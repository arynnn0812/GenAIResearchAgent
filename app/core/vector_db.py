"""Qdrant client (vector database).

One shared client per process. Collections are created in Phase 2.
"""

from functools import lru_cache

from qdrant_client import QdrantClient

from .config import get_settings


@lru_cache
def get_qdrant() -> QdrantClient:
    settings = get_settings()
    return QdrantClient(
        url=str(settings.qdrant_url),
        api_key=settings.qdrant_api_key,
        timeout=settings.dependency_timeout_seconds,
    )


def check_qdrant() -> None:
    """Raise an exception if Qdrant is not reachable."""
    get_qdrant().get_collections()
