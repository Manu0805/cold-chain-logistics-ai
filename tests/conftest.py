import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture(scope="session")
def database():
    """Skip database tests when SQL Server is not set up."""
    from src.agent_tools import agent_engine

    try:
        agent_engine().connect().close()
    except Exception as error:
        pytest.skip(f"SQL Server not available: {type(error).__name__}")
    return agent_engine()
