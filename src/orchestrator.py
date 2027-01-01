"""LangGraph ReAct agent: reasoner -> tools -> reasoner ... -> answer.

An answer that used the policy documents goes through a checker, which removes steps the
documents do not support."""

import os
import re
import uuid
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from openai import BadRequestError

from src.agent_tools import FDE_TOOLS
from src.config import PROJECT_ROOT, require

MAX_TOOL_ROUNDS = 6  # then the agent must answer with what it has
MAX_STEPS = 20  # stops a confused agent from calling tools for ever


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


# provider: (default model, API key setting, base URL, max tokens per reply)
PROVIDERS = {
    # Free. Groq counts the reply allowance towards its per-minute limit, so keep it small.
    "groq": ("openai/gpt-oss-120b", "GROQ_API_KEY", "https://api.groq.com/openai/v1", 2000),
    "deepseek": ("deepseek-v4-flash", "DEEPSEEK_API_KEY", "https://api.deepseek.com", 4096),
    "openai": ("gpt-4o", "OPENAI_API_KEY", None, 4096),
}


def llm_name() -> str:
    provider = (os.getenv("AGENT_LLM") or "groq").strip().lower()
    if provider not in PROVIDERS:
        raise ValueError(f"AGENT_LLM must be one of: {', '.join(PROVIDERS)}")
    return f"{provider}/{os.getenv('AGENT_MODEL') or PROVIDERS[provider][0]}"


def build_llm():
    from langchain_openai import ChatOpenAI

    provider, model = llm_name().split("/", 1)
    _, key_name, base_url, max_tokens = PROVIDERS[provider]
    # Retries wait as long as the provider asks, which rides out per-minute limits.
    return ChatOpenAI(
        model=model, api_key=require(key_name), base_url=base_url,
        temperature=0, max_tokens=max_tokens, timeout=90, max_retries=4,
    )


def _prompt(name: str) -> SystemMessage:
    return SystemMessage((PROJECT_ROOT / "src" / "prompts" / name).read_text(encoding="utf-8"))


def _this_turn(messages: list) -> list:
    """The messages from the latest question on."""
    return messages[max(i for i, m in enumerate(messages) if m.type == "human"):]


def _excerpts(messages: list) -> list[str]:
    """Policy text found for the latest question."""
    return [m.text for m in _this_turn(messages)
            if m.type == "tool" and m.name == "search_compliance_sop" and "<excerpt>" in m.text]


# Steps, table rows and headings. Prose stays, because it holds the answer itself.
_REMOVABLE = re.compile(r"\s*([-*\u2022]\s|\d+[.)]\s|\||#|\*\*[^*]+\*\*:?\s*$)")
_STEP = re.compile(r"\d+([.)]\s)")


