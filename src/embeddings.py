"""Embedding model choice. Each mode has its own Pinecone index, because vectors
from different models cannot be compared."""

import os
from functools import lru_cache

from src.config import require


def embedding_mode() -> str:
    mode = (os.getenv("EMBEDDING_MODE") or "local").strip().lower()
    if mode not in ("local", "openai"):
        raise ValueError("EMBEDDING_MODE must be 'local' or 'openai'")
    return mode


def index_name() -> str:
    return f"fde-sop-index-{embedding_mode()}"


@lru_cache(maxsize=1)
def get_embeddings():
    # Imported here because torch is slow to load and only local mode needs it.
    if embedding_mode() == "openai":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(model="text-embedding-3-small", api_key=require("OPENAI_API_KEY"))

    from langchain_huggingface import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(
        model_name=os.getenv("LOCAL_EMBEDDING_MODEL") or "BAAI/bge-m3",
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )
