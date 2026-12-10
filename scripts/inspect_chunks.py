"""Print how a PDF is parsed and chunked, to check the result by eye.

Usage:
    uv run python -m scripts.inspect_chunks path/to/file.pdf
    uv run python -m scripts.inspect_chunks path/to/file.pdf --strategy fixed --show 3
"""

import argparse
import statistics
import time
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.ingestion.pipeline import prepare_document
from app.rag.embedder import get_embedder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--strategy", choices=["semantic", "fixed"], default="semantic")
    parser.add_argument("--show", type=int, default=5, help="how many chunks to print in full (0 = none)")
    args = parser.parse_args()

    settings = get_settings()
    setup_logging("WARNING")
    embedder = get_embedder()

    started = time.perf_counter()
    prepared = prepare_document(args.pdf.read_bytes(), args.pdf.name, embedder, settings, args.strategy)
    seconds = time.perf_counter() - started

    chunks = prepared.chunks
    tokens = [c.token_count for c in chunks]
    print(f"\n{args.pdf.name}: {prepared.parsed.page_count} pages, {prepared.parsed.char_count:,} chars")
    print(f"strategy={args.strategy}  chunks={len(chunks)}  time={seconds:.1f}s")
    if chunks:
        print(
            f"tokens per chunk: min={min(tokens)} median={int(statistics.median(tokens))} "
            f"max={max(tokens)} (limit {settings.chunk_max_tokens})"
        )
        over = [c.chunk_index for c in chunks if c.token_count > settings.chunk_max_tokens]
        print(f"chunks over the limit: {over or 'none'}")

    for chunk in chunks[: args.show]:
        pages = f"p.{chunk.page_start}" if chunk.page_start == chunk.page_end else f"p.{chunk.page_start}-{chunk.page_end}"
        print(f"\n--- chunk {chunk.chunk_index} | {pages} | {chunk.token_count} tokens ---")
        print(chunk.text)


if __name__ == "__main__":
    main()
