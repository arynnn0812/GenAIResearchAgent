"""PDF parsing and cleaning."""

import pymupdf
import pytest

from app.ingestion.errors import (
    EncryptedPDFError,
    IngestionError,
    InvalidPDFError,
    NoTextLayerError,
    TooManyPagesError,
)
from app.ingestion.parser import Vocabulary, clean_block, parse_pdf
from tests.fakes import make_pdf

BODY = "Retrieval augmented generation grounds answers in documents. It reduces hallucination."


# --- clean_block -------------------------------------------------------------

def test_clean_block_joins_hyphenated_line_breaks():
    assert clean_block("an exam-\nple of text") == "an example of text"


def test_clean_block_keeps_hyphen_before_capital_letter():
    # "Retrieval-\nAugmented" is a real compound word, not a split word.
    assert clean_block("Retrieval-\nAugmented Generation") == "Retrieval- Augmented Generation"


@pytest.mark.parametrize(
    ("document_text", "expected"),
    [
        # The hyphenated form appears elsewhere -> keep the hyphen.
        ("We use vector-search here.", "vector-search"),
        # The joined form appears elsewhere -> join.
        ("We use vectorsearch here.", "vectorsearch"),
        # Both halves are words in the document -> a compound, keep the hyphen.
        ("A vector is used for search.", "vector-search"),
        # No evidence ("search" alone isn't there) -> treat as a split word and join.
        ("A vector only.", "vectorsearch"),
    ],
)
def test_vocabulary_decides_how_to_repair_line_break_hyphens(document_text, expected):
    vocabulary = Vocabulary(document_text + "\nthe vector-\nsearch step")
    assert expected in clean_block("the vector-\nsearch step", vocabulary)


def test_vocabulary_ignores_the_ambiguous_pieces_themselves():
    # "exam" and "ple" exist only as the halves of the break, which must not count
    # as evidence that they are standalone words.
    vocabulary = Vocabulary("an exam-\nple of text")
    assert clean_block("an exam-\nple of text", vocabulary) == "an example of text"


def test_compound_words_survive_in_a_real_pdf():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Retrieval uses vector search and then reranking.")
    page.insert_text((72, 200), "A retrieve-\nthen-generate design with vector-\nsearch filtering.")
    parsed = parse_pdf(doc.tobytes(), "c.pdf")
    assert "retrieve-then-generate" in parsed.pages[0].text
    assert "vector-search filtering" in parsed.pages[0].text


def test_clean_block_expands_ligatures_and_collapses_whitespace():
    assert clean_block("  deﬁned\n  and eﬃcient \n") == "defined and efficient"


# --- parse_pdf: content -------------------------------------------------------

def test_pages_are_numbered_from_one_and_keep_their_text():
    parsed = parse_pdf(make_pdf(["First page text.", "Second page text."]), "a.pdf")
    assert [p.page_number for p in parsed.pages] == [1, 2]
    assert parsed.pages[0].text == "First page text."
    assert parsed.pages[1].text == "Second page text."
    assert parsed.page_count == 2


def test_hyphenated_word_is_repaired_inside_a_real_pdf():
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 120), "This is an exam-\nple of de-\nhyphenation in a document.")
    parsed = parse_pdf(doc.tobytes(), "h.pdf")
    assert parsed.pages[0].text == "This is an example of dehyphenation in a document."


def test_running_headers_and_footers_are_removed():
    pdf = make_pdf([BODY] * 4, header="Journal of Testing, Vol. 3", footer="Page {n} of 4")
    parsed = parse_pdf(pdf, "j.pdf")
    for page in parsed.pages:
        assert page.text == BODY
        assert "Journal of Testing" not in page.text
        assert "Page" not in page.text


def test_headers_kept_for_short_documents():
    # With only 2 pages there isn't enough evidence that a line is a header.
    pdf = make_pdf([BODY] * 2, header="Journal of Testing")
    parsed = parse_pdf(pdf, "short.pdf")
    assert all("Journal of Testing" in page.text for page in parsed.pages)


def test_repeated_text_in_the_middle_of_a_page_is_kept():
    doc = pymupdf.open()
    for n in range(4):
        page = doc.new_page()
        page.insert_text((72, 100), f"Unique opening paragraph number {n}.")
        page.insert_text((72, 300), "Note: repeated in the middle of every page.")
        page.insert_text((72, 500), f"Unique closing paragraph number {n}.")
    parsed = parse_pdf(doc.tobytes(), "m.pdf")
    assert all("repeated in the middle" in page.text for page in parsed.pages)


def test_empty_page_in_the_middle_keeps_numbering():
    parsed = parse_pdf(make_pdf(["Page one has enough text.", "", "Page three has text."]), "gap.pdf")
    assert [p.page_number for p in parsed.pages] == [1, 2, 3]
    assert parsed.pages[1].text == ""
    assert parsed.pages[2].text == "Page three has text."


def test_blocks_are_separated_by_blank_lines():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "1 Introduction")
    page.insert_text((72, 200), "Body paragraph starts here.")
    parsed = parse_pdf(doc.tobytes(), "b.pdf")
    assert parsed.pages[0].text == "1 Introduction\n\nBody paragraph starts here."


# --- parse_pdf: rejected inputs -----------------------------------------------

@pytest.mark.parametrize("data", [b"definitely not a pdf", b""])
def test_invalid_bytes_raise_invalid_pdf(data):
    with pytest.raises(InvalidPDFError, match="not a valid PDF"):
        parse_pdf(data, "bad.pdf")


def test_encrypted_pdf_is_rejected():
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Top secret research notes.")
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="user", owner_pw="owner")
    with pytest.raises(EncryptedPDFError, match="password"):
        parse_pdf(data, "locked.pdf")


def test_pdf_without_text_is_rejected_as_scanned():
    with pytest.raises(NoTextLayerError, match="scanned"):
        parse_pdf(make_pdf(["", ""]), "scan.pdf")


def test_page_limit_is_enforced():
    with pytest.raises(TooManyPagesError, match="3 pages; the limit is 2"):
        parse_pdf(make_pdf(["a long enough text"] * 3), "long.pdf", max_pages=2)


def test_all_ingestion_errors_share_a_base_class():
    with pytest.raises(IngestionError):
        parse_pdf(b"junk", "x.pdf")
