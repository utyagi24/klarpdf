"""Replies stay with their mark when a page is copied or its marks are drawn again (M239.3, `klarpdf/model/replies.py`).

The functional cases NOTE-03 and NOTE-04 cover a reply to another program's note, and one to a highlight made in
KlarPDF. These cover the shapes of a thread that those do not have.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pymupdf as fitz
import pytest

from app import PdfApp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.foreign_annots import ForeignDeletion
from klarpdf.model.mark_ids import page_mark_ids
from klarpdf.model.page_edits import Highlight, merge_markup
from klarpdf.model.virtual_document import VirtualDocument
from viewer.pdf_view import PdfView

if TYPE_CHECKING:
    from pathlib import Path

_WORDS = (72.0, 60.0, 140.0, 76.0)
#: What the marks on page 1 say, each with what it answers.
_THREAD = {"ours": None, "to ours": "ours", "to the reply": "to ours", "grouped": "ours", "theirs": None,
           "to theirs": "theirs", "to page 2": None}


@pytest.fixture(scope="session")
def qapp() -> PdfApp:
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def given(tmp_path: Path) -> str:
    """Two pages. On page 1 is a highlight by KlarPDF with replies, and a note by Ann with one. The replies come first
    in the page's list. One more answers a mark on page 2."""
    path = str(tmp_path / "given.pdf")
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), "Words to mark")
        doc.new_page()
        doc.save(path)
    vdoc = VirtualDocument.from_path(path)
    vdoc.ordered[0] = vdoc.ordered[0].with_annotations([Highlight((_WORDS,), (1, 1, 0), note="ours")])
    marked = str(tmp_path / "marked.pdf")
    PyMuPDFEngine().materialize(vdoc, tmp_path / "marked.pdf")
    with fitz.open(marked) as doc:
        page, other = doc[0], doc[1]
        marks = {"ours": next(page.annots()).xref, "page 2": other.add_text_annot((50, 50), "page 2").xref}
        for says, answers in (("theirs", ""), ("to theirs", "theirs"), ("to ours", "ours"), ("to the reply", "to ours"),
                              ("grouped", "ours"), ("to page 2", "page 2")):
            note = page.add_text_annot((150 + 30 * len(marks), 60), says)
            note.set_info(title="Ann")
            note.update()
            marks[says] = note.xref
            if answers:
                doc.xref_set_key(note.xref, "IRT", f"{marks[answers]} 0 R")
        doc.xref_set_key(marks["grouped"], "RT", "/Group")
        listed = [xref for xref, *_ in page.annot_xrefs()][::-1]
        doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{xref} 0 R" for xref in listed) + "]")
        doc.saveIncr()
    return marked


def _threads(path: Path) -> list[dict[str, str | None]]:
    """What the marks on each page say, each with what it answers. "-" when that is not on the same page."""
    pages: list[dict[str, str | None]] = []
    with fitz.open(path) as doc:
        assert not [xref for xref in range(1, doc.xref_length()) if "KlarPDFAnswers" in doc.xref_object(xref)]
        for page in doc.pages():
            says = {annot.xref: annot.info["content"] for annot in page.annots()}
            answers = {xref: doc.xref_get_key(xref, "IRT")[1] for xref in says}
            pages.append({says[xref]: None if to == "null" else says.get(int(to.split()[0]), "-")
                          for xref, to in answers.items()})
    return pages


def test_a_thread_stays_whole_on_each_copy_of_a_page(given: str, tmp_path: Path) -> None:
    vdoc = VirtualDocument.from_path(given)
    first = vdoc.pages_with_new_ids([vdoc.ordered[0]])
    vdoc.ordered[1:1] = first
    vdoc.ordered[2:2] = vdoc.pages_with_new_ids(first)   # a copy of the copy
    for place, colour in ((1, (0.0, 1.0, 0.0)), (2, (0.0, 1.0, 1.0))):   # so nothing but its ID tells which it is
        ref = vdoc.ordered[place]
        vdoc.ordered[place] = ref.with_annotations(merge_markup(ref.annotations, (_WORDS,), Highlight, colour))
    PyMuPDFEngine().materialize(vdoc, tmp_path / "out.pdf")
    assert _threads(tmp_path / "out.pdf") == [_THREAD, _THREAD, _THREAD, {"page 2": None}]


def test_replies_go_with_their_mark_when_it_is_deleted(given: str, tmp_path: Path) -> None:
    """Also the reply to a reply. Nothing else goes."""
    vdoc = VirtualDocument.from_path(given)
    vdoc.ordered[1:1] = vdoc.pages_with_new_ids([vdoc.ordered[0]])
    page = vdoc.page_of(vdoc.ordered[0])
    ids = page_mark_ids(page)
    [theirs] = [ids[annot.xref] for annot in page.annots() if annot.info["content"] == "theirs"]
    for copy in (0, 1):
        [ours] = [mark for mark in vdoc.page_annotations(copy) if isinstance(mark, Highlight)]
        vdoc.remove_annotation(copy, ours)
    vdoc.add_annotation(0, ForeignDeletion(theirs))
    PyMuPDFEngine().materialize(vdoc, tmp_path / "out.pdf")
    assert _threads(tmp_path / "out.pdf") == [
        {"to page 2": None}, {"theirs": None, "to theirs": "theirs", "to page 2": None}, {"page 2": None}]


def test_replies_stay_when_their_highlight_is_joined_into_another(given: str, tmp_path: Path) -> None:
    """Nobody deleted the highlight, so the words of another person stay. The joined one has the other one's ID, so they
    are marks of their own."""
    vdoc = VirtualDocument.from_path(given)
    other = Highlight(((20.0, 60.0, 60.0, 76.0),), (0, 1, 0))
    vdoc.set_annotations(0, (other, *vdoc.page_annotations(0)))
    vdoc.set_annotations(0, merge_markup(vdoc.page_annotations(0), ((20.0, 60.0, 140.0, 76.0),), Highlight, (0, 1, 0)))
    PyMuPDFEngine().materialize(vdoc, tmp_path / "out.pdf")
    assert _threads(tmp_path / "out.pdf")[0] == _THREAD | {"to ours": None, "grouped": None, "to page 2": "-"}


def test_a_reply_finds_a_highlight_of_an_old_version(given: str, tmp_path: Path) -> None:
    """Old versions gave their marks no ID. One then comes from the mark's place, and Remove Crop changes how places are
    measured."""
    with fitz.open(given) as doc:
        page = doc[0]
        [ours] = [annot for annot in page.annots() if annot.info["content"] == "ours"]
        doc.xref_set_key(ours.xref, "NM", "null")
        page.set_cropbox(fitz.Rect(20, 30, 500, 700))
        doc.saveIncr()
    vdoc = VirtualDocument.from_path(given)
    vdoc.reset_crop([0])
    PyMuPDFEngine().materialize(vdoc, tmp_path / "out.pdf")
    assert _threads(tmp_path / "out.pdf")[0] == _THREAD | {"to page 2": "-"}


def test_the_window_shows_the_replies_to_our_highlight(qapp: PdfApp, given: str) -> None:
    """The window draws our marks itself, over a picture of the page without them."""
    vdoc = VirtualDocument.from_path(given)
    view = PdfView(vdoc)
    page = view._render_source_page(vdoc.ordered[0])
    assert page is not None
    assert {annot.info["content"] for annot in page.annots()} == set(_THREAD) - {"ours"}
