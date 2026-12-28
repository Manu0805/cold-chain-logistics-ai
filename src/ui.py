"""Streamlit app. Run from the project root: streamlit run src/ui.py"""

import json
import os
import sys
import uuid
from pathlib import Path

import streamlit as st
from langgraph.errors import GraphRecursionError
from openai import AuthenticationError, RateLimitError
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:  # Streamlit Community Cloud keeps settings in st.secrets; the app reads the environment.
    for key, value in st.secrets.items():
        if isinstance(value, str):
            os.environ.setdefault(key, value)
except FileNotFoundError:
    pass

from src import audit, easy
from src.config import easy_mode
from src.orchestrator import build_agent, llm_name, stream_steps

MAX_QUESTIONS = 20  # per session, so one visitor cannot use up the shared model quota
MAX_LENGTH = 500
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


@st.cache_resource(show_spinner="Preparing the fleet data (first run only)...")
def fleet_data_source() -> str:
    return easy.data_source()


def new_session() -> None:
    st.session_state.thread_id = str(uuid.uuid4())
    st.session_state.messages = []
    st.session_state.rated = set()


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
            elif isinstance(error, RateLimitError):
                reply = "The AI provider's usage limit is reached. Wait a minute, or try again tomorrow if it keeps happening."
            elif isinstance(error, AuthenticationError):
                reply = "Setup problem: the AI provider rejected the API key."
            elif isinstance(error, ValueError):
                reply = f"Setup problem: {error}"
            else:
                reply = f"The assistant failed ({type(error).__name__}). Please try again."
            print(f"[{session}] {type(error).__name__}: {error}", file=sys.stderr)
    return {"role": "assistant", "content": reply, "steps": steps}


def show_feedback() -> None:
    """Ask about the latest answer and store the reply in the audit log."""
    turn = len(st.session_state.messages)
    if turn in st.session_state.rated:
        st.caption("Thanks for your feedback.")
        return
    with st.form(f"feedback_{st.session_state.thread_id}_{turn}"):
        st.write("Did this answer help you decide what to do?")
        vote = st.radio("Your answer", ["Yes", "Partly", "No"], index=None, horizontal=True, label_visibility="collapsed")
        comment = st.text_input("What was missing or confusing? (optional)", max_chars=MAX_LENGTH)
        sent = st.form_submit_button("Send feedback")
    if sent and vote:
        try:
            audit.write_step(
                st.session_state.thread_id,
                {"node": "feedback", "tool": None, "content": {
                    "question": st.session_state.messages[-2]["content"], "helped": vote, "comment": comment}},
            )
        except SQLAlchemyError:
            st.error("Your feedback could not be saved.")
            return
        st.session_state.rated.add(turn)
        st.rerun()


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

    if st.session_state.messages:
        show_feedback()
    asked = sum(m["role"] == "user" for m in st.session_state.messages)
    if asked >= MAX_QUESTIONS:
        st.info("You have reached the question limit for this session. Thank you for trying the demo.")
        return
    question = st.chat_input("Ask a question", max_chars=MAX_LENGTH)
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


def easy_audit_page() -> None:
    st.caption("The latest 500 entries are shown.")
    if not easy.audit_password():
        st.info("To view the logs, set AUDIT_PASSWORD in your settings and restart the app.")
        return
    with st.form("audit_login"):
        password = st.text_input("Audit password", type="password")
        submitted = st.form_submit_button("Load logs")
    if submitted:
        log = audit.read_easy_log(password)
        if log is None:
            st.error("Wrong password.")
        else:
            st.dataframe(log, height=600, hide_index=True)


def audit_page() -> None:
    st.title("Security & audit logs")
    if easy_mode():
        easy_audit_page()
        return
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
    if easy_mode():
        st.caption(f"Data: {fleet_data_source()}")
    st.caption(f"Session: {st.session_state.thread_id[:8]}")
    if st.button("New session"):
        new_session()
        st.rerun()

if page == CHAT:
    chat_page()
else:
    audit_page()
