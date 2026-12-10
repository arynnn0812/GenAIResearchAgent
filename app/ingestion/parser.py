"""PDF → clean text, page by page (PyMuPDF).

Why PyMuPDF? It is fast (C library underneath) and gives us text *blocks*
(roughly paragraphs) with their positions, which plain extractors don't.

Raw PDF text is messy. This module cleans it in four steps:
1. Extract text blocks per page, in reading order (top-to-bottom, left-to-right).
2. Remove running headers/footers: blocks at the very top or bottom of a page
   whose text repeats on most pages (journal names, "Page 3 of 10").
3. Repair line breaks inside a block: decide for every "a-\\nb" whether it is a
   word split by the typesetter ("exam-\\nple" -> "example") or a hyphenated
   compound that happened to break ("vector-\\nsearch" -> "vector-search"),
   using the rest of the document as evidence (see `Vocabulary`). Remaining
   line breaks become spaces (PDF lines are visual, not logical).
4. Normalise Unicode (NFKC): ligatures like "ﬁ" become "fi", odd spaces become
   normal spaces, so search and embeddings see ordinary text.

Blocks stay separated by a blank line ("\\n\\n"), so later steps know where
paragraphs and headings end.
"""

import logging
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from .errors import EncryptedPDFError, InvalidPDFError, NoTextLayerError, TooManyPagesError

logger = logging.getLogger(__name__)

# Fewer non-space characters than this in the WHOLE document = treat as scanned.
MIN_TEXT_CHARS = 20
# A top/bottom block must appear on at least this share of pages to count as a
# running header/footer. Only applied to documents with >= 3 pages.
REPEAT_THRESHOLD = 0.6
MIN_PAGES_FOR_HEADER_DETECTION = 3

_HYPHEN_BREAK = re.compile(r"([A-Za-z]*[a-z])-\n([a-z][A-Za-z]*)")  # "exam-\nple"
_WHITESPACE = re.compile(r"[ \t\r\f\v\n]+")
_DIGITS = re.compile(r"\d+")
_WORD = re.compile(r"[a-z]+(?:-[a-z]+)*")


class Vocabulary:
    """Words that appear in a document OUTSIDE of line-break hyphens.

    Used as evidence when repairing "a-\\nb": a typesetter split ("exam-\\nple")
    should be joined, a real compound ("vector-\\nsearch") should keep its hyphen.
    """

    def __init__(self, raw_text: str):
        text = unicodedata.normalize("NFKC", raw_text).lower()
        text = _HYPHEN_BREAK.sub(" ", text)  # exclude the ambiguous pieces themselves
        self.words: set[str] = set()
        for token in _WORD.findall(text):
            self.words.add(token)
            self.words.update(token.split("-"))  # "vector-search" also counts "vector", "search"

    def keep_hyphen(self, left: str, right: str) -> bool:
        a, b = left.lower(), right.lower()
        if f"{a}-{b}" in self.words:  # written hyphenated elsewhere
            return True
        if a + b in self.words:  # written as one word elsewhere
            return False
        # Both halves are real words in this document -> compound ("retrieve-then").
        # Otherwise a split word ("exam" + "ple": "ple" is not a word) -> join.
        return a in self.words and b in self.words


@dataclass(frozen=True)
class PageText:
    page_number: int  # 1-based, as people count pages
    text: str  # cleaned; blocks separated by "\n\n"; may be "" for an empty page


@dataclass(frozen=True)
class ParsedDocument:
    filename: str
    pages: list[PageText]

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def char_count(self) -> int:
        return sum(len(page.text) for page in self.pages)


def clean_block(raw: str, vocabulary: Vocabulary | None = None) -> str:
    """Clean the text of one block (see module docstring, steps 3 and 4).

    Without a vocabulary every "a-\\nb" is joined (the usual case in typeset papers).
    """

    def repair(match: re.Match[str]) -> str:
        left, right = match.group(1), match.group(2)
        # "retrieve-\nthen-generate": the right part continues a hyphenated
        # chain, so this is a compound, never a typesetter split.
        continues_chain = match.string[match.end() : match.end() + 1] == "-"
        if continues_chain or (vocabulary is not None and vocabulary.keep_hyphen(left, right)):
            return f"{left}-{right}"
        return left + right

    text = unicodedata.normalize("NFKC", raw)
    text = _HYPHEN_BREAK.sub(repair, text)
    return _WHITESPACE.sub(" ", text).strip()


