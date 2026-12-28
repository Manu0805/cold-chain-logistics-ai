import pytest
from sqlalchemy.exc import DBAPIError

from src import easy
from src.sample_data import generate


@pytest.fixture
def fleet(tmp_path, monkeypatch):
    monkeypatch.setattr(easy, "LOCAL_DIR", tmp_path)
    monkeypatch.setattr(easy, "FLEET_DB", tmp_path / "fleet.db")
    monkeypatch.setattr(easy, "AUDIT_DB", tmp_path / "audit.db")
    monkeypatch.setattr(easy, "_load_source", lambda: (generate(rows=200), "test data"))
    easy.fleet_engine.cache_clear()
    easy.audit_engine.cache_clear()
    yield easy.fleet_engine()
    easy.fleet_engine.cache_clear()
    easy.audit_engine.cache_clear()


def test_builds_and_reads(fleet):
    with fleet.connect() as conn:
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM fleet").scalar() == 200
    assert easy.data_source() == "test data"


@pytest.mark.parametrize("sql", [
    "DELETE FROM fleet",
    "UPDATE fleet SET latitude = 0",
    "DROP TABLE fleet",
    "CREATE TABLE evil (id INT)",
    "ATTACH DATABASE 'audit.db' AS a",
])
def test_file_is_read_only_even_without_the_python_check(fleet, sql):
    with pytest.raises(DBAPIError), fleet.connect() as conn:
        conn.exec_driver_sql(sql)


def test_runaway_query_is_stopped(fleet, monkeypatch):
    monkeypatch.setattr(easy, "QUERY_TIMEOUT_SECONDS", 0.2)
    with pytest.raises(DBAPIError, match="interrupted"), fleet.connect() as conn:
        conn.exec_driver_sql("SELECT COUNT(*) FROM fleet a, fleet b, fleet c, fleet d, fleet e").scalar()


def sop_search(embedder=None):
    from src.config import POLICY_DIR
    from src.retrieval import SopSearch
    from src.sop_parser import parse_and_chunk

    return SopSearch([c for p in sorted(POLICY_DIR.glob("*.md")) for c in parse_and_chunk(p)], embedder)


def test_keyword_fallback_works_without_a_model():
    top = sop_search().search("When is port congestion too high to hold freight?")
    assert "hold freight" in top[0].page_content
    assert sop_search().search("zzz qqq") == []


def test_vector_ranking_uses_similarity():
    import numpy as np

    def embedder(texts):  # one axis: does the text mention wind?
        return np.array([[1.0, 0.0] if "wind" in t.lower() else [0.0, 1.0] for t in texts])

    assert "wind" in sop_search(embedder).search("wind", k=1)[0].page_content.lower()


def test_audit_log_needs_the_right_password(fleet, monkeypatch):
    from src import audit

    monkeypatch.setattr(audit, "TABLE", "agent_audit_log")
    monkeypatch.setenv("AUDIT_PASSWORD", "")
    assert audit.read_easy_log("") is None
    monkeypatch.setenv("AUDIT_PASSWORD", "right")
    assert audit.read_easy_log("wrong") is None
    assert audit.read_easy_log("right").empty


def test_broken_model_falls_back_to_keyword_search(monkeypatch):
    from src import retrieval

    def broken():
        raise AttributeError("incompatible library")

    monkeypatch.setattr(retrieval, "Embedder", broken)
    chunks = sop_search().chunks
    assert "hold freight" in retrieval.build_search(chunks).search("hold freight at the port")[0].page_content
