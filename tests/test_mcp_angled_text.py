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
from klarpdf.model.find_text import Search
from klarpdf.model.page_parts import PageParts
from tests.conftest import angled_doc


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
    """A mark on part of a word says which word. For "SAMP", the bridge read every word the box touched, from three
    lines."""
    (found,) = Search("SAMP").among(PageParts(fitz.open(angled_pdf)[0]))
    assert found.words == "SAMPLE"


def test_the_boxes_are_the_ones_search_for_gives(angled_pdf):
    """MuPDF's own search is the check that a match's boxes and outlines are where its letters are."""
    doc = fitz.open(angled_pdf)
    for page in doc.pages():
        for term in ("Smith", "SAMPLE", "quick brown fox", "a"):
            found = Search(term).among(PageParts(page))
            quads = page.search_for(term, quads=True)
            assert [v for match in found for box in match.boxes for v in box] == pytest.approx(
                [v for quad in quads for v in quad.rect], abs=0.01)
            corners = [sorted(outline) for match in found for outline in match.outlines]
            expected = [sorted(map(tuple, (quad.ul, quad.ur, quad.ll, quad.lr))) for quad in quads]
            assert [v for four in corners for corner in four for v in corner] == pytest.approx(
                [v for four in expected for corner in four for v in corner], abs=0.01)


def test_a_match_drawn_at_an_angle_gives_its_outline(angled_pdf):
    """M208.2: ``outlines`` gives the corners of the shape the match covers, in order around it,
    starting at the top-left of the text as it reads. Its upright box covers the lines it crosses."""
    ((hit,),) = [[h for h in search(angled_pdf, "SAMPLE") if h["page"] == 1]]
    doc = fitz.open(angled_pdf)
    (quad,) = doc[0].search_for("SAMPLE", quads=True)
    ((outline,), (box,)) = hit["outlines"], hit["boxes"]
    assert outline == [pytest.approx(tuple(p), abs=0.01) for p in (quad.ul, quad.ur, quad.lr, quad.ll)]
    assert box == pytest.approx(tuple(quad.rect), abs=0.01)


def test_text_that_fills_its_box_gives_no_outline(angled_pdf):
    """Level text, and text turned a quarter or upside down, fills its box: no ``outlines``."""
    for query in ("John Smith", "quick brown fox", "Smithsonian"):
        for hit in search(angled_pdf, query, whole_words=True):
            assert "outlines" not in hit, (query, hit)
