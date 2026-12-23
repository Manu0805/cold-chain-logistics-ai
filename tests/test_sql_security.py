import pytest
from sqlalchemy.exc import DBAPIError

from src.agent_tools import check_sql, query_telemetry_database

VIEW = "FDE_Views.VW_ACTIVE_FLEET"


@pytest.mark.parametrize("sql", [
    f"SELECT TOP 5 * FROM {VIEW}",
    f"  select count(*) from {VIEW};  ",
    f"WITH x AS (SELECT latitude FROM {VIEW}) SELECT COUNT(*) FROM x",
    f"SELECT COUNT(*) FROM {VIEW} WHERE risk_classification = 'drop; delete -- it''s text'",
])
def test_reads_are_allowed(sql):
    assert check_sql(sql) is None


@pytest.mark.parametrize("sql", [
    "DELETE FROM x",
    "SELECT 1; DROP TABLE x",
    "SELECT 1 DELETE FROM x",
    "SELECT * INTO copy FROM x",
    "SELECT 1 -- hidden",
    "SELECT 1 /* hidden */",
    "WITH x AS (SELECT 1 a) DELETE FROM x",
    "EXEC xp_cmdshell 'dir'",
    "",
])
def test_everything_else_is_blocked(sql):
    assert check_sql(sql)


@pytest.mark.parametrize("sql", [
    "SELECT TOP 1 * FROM dbo.TBL_SC_FLEET_HISTO",
    "DELETE FROM dbo.TBL_SC_FLEET_HISTO",
    f"UPDATE {VIEW} SET cargo_temperature_c = 2",
    f"DELETE FROM {VIEW}",
    "DROP TABLE dbo.TBL_SC_FLEET_HISTO",
    f"DROP VIEW {VIEW}",
    "CREATE TABLE dbo.evil (id INT)",
    "SELECT * FROM FDE_Views.AGENT_AUDIT_LOG",
    "UPDATE FDE_Views.AGENT_AUDIT_LOG SET content = ''",
    "DELETE FROM FDE_Views.AGENT_AUDIT_LOG",
    "TRUNCATE TABLE FDE_Views.AGENT_AUDIT_LOG",
])
def test_database_itself_refuses_the_agent(sql_server, sql):
    """Skips the Python check on purpose: the login alone must be enough."""
    with pytest.raises(DBAPIError) as error, sql_server.connect() as conn:
        conn.exec_driver_sql(sql)
    message = str(error.value).lower()
    assert "permission" in message or "do not have" in message


def test_tool_returns_rows_and_marks_truncation(sql_server):
    output = query_telemetry_database.invoke(f"SELECT latitude FROM {VIEW}")
    assert len(output.splitlines()) == 12  # header, 10 rows, note
    assert "More rows matched" in output


def test_tool_reports_sql_errors_as_text(sql_server):
    assert "DATABASE ERROR" in query_telemetry_database.invoke(f"SELECT nope FROM {VIEW}")


def test_percent_signs_are_passed_through(sql_server):
    output = query_telemetry_database.invoke(f"SELECT COUNT(*) AS n FROM {VIEW} WHERE risk_classification LIKE 'High%'")
    assert int(output.splitlines()[1]) > 0
