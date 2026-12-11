"""Embedding provider abstraction (Local deterministic hash, Ollama, SentenceTransformers)."""

import hashlib
import re
from abc import ABC, abstractmethod

import httpx
import numpy as np

from app.core.config import get_settings


class EmbeddingProvider(ABC):
    """Abstract interface for dense text embedding generation."""

    model_name: str
    dimension: int

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts into fixed-dimension dense vectors."""

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        return self.embed_texts([text])[0]


class LocalHashEmbeddingProvider(EmbeddingProvider):
    """Offline, deterministic token/trigram projection embedding for fast testing and MVP fallback."""

    def __init__(self, model_name: str = "local-hash-384", dimension: int = 384) -> None:
        self.model_name = model_name
        self.dimension = dimension

    def _embed_one(self, text: str) -> list[float]:
        vec = np.zeros(self.dimension, dtype=np.float32)
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        if not tokens:
            return vec.tolist()

        for tok in tokens:
            features = [tok] + [tok[i : i + 3] for i in range(max(1, len(tok) - 2))]
            for feat in features:
                digest = hashlib.sha256(feat.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "little") % self.dimension
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                vec[idx] += sign

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return [round(float(x), 6) for x in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Embedding provider calling a local Ollama server."""

    def __init__(self, base_url: str, model_name: str, dimension: int = 384) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.dimension = dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        with httpx.Client(timeout=30.0) as client:
            for text in texts:
                resp = client.post(
                    f"{self.base_url}/api/embeddings",
                    json={"model": self.model_name, "prompt": text},
                )
                resp.raise_for_status()
                vectors.append([float(x) for x in resp.json()["embedding"]])
        return vectors


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """Lazy-loaded SentenceTransformers embedding provider."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", dimension: int = 384) -> None:
        self.model_name = model_name
        self.dimension = dimension
        self._model = None

    def _load_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        model = self._load_model()
        embeddings = model.encode(texts, normalize_embeddings=True)
        return [[float(x) for x in row] for row in embeddings]


def get_embedding_provider() -> EmbeddingProvider:
    """Return configured EmbeddingProvider instance."""
    settings = get_settings()
    provider_name = settings.embedding_provider.lower().strip()
    if provider_name == "ollama":
        return OllamaEmbeddingProvider(
            base_url=settings.ollama_base_url,
            model_name=settings.embedding_model,
            dimension=settings.embedding_dim,
        )
    if provider_name == "sentence_transformers":
        return SentenceTransformerEmbeddingProvider(
            model_name=settings.embedding_model,
            dimension=settings.embedding_dim,
        )
    return LocalHashEmbeddingProvider(
        model_name=settings.embedding_model,
        dimension=settings.embedding_dim,
    )
