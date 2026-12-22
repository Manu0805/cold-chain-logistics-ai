"""LangGraph ReAct agent: reasoner -> tools -> reasoner ... -> answer."""

import os
import uuid
from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from src.agent_tools import FDE_TOOLS
from src.config import PROJECT_ROOT, require

MAX_STEPS = 20  # stops a confused agent from calling tools for ever


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def llm_name() -> str:
    provider = (os.getenv("AGENT_LLM") or "deepseek").strip().lower()
    default = {"deepseek": "deepseek-v4-flash", "openai": "gpt-4o"}.get(provider)
    if default is None:
        raise ValueError("AGENT_LLM must be 'deepseek' or 'openai'")
    return f"{provider}/{os.getenv('AGENT_MODEL') or default}"


def build_llm():
    from langchain_openai import ChatOpenAI

    provider, model = llm_name().split("/", 1)
    common = dict(model=model, temperature=0, max_tokens=4096, timeout=90)
    if provider == "openai":
        return ChatOpenAI(api_key=require("OPENAI_API_KEY"), **common)
    return ChatOpenAI(api_key=require("DEEPSEEK_API_KEY"), base_url="https://api.deepseek.com", **common)


def build_agent(llm=None):
    llm_with_tools = (llm or build_llm()).bind_tools(FDE_TOOLS)
    prompt = SystemMessage((PROJECT_ROOT / "src" / "prompts" / "system_prompt.md").read_text(encoding="utf-8"))

    def reasoner(state: AgentState):
        return {"messages": [llm_with_tools.invoke([prompt, *state["messages"]])]}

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
