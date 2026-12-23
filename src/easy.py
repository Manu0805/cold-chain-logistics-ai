"""Easy mode: SQLite files and built-in SOP search, so only one free API key is needed."""

import io
import math
import os
import re
import sqlite3
import time
import zipfile
from functools import lru_cache
from threading import Lock

import pandas as pd
import requests
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.pool import NullPool

from src.config import POLICY_DIR, PROJECT_ROOT, RAW_DIR
from src.sop_parser import SUPPORTED, parse_and_chunk

LOCAL_DIR = PROJECT_ROOT / "data" / "local"
FLEET_DB = LOCAL_DIR / "fleet.db"
AUDIT_DB = LOCAL_DIR / "audit.db"
KAGGLE_URL = "https://www.kaggle.com/api/v1/datasets/download/datasetengineer/logistics-and-supply-chain-dataset"
QUERY_TIMEOUT_SECONDS = 15

# Same readable names as sql/security.sql.
COLUMNS = {
    "timestamp": "recorded_at_utc",
    "vehicle_gps_latitude": "latitude",
    "vehicle_gps_longitude": "longitude",
    "iot_temperature": "cargo_temperature_c",
    "eta_variation_hours": "eta_delay_hours",
    "traffic_congestion_level": "traffic_congestion_level",
    "port_congestion_level": "port_congestion_index",
    "weather_condition_severity": "weather_severity",
    "cargo_condition_status": "cargo_condition",
    "route_risk_level": "route_risk_level",
    "disruption_likelihood_score": "disruption_likelihood",
    "delay_probability": "delay_probability",
    "risk_classification": "risk_classification",
    "delivery_time_deviation": "delivery_time_deviation_hours",
    "shipping_costs": "shipping_cost_usd",
    "driver_behavior_score": "driver_behavior_score",
    "fatigue_monitoring_score": "driver_fatigue_score",
}
_setup_lock = Lock()


def _load_source() -> tuple[pd.DataFrame, str]:
    """A CSV in data/raw, else the Kaggle download, else synthetic data."""
    files = sorted(f for f in RAW_DIR.glob("*.csv") if not f.name.startswith("sample_"))
    if files:
        return pd.read_csv(files[0]), "Kaggle dataset"
    try:
        response = requests.get(KAGGLE_URL, timeout=60)
        response.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            name = next(n for n in archive.namelist() if n.endswith(".csv"))
            return pd.read_csv(archive.open(name)), "Kaggle dataset"
    except (requests.RequestException, zipfile.BadZipFile, StopIteration):
        from src.sample_data import generate

        return generate(), "synthetic sample data"


def ensure_databases() -> None:
    """Build both files on first use."""
    with _setup_lock:
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        if not FLEET_DB.exists():
            df, source = _load_source()
            df = df[list(COLUMNS)].rename(columns=COLUMNS)
            df["recorded_at_utc"] = pd.to_datetime(df["recorded_at_utc"]).dt.strftime("%Y-%m-%d %H:%M:%S")
            # Build under another name, so a half-written file is never used.
            building = FLEET_DB.with_suffix(".building")
            building.unlink(missing_ok=True)
            conn = sqlite3.connect(building)
            df.to_sql("fleet", conn, index=False)
            pd.DataFrame({"source": [source]}).to_sql("data_source", conn, index=False)
            conn.commit()
            conn.close()
            building.replace(FLEET_DB)
        conn = sqlite3.connect(AUDIT_DB)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS agent_audit_log (id INTEGER PRIMARY KEY, "
            "logged_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, session_id TEXT NOT NULL, "
            "node_name TEXT NOT NULL, tool_name TEXT, content TEXT NOT NULL)"
        )
        conn.commit()
        conn.close()


def _connect_read_only() -> sqlite3.Connection:
    conn = sqlite3.connect(f"{FLEET_DB.as_uri()}?mode=ro", uri=True, check_same_thread=False)
    conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)  # no reaching the audit file with ATTACH
    deadline = time.monotonic() + QUERY_TIMEOUT_SECONDS
    conn.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    return conn


@lru_cache(maxsize=1)
def fleet_engine() -> Engine:
    """The file is opened read-only, so no query can change it."""
    ensure_databases()
    # NullPool: each query gets a new connection and so its own time limit.
    return create_engine("sqlite://", creator=_connect_read_only, poolclass=NullPool)


@lru_cache(maxsize=1)
def audit_engine() -> Engine:
    ensure_databases()
    return create_engine(f"sqlite:///{AUDIT_DB}", connect_args={"timeout": 10})


def data_source() -> str:
    with fleet_engine().connect() as conn:
        return conn.execute(text("SELECT source FROM data_source")).scalar_one()


@lru_cache(maxsize=1)
def _sop_chunks():
    return [c for p in sorted(POLICY_DIR.iterdir()) if p.suffix.lower() in SUPPORTED for c in parse_and_chunk(p)]


def _words(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", value.lower()))


def search_sop(question: str, limit: int = 12) -> list:
    """Small SOPs are returned whole, so nothing is missed. Larger sets are ranked by
    shared words, with rare words counting more."""
    chunks = _sop_chunks()
    if len(chunks) <= limit:
        return list(chunks)
    bags = [_words(c.page_content) for c in chunks]
    weight = {w: math.log(len(bags) / n) for w in _words(question) if (n := sum(w in b for b in bags))}
    scores = [sum(weight[w] for w in weight if w in bag) for bag in bags]
    ranked = sorted(range(len(chunks)), key=lambda i: -scores[i])
    return [chunks[i] for i in ranked[:limit] if scores[i] > 0]


def audit_password() -> str:
    return os.getenv("AUDIT_PASSWORD", "").strip()
