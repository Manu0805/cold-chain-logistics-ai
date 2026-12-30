"""LangGraph ReAct agent: reasoner -> tools -> reasoner ... -> answer."""

import os
import uuid
from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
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


def build_agent(llm=None):
    llm_with_tools = (llm or build_llm()).bind_tools(FDE_TOOLS)
    prompt = SystemMessage((PROJECT_ROOT / "src" / "prompts" / "system_prompt.md").read_text(encoding="utf-8"))

    names = ", ".join(t.name for t in FDE_TOOLS)
    reminder = SystemMessage(f"Your last reply was rejected: it was not a valid tool call. The only tools are {names}. "
                             "Call one of them, or answer from the results you already have.")

    def reasoner(state: AgentState):
        messages = [prompt, *state["messages"]]
        last_question = max(i for i, m in enumerate(messages) if m.type == "human")
        if sum(m.type == "ai" for m in messages[last_question:]) >= MAX_TOOL_ROUNDS:
            messages.append(SystemMessage("Do not call any more tools. Answer now from the results above, "
                                          "and say what could not be found."))
        for _ in range(2):
            try:
                return {"messages": [llm_with_tools.invoke(messages)]}
            except BadRequestError as error:
                # The model sometimes invents a tool. The provider then rejects its whole reply.
                if "tool" not in str(error).lower():
                    raise
                messages = [*messages, reminder]
        return {"messages": [llm_with_tools.invoke(messages)]}

    graph = StateGraph(AgentState)
    graph.add_node("reasoner", reasoner)
    graph.add_node("tools", ToolNode(FDE_TOOLS))
    graph.add_edge(START, "reasoner")
    graph.add_conditional_edges("reasoner", tools_condition)
    graph.add_edge("tools", "reasoner")
    return graph.compile(checkpointer=MemorySaver())


def run_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS}


def stream_steps(agent, question: str, thread_id: str):
    """Yield one plain dict per step, used by the terminal chat, the UI and the audit log."""
    for event in agent.stream({"messages": [("user", question)]}, run_config(thread_id), stream_mode="updates"):
        for node, update in event.items():
            for message in update["messages"]:
                if node == "tools":
                    yield {"type": "tool_output", "node": node, "tool": message.name, "content": str(message.content)}
                elif message.tool_calls:
                    for call in message.tool_calls:
                        yield {"type": "tool_input", "node": node, "tool": call["name"], "content": call["args"]}
                else:
                    yield {"type": "answer", "node": node, "tool": None, "content": str(message.text)}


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
