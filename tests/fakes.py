"""Test doubles and helpers shared by many tests."""

from collections.abc import Sequence

import numpy as np
import pymupdf


class KeywordEmbedder:
    """Fake Embedder: each topic keyword is one axis of the vector.

    "cats purr" -> [1, 0, 0, ...]; "rockets fly" -> [0, 1, 0, ...]; a text with
    both points halfway between. That makes topic distances predictable, so
    tests can assert exactly where the chunker cuts. Tokens = words.
    """

    def __init__(self, topics: Sequence[str] = ("cat", "rocket", "bread")):
        self.topics = list(topics)
        self.dimension = len(self.topics) + 1  # +1 "other" axis so no vector is zero
        self.embedded_batches: list[list[str]] = []

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        self.embedded_batches.append(list(texts))
        rows = []
        for text in texts:
            lowered = text.lower()
            vector = np.array(
                [lowered.count(topic) for topic in self.topics] + [0.01], dtype=np.float32
            )
            rows.append(vector / np.linalg.norm(vector))
        return np.array(rows, dtype=np.float32).reshape(len(texts), self.dimension)

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed_documents([text])[0]

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        return [len(text.split()) for text in texts]


def make_pdf(
    pages: Sequence[str],
    header: str | None = None,
    footer: str | None = None,
) -> bytes:
    """Build a PDF in memory. `footer` may contain {n} for the page number."""
    doc = pymupdf.open()
    for number, body in enumerate(pages, start=1):
        page = doc.new_page()  # A4-ish default size: 595 x 842 points
        if header:
            page.insert_text((72, 40), header, fontsize=9)
        if body:
            page.insert_textbox(pymupdf.Rect(72, 90, 523, 760), body, fontsize=11)
        if footer:
            page.insert_text((280, 815), footer.format(n=number), fontsize=9)
    data = doc.tobytes()
    doc.close()
    return data
