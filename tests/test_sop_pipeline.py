import pandas as pd
import pytest
from ingest_sop_pinecone import sync

from src.config import POLICY_DIR
from src.sop_parser import parse_and_chunk


class FakePinecone:
    """Stands in for both the index and the vector store."""

    def __init__(self):
        self.vectors, self.fail = {}, False

    def list(self, prefix):
        yield [i for i in self.vectors if i.startswith(prefix)]

    def delete(self, ids):
        for i in ids:
            del self.vectors[i]

    def add_documents(self, documents, ids):
        if self.fail:
            raise ConnectionError
        self.vectors.update(zip(ids, documents, strict=True))

    def files(self):
        return {d.metadata["source_file"] for d in self.vectors.values()}


def test_markdown_chunks_keep_section_and_source():
    chunks = parse_and_chunk(POLICY_DIR / "cold_chain_incident_SOP_v2.md")
    tier2 = next(c for c in chunks if "0.75" in c.page_content)
    assert "Tier 2" in tier2.metadata["header_3"]
    assert tier2.metadata["source_file"] == "cold_chain_incident_SOP_v2.md"


def test_tables_become_one_chunk_per_row(tmp_path):
    frame = pd.DataFrame({"site": ["A", "B"], "limit": [4, None]})
    frame.to_csv(tmp_path / "t.csv", index=False)
    frame.to_excel(tmp_path / "t.xlsx", index=False)
    for name in ("t.csv", "t.xlsx"):
        chunks = parse_and_chunk(tmp_path / name)
        assert [c.page_content for c in chunks][1] == "site: B"
        assert len(chunks) == 2


def test_sync_handles_add_change_delete(tmp_path):
    folder, cache, pc = tmp_path / "policy", tmp_path / "cache.json", FakePinecone()
    folder.mkdir()
    (folder / "a.txt").write_text("word " * 500)
    (folder / "b.txt").write_text("second")
    assert sync(pc, pc, folder, cache)["updated"] == ["a.txt", "b.txt"]
    assert sync(pc, pc, folder, cache)["unchanged"] == ["a.txt", "b.txt"]

    (folder / "a.txt").write_text("short now")
    (folder / "b.txt").unlink()
    result = sync(pc, pc, folder, cache)
    assert (result["updated"], result["deleted"]) == (["a.txt"], ["b.txt"])
    assert [d.page_content for d in pc.vectors.values()] == ["short now"]  # no stale chunks


def test_failed_upload_is_retried(tmp_path):
    folder, cache, pc = tmp_path / "policy", tmp_path / "cache.json", FakePinecone()
    folder.mkdir()
    (folder / "a.txt").write_text("hello")
    pc.fail = True
    with pytest.raises(ConnectionError):
        sync(pc, pc, folder, cache)
    pc.fail = False
    assert sync(pc, pc, folder, cache)["updated"] == ["a.txt"]
    assert pc.files() == {"a.txt"}
