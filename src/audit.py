"""Audit trail kept in the client's own database, so no trace data leaves it."""

import hmac
import json

import pandas as pd
from sqlalchemy import text

from src import easy
from src.agent_tools import agent_engine
from src.config import easy_mode, sql_engine

TABLE = "agent_audit_log" if easy_mode() else "FDE_Views.AGENT_AUDIT_LOG"


def write_step(session_id: str, step: dict) -> None:
    content = step["content"]
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False)
    engine = easy.audit_engine() if easy_mode() else agent_engine()
    with engine.begin() as conn:
        conn.execute(
            text(f"INSERT INTO {TABLE} (session_id, node_name, tool_name, content) VALUES (:s, :n, :t, :c)"),
            {"s": session_id, "n": step["node"], "t": step["tool"], "c": content},
        )


def read_easy_log(password: str, limit: int = 500) -> pd.DataFrame | None:
    """Easy mode has no database logins, so one password from the settings guards the log."""
    expected = easy.audit_password()
    if not expected or not hmac.compare_digest(password.encode(), expected.encode()):
        return None
    with easy.audit_engine().connect() as conn:
        return pd.read_sql(text(f"SELECT * FROM {TABLE} ORDER BY id DESC LIMIT {int(limit)}"), conn)


def read_log(user: str, password: str, limit: int = 500) -> pd.DataFrame:
    """The database checks the login, so no auditor password is stored in the app."""
    engine = sql_engine(user, password)
    try:
        with engine.connect() as conn:
            return pd.read_sql(text(f"SELECT TOP {int(limit)} * FROM {TABLE} ORDER BY id DESC"), conn)
    finally:
        engine.dispose()
