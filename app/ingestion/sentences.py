"""Split cleaned page text into sentences, keeping each sentence's page number.

Why not just `text.split(". ")`? Research text is full of periods that do NOT
end a sentence: "et al.", "Fig. 3", "e.g.", "3.14", "J. Smith". Splitting
there would cut sentences in half and confuse the chunker.

Approach: find every *candidate* boundary (". ", "? ", "! " followed by a
capital letter, digit or opening quote/bracket), then reject candidates where
the word before the period is a known abbreviation or a single initial.

Trade-off: rule-based splitting is fast and dependency-free, but not perfect
(e.g. "the U.S. The ..." stays joined). A slightly wrong boundary only shifts a
chunk edge a little, so it's acceptable here. NLTK/spaCy would be more accurate
at the cost of heavier dependencies.
"""

import re
from dataclasses import dataclass

from .parser import ParsedDocument

ABBREVIATIONS = {
    "e.g.", "i.e.", "etc.", "vs.", "cf.", "al.", "approx.", "fig.", "figs.",
    "eq.", "eqs.", "sec.", "no.", "vol.", "pp.", "ch.", "ref.", "refs.",
    "dr.", "mr.", "mrs.", "ms.", "prof.", "inc.", "ltd.", "jr.", "sr.", "st.",
}

# Group 1 = the sentence-ending punctuation (plus closing quotes/brackets).
# The lookahead requires the next sentence to start like a sentence.
_BOUNDARY = re.compile(r"([.!?][\"'”’)\]]*)\s+(?=[\"'“‘(\[]?[A-Z0-9])")
_INITIAL = re.compile(r"[A-Z]\.")  # "J." in "J. Smith"
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


@dataclass(frozen=True)
class Sentence:
    text: str
    page_number: int


def _ends_with_abbreviation(candidate: str) -> bool:
    words = candidate.split()
    if not words:
        return False
    last = words[-1].lstrip("([\"'“‘")
    return last.lower() in ABBREVIATIONS or bool(_INITIAL.fullmatch(last))


def split_sentences(text: str) -> list[str]:
    """Split one piece of text into sentences. Paragraph breaks always split."""
    sentences: list[str] = []
    for paragraph in _PARAGRAPH_BREAK.split(text):
        start = 0
        for match in _BOUNDARY.finditer(paragraph):
            candidate = paragraph[start : match.end(1)]
            if _ends_with_abbreviation(candidate):
                continue
            sentences.append(candidate.strip())
            start = match.end()
        tail = paragraph[start:].strip()
        if tail:
            sentences.append(tail)
    return [s for s in sentences if s]


_ENDS_SENTENCE = re.compile(r"[.!?:;][\"'”’)\]]*$")


def document_sentences(document: ParsedDocument) -> list[Sentence]:
    """All sentences of a document, in order, each tagged with its page.

    Sentences that run across a page break are rejoined: if a page's last
    sentence has no ending punctuation and the next page starts in lowercase,
    they are one sentence. It is tagged with the page where it STARTS.
    (Headings like "2 Methods" at the bottom of a page also lack punctuation,
    but the next page then starts with a capital, so they stay separate.)
    """
    result: list[Sentence] = []
    carry: Sentence | None = None  # unfinished sentence from the previous page
    for page in document.pages:
        texts = split_sentences(page.text)
        if not texts:
            continue  # blank page: keep the carry for the next page with text
        if carry is not None:
            if texts[0][:1].islower():
                result.append(Sentence(f"{carry.text} {texts[0]}", carry.page_number))
                texts = texts[1:]
            else:
                result.append(carry)
            carry = None
        result.extend(Sentence(text, page.page_number) for text in texts)
        if result and not _ENDS_SENTENCE.search(result[-1].text):
            carry = result.pop()
    if carry is not None:
        result.append(carry)
    return result
