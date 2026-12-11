"""Configurable overlap-aware text chunker backed by LangChain RecursiveCharacterTextSplitter."""

import hashlib
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass(frozen=True)
class ChunkDraft:
    """Intermediate chunk produced prior to embedding and database insertion."""

    chunk_index: int
    page_number: int
    section_title: str | None
    content: str
    content_hash: str


def chunk_pages(
    pages: list[dict[str, object]],
    *,
    chunk_size: int = 600,
    chunk_overlap: int = 100,
) -> list[ChunkDraft]:
    """Split extracted document pages using LangChain RecursiveCharacterTextSplitter."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must satisfy 0 <= chunk_overlap < chunk_size.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
    )

    drafts: list[ChunkDraft] = []
    chunk_idx = 0

    for page_obj in pages:
        page_num = int(page_obj.get("page", 1))
        section = str(page_obj["section"]) if page_obj.get("section") else None
        raw_text = str(page_obj.get("text", "")).strip()
        if not raw_text:
            continue

        for piece in splitter.split_text(raw_text):
            cleaned = piece.strip()
            if not cleaned:
                continue
            digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
            drafts.append(
                ChunkDraft(
                    chunk_index=chunk_idx,
                    page_number=page_num,
                    section_title=section,
                    content=cleaned,
                    content_hash=digest,
                )
            )
            chunk_idx += 1

    return drafts
