"""The three tools the agent can call. Errors come back as text so the agent can
correct itself or report the gap instead of guessing."""

import re
from functools import lru_cache

import requests
from langchain_core.tools import tool
from sqlalchemy.exc import SQLAlchemyError

from src import easy
from src.config import easy_mode, require, sql_engine

MAX_ROWS = 10
QUERY_TIMEOUT_SECONDS = 30
WIND_RISK_KMH = 40

# Defence in depth only. The real protection is the agent login's permissions, or the
# read-only file in easy mode.
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|truncate|exec|execute|grant|revoke|deny|"
    r"into|commit|attach|detach|pragma|vacuum|load_extension|openrowset|opendatasource|openquery|waitfor|shutdown|backup|restore|dbcc)\b",
    re.IGNORECASE,
)


def check_sql(sql: str) -> str | None:
    """Return the reason a query is refused, or None if it may run."""
    # Blank out string literals so their contents cannot trigger a false match.
    bare = re.sub(r"'(?:[^']|'')*'", "''", sql).strip()
    if "--" in bare or "/*" in bare:
        return "comments are not allowed"
    if ";" in bare.rstrip("; \n\t"):
        return "only one statement is allowed"
    if not re.match(r"(select|with)\b", bare, re.IGNORECASE):
        return "only SELECT queries are allowed"
    if match := _FORBIDDEN.search(bare):
        return f"'{match.group(0)}' is not allowed"
    return None


@lru_cache(maxsize=1)
def agent_engine():
    if easy_mode():
        return easy.fleet_engine()
    return sql_engine(require("SQL_AGENT_USER"), require("SQL_AGENT_PASSWORD"), pool_pre_ping=True)


_TABLE, _DIALECT = (
    ("fleet", "SQLite syntax (LIMIT, not TOP)") if easy_mode()
    else ("FDE_Views.VW_ACTIVE_FLEET", "T-SQL syntax (TOP, not LIMIT)")
)
_QUERY_DESCRIPTION = f"""Run one read-only SELECT against the fleet telemetry table {_TABLE}. Use {_DIALECT}.

One row per hour, January 2021 to August 2024. Positions span latitude 30 to 50 and
longitude -120 to -70, so filter by position for any region, including Southern
California. For a period, use recorded_at_utc >= the first day AND recorded_at_utc < the day after the
last day. Do not use BETWEEN with dates: it leaves out most of the last day. Treat the latest recorded_at_utc as "now". There are no shipment, vehicle,
driver or product columns. At most {MAX_ROWS} rows are returned, so use COUNT, AVG,
GROUP BY or a sorted, limited query.

Columns:
  recorded_at_utc ('YYYY-MM-DD HH:MM:SS'), latitude, longitude,
  cargo_temperature_c (IoT sensor, Celsius), eta_delay_hours (positive = late),
  traffic_congestion_level (0-10), port_congestion_index (0-10), weather_severity (0-1),
  cargo_condition (0-1), route_risk_level (0-10), disruption_likelihood (0-1),
  delay_probability (0-1),
  risk_classification ('Low Risk', 'Moderate Risk', 'High Risk'),
  delivery_time_deviation_hours, shipping_cost_usd,
  driver_behavior_score (0-1), driver_fatigue_score (0-1)
"""


@tool(description=_QUERY_DESCRIPTION)
def query_telemetry_database(sql_query: str) -> str:
    if reason := check_sql(sql_query):
        return f"SECURITY BLOCK: {reason}."
    try:
        with agent_engine().connect() as conn:
            if not easy_mode():
                conn.connection.driver_connection.timeout = QUERY_TIMEOUT_SECONDS
            result = conn.exec_driver_sql(sql_query)
            columns = list(result.keys())
            rows = result.fetchmany(MAX_ROWS + 1)
    except (SQLAlchemyError, ValueError) as error:
        return f"DATABASE ERROR: {getattr(error, 'orig', None) or error}"
    if not rows:
        return "The query ran but matched no rows."
    lines = [" | ".join(columns)] + [" | ".join(str(v) for v in row) for row in rows[:MAX_ROWS]]
    if len(rows) > MAX_ROWS:
        lines.append(f"(Only the first {MAX_ROWS} rows are shown. More rows matched.)")
    return "\n".join(lines)


@tool
def check_corridor_conditions(latitude: float, longitude: float) -> str:
    """Get the live outside temperature and wind at a GPS position.

    This is the weather right now, while the fleet telemetry is historical.
    """
    try:
        response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": latitude, "longitude": longitude, "current": "temperature_2m,wind_speed_10m"},
            timeout=6,
        )
        if response.status_code == 429:
            return "WEATHER API ERROR: the free request limit is used up. Do not estimate live conditions."
        response.raise_for_status()
        current = response.json()["current"]
        temperature, wind = current["temperature_2m"], current["wind_speed_10m"]
    except (requests.RequestException, KeyError, ValueError) as error:
        return f"WEATHER API ERROR: live conditions are unavailable ({type(error).__name__}). Do not estimate them."
    risk = "high wind, disruption possible" if wind >= WIND_RISK_KMH else "normal"
    return (
        f"Live weather at {latitude}, {longitude}: {temperature}°C, wind {wind} km/h. "
        f"Wind risk: {risk} (threshold {WIND_RISK_KMH} km/h)."
    )


# A document must not be able to close its own excerpt and pose as something else.
_TAG = re.compile(r"<\s*/?\s*excerpt\s*>", re.IGNORECASE)


@lru_cache(maxsize=1)
def sop_retriever():
    from langchain_pinecone import PineconeVectorStore

    from src.embeddings import get_embeddings, index_name

    store = PineconeVectorStore(
        index_name=index_name(), embedding=get_embeddings(), pinecone_api_key=require("PINECONE_API_KEY")
    )
    return store.as_retriever(search_kwargs={"k": 3})


@tool
def search_compliance_sop(question: str) -> str:
    """Search the company's standard operating procedures: temperature limits, breach
    protocols, port congestion, diversion rules and Tier 1 / Tier 2 escalation."""
    try:
        documents = easy.search_sop(question) if easy_mode() else sop_retriever().invoke(question)
    except Exception as error:  # Pinecone, model download and config errors share no base class
        return f"SOP SEARCH ERROR: {type(error).__name__}: {error}. Do not guess what the SOP says."
    if not documents:
        return "No matching SOP clause was found. After two searches without a match, tell the user."
    return "\n\n".join(
        f"<excerpt>\n[Source: {doc.metadata.get('source_file', 'unknown')}"
        + (f", page {int(doc.metadata['page'])}" if "page" in doc.metadata else "")
        + f"]\n{_TAG.sub('', doc.page_content)}\n</excerpt>"
        for doc in documents
    )


FDE_TOOLS = [query_telemetry_database, check_corridor_conditions, search_compliance_sop]


if __name__ == "__main__":
    print("--- SQL telemetry ---")
    print(query_telemetry_database.invoke(f"SELECT COUNT(*) AS total FROM {_TABLE}"))
    print("\n--- Live weather ---")
    print(check_corridor_conditions.invoke({"latitude": 34.05, "longitude": -118.24}))
    print("\n--- SOP search ---")
    print(search_compliance_sop.invoke("What if fresh perishables go above 4 degrees?"))
