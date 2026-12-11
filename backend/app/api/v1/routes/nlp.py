"""Phase 4 NLP Foundations Learning Lab endpoints."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.nlp import (
    NlpAnalyzeRequest,
    NlpAnalyzeResponse,
    NlpSimilarityRequest,
    NlpSimilarityResponse,
)
from app.services.nlp.lab import (
    CONCEPT_NOTES,
    compute_bow_and_tfidf,
    extract_entities,
    lemmatize_token,
    normalize_text,
    pos_tag_tokens,
    remove_stopwords,
    stem_token,
    tokenize,
)

router = APIRouter(prefix="/nlp", tags=["nlp-lab"])


@router.get("/concepts")
def get_nlp_concepts(_user: User = Depends(get_current_user)) -> list[dict[str, str]]:
    """Return concise notes comparing sparse, static, and contextual representations."""
    return CONCEPT_NOTES


@router.post("/analyze", response_model=NlpAnalyzeResponse)
def analyze_text(
    payload: NlpAnalyzeRequest,
    _user: User = Depends(get_current_user),
) -> NlpAnalyzeResponse:
    """Run normalization, tokenization, stopwords, stemming, lemmatization, POS, and NER."""
    tokens = tokenize(payload.text)
    filtered = remove_stopwords(tokens)
    return NlpAnalyzeResponse(
        normalized=normalize_text(payload.text),
        tokens=tokens,
        without_stopwords=filtered,
        stemmed=[stem_token(t) for t in filtered],
        lemmatized=[lemmatize_token(t) for t in filtered],
        pos_tags=pos_tag_tokens(tokens),
        entities=extract_entities(payload.text),
    )


@router.post("/similarity", response_model=NlpSimilarityResponse)
def compare_similarity(
    payload: NlpSimilarityRequest,
    _user: User = Depends(get_current_user),
) -> NlpSimilarityResponse:
    """Compare Bag-of-Words and TF-IDF cosine similarity between two texts."""
    result = compute_bow_and_tfidf(payload.text_a, payload.text_b)
    return NlpSimilarityResponse(**result)
