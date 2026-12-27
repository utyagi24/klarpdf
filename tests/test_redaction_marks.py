"""The marks of a redaction: their shape, and what else is under them (M215.2, ``klarpdf/model/redaction_marks.py``).

The first test holds the core to the approved cases in ``functional_tests/cases/REDACT.md``. When M216 and M217 build
the cases, they check this from the outside, and this test goes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from functional_tests.redact_expected import MARKED
from klarpdf.model.find_text import ReadPage, Search
from klarpdf.model.page_letters import box_outline
from klarpdf.model.page_parts import PageParts
from klarpdf.model.page_reading import page_words
from klarpdf.model.redaction_marks import Inks, Marking, Outlines, overlap, region
from klarpdf.model.reports import RedactionSearch
from klarpdf.model.virtual_document import VirtualDocument
from tests.built_pdf import written_down
from tests.conftest import drawn_doc

PDFS = Path(__file__).parent.parent / "functional_tests" / "pdfs"


def page_of(name, number):
    """A page of a test PDF, and its document, which has to stay open."""
    vdoc = VirtualDocument.from_path(str(PDFS / name))
    page = vdoc.sources[vdoc.ordered[number - 1].source_id][number - 1]
    return ReadPage(PageParts(page)), (vdoc, page)


def marks_on(read, *queries):
    marking = Marking(read)
    return marking, [marking.mark(part, found) for query in queries
                     for part, matches in Search(query).by_part(read) for found in matches]


@pytest.mark.parametrize("case", MARKED)
def test_the_approved_cases(case):
    for expected in MARKED[case]:
        vdoc = VirtualDocument.from_path(str(PDFS / expected.pdf))
        search = RedactionSearch(vdoc, expected.words)
        marks = [mark for n in range(len(vdoc.ordered)) for mark in search.on_page(n).marks]
        assert len(marks) == expected.marks, expected
        assert tuple(mark.inside for mark in marks if mark.inside) == expected.inside, expected
        assert tuple(mark.also_covers for mark in marks if mark.also_covers) == expected.covers, expected


@pytest.mark.parametrize(("name", "number", "query"), [
    ("settlement.pdf", 4, "Harkness was"),     # close under a heading, with a first letter two lines tall
    ("overlaps.pdf", 4, "My PASSPORT is lost"),   # printed twice
    ("page-content.pdf", 1, "WORD"),           # with letters of no size
    ("lease.pdf", 1, "Once"),                  # a drawing of the first letter, and the other letters
])
def test_a_mark_covers_all_of_its_match(name, number, query):
    read, _open = page_of(name, number)
    _marking, marks = marks_on(read, query)
    inks = Inks(read)
    for mark in marks:
        assert len(mark.outlines) == len(mark.found.outlines)
        under = {inks.id_of(*one) for outline in mark.outlines for one in inks.under(outline)}
        letters = {inks.id_of(part, i): read.of(part).letters.chars[i] for part in read.parts.parts
                   for i in range(len(read.of(part).letters.chars))}
        assert [letters[one] for one in mark.own - under if not letters[one].isspace()] == []


@pytest.mark.parametrize(("name", "number", "query", "words"), [
    ("annual-report.pdf", 3, "J\u00fcrgen Strau\u00df", ["J\u00fcrgen", "Strau\u00df"]),   # with a line close below it
    ("phrases.pdf", 3, "SAMPLE", ["SAMPLE"]),       # at an angle, over other words
    ("lease.pdf", 1, "John Smith", ["John Smith"]),   # a signature, which is a drawing
])
def test_selected_text_is_marked_like_a_match(name, number, query, words):
    read, _open = page_of(name, number)
    marking, (found, *_others) = marks_on(read, query)
    selected = marking.selected([word for word in page_words(read.parts.page) if word.text in words][:len(words)])
    assert selected.outlines == found.outlines
    assert marking.flagged([selected])[0].also_covers == marking.flagged([found])[0].also_covers


def test_a_mark_is_no_smaller_than_it_has_to_be():
    """Drawn in to the letters, it would say how tall they are. "Trust" has no letter that reaches below the line."""
    read, _open = page_of("annual-report.pdf", 2)
    (mark, *_others) = marks_on(read, "Trust")[1]
    assert mark.outlines == mark.found.outlines


def test_no_mark_is_passed_over():
    """Only the marks near a shape are compared with it. One is as tall as a file can ask for, and one is above the
    page. A letter of no size stands a hundredth of a point beside the first."""
    boxes = (100, 100, 200, 115), (100, 100, 200, 1e9), (100, -300, 200, -40)
    marks = [*map(box_outline, boxes), ((100, 200), (150, 150), (110, 210), (160, 160))]   # and one that tilts
    shapes = [box_outline(box) for box in ((99.995, 110, 99.995, 110), (120, 90, 130, 101), (150, -50, 160, 170),
                                           (150, 5e8, 151, 5e8 + 9), (104, 205, 105, 206), (0, 0, 90, 90))]
    assert [[*Outlines(marks).over(shape)] for shape in shapes] == [
        [mark for mark in marks if overlap(shape, mark)] for shape in shapes]


def test_what_a_mark_covers_changes_with_the_other_marks():
    read, _open = page_of("phrases.pdf", 3)
    marking, (sample, *numbers) = marks_on(read, "SAMPLE", "4417-9902-5531")
    assert [mark.also_covers for mark in marking.flagged([sample, *numbers])] == [
        ("account", "Smith account"), (), (), ()]
    # Alone, or with marks on only a part of each number, whose other digits go too.
    parts = marks_on(read, "4417-99")[1]
    for others in ([], parts):
        assert marking.flagged([sample, *others])[0].also_covers[0] == "4417-9902-5531"


@pytest.mark.parametrize(("content", "query"), [
    (" ".join(f"1 0 0 1 {x} {y} Tm ({word}) Tj" for x in (72, 73) for y, word in ((700, "bold"), (680, "lines"))),
     "bold"),                                            # printed again a point to the right
    ("-2 Tc 72 700 Td (Harkness) Tj", "Hark"),           # with letters that run into each other
    ('72 700 Td ("Nasdaq") Tj 1 0 Td (Nasdaq) Tj', "Nasdaq"),   # another copy, whose quotation mark goes too
], ids=["printed twice", "close letters", "beside a quote"])
def test_a_mark_does_not_name_what_the_marks_are_for(content, query):
    doc = drawn_doc(f"BT /F1 12 Tf {content} ET")
    page = doc[0]
    marking, marks = marks_on(ReadPage(PageParts(page)), query)
    assert {mark.also_covers for mark in marking.flagged(marks)} == {()}


def test_text_that_does_not_show_is_not_named():
    read, _open = page_of("overlaps.pdf", 1)
    marking, marks = marks_on(read, "8,203")   # over the covered 1,103
    assert [mark.also_covers for mark in marking.flagged(marks)] == [()]


def test_a_letter_of_a_line_that_goes_down_is_named():
    """Each number is drawn over the first letter of a line. The second line is turned, so it runs to the right."""
    page = written_down("1 0 0 1 100 700 Tm /Down 24 Tf (東京) Tj 0 1 -1 0 300 700 Tm (都港) Tj "
                        "1 0 0 1 91 685 Tm /Across 6 Tf (441) Tj 1 0 0 1 303 697 Tm (447) Tj")[0]
    marking, marks = marks_on(ReadPage(PageParts(page)), "44")
    assert [mark.also_covers for mark in marking.flagged(marks)] == [("東京",), ("都港",)]


def test_an_area_the_reader_chose_names_nothing():
    """The reader sees what is in it."""
    read, _open = page_of("overlaps.pdf", 1)
    (area,) = Marking(read).flagged([region((0, 0, 612, 400))])
    assert (area.inside, area.also_covers) == (None, ())
