"""KlarPDF's redaction marks in a file (M217.2, ``klarpdf/model/marks_in_file.py``).

REDACT-47 to REDACT-57 in ``functional_tests/cases/REDACT.md`` check them from the outside, with the bridge's tools.
These tests are about files that those cases do not have.
"""

from __future__ import annotations

import math

import pymupdf as fitz
import pytest

from klarpdf.model.find_text import ReadPage
from klarpdf.model.marks_in_file import flags_in, marks_in, words_of, write_marks
from klarpdf.model.page_parts import PageParts, parts_of
from klarpdf.model.redaction_marks import Marking, region
from klarpdf.model.reports import RedactionSearch
from klarpdf.model.virtual_document import VirtualDocument
from tests.built_pdf import PDFS, File

#: "ward" and "xylem" start on the same point. The line below is printed twice, to look bold.
PRINTED_OVER = b" ".join(b"BT /C 10 Tf %s Td (%s) Tj ET" % one for one in (
    (b"60 60", b"a steward or warden"), (b"60 100", b"ward"), (b"60 100", b"xylem"),
    (b"60.3 60", b"a steward or warden")))


def cropped_and_turned():
    doc = File().pages(b"", PRINTED_OVER)
    doc[1].set_cropbox(fitz.Rect(10, 20, 390, 180))
    doc[1].set_rotation(90)
    return doc


def with_a_tag_over_a_drawing():
    """The tag of a drawing gives screen readers the word "Signature"."""
    return File().pages(b"/Span<</ActualText(Signature)>>BDC 60 60 40 20 re f EMC BT /C 10 Tf 60 100 Td (sign) Tj ET")


@pytest.mark.parametrize("make, query, words", [
    (cropped_and_turned, "ward", ["steward", "warden", "ward"]), (cropped_and_turned, "xyl", ["xylem"]),
    (with_a_tag_over_a_drawing, "sign", ["sign", "Signature"]),
    (lambda: fitz.open(PDFS / "screen-reader.pdf"), "WORD", ["DRAWNWORD", "firmWORD", "INLINEWORD"])])
def test_a_mark_in_a_file_says_what_it_said_before(tmp_path, make, query, words):
    make().save(tmp_path / "unmarked.pdf")
    vdoc = VirtualDocument.from_path(str(tmp_path / "unmarked.pdf"))
    search = RedactionSearch(vdoc, query)
    marks = {n: found for n in range(vdoc.page_count) if (found := search.on_page(n).marks)}
    doc = make()
    ids = write_marks(doc, marks)
    doc = fitz.open("pdf", doc.tobytes(garbage=3))
    held = marks_in(doc)
    assert [(one.page, one.id) for one in held] == [(n, one) for n, some in ids.items() for one in some]
    before = [mark for n, some in marks.items()
              for mark in Marking(ReadPage(PageParts(vdoc.page_of(vdoc.ordered[n])))).flagged(some)]
    assert [(flag.inside, flag.also_covers, flag.gone) for flag in flags_in(doc, held)] == [
        (mark.inside, mark.also_covers, None) for mark in before]
    assert words_of(doc, held) == words
    assert all(math.dist(a, b) < 0.001 for one, mark in zip(held, before, strict=True)
               for outline, was in zip(one.outlines, mark.outlines, strict=True)
               for a, b in zip(outline, was, strict=True))


def test_a_mark_says_when_its_words_are_gone(tmp_path):
    doc = File().pages(b"BT /C 10 Tf 60 100 Td (one) Tj ET")
    page = doc[0]
    page.add_freetext_annot(fitz.Rect(60, 20, 160, 40), "one")
    path = tmp_path / "boxed.pdf"
    doc.save(path)
    vdoc = VirtualDocument.from_path(str(path))
    write_marks(doc, {0: RedactionSearch(vdoc, "one").on_page(0).marks})
    page = doc[0]
    page.delete_annot(next(page.annots(types=[fitz.PDF_ANNOT_FREE_TEXT])))
    assert sorted(str(flag.gone) for flag in flags_in(doc, marks_in(doc))) == ["", "None"]


def test_the_other_items_of_a_page_stay_as_they_were():
    """Two pages share one list of items. It has a mark of another program."""
    doc = File().pages(b"", b"", b"")
    mark, items = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(mark, "<</Type/Annot/Subtype/Redact/Rect[10 10 20 20]>>")
    doc.update_object(items, f"[{mark} 0 R]")
    for page in doc.pages(0, 2):
        doc.xref_set_key(page.xref, "Annots", f"{items} 0 R")
    held_open = [doc[0], *parts_of(doc[0])]
    write_marks(doc, {0: [region((20, 20, 60, 60))], 2: [region((20, 20, 60, 60))]})
    assert len(marks_in(doc)) == 4 and held_open
    doc = fitz.open("pdf", doc.tobytes(garbage=3))
    assert [(one.page, one.ours) for one in marks_in(doc)] == [(0, False), (0, True), (1, False), (2, True)]
