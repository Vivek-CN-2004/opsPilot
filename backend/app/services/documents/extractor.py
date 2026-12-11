"""Text extraction for PDF, DOCX, and TXT with page/section metadata."""

import io

import docx
import pymupdf


def extract_pages(raw_bytes: bytes, file_type: str) -> list[dict[str, object]]:
    """Extract normalized page/section text blocks from raw document bytes."""
    if file_type == "pdf":
        pages: list[dict[str, object]] = []
        with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf_doc:
            for idx, page in enumerate(pdf_doc, start=1):
                text = (page.get_text("text") or "").strip()
                pages.append({"page": idx, "section": f"Page {idx}", "text": text})
        return pages

    if file_type == "docx":
        document = docx.Document(io.BytesIO(raw_bytes))
        paragraphs = [p.text.strip() for p in document.paragraphs if p.text and p.text.strip()]
        combined = "\n\n".join(paragraphs)
        return [{"page": 1, "section": "Document Body", "text": combined}]

    if file_type == "txt":
        text = raw_bytes.decode("utf-8").strip()
        return [{"page": 1, "section": "Plain Text", "text": text}]

    raise ValueError(f"Unsupported file_type for extraction: {file_type}")