def _header_key(text: str) -> str:
    """Comparison key for header/footer detection.

    Digits are replaced so "Page 3" and "Page 4" count as the same footer.
    """
    return _DIGITS.sub("#", text.lower()).strip()


def _raw_blocks(page: pymupdf.Page) -> list[str]:
    blocks = page.get_text("blocks", sort=True)
    # Each block is (x0, y0, x1, y1, text, block_no, block_type); type 0 = text, 1 = image.
    return [block[4] for block in blocks if block[6] == 0]


def _find_repeated_edge_blocks(pages_blocks: list[list[str]]) -> set[str]:
    """Header/footer keys: first/last block texts that repeat on most pages."""
    if len(pages_blocks) < MIN_PAGES_FOR_HEADER_DETECTION:
        return set()
    counts: Counter[str] = Counter()
    for blocks in pages_blocks:
        if not blocks:
            continue
        # A set per page, so one page can't count the same key twice.
        counts.update({_header_key(blocks[0]), _header_key(blocks[-1])})
    min_pages = REPEAT_THRESHOLD * len(pages_blocks)
    return {key for key, count in counts.items() if count >= min_pages}


def _strip_edges(blocks: list[str], repeated: set[str]) -> list[str]:
    """Remove repeated header/footer blocks, only at the top and bottom of a page."""
    start, end = 0, len(blocks)
    if start < end and _header_key(blocks[start]) in repeated:
        start += 1
    if start < end and _header_key(blocks[end - 1]) in repeated:
        end -= 1
    return blocks[start:end]


def parse_pdf(data: bytes, filename: str, max_pages: int | None = None) -> ParsedDocument:
    """Parse PDF bytes into cleaned per-page text.

    Raises an IngestionError subclass for files we can't use. Bytes rather than
    a path, because uploads arrive in memory (Phase 2).
    """
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as exc:
        raise InvalidPDFError(f"'{filename}' is not a valid PDF file.") from exc

    with doc:  # closes the document (frees C memory) even if an error is raised
        if doc.needs_pass:
            raise EncryptedPDFError(f"'{filename}' is password-protected. Remove the password and upload again.")
        if max_pages is not None and doc.page_count > max_pages:
            raise TooManyPagesError(
                f"'{filename}' has {doc.page_count} pages; the limit is {max_pages}."
            )
        raw_pages = [_raw_blocks(page) for page in doc]

    # Two passes: first learn the document's vocabulary, then clean every block with it.
    vocabulary = Vocabulary("\n".join(block for blocks in raw_pages for block in blocks))
    pages_blocks = [
        [text for text in (clean_block(block, vocabulary) for block in blocks) if text]
        for blocks in raw_pages
    ]

    repeated = _find_repeated_edge_blocks(pages_blocks)
    if repeated:
        logger.debug("Removing repeated headers/footers from %s: %s", filename, repeated)

    pages = [
        PageText(page_number=index + 1, text="\n\n".join(_strip_edges(blocks, repeated)))
        for index, blocks in enumerate(pages_blocks)
    ]
    parsed = ParsedDocument(filename=filename, pages=pages)

    non_space_chars = sum(len(page.text.replace(" ", "").replace("\n", "")) for page in pages)
    if non_space_chars < MIN_TEXT_CHARS:
        raise NoTextLayerError(
            f"'{filename}' has no extractable text. It may be a scanned document; OCR is not supported."
        )

    logger.info("Parsed %s: %d pages, %d chars", filename, parsed.page_count, parsed.char_count)
    return parsed


def parse_pdf_file(path: str | Path, max_pages: int | None = None) -> ParsedDocument:
    """Convenience wrapper for scripts and tests."""
    path = Path(path)
    return parse_pdf(path.read_bytes(), filename=path.name, max_pages=max_pages)
