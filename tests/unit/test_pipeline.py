"""The full ingestion pipeline on a generated PDF (fake embedder)."""

import pytest

from app.core.config import Settings
from app.ingestion.errors import NoTextLayerError
from app.ingestion.pipeline import prepare_document
from tests.fakes import KeywordEmbedder, make_pdf

CATS = " ".join(f"Cats sleep a lot and cat number {i} purrs loudly." for i in range(12))
ROCKETS = " ".join(f"Rockets burn fuel and rocket number {i} reaches orbit." for i in range(12))


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg://u:p@localhost/db",
        chunk_max_tokens=200,
        chunk_min_tokens=20,
        chunk_buffer_size=0,
    )


@pytest.mark.parametrize("strategy", ["semantic", "fixed"])
def test_prepare_document_produces_cited_chunks(settings, strategy):
    prepared = prepare_document(make_pdf([CATS, ROCKETS]), "topics.pdf", KeywordEmbedder(), settings, strategy)
    assert prepared.parsed.page_count == 2
    assert prepared.chunks, "expected at least one chunk"
    assert all(c.token_count <= 200 for c in prepared.chunks)
    assert prepared.chunks[0].page_start == 1
    assert prepared.chunks[-1].page_end == 2


def test_semantic_strategy_separates_the_two_topics(settings):
    prepared = prepare_document(make_pdf([CATS, ROCKETS]), "topics.pdf", KeywordEmbedder(), settings)
    for chunk in prepared.chunks:
        assert not ("cat" in chunk.text.lower() and "rocket" in chunk.text.lower())


def test_pipeline_propagates_ingestion_errors(settings):
    with pytest.raises(NoTextLayerError):
        prepare_document(make_pdf([""]), "scan.pdf", KeywordEmbedder(), settings)
