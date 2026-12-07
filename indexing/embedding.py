"""Text chunking and SentenceTransformer embedding engine for RecallX."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Sequence

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TextChunk:
    """Represents a contiguous slice of document text for vector indexing."""

    chunk_index: int
    text: str
    char_start: int
    char_end: int


def chunk_text(
    text: str,
    chunk_size: int = 900,
    overlap: int = 180,
) -> list[TextChunk]:
    """Split text into overlapping chunks preferring paragraph or sentence boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []

    if len(cleaned) <= chunk_size:
        return [
            TextChunk(chunk_index=0, text=cleaned, char_start=0, char_end=len(cleaned))
        ]

    chunks: list[TextChunk] = []
    start = 0
    idx = 0
    text_len = len(cleaned)
    safe_overlap = max(0, min(overlap, chunk_size // 2))

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            # Prefer breaking cleanly on paragraph, newline, or sentence period
            window = cleaned[start:end]
            for sep in ("\n\n", "\n", ". ", " "):
                pos = window.rfind(sep)
                if pos > chunk_size // 2:
                    end = start + pos + len(sep)
                    break

        segment = cleaned[start:end].strip()
        if segment:
            chunks.append(
                TextChunk(
                    chunk_index=idx,
                    text=segment,
                    char_start=start,
                    char_end=end,
                )
            )
            idx += 1

        if end >= text_len:
            break
        next_start = max(end - safe_overlap, start + 1)
        start = next_start

    return chunks


class EmbeddingEngine:
    """Thread-safe lazy loader and encoder wrapping SentenceTransformers."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model = None
        self._lock = threading.Lock()
        self._dimension: int = 384  # Default for all-MiniLM-L6-v2

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading SentenceTransformer model: %s", self.model_name)
                self._model = SentenceTransformer(self.model_name)
                dim_fn = getattr(
                    self._model,
                    "get_embedding_dimension",
                    getattr(self._model, "get_sentence_embedding_dimension", None),
                )
                dim = dim_fn() if dim_fn else None
                if dim:
                    self._dimension = int(dim)
        return self._model

    @property
    def dimension(self) -> int:
        if self._model is not None:
            dim_fn = getattr(
                self._model,
                "get_embedding_dimension",
                getattr(self._model, "get_sentence_embedding_dimension", None),
            )
            dim = dim_fn() if dim_fn else None
            if dim:
                return int(dim)
        return self._dimension

    def is_loaded(self) -> bool:
        """Return True if the embedding model is currently loaded in memory."""
        return self._model is not None

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        """Encode texts into L2-normalized float32 embeddings."""
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)

        model = self._ensure_model()
        vectors = model.encode(
            list(texts),
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    def encode_query(self, query: str) -> np.ndarray:
        """Encode a single search query into shape (1, dim) float32 array."""
        return self.encode([query])
