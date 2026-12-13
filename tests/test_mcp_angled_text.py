"""A match is read by its own letters, not by everything its box covers (M208, #573). The bridge's
side, and the core's.

A word drawn at an angle has an upright box far larger than itself. On #573's page, the box of a
large "SAMPLE" drawn at 30 degrees covers the end of two lines of text. Whole-word search took the
word as running on from those lines and missed both, and the match for "SAMPLE" quoted one of them.
An upright watermark over lines did the same. The app's side is ``test_search_angled_text.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge.queries import search
from klarpdf.model.hidden_text import PageMatches, _with_outlines
from klarpdf.model.page_text import PageText
from tests.conftest import angled_doc, respelled_doc, unsized_word_doc


@pytest.fixture
def angled_pdf(tmp_path) -> str:
    path = str(tmp_path / "angled.pdf")
    angled_doc().save(path)
    return path


def _on(hits, page: int) -> list[str]:
    """The snippets of the hits on ``page``."""
    return [hit["snippet"] for hit in hits if hit["page"] == page]


def test_whole_words_finds_every_line_under_an_angled_word(angled_pdf):
    """#573: one match instead of three on page 1, and none on page 4."""
    hits = search(angled_pdf, "John Smith", whole_words=True)
    assert [hit["page"] for hit in hits] == [1, 1, 1, 4]


def test_the_match_for_an_angled_word_quotes_the_word(angled_pdf):
    """#573: the match for "SAMPLE" quoted "John Smith, account 4417-9902-5531". Match case and
    Whole words lost it too, because they read the letters of the lines it crosses."""
    assert _on(search(angled_pdf, "SAMPLE"), 1) == ["SAMPLE"]
    assert _on(search(angled_pdf, "SAMPLE", match_case=True), 1) == ["SAMPLE"]
    assert _on(search(angled_pdf, "SAMPLE", whole_words=True), 1) == ["SAMPLE"]
    assert _on(search(angled_pdf, "sample", match_case=True), 1) == []


def test_part_of_an_angled_word_holds_only_its_own_letters(angled_pdf):
    """The upright box of "SAMP" holds the centre of the "L" after it, so it read as "SAMPL". Its
    outline holds the four letters and no more."""
    assert _on(search(angled_pdf, "SAMP", match_case=True), 1) == ["SAMPLE"]
    assert _on(search(angled_pdf, "SAMP", whole_words=True), 1) == []


def test_lines_under_an_upright_watermark_stay_findable(angled_pdf):
    """The shape of #571's watermark, shown: every line under it was missed with Whole words on."""
    assert _on(search(angled_pdf, "quick brown fox", whole_words=True), 2) == ["the quick brown fox jumps"] * 4
    assert _on(search(angled_pdf, "WATERMARK", whole_words=True), 2) == ["WATERMARK"]


def test_part_of_a_turned_word_is_not_a_whole_word(angled_pdf):
    """A word turned a quarter has the width of one letter, so its box ended where "Smith" did and
    "Smith" passed as a whole word. Read along its line, "sonian" follows it."""
    assert _on(search(angled_pdf, "Smith", whole_words=True), 3) == []
    assert len(_on(search(angled_pdf, "Smithsonian", whole_words=True), 3)) == 3


def test_each_of_two_angled_words_is_whole(angled_pdf):
    """The upright boxes of two words on one angled line overlap, so each seemed to run on into the
    other."""
    assert _on(search(angled_pdf, "SAMPLE", whole_words=True), 4) == ["SAMPLE TEXT"]
    assert _on(search(angled_pdf, "TEXT", whole_words=True), 4) == ["SAMPLE TEXT"]
    assert _on(search(angled_pdf, "SAMPLE TEXT", whole_words=True), 4) == ["SAMPLE TEXT"]


def test_a_match_names_the_word_it_was_cut_from(angled_pdf):
    """``redact_text`` reports a match inside a longer word by that word. For "SAMP" it read every
    word the box touched, from three lines."""
    doc = fitz.open(angled_pdf)
    page = doc[0]
    text = PageText(page, hidden=True)
    ((boxes, _term, _read),) = PageMatches(page, ["SAMP"]).grouped(text)
    assert text.match_words(boxes[0]) == ["SAMPLE"]