def remove_lines(lines: list[str], verdict: str) -> str:
    """Apply the checker's verdict, such as "4, 6" or "none". Anything else removes nothing."""
    verdict = verdict.strip().strip(".")
    if not re.fullmatch(r"\d+(\s*,\s*\d+)*", verdict):
        return "\n".join(lines)
    first = next((i for i, line in enumerate(lines, start=1) if line.strip()), 0)
    removed = {n for n in map(int, verdict.split(","))
               if first < n <= len(lines) and _REMOVABLE.match(lines[n - 1])}
    kept, step = [], 0
    for i, line in enumerate(lines, start=1):
        if i in removed:
            continue
        if _STEP.match(line):  # close the gaps in a numbered list
            step += 1
            line = _STEP.sub(rf"{step}\1", line, count=1)
        elif line.strip() and not line[0].isspace():
            step = 0
        kept.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def build_agent(llm=None):
    llm = llm or build_llm()
    llm_with_tools = llm.bind_tools(FDE_TOOLS)
    prompt, checker_prompt = _prompt("system_prompt.md"), _prompt("checker_prompt.md")

    names = ", ".join(t.name for t in FDE_TOOLS)
    reminder = SystemMessage(f"Your last reply was rejected: it was not a valid tool call. The only tools are {names}. "
                             "Call one of them, or answer from the results you already have.")
    empty = SystemMessage("Your last reply was empty. Write the answer for the user now.")

    def reasoner(state: AgentState):
        messages = [prompt, *state["messages"]]
        if sum(m.type == "ai" for m in _this_turn(messages)) >= MAX_TOOL_ROUNDS:
            messages.append(SystemMessage("Do not call any more tools. Answer now from the results above, "
                                          "and say what could not be found."))
        for attempt in range(3):
            try:
                reply = llm_with_tools.invoke(messages)
                if reply.tool_calls or reply.text.strip():
                    break
                problem = empty  # the model sometimes stops without writing its answer
            except BadRequestError as error:
                # The model sometimes invents a tool. The provider then rejects its whole reply.
                if "tool" not in str(error).lower() or attempt == 2:
                    raise
                problem = reminder
            messages = [*messages, problem]
        else:
            reply = AIMessage("I couldn't write an answer to that. Please ask again.")
        return {"messages": [reply]}

    def checker(state: AgentState):
        """The checker reads untrusted documents too, so it may only remove lines. A poisoned
        document can then make an answer shorter, but cannot put words into it."""
        messages = state["messages"]
        draft = messages[-1]
        lines = draft.text.splitlines()
        numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(lines, start=1))
        request = (f"<question>\n{_this_turn(messages)[0].text}\n</question>\n\n"
                   + "\n\n".join(dict.fromkeys(_excerpts(messages)))
                   + f"\n\n<draft>\n{numbered}\n</draft>")
        verdict = llm.invoke([checker_prompt, HumanMessage(request)]).text
        # The same id replaces the draft, so later questions build on the checked answer.
        return {"messages": [AIMessage(remove_lines(lines, verdict), id=draft.id)]}

    def next_step(state: AgentState) -> str:
        if state["messages"][-1].tool_calls:
            return "tools"
        return "checker" if _excerpts(state["messages"]) else END

    graph = StateGraph(AgentState)
    graph.add_node("reasoner", reasoner)
    graph.add_node("tools", ToolNode(FDE_TOOLS))
    graph.add_edge(START, "reasoner")
    graph.add_node("checker", checker)
    graph.add_conditional_edges("reasoner", next_step, ["tools", "checker", END])
    graph.add_edge("tools", "reasoner")
    graph.add_edge("checker", END)
    return graph.compile(checkpointer=MemorySaver())


def run_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS}


def stream_steps(agent, question: str, thread_id: str):
    """Yield one plain dict per step, used by the terminal chat, the UI and the audit log.

    An answer that goes to the checker is yielded first as a "draft", so the audit log shows both."""
    searched = False
    for event in agent.stream({"messages": [("user", question)]}, run_config(thread_id), stream_mode="updates"):
        for node, update in event.items():
            for message in update["messages"]:
                if node == "tools":
                    searched |= message.name == "search_compliance_sop" and "<excerpt>" in str(message.content)
                    yield {"type": "tool_output", "node": node, "tool": message.name, "content": str(message.content)}
                elif message.tool_calls:
                    for call in message.tool_calls:
                        yield {"type": "tool_input", "node": node, "tool": call["name"], "content": call["args"]}
                else:
                    kind = "draft" if searched and node == "reasoner" else "answer"
                    yield {"type": kind, "node": node, "tool": None, "content": str(message.text)}


if __name__ == "__main__":
    print(f"Cold chain assistant ({llm_name()}). Type 'exit' to stop.")
    agent, thread = build_agent(), str(uuid.uuid4())
    while (question := input("\nDispatcher: ").strip()).lower() not in ("exit", "quit"):
        if not question:
            continue
        for step in stream_steps(agent, question, thread):
            if step["type"] == "tool_input":
                print(f"  [calling {step['tool']}: {step['content']}]")
            elif step["type"] == "answer":
                print(f"\nAssistant: {step['content']}")
