"""Split a document's sentences into chunks for retrieval.

Why chunk at all? The retriever returns chunks, not whole documents. A chunk
must be small enough to be specific (and to fit the embedding model's 512-token
window), but large enough to make sense on its own.

Two strategies:

1. SemanticChunker (the one we use)
   Cut where the TOPIC changes, not every N tokens.
   a. Embed each sentence (together with its neighbours, see `buffer_size`).
   b. distance[i] = 1 - cosine_similarity(sentence i, sentence i+1).
      A big distance = the text moved to a different subject.
   c. Cut wherever distance is above the given percentile of all distances in
      this document (e.g. the top 10% of topic shifts). Using a percentile
      instead of a fixed number adapts to each document's writing style.
   d. Enforce limits:
      - too big  → split again at the largest topic shift inside the group;
      - too small → merge into the neighbour it is most similar to, if the
        result still fits.

2. FixedSizeChunker (baseline, for the Phase 11 comparison)
   Pack whole sentences until the token limit, repeating the last sentence(s)
   at the start of the next chunk (overlap) so boundary context isn't lost.

Both return Chunk objects that remember which pages they came from, so answers
can cite "page 4-5".
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from ..rag.embedder import Embedder
from .sentences import Sentence

logger = logging.getLogger(__name__)

TokenCounter = Callable[[Sequence[str]], list[int]]
Span = tuple[int, int]  # [start, end) indexes into the sentence list


@dataclass(frozen=True)
class Chunk:
    text: str
    page_start: int
    page_end: int
    chunk_index: int
    token_count: int


def split_long_sentences(
    sentences: Sequence[Sentence], count_tokens: TokenCounter, max_tokens: int
) -> list[Sentence]:
    """Cut any single sentence longer than max_tokens into word windows.

    Rare in prose, but tables and reference lists often extract as one giant
    "sentence" with no periods.
    """
    counts = count_tokens([s.text for s in sentences])
    result: list[Sentence] = []
    for sentence, tokens in zip(sentences, counts, strict=True):
        if tokens <= max_tokens:
            result.append(sentence)
            continue
        words = sentence.text.split()
        # Estimate words per window from this sentence's tokens-per-word ratio,
        # with a 10% safety margin; then verify and shrink if still too long.
        words_per_window = max(1, int(len(words) * max_tokens / tokens * 0.9))
        while True:
            pieces = [
                " ".join(words[i : i + words_per_window]) for i in range(0, len(words), words_per_window)
            ]
            if words_per_window == 1 or max(count_tokens(pieces)) <= max_tokens:
                break
            words_per_window = max(1, int(words_per_window * 0.8))
        result.extend(Sentence(text=piece, page_number=sentence.page_number) for piece in pieces)
    return result


def _build_chunks(sentences: Sequence[Sentence], spans: Sequence[Span], count_tokens: TokenCounter) -> list[Chunk]:
    texts = [" ".join(s.text for s in sentences[start:end]) for start, end in spans]
    token_counts = count_tokens(texts)
    return [
        Chunk(
            text=text,
            page_start=sentences[start].page_number,
            page_end=sentences[end - 1].page_number,
            chunk_index=index,
            token_count=tokens,
        )
        for index, ((start, end), text, tokens) in enumerate(zip(spans, texts, token_counts, strict=True))
    ]


class SemanticChunker:
    def __init__(
        self,
        embedder: Embedder,
        max_tokens: int = 400,
        min_tokens: int = 60,
        breakpoint_percentile: float = 90.0,
        buffer_size: int = 1,
    ):
        if min_tokens >= max_tokens:
            raise ValueError("min_tokens must be smaller than max_tokens")
        self.embedder = embedder
        self.max_tokens = max_tokens
        self.min_tokens = min_tokens
        self.breakpoint_percentile = breakpoint_percentile
        self.buffer_size = buffer_size

    # -- public ---------------------------------------------------------------

    def chunk(self, sentences: Sequence[Sentence]) -> list[Chunk]:
        if not sentences:
            return []
        count = self.embedder.count_tokens
        sentences = split_long_sentences(sentences, count, self.max_tokens)
        if len(sentences) == 1:
            return _build_chunks(sentences, [(0, 1)], count)

        # Summing per-sentence token counts estimates a span's size without
        # re-tokenising. Each count includes the model's 2 special tokens, so
        # the sum slightly OVERestimates: safe for the max limit. The final
        # chunks are re-counted exactly in _build_chunks.
        self._tokens = np.array(count([s.text for s in sentences]))
        self._distances = self._topic_distances(sentences)

        threshold = float(np.percentile(self._distances, self.breakpoint_percentile))
        breakpoints = [i + 1 for i, d in enumerate(self._distances) if d > threshold]
        edges = [0, *breakpoints, len(sentences)]
        spans: list[Span] = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]

        spans = [piece for span in spans for piece in self._split_oversized(span)]
        spans = self._merge_undersized(spans)

        chunks = _build_chunks(sentences, spans, count)
        logger.info(
            "Semantic chunking: %d sentences -> %d chunks (threshold distance %.3f)",
            len(sentences), len(chunks), threshold,
        )
        return chunks

    # -- steps ------------------------------------------------------------------

    def _topic_distances(self, sentences: Sequence[Sentence]) -> np.ndarray:
        """distance[i] between sentence i and i+1 (1 - cosine similarity)."""
        b = self.buffer_size
        windows = [
            " ".join(s.text for s in sentences[max(0, i - b) : i + b + 1]) for i in range(len(sentences))
        ]
        vectors = self.embedder.embed_documents(windows)  # rows are L2-normalised
        similarities = np.sum(vectors[:-1] * vectors[1:], axis=1)  # row-wise dot product
        return 1.0 - similarities

    def _span_tokens(self, span: Span) -> int:
        start, end = span
        return int(self._tokens[start:end].sum()) + (end - start - 1)

    def _split_oversized(self, span: Span) -> list[Span]:
        """Recursively split at the largest internal topic shift until it fits."""
        start, end = span
        if self._span_tokens(span) <= self.max_tokens or end - start == 1:
            return [span]
        # distances[start : end-1] are the shifts *inside* this span.
        cut = start + int(np.argmax(self._distances[start : end - 1])) + 1
        return self._split_oversized((start, cut)) + self._split_oversized((cut, end))

    def _merge_undersized(self, spans: list[Span]) -> list[Span]:
        """Merge chunks below min_tokens into their most similar neighbour."""
        spans = list(spans)
        changed = True
        while changed and len(spans) > 1:
            changed = False
            for i, span in enumerate(spans):
                if self._span_tokens(span) >= self.min_tokens:
                    continue
                # Candidate neighbours, as (topic distance at the shared boundary, index).
                options: list[tuple[float, int]] = []
                if i > 0:
                    options.append((float(self._distances[span[0] - 1]), i - 1))
                if i < len(spans) - 1:
                    options.append((float(self._distances[span[1] - 1]), i + 1))
                for _, j in sorted(options):  # most similar neighbour first
                    merged = (min(spans[i][0], spans[j][0]), max(spans[i][1], spans[j][1]))
                    if self._span_tokens(merged) <= self.max_tokens:
                        spans[min(i, j)] = merged
                        del spans[max(i, j)]
                        changed = True
                        break
                if changed:
                    break  # indexes shifted; rescan from the start
        return spans


class FixedSizeChunker:
    """Baseline: pack sentences up to max_tokens, with sentence overlap."""

    def __init__(self, count_tokens: TokenCounter, max_tokens: int = 400, overlap_sentences: int = 1):
        if overlap_sentences < 0:
            raise ValueError("overlap_sentences must be >= 0")
        self.count_tokens = count_tokens
        self.max_tokens = max_tokens
        self.overlap_sentences = overlap_sentences

    def chunk(self, sentences: Sequence[Sentence]) -> list[Chunk]:
        if not sentences:
            return []
        sentences = split_long_sentences(sentences, self.count_tokens, self.max_tokens)
        tokens = self.count_tokens([s.text for s in sentences])

        spans: list[Span] = []
        start = 0
        while start < len(sentences):
            end, total = start, 0
            while end < len(sentences) and (end == start or total + tokens[end] + 1 <= self.max_tokens):
                total += tokens[end] + (1 if end > start else 0)
                end += 1
            spans.append((start, end))
            if end >= len(sentences):
                break
            # Step back for overlap, but always move forward by at least one.
            start = max(start + 1, end - self.overlap_sentences)
        return _build_chunks(sentences, spans, self.count_tokens)
