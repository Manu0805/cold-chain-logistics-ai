"""Audit trail kept in the client's own database, so no trace data leaves it."""

import json

import pandas as pd
from sqlalchemy import text

from src.agent_tools import agent_engine
from src.config import sql_engine

TABLE = "FDE_Views.AGENT_AUDIT_LOG"


def write_step(session_id: str, step: dict) -> None:
    content = step["content"]
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False)
    with agent_engine().begin() as conn:
        conn.execute(
            text(f"INSERT INTO {TABLE} (session_id, node_name, tool_name, content) VALUES (:s, :n, :t, :c)"),
            {"s": session_id, "n": step["node"], "t": step["tool"], "c": content},
        )


def read_log(user: str, password: str, limit: int = 500) -> pd.DataFrame:
    """The database checks the login, so no auditor password is stored in the app."""
    engine = sql_engine(user, password)
    try:
        with engine.connect() as conn:
            return pd.read_sql(text(f"SELECT TOP {int(limit)} * FROM {TABLE} ORDER BY id DESC"), conn)
    finally:
        engine.dispose()
