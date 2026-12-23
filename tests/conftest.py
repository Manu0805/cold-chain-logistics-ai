import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture(scope="session")
def sql_server(database):
    from src.config import easy_mode

    if easy_mode():
        pytest.skip("needs APP_MODE=enterprise")
    return database


@pytest.fixture(scope="session")
def database():
    """The agent's database in the current mode; skips when it is not available."""
    from src.agent_tools import agent_engine

    try:
        agent_engine().connect().close()
    except Exception as error:
        pytest.skip(f"SQL Server not available: {type(error).__name__}")
    return agent_engine()
