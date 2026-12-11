"""Pydantic schemas for the Phase 4 NLP Foundations Learning Lab."""

from pydantic import BaseModel, Field


class NlpAnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class NlpAnalyzeResponse(BaseModel):
    normalized: str
    tokens: list[str]
    without_stopwords: list[str]
    stemmed: list[str]
    lemmatized: list[str]
    pos_tags: list[dict[str, str]]
    entities: list[dict[str, str]]


class NlpSimilarityRequest(BaseModel):
    text_a: str = Field(min_length=1, max_length=2000)
    text_b: str = Field(min_length=1, max_length=2000)


class NlpSimilarityResponse(BaseModel):
    vocabulary: list[str]
    bow_a: list[int]
    bow_b: list[int]
    tfidf_a: list[float]
    tfidf_b: list[float]
    bow_cosine_similarity: float
    tfidf_cosine_similarity: float
