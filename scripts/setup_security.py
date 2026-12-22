"""Create the agent's view, the audit log and the restricted logins."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import PROJECT_ROOT, require, sql_engine


def main() -> None:
    values = {
        "AGENT_USER": require("SQL_AGENT_USER"),
        "AGENT_PASSWORD": require("SQL_AGENT_PASSWORD").replace("'", "''"),
        "AUDITOR_USER": require("SQL_AUDITOR_USER"),
        "AUDITOR_PASSWORD": require("SQL_AUDITOR_PASSWORD").replace("'", "''"),
    }
    for name in ("AGENT_USER", "AUDITOR_USER"):
        if not re.fullmatch(r"\w+", values[name]):
            sys.exit(f"SQL_{name} may contain only letters, digits and underscores.")

    script = (PROJECT_ROOT / "sql" / "security.sql").read_text(encoding="utf-8")
    engine = sql_engine(require("SQL_ADMIN_USER"), require("SQL_ADMIN_PASSWORD"), isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        # GO is a client-side separator, so each batch is sent on its own.
        for batch in re.split(r"(?im)^\s*GO\s*$", script):
            batch = re.sub(r"\$\((\w+)\)", lambda m: values[m.group(1)], batch).strip()
            if batch:
                conn.exec_driver_sql(batch)
    print("Security layer ready: view, audit log, agent login and auditor login.")


if __name__ == "__main__":
    main()
