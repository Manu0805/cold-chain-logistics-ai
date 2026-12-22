"""Turn SOP files into chunks, with a strategy suited to each file type."""

from pathlib import Path

import pandas as pd
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from pypdf import PdfReader

SUPPORTED = {".md", ".txt", ".pdf", ".csv", ".xlsx"}

_splitter = RecursiveCharacterTextSplitter(chunk_size=600, chunk_overlap=60)
_markdown = MarkdownHeaderTextSplitter(
    [("#", "header_1"), ("##", "header_2"), ("###", "header_3")], strip_headers=False
)


def _table_rows(path: Path) -> list[Document]:
    """One chunk per row, so a row is never cut in half."""
    if path.suffix.lower() == ".csv":
        sheets = {"": pd.read_csv(path)}
    else:
        sheets = pd.read_excel(path, sheet_name=None)
    return [
        Document(
            page_content=" | ".join(f"{col}: {val}" for col, val in row.items() if pd.notna(val)),
            metadata={"row": number, **({"sheet": sheet} if sheet else {})},
        )
        for sheet, frame in sheets.items()
        for number, row in enumerate(frame.to_dict("records"), start=1)
    ]


def parse_and_chunk(path: Path) -> list[Document]:
    suffix = path.suffix.lower()
    if suffix == ".md":
        chunks = _splitter.split_documents(_markdown.split_text(path.read_text(encoding="utf-8")))
    elif suffix == ".txt":
        chunks = _splitter.create_documents([path.read_text(encoding="utf-8")])
    elif suffix == ".pdf":
        pages = [
            Document(page_content=page.extract_text() or "", metadata={"page": number})
            for number, page in enumerate(PdfReader(path).pages, start=1)
        ]
        chunks = _splitter.split_documents(pages)
    elif suffix in (".csv", ".xlsx"):
        chunks = _table_rows(path)
    else:
        raise ValueError(f"Unsupported file type: {path.name}")

    chunks = [c for c in chunks if c.page_content.strip()]
    for chunk in chunks:
        chunk.page_content = chunk.page_content.strip()
        chunk.metadata.update(source_file=path.name, file_format=suffix.lstrip("."))
    return chunks
