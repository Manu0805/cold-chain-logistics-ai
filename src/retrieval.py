"""Procedure search for the free version. Vector search is the default because it scored best
in evals/run_retrieval.py; keyword (BM25) is the fallback and hybrid is kept for comparison.

The vector model is all-MiniLM-L6-v2 in ONNX form (about 80 MB), so torch is not needed.
"""

import hashlib
import io
import math
import re
import sys
import tarfile
from collections import Counter

import numpy as np
import requests
from langchain_core.documents import Document

from src.config import CACHE_DIR

MODEL_URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
MODEL_SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"
MODEL_DIR = CACHE_DIR / "all-MiniLM-L6-v2"
_STOPWORDS = set("a an and are as at be by do does for from how i if in is it my of on or our "
                 "that the this to we what when which who with you your can should".split())


class Embedder:
    def __init__(self):
        import onnxruntime
        from tokenizers import Tokenizer

        self._download()
        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_truncation(256)
        self.tokenizer.enable_padding()
        self.session = onnxruntime.InferenceSession(
            str(MODEL_DIR / "model.onnx"), providers=["CPUExecutionProvider"]
        )

    @staticmethod
    def _download() -> None:
        names = ("tokenizer.json", "model.onnx")
        if all((MODEL_DIR / n).exists() for n in names):
            return
        response = requests.get(MODEL_URL, timeout=120)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != MODEL_SHA256:
            raise ValueError("The embedding model download does not match its checksum")
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(response.content)) as archive:
            for name in names:
                partial = MODEL_DIR / f"{name}.partial"
                partial.write_bytes(archive.extractfile(f"onnx/{name}").read())
                partial.replace(MODEL_DIR / name)

    def __call__(self, texts: list[str]) -> np.ndarray:
        encoded = self.tokenizer.encode_batch(texts)
        ids = np.array([e.ids for e in encoded], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        hidden = self.session.run(
            None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        )[0]
        weights = mask[..., None]
        vectors = (hidden * weights).sum(axis=1) / weights.sum(axis=1)  # average of real tokens
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOPWORDS]


def _with_context(chunk: Document) -> str:
    """Put the document title and section in front, so a chunk makes sense by itself."""
    title = chunk.metadata.get("source_file", "").rsplit(".", 1)[0].replace("_", " ")
    headers = [chunk.metadata[h] for h in ("header_1", "header_2", "header_3") if h in chunk.metadata]
    return " > ".join([title, *headers]) + "\n" + chunk.page_content


class SopSearch:
    def __init__(self, chunks: list[Document], embedder=None):
        self.chunks = chunks
        texts = [_with_context(c) for c in chunks]
        self.counts = [Counter(_words(t)) for t in texts]
        self.lengths = np.array([sum(c.values()) for c in self.counts])
        self.document_frequency = Counter(w for c in self.counts for w in c)
        self.embedder = embedder
        self.vectors = embedder(texts) if embedder else None

    def _keyword_scores(self, question: str) -> np.ndarray:
        """BM25 with the usual constants."""
        k1, b, n = 1.5, 0.75, len(self.chunks)
        norm = k1 * (1 - b + b * self.lengths / self.lengths.mean())
        scores = np.zeros(n)
        for word in set(_words(question)):
            df = self.document_frequency.get(word)
            if df:
                tf = np.array([c[word] for c in self.counts])
                scores += math.log(1 + (n - df + 0.5) / (df + 0.5)) * tf * (k1 + 1) / (tf + norm)
        return scores

    def search(self, question: str, k: int = 5, method: str = "vector") -> list[Document]:
        if self.vectors is None:
            method = "keyword"
        rankings = []
        if method in ("keyword", "hybrid"):
            scores = self._keyword_scores(question)
            rankings.append([i for i in np.argsort(-scores, kind="stable") if scores[i] > 0])
        if method in ("vector", "hybrid"):
            rankings.append(list(np.argsort(-(self.vectors @ self.embedder([question])[0]), kind="stable")))
        # Reciprocal rank fusion: combines rank positions, as the two scores are not comparable.
        fused = Counter()
        for ranking in rankings:
            for position, i in enumerate(ranking):
                fused[int(i)] += 1 / (60 + position)
        return [self.chunks[i] for i, _ in fused.most_common(k)]


def build_search(chunks: list[Document]) -> SopSearch:
    try:
        return SopSearch(chunks, Embedder())
    except (ImportError, OSError, ValueError) as error:  # requests errors are OSErrors
        print(f"Vector search unavailable ({type(error).__name__}); using keyword search.", file=sys.stderr)
        return SopSearch(chunks)
