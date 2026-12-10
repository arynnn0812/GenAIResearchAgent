"""Text → vectors with BAAI/bge-base-en-v1.5 (768 dimensions), run locally.

An *embedding* is a list of numbers that represents meaning: texts with similar
meaning get vectors pointing in similar directions. We compare them with
*cosine similarity*. Because we L2-normalise every vector (length 1), cosine
similarity is simply the dot product.

BGE specifics:
- Documents are embedded as-is.
- Queries get an instruction prefix (recommended by the model authors for
  short-query → passage retrieval). Using it for documents too would hurt.
- Max input is 512 tokens; longer input is silently truncated. That's why the
  chunker counts tokens with THIS model's tokenizer and keeps chunks smaller.

The `Embedder` Protocol describes what the rest of the code needs. Tests pass
in a tiny fake that has the same methods, so they don't need the 440 MB model.
"""

import logging
from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol

import numpy as np

from ..core.config import get_settings

logger = logging.getLogger(__name__)

BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    dimension: int

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        """Shape (len(texts), dimension), rows L2-normalised."""
        ...

    def embed_query(self, text: str) -> np.ndarray:
        """Shape (dimension,), L2-normalised."""
        ...

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        """Model tokens per text, including special tokens, without truncation."""
        ...


class BGEEmbedder:
    def __init__(self, model_name: str, batch_size: int = 32, device: str | None = None):
        # Imported here, not at module top: importing torch takes seconds, and
        # code paths that only need the Protocol (tests, the API at startup)
        # shouldn't pay for it.
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model %s (first run downloads it)", model_name)
        self._model = SentenceTransformer(model_name, device=device)
        self._batch_size = batch_size
        self.dimension: int = self._model.get_embedding_dimension()
        self.max_tokens: int = self._model.max_seq_length
        logger.info(
            "Embedding model ready: dim=%d, max_tokens=%d, device=%s",
            self.dimension, self.max_tokens, self._model.device,
        )

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        return self._model.encode(
            list(texts),
            batch_size=self._batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed_documents([BGE_QUERY_INSTRUCTION + text])[0]

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        if not texts:
            return []
        encoded = self._model.tokenizer(list(texts), add_special_tokens=True, truncation=False, verbose=False)
        return [len(ids) for ids in encoded["input_ids"]]


@lru_cache
def get_embedder() -> BGEEmbedder:
    """Load the model once per process (it takes seconds and ~0.5 GB of RAM)."""
    settings = get_settings()
    return BGEEmbedder(
        settings.embedding_model,
        batch_size=settings.embedding_batch_size,
        device=settings.embedding_device,
    )
