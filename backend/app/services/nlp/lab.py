"""NLP Foundations Learning Lab: classical NLP algorithms and educational notes."""

import math
import re
from collections import Counter

import numpy as np

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "that", "the", "to", "was", "were", "will", "with",
}

LEMMA_MAP = {
    "running": "run",
    "ran": "run",
    "runs": "run",
    "better": "good",
    "best": "good",
    "policies": "policy",
    "documents": "document",
    "embeddings": "embedding",
    "models": "model",
    "queries": "query",
    "searching": "search",
    "searched": "search",
    "studies": "study",
    "studying": "study",
}

DETERMINERS = {"the", "a", "an", "this", "that", "these", "those"}
PREPOSITIONS = {"in", "on", "at", "by", "for", "with", "from", "to", "of", "into"}
PRONOUNS = {"i", "you", "he", "she", "it", "we", "they", "me", "him", "her", "us", "them"}


def normalize_text(text: str) -> str:
    """Lowercase, strip punctuation, and collapse whitespace."""
    lowered = text.lower()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return re.sub(r"\s+", " ", cleaned).strip()


def tokenize(text: str) -> list[str]:
    """Split normalized text into word tokens."""
    normalized = normalize_text(text)
    return normalized.split() if normalized else []


def remove_stopwords(tokens: list[str]) -> list[str]:
    """Filter out high-frequency function words."""
    return [tok for tok in tokens if tok not in STOPWORDS]


def stem_token(token: str) -> str:
    """Lightweight suffix-stripping stemmer for educational demonstration."""
    if len(token) <= 3:
        return token
    for suffix in ("ingly", "edly", "ing", "ies", "ied", "ment", "ness", "ers", "ed", "es", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            if suffix in ("ies", "ied"):
                return token[: -len(suffix)] + "y"
            return token[: -len(suffix)]
    return token


def lemmatize_token(token: str) -> str:
    """Dictionary + simple morphological lemmatization."""
    if token in LEMMA_MAP:
        return LEMMA_MAP[token]
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("s") and len(token) > 3 and not token.endswith("ss"):
        return token[:-1]
    return token


def pos_tag_tokens(tokens: list[str]) -> list[dict[str, str]]:
    """Lightweight rule-based Part-of-Speech tagger."""
    tagged: list[dict[str, str]] = []
    for tok in tokens:
        if tok.isdigit():
            tag = "NUM"
        elif tok in DETERMINERS:
            tag = "DET"
        elif tok in PREPOSITIONS:
            tag = "PREP"
        elif tok in PRONOUNS:
            tag = "PRON"
        elif tok.endswith(("ing", "ed")):
            tag = "VERB"
        elif tok.endswith("ly"):
            tag = "ADV"
        elif tok.endswith(("ive", "ous", "able", "al")):
            tag = "ADJ"
        else:
            tag = "NOUN"
        tagged.append({"token": tok, "pos": tag})
    return tagged


def extract_entities(text: str) -> list[dict[str, str]]:
    """Pattern-based Named Entity Recognition (NER) for business documents."""
    entities: list[dict[str, str]] = []
    patterns = [
        ("EMAIL", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        ("MONEY", r"\$\s?\d+(?:,\d{3})*(?:\.\d{2})?"),
        ("PERCENT", r"\b\d+(?:\.\d+)?%"),
        ("DATE", r"\b\d{4}-\d{2}-\d{2}\b"),
        ("ORG", r"\b(?:OpsPilot|OpenAI|Google|Supabase|PostgreSQL|FastAPI)\b"),
    ]
    for label, pattern in patterns:
        for match in re.finditer(pattern, text):
            entities.append({"text": match.group(0), "label": label})
    return entities


def compute_bow_and_tfidf(text_a: str, text_b: str) -> dict[str, object]:
    """Compute Bag-of-Words, TF-IDF vectors, and cosine similarity for two texts."""
    docs = [remove_stopwords(tokenize(text_a)), remove_stopwords(tokenize(text_b))]
    vocab = sorted({tok for doc in docs for tok in doc})
    if not vocab:
        return {
            "vocabulary": [],
            "bow_a": [],
            "bow_b": [],
            "tfidf_a": [],
            "tfidf_b": [],
            "bow_cosine_similarity": 0.0,
            "tfidf_cosine_similarity": 0.0,
        }

    idx = {word: i for i, word in enumerate(vocab)}
    bow_matrix = np.zeros((2, len(vocab)), dtype=float)
    for row, doc in enumerate(docs):
        counts = Counter(doc)
        for word, count in counts.items():
            bow_matrix[row, idx[word]] = float(count)

    # Smooth IDF: log((1 + N) / (1 + df)) + 1
    n_docs = 2
    df = np.count_nonzero(bow_matrix > 0, axis=0)
    idf = np.array([math.log((1 + n_docs) / (1 + d)) + 1.0 for d in df])

    tf = np.zeros_like(bow_matrix)
    for row in range(n_docs):
        total = bow_matrix[row].sum()
        if total > 0:
            tf[row] = bow_matrix[row] / total
    tfidf_matrix = tf * idf

    return {
        "vocabulary": vocab,
        "bow_a": [int(x) for x in bow_matrix[0]],
        "bow_b": [int(x) for x in bow_matrix[1]],
        "tfidf_a": [round(float(x), 4) for x in tfidf_matrix[0]],
        "tfidf_b": [round(float(x), 4) for x in tfidf_matrix[1]],
        "bow_cosine_similarity": round(_cosine(bow_matrix[0], bow_matrix[1]), 4),
        "tfidf_cosine_similarity": round(_cosine(tfidf_matrix[0], tfidf_matrix[1]), 4),
    }


def _cosine(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    norm_a = float(np.linalg.norm(vec_a))
    norm_b = float(np.linalg.norm(vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


CONCEPT_NOTES: list[dict[str, str]] = [
    {
        "topic": "Sparse Vectors (Bag of Words & TF-IDF)",
        "summary": (
            "Represent text as high-dimensional sparse vectors where each dimension is a vocabulary "
            "word. Great for exact keyword matching (BM25/tsvector), but blind to synonyms."
        ),
    },
    {
        "topic": "Static Word Embeddings (Word2Vec / GloVe)",
        "summary": (
            "Map each word to a fixed dense vector learned from co-occurrence. Captures similarity "
            "(king - man + woman), but assigns one static vector per word regardless of context."
        ),
    },
    {
        "topic": "Contextual Transformer Embeddings",
        "summary": (
            "Produce dense vectors conditioned on the entire sentence via self-attention. "
            "Handles polysemy ('bank' of a river vs. financial 'bank') and powers semantic RAG."
        ),
    },
    {
        "topic": "Preprocessing Trade-off for Modern RAG",
        "summary": (
            "Do NOT stem or strip stopwords before feeding text to Transformer embeddings or LLMs: "
            "negations ('not', 'never') and grammatical cues carry critical meaning."
        ),
    },
]
