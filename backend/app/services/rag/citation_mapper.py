"""Citation validator ensuring only retrieved chunks can be cited."""

import re
from dataclasses import dataclass

from app.services.retrieval.vector_search import RetrievedChunk


@dataclass(frozen=True)
class VerifiedCitation:
    """Validated citation mapped back to a real retrieved DocumentChunk."""

    citation_index: int
    chunk: RetrievedChunk


def extract_verified_citations(
    answer_text: str, chunk_map: dict[str, RetrievedChunk]
) -> tuple[str, list[VerifiedCitation]]:
    """Verify [C#] markers against chunk_map and remove any unverified/hallucinated markers."""
    valid_citations: list[VerifiedCitation] = []
    seen_ids: set[str] = set()

    def _replace_marker(match: re.Match[str]) -> str:
        cid = match.group(1)
        if cid not in chunk_map:
            return ""
        if cid not in seen_ids:
            seen_ids.add(cid)
            idx = int(cid[1:])
            valid_citations.append(VerifiedCitation(citation_index=idx, chunk=chunk_map[cid]))
        return f"[{cid}]"

    cleaned_text = re.sub(r"\[(C\d+)\]", _replace_marker, answer_text)
    cleaned_text = re.sub(r" +", " ", cleaned_text).strip()

    # If the model used chunks without emitting markers while context existed and didn't refuse,
    # ensure grounded answers never lose attribution if markers were omitted only by mistake?
    # Better: keep strictly what was cited, sorted by citation_index.
    valid_citations.sort(key=lambda c: c.citation_index)
    return cleaned_text, valid_citations
