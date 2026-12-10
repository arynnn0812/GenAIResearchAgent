"""Semantic and fixed-size chunking, with a keyword-based fake embedder."""

import pytest

from app.ingestion.chunker import FixedSizeChunker, SemanticChunker, split_long_sentences
from app.ingestion.sentences import Sentence
from tests.fakes import KeywordEmbedder


def topic_sentences(topic: str, count: int, page: int = 1, words: int = 10) -> list[Sentence]:
    """`count` sentences about one topic, each exactly `words` words long."""
    filler = " ".join(["word"] * (words - 2))
    return [Sentence(f"{topic} {filler} s{i}.", page) for i in range(count)]


def chunker(**overrides) -> SemanticChunker:
    options = dict(max_tokens=400, min_tokens=0, breakpoint_percentile=90, buffer_size=0)
    options.update(overrides)
    return SemanticChunker(KeywordEmbedder(), **options)


def assert_covers_all_sentences_in_order(chunks, sentences):
    assert " ".join(c.text for c in chunks) == " ".join(s.text for s in sentences)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


# --- SemanticChunker -----------------------------------------------------------

def test_cuts_exactly_where_the_topic_changes():
    sentences = topic_sentences("cat", 5) + topic_sentences("rocket", 5)
    chunks = chunker().chunk(sentences)
    assert len(chunks) == 2
    assert chunks[0].text.count("cat") == 5 and "rocket" not in chunks[0].text
    assert chunks[1].text.count("rocket") == 5 and "cat" not in chunks[1].text
    assert_covers_all_sentences_in_order(chunks, sentences)


def test_oversized_group_is_split_at_the_largest_topic_shift():
    sentences = topic_sentences("cat", 4) + topic_sentences("rocket", 4) + topic_sentences("bread", 4)
    # Percentile 99 puts the threshold at the biggest shift, so nothing is cut
    # first; then the 50-token limit forces splits at the topic boundaries.
    chunks = chunker(max_tokens=50, breakpoint_percentile=99).chunk(sentences)
    assert [c.text.split()[0] for c in chunks] == ["cat", "rocket", "bread"]
    assert all(c.token_count <= 50 for c in chunks)
    assert_covers_all_sentences_in_order(chunks, sentences)


def test_small_chunk_is_merged_into_its_most_similar_neighbour():
    bridge = Sentence("bread rocket now.", 1)  # 3 tokens, closer to rockets than to cats
    sentences = topic_sentences("cat", 4) + [bridge] + topic_sentences("rocket", 4)
    chunks = chunker(min_tokens=10, breakpoint_percentile=50).chunk(sentences)
    assert len(chunks) == 2
    assert chunks[1].text.startswith("bread rocket now.")
    assert_covers_all_sentences_in_order(chunks, sentences)


def test_merge_never_exceeds_max_tokens():
    tiny = Sentence("bread.", 1)
    sentences = topic_sentences("cat", 1, words=20) + [tiny] + topic_sentences("rocket", 1, words=20)
    # Each neighbour is one 20-token sentence; with max 20 the 1-token chunk
    # can't join either side, so it must stay on its own.
    chunks = chunker(max_tokens=20, min_tokens=5, breakpoint_percentile=10).chunk(sentences)
    assert all(c.token_count <= 20 for c in chunks)
    assert "bread." in [c.text for c in chunks]


def test_chunks_record_their_page_range():
    sentences = topic_sentences("cat", 2, page=3) + topic_sentences("cat", 2, page=4)
    chunks = chunker().chunk(sentences)
    assert len(chunks) == 1
    assert (chunks[0].page_start, chunks[0].page_end) == (3, 4)


def test_buffer_size_embeds_each_sentence_with_its_neighbours():
    embedder = KeywordEmbedder()
    sentences = [Sentence(t, 1) for t in ("A cat.", "B cat.", "C cat.")]
    SemanticChunker(embedder, min_tokens=0, buffer_size=1).chunk(sentences)
    assert embedder.embedded_batches[0] == ["A cat. B cat.", "A cat. B cat. C cat.", "B cat. C cat."]


def test_empty_and_single_sentence_inputs():
    assert chunker().chunk([]) == []
    chunks = chunker().chunk([Sentence("Only one cat.", 7)])
    assert len(chunks) == 1
    assert (chunks[0].text, chunks[0].page_start, chunks[0].page_end) == ("Only one cat.", 7, 7)


def test_min_must_be_smaller_than_max():
    with pytest.raises(ValueError):
        SemanticChunker(KeywordEmbedder(), max_tokens=50, min_tokens=50)


# --- long sentences --------------------------------------------------------------

def test_long_sentence_is_split_into_windows_under_the_limit():
    words = [f"w{i}" for i in range(1000)]
    pieces = split_long_sentences([Sentence(" ".join(words), 2)], KeywordEmbedder().count_tokens, 100)
    assert all(len(p.text.split()) <= 100 for p in pieces)
    assert " ".join(p.text for p in pieces).split() == words  # nothing lost or reordered
    assert {p.page_number for p in pieces} == {2}


def test_semantic_chunker_handles_a_giant_sentence():
    giant = Sentence(" ".join(["cat"] * 900), 1)
    chunks = chunker(max_tokens=200).chunk([giant])
    assert all(c.token_count <= 200 for c in chunks)
    assert sum(c.token_count for c in chunks) == 900


# --- FixedSizeChunker ---------------------------------------------------------------

def test_fixed_chunker_respects_max_and_overlaps_one_sentence():
    sentences = topic_sentences("cat", 10)  # 10 tokens each
    chunks = FixedSizeChunker(KeywordEmbedder().count_tokens, max_tokens=35, overlap_sentences=1).chunk(sentences)
    assert all(c.token_count <= 35 for c in chunks)
    # 3 sentences fit (30 tokens + joins); the next chunk repeats the last one.
    assert chunks[0].text.endswith("s2.") and chunks[1].text.startswith("cat word word word word word word word word s2.")
    assert chunks[-1].text.endswith("s9.")


def test_fixed_chunker_always_makes_progress_with_large_overlap():
    sentences = topic_sentences("cat", 5)
    chunks = FixedSizeChunker(KeywordEmbedder().count_tokens, max_tokens=10, overlap_sentences=5).chunk(sentences)
    assert len(chunks) == 5  # one sentence per chunk, no infinite loop
