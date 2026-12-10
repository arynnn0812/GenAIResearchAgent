"""Ingestion pipeline: PDF bytes → parsed pages → sentences → chunks.

This is the single entry point the upload route will call in Phase 2 (which
adds: embed chunks → store in Qdrant and Postgres). Keeping the steps in one
function makes the order explicit and easy to test.
"""

from dataclasses import dataclass
from typing import Literal

from ..core.config import Settings
from ..rag.embedder import Embedder
from .chunker import Chunk, FixedSizeChunker, SemanticChunker
from .parser import ParsedDocument, parse_pdf
from .sentences import document_sentences

ChunkStrategy = Literal["semantic", "fixed"]


@dataclass(frozen=True)
class PreparedDocument:
    parsed: ParsedDocument
    chunks: list[Chunk]


def prepare_document(
    data: bytes,
    filename: str,
    embedder: Embedder,
    settings: Settings,
    strategy: ChunkStrategy = "semantic",
) -> PreparedDocument:
    parsed = parse_pdf(data, filename, max_pages=settings.max_pdf_pages)
    sentences = document_sentences(parsed)

    if strategy == "semantic":
        chunker = SemanticChunker(
            embedder,
            max_tokens=settings.chunk_max_tokens,
            min_tokens=settings.chunk_min_tokens,
            breakpoint_percentile=settings.chunk_breakpoint_percentile,
            buffer_size=settings.chunk_buffer_size,
        )
    else:
        chunker = FixedSizeChunker(embedder.count_tokens, max_tokens=settings.chunk_max_tokens)

    return PreparedDocument(parsed=parsed, chunks=chunker.chunk(sentences))
