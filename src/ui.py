"""Streamlit app. Run from the project root: streamlit run src/ui.py"""

import json
import sys
import uuid
from pathlib import Path

import streamlit as st
from langgraph.errors import GraphRecursionError
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import audit
from src.orchestrator import build_agent, llm_name, stream_steps

CHAT, AUDIT = "Dispatch console", "Security & audit logs"
EXAMPLES = [
    "How many high-risk readings were there in the first 15 days of January 2024?",
    "Find the latest readings near Los Angeles (34.05, -118.24). Do any break the fresh perishables limits?",
    "I'm new on the night shift. What is the difference between Tier 1 and Tier 2?",
]

st.set_page_config(page_title="Cold Chain Assistant", page_icon="❄️", layout="wide")


@st.cache_resource(show_spinner="Starting the assistant...")
def get_agent():
    return build_agent()


def new_session() -> None:
    st.session_state.thread_id = str(uuid.uuid4())
    st.session_state.messages = []


def show_step(step: dict) -> None:
    if step["type"] == "tool_input":
        with st.expander(f"Called {step['tool']}"):
            st.code(json.dumps(step["content"], indent=2, ensure_ascii=False), language="json")
    elif step["type"] == "tool_output":
        with st.expander(f"Result from {step['tool']}"):
            st.code(step["content"], language=None)


def answer(question: str) -> dict:
    """Run one turn. Every step is logged before it is shown; if logging fails, the turn stops."""
    session, steps, reply = st.session_state.thread_id, [], ""
    with st.status("Working...", expanded=True) as status:
        try:
            audit.write_step(session, {"node": "user", "tool": None, "content": question})
            for step in stream_steps(get_agent(), question, session):
                audit.write_step(session, step)
                if step["type"] == "answer":
                    reply = step["content"]
                else:
                    steps.append(step)
                    show_step(step)
            status.update(label="Done", state="complete", expanded=False)
        except Exception as error:
            status.update(label="Something went wrong", state="error")
            # A turn that stops halfway leaves unanswered tool calls in the agent's
            # memory, which the LLM would reject next time. Start a clean thread.
            st.session_state.thread_id = str(uuid.uuid4())
            if isinstance(error, SQLAlchemyError):
                reply = "I can't reach the database or its audit log, so I stopped. Please contact support."
            elif isinstance(error, GraphRecursionError):
                reply = "I couldn't finish that in a reasonable number of steps. Try a narrower question."
            elif isinstance(error, ValueError):
                reply = f"Setup problem: {error}"
            else:
                reply = f"The assistant failed ({type(error).__name__}). Please try again."
            print(f"[{session}] {type(error).__name__}: {error}", file=sys.stderr)
    return {"role": "assistant", "content": reply, "steps": steps}


def chat_page() -> None:
    st.title("Cold Chain Assistant")
    st.caption("Ask about fleet temperatures, delays, risk, live weather or company procedure.")
    for entry in st.session_state.messages:
        with st.chat_message(entry["role"]):
            if entry.get("steps"):
                with st.status("Done", state="complete", expanded=False):
                    for step in entry["steps"]:
                        show_step(step)
            st.markdown(entry["content"])

    question = st.chat_input("Ask a question")
    if not st.session_state.messages and not question:
        for example in EXAMPLES:
            if st.button(example):
                question = example
    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            entry = answer(question)
        st.session_state.messages.append(entry)
        st.rerun()


def audit_page() -> None:
    st.title("Security & audit logs")
    st.caption("Sign in with the auditor database login. The latest 500 entries are shown.")
    with st.form("audit_login"):
        left, right = st.columns(2)
        user = left.text_input("Username")
        password = right.text_input("Password", type="password")
        submitted = st.form_submit_button("Load logs")
    if submitted:
        try:
            st.dataframe(audit.read_log(user, password), height=600, hide_index=True)
        except SQLAlchemyError:
            st.error("Could not load the logs. Check the username and password.")


if "thread_id" not in st.session_state:
    new_session()

with st.sidebar:
    st.header("Command center")
    page = st.radio("View", [CHAT, AUDIT])
    st.divider()
    st.caption(f"Model: {llm_name()}")
    st.caption(f"Session: {st.session_state.thread_id[:8]}")
    if st.button("New session"):
        new_session()
        st.rerun()

if page == CHAT:
    chat_page()
else:
    audit_page()