@pytest.mark.parametrize("query", ["vote", "FOR", "each", "AI", "done", "abc", "end"])
def test_reading_along_the_line_splits_words_as_the_page_does(query):
    """On level text, a match read along its line gives what its box gives. The line holds the three
    places where a space by Python's rule and a word break by PyMuPDF's differ: a narrow no-break
    space, which does not end a word; a mark that changes the direction of the text, which does;
    and a change from Hebrew to Latin letters, which does too."""
    doc = respelled_doc("voteQFOR each AIXdone and ZYabc end",
                        {"Q": "\u202f", "X": "\u202c", "Z": "\u05d0", "Y": "\u05d1"})
    page = doc[0]
    by_line = PageText(page, hidden=True)
    ((boxes, _term, _read),) = PageMatches(page, [query]).grouped(by_line)
    by_box = PageText(page, hidden=True)   # nothing grouped, so nothing read along the line
    assert by_line.is_whole_word(boxes[0]) == by_box.is_whole_word(boxes[0])
    assert by_line.snippet(boxes[0]) == by_box.snippet(boxes[0])
    assert by_line.match_words(boxes[0]) == by_box.match_words(boxes[0])


@pytest.mark.parametrize("query", ["Number", "8,301", "the"])
def test_reading_along_the_line_leaves_out_a_word_with_no_width(query):
    """TC-059: in a bank's fee schedule, "United States" is replacement text with no width
    (``unsized_word_doc``). ``get_text("words")`` leaves it out, and the snippet read along the line
    quoted it.

    Each query is a whole word. Read by its box, "8,301" was not: PyMuPDF's word "8,301" starts
    where the unsized word was, so its letters seemed to run on before the match."""
    page = unsized_word_doc()[0]
    by_line = PageText(page, hidden=True)
    ((boxes, _term, _read),) = PageMatches(page, [query]).grouped(by_line)
    by_box = PageText(page, hidden=True)
    assert by_line.snippet(boxes[0]) == by_box.snippet(boxes[0]) == "Patent Number 8,301 the end"
    assert by_line.is_whole_word(boxes[0])


def test_the_boxes_are_the_ones_search_for_gives(angled_pdf):
    """``PageMatches`` asks for outlines, and ``search_for`` gives them unjoined. Its boxes must stay
    the ones ``search_for`` gives without outlines."""
    doc = fitz.open(angled_pdf)
    for page in doc.pages():
        for term in ("Smith", "SAMPLE", "quick brown fox", "a"):
            ((_term, boxes),) = PageMatches(page, [term]).found
            expected = [(r.x0, r.y0, r.x1, r.y1) for r in page.search_for(term)]
            assert boxes == expected


def test_overlapping_boxes_on_one_line_are_joined_as_search_for_joins_them():
    """``search_for`` joins two boxes on one line that overlap; a joined box is its own outline."""
    first, second = fitz.Rect(10, 10, 30, 20).quad, fitz.Rect(25, 10, 50, 20).quad
    apart = fitz.Rect(60, 10, 70, 20).quad
    assert _with_outlines([first, second, apart]) == [
        ((10, 10, 50, 20), ((10, 10), (50, 10), (10, 20), (50, 20))),
        ((60, 10, 70, 20), ((60, 10), (70, 10), (60, 20), (70, 20))),
    ]


def test_a_match_drawn_at_an_angle_gives_its_outline(angled_pdf):
    """M208.2: ``outlines`` gives the corners of the shape the match covers, in order around it,
    starting at the top-left of the text as it reads. Its upright box covers the lines it crosses."""
    ((hit,),) = [[h for h in search(angled_pdf, "SAMPLE") if h["page"] == 1]]
    doc = fitz.open(angled_pdf)
    (quad,) = doc[0].search_for("SAMPLE", quads=True)
    expected = [[round(p.x, 2), round(p.y, 2)] for p in (quad.ul, quad.ur, quad.lr, quad.ll)]
    assert hit["outlines"] == [expected]
    assert hit["boxes"] == [[round(v, 2) for v in quad.rect]]


def test_text_that_fills_its_box_gives_no_outline(angled_pdf):
    """Level text, and text turned a quarter or upside down, fills its box: no ``outlines``."""
    for query in ("John Smith", "quick brown fox", "Smithsonian"):
        for hit in search(angled_pdf, query, whole_words=True):
            assert "outlines" not in hit, (query, hit)
