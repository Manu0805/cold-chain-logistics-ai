"""Sync data/policy with Pinecone. Only new, changed and deleted files are touched."""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import CACHE_DIR, POLICY_DIR, require
from src.embeddings import embedding_mode, get_embeddings, index_name
from src.sop_parser import SUPPORTED, parse_and_chunk

BATCH_SIZE = 100


def file_id(name: str) -> str:
    """Pinecone ids must be ASCII, so file names are hashed."""
    return hashlib.sha256(name.encode()).hexdigest()[:16]


def delete_file(index, name: str) -> None:
    for ids in index.list(prefix=f"{file_id(name)}#"):
        if ids:
            index.delete(ids=list(ids))


def sync(index, store, folder: Path, cache_file: Path) -> dict[str, list[str]]:
    old = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    files = {p.name: p for p in sorted(folder.iterdir()) if p.suffix.lower() in SUPPORTED}
    result = {"deleted": [], "updated": [], "unchanged": []}

    def save() -> None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(old, indent=2))

    for name in sorted(set(old) - set(files)):
        delete_file(index, name)
        del old[name]
        save()
        result["deleted"].append(name)

    for name, path in files.items():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if old.get(name) == digest:
            result["unchanged"].append(name)
            continue
        chunks = parse_and_chunk(path)  # parse first: a broken file must not wipe the old version
        # Forget the file until it is fully uploaded, so a failed run is retried.
        old.pop(name, None)
        save()
        delete_file(index, name)
        ids = [f"{file_id(name)}#{i}" for i in range(len(chunks))]
        for start in range(0, len(chunks), BATCH_SIZE):
            store.add_documents(chunks[start:start + BATCH_SIZE], ids=ids[start:start + BATCH_SIZE])
        old[name] = digest
        save()
        result["updated"].append(name)
    return result


def main() -> None:
    from langchain_pinecone import PineconeVectorStore
    from pinecone import Pinecone, ServerlessSpec

    api_key = require("PINECONE_API_KEY")
    name = index_name()
    cache_file = CACHE_DIR / f"sop_hashes_{embedding_mode()}.json"
    print(f"Loading {embedding_mode()} embedding model...")
    embeddings = get_embeddings()
    dimension = len(embeddings.embed_query("dimension check"))

    pc = Pinecone(api_key=api_key)
    if pc.has_index(name) and pc.describe_index(name).dimension != dimension:
        print(f"Index {name} was built with a different model; rebuilding it.")
        pc.delete_index(name)
    if not pc.has_index(name):
        print(f"Creating index {name} ({dimension} dimensions)...")
        pc.create_index(name, spec=ServerlessSpec(cloud="aws", region="us-east-1"), dimension=dimension, metric="cosine")
        cache_file.unlink(missing_ok=True)

    index = pc.Index(name)
    store = PineconeVectorStore(index=index, embedding=embeddings)
    for action, names in sync(index, store, POLICY_DIR, cache_file).items():
        print(f"{action}: {', '.join(names) or '-'}")


if __name__ == "__main__":
    main()
