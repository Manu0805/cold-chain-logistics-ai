"""Settings and database connections shared by the app and the scripts.

APP_MODE=easy (default) uses local SQLite files; enterprise uses SQL Server and Pinecone."""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, Engine, create_engine

PROJECT_ROOT = Path(__file__).resolve().parent.parent
POLICY_DIR = PROJECT_ROOT / "data" / "policy"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
CACHE_DIR = PROJECT_ROOT / ".cache"

load_dotenv(PROJECT_ROOT / ".env")


def easy_mode() -> bool:
    mode = (os.getenv("APP_MODE") or "easy").strip().lower()
    if mode not in ("easy", "enterprise"):
        raise ValueError("APP_MODE must be 'easy' or 'enterprise'")
    return mode == "easy"


def require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"{name} is not set. Add it to {PROJECT_ROOT / '.env'}")
    return value


def database_name() -> str:
    return os.getenv("SQL_DATABASE") or "ColdChainLegacy"


def sql_engine(user: str, password: str, database: str | None = None, **kwargs) -> Engine:
    url = URL.create(
        "mssql+pyodbc",
        username=user,
        password=password,
        host=os.getenv("SQL_SERVER_HOST") or "localhost",
        port=int(os.getenv("SQL_SERVER_PORT") or 1433),
        database=database or database_name(),
        query={
            "driver": "ODBC Driver 18 for SQL Server",
            "Encrypt": "yes",
            # The SQL Server container uses a self-signed certificate.
            "TrustServerCertificate": "yes",
        },
    )
    return create_engine(url, connect_args={"timeout": 10}, **kwargs)
