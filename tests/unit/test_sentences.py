"""Sentence splitting."""

import pytest

from app.ingestion.parser import PageText, ParsedDocument
from app.ingestion.sentences import Sentence, document_sentences, split_sentences


def test_splits_on_sentence_endings():
    assert split_sentences("One. Two? Three! Four.") == ["One.", "Two?", "Three!", "Four."]


@pytest.mark.parametrize(
    "text",
    [
        "Results are shown in Fig. 3 of the paper.",
        "Smith et al. Reported similar results in 2021.",  # capital after "al." still not a break
        "Use simple models, e.g. Linear regression, first.",
        "The value is 3.14 on average.",
        "As J. Smith wrote in his thesis.",
        "See Eq. 2 and Sec. 4 for details.",
    ],
)
def test_abbreviations_decimals_and_initials_do_not_split(text):
    assert split_sentences(text) == [text]


def test_closing_quotes_and_brackets_stay_with_their_sentence():
    assert split_sentences('He said "stop." Then left. (It was late.) Done.') == [
        'He said "stop."',
        "Then left.",
        "(It was late.)",
        "Done.",
    ]


def test_lowercase_after_period_is_not_a_boundary():
    assert split_sentences("Version 2. it continues here.") == ["Version 2. it continues here."]


def test_paragraph_breaks_always_split_even_without_punctuation():
    assert split_sentences("3 Methods\n\nWe train a model.") == ["3 Methods", "We train a model."]


def test_empty_text_gives_no_sentences():
    assert split_sentences("") == []
    assert split_sentences("  \n\n ") == []


def test_sentence_split_by_a_page_break_is_rejoined():
    doc = ParsedDocument(
        filename="d.pdf",
        pages=[
            PageText(1, "First sentence. This is what keeps the"),
            PageText(2, ""),  # a blank page in between doesn't break the rejoin
            PageText(3, "answer grounded in the text. Next one."),
        ],
    )
    assert document_sentences(doc) == [
        Sentence("First sentence.", 1),
        Sentence("This is what keeps the answer grounded in the text.", 1),
        Sentence("Next one.", 3),
    ]


def test_heading_at_bottom_of_page_is_not_glued_to_next_page():
    doc = ParsedDocument(
        filename="d.pdf",
        pages=[PageText(1, "Done here.\n\n2 Methods"), PageText(2, "We train a model.")],
    )
    assert document_sentences(doc) == [
        Sentence("Done here.", 1),
        Sentence("2 Methods", 1),
        Sentence("We train a model.", 2),
    ]


def test_unfinished_last_sentence_of_document_is_kept():
    doc = ParsedDocument(filename="d.pdf", pages=[PageText(1, "Complete. Trailing fragment")])
    assert [s.text for s in document_sentences(doc)] == ["Complete.", "Trailing fragment"]


def test_document_sentences_keep_page_numbers():
    doc = ParsedDocument(
        filename="d.pdf",
        pages=[PageText(1, "A one. A two."), PageText(2, ""), PageText(3, "C one.")],
    )
    assert document_sentences(doc) == [
        Sentence("A one.", 1),
        Sentence("A two.", 1),
        Sentence("C one.", 3),
    ]
