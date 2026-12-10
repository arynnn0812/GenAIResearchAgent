"""Real-model tests for BGEEmbedder. Run explicitly:  uv run pytest -m slow

These check facts the fakes can't: the real dimension, normalisation,
tokenizer counts, and that meaning is actually captured.
"""

import numpy as np
import pytest

from app.ingestion.chunker import SemanticChunker
from app.ingestion.sentences import Sentence
from app.rag.embedder import BGEEmbedder

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def embedder() -> BGEEmbedder:
    return BGEEmbedder("BAAI/bge-base-en-v1.5")


def test_dimension_is_768_and_vectors_are_normalised(embedder):
    vectors = embedder.embed_documents(["Transformers use self-attention.", "Bread needs flour."])
    assert embedder.dimension == 768
    assert vectors.shape == (2, 768)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-3)


def test_related_texts_are_closer_than_unrelated(embedder):
    a, b, c = embedder.embed_documents([
        "Transformers use self-attention to relate tokens.",
        "Attention lets each word look at every other word in the sequence.",
        "Knead the dough and let the bread rise for an hour.",
    ])
    assert a @ b > a @ c + 0.1


def test_query_prefix_finds_the_relevant_passage(embedder):
    passages = embedder.embed_documents([
        "The Eiffel Tower is in Paris.",
        "Photosynthesis converts light into chemical energy in plants.",
    ])
    query = embedder.embed_query("how do plants make energy from sunlight?")
    assert int(np.argmax(passages @ query)) == 1


def test_count_tokens_includes_special_tokens_and_does_not_truncate(embedder):
    short, long = embedder.count_tokens(["hello world", "word " * 600])
    assert short == 4  # [CLS] hello world [SEP]
    assert long == 602
    assert embedder.max_tokens == 512


def test_empty_input(embedder):
    assert embedder.embed_documents([]).shape == (0, 768)
    assert embedder.count_tokens([]) == []


def test_semantic_chunker_with_real_embeddings_separates_topics(embedder):
    ml = [
        "Neural networks learn weights by gradient descent.",
        "Backpropagation computes the gradient of the loss for each weight.",
        "A learning rate that is too high makes training diverge.",
        "Regularisation such as dropout reduces overfitting.",
    ]
    cooking = [
        "To bake sourdough you first feed the starter with flour and water.",
        "The dough is folded several times during bulk fermentation.",
        "Bake the loaf in a hot Dutch oven for a crisp crust.",
        "Let the bread cool completely before slicing it.",
    ]
    sentences = [Sentence(t, 1) for t in ml] + [Sentence(t, 2) for t in cooking]
    chunker = SemanticChunker(embedder, max_tokens=400, min_tokens=10, breakpoint_percentile=85, buffer_size=0)
    chunks = chunker.chunk(sentences)
    assert len(chunks) == 2
    assert chunks[0].text.startswith("Neural") and "sourdough" not in chunks[0].text
    assert chunks[1].text.startswith("To bake") and (chunks[1].page_start, chunks[1].page_end) == (2, 2)
