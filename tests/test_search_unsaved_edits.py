"""The find bar and the edits not saved yet (M213.3): text boxes, notes, form answers and what covers a word.

What the reader sees of it is in ``functional_tests/cases/FIND.md`` (FIND-23 to FIND-26). These are the details
those cases do not reach. Offscreen GUI.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from app import PdfApp
from edit_commands import AddAnnotationCommand
from klarpdf.model.content_marks import Stamp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.foreign_annots import ForeignDeletion, ForeignMove, read_foreign_annotations
from klarpdf.model.form_fields import NewField
from klarpdf.model.page_edits import Highlight, Redaction, Shape, TextBox
from store.settings import Settings
from viewer import search as search_mod

PAGES = 30


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def opener(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    opened = []

    def _open(path):
        w = qapp.open_document(str(path))
        w.show()
        qapp.processEvents()
        opened.append(w)
        return w

    yield _open
    for w in opened:
        w.undo_stack.setClean()
        w.close()


@pytest.fixture
def pages(opener, tmp_path):
    """Thirty pages, with "alpha" on each."""
    doc = fitz.open()
    for index in range(PAGES):
        doc.new_page().insert_text((72, 100), f"alpha {index + 1}", fontsize=12)
    doc.save(tmp_path / "pages.pdf")
    win = opener(tmp_path / "pages.pdf")
    win.find_bar.show_bar()
    win.find_bar._edit.setText("alpha")
    return win


def test_find_gives_the_same_matches_before_and_after_a_save(opener, tmp_path):
    """On a page turned by a quarter, whose visible area does not start at the page's corner: each kind of mark, a
    new form field, and another program's note, one moved and one deleted. Each match keeps its label, its words
    and its place, and a text box beyond the page's edge is left out."""
    doc = fitz.open()
    page = doc.new_page(width=600, height=800)
    for y in (200, 240, 280):
        page.insert_text((120, y), f"alpha at {y}", fontsize=12)
    page.add_text_annot((400, 200), "alpha moved")
    page.add_text_annot((400, 300), "alpha deleted")
    page.set_cropbox(fitz.Rect(50, 100, 550, 700))
    page.set_rotation(90)
    doc.new_page().set_rotation(90)
    doc.save(tmp_path / "marks.pdf")
    before = opener(tmp_path / "marks.pdf")
    source = before.vdoc.sources[before.vdoc.ordered[0].source_id][0]
    ids = {mark.contents: mark.id for mark in read_foreign_annotations(source)}
    for edit in (
        Highlight(rects=((70, 90, 100, 104),), note="alpha noted"),
        Shape("rect", (60, 125, 200, 145), fill_color=(0, 0, 0)),   # over "alpha at 240"
        TextBox((60, 300, 200, 320), "alpha typed"),
        TextBox((520, 300, 640, 320), "alpha off the page"),
        NewField((60, 420, 260, 440), "answer", value="alpha answered"),
        ForeignMove(ids["alpha moved"], 20.0, 100.0),
        ForeignDeletion(ids["alpha deleted"]),
    ):
        before.vdoc.add_annotation(0, edit)
    before.vdoc.add_annotation(1, Stamp((60, 340, 260, 380), "alpha stamped"))   # not on page 1: #602
    PyMuPDFEngine().materialize(before.vdoc, str(tmp_path / "saved.pdf"))
    after = opener(tmp_path / "saved.pdf")
    found = []
    for win in (before, after):
        search = win.view.search
        search.search("alpha")
        found.append({(snippet, search.labels(i)): boxes for i, (_page, boxes, snippet) in enumerate(search.hits())})
    assert sorted(found[0], key=str) == sorted(found[1], key=str) == sorted([
        ("alpha at 200", ()), ("alpha at 240", ("Covered text",)), ("alpha at 280", ()), ("alpha noted", ("Comment",)),
        ("alpha typed", ("Text box",)), ("alpha stamped", ()), ("alpha answered", ("Form field",)),
        ("alpha moved", ("Comment",))], key=str)
    for match, boxes in found[0].items():
        assert boxes[0] == pytest.approx(found[1][match][0], abs=1.5), match


def test_a_row_follows_an_edit_to_its_page_and_the_others_stay_where_they_are(pages, qapp):
    """A mark for redaction covers the word on page 3. The list is scrolled past it, and the page the reader is on
    does not move."""
    win, panel = pages, pages.search_results
    win.find_bar._list_btn.setChecked(True)
    win.find_bar.find_next()
    qapp.processEvents()
    panel.verticalScrollBar().setValue(12)
    kept = [panel.item(row) for row in range(panel.count()) if row != 2]
    win.undo_stack.push(AddAnnotationCommand(win.vdoc, 2, Redaction(rects=((70, 85, 200, 105),))))
    assert panel.item(2).text() == "p. 3   alpha 3   [Covered text]"
    assert [panel.item(row) for row in range(panel.count()) if row != 2] == kept
    assert panel.verticalScrollBar().value() == 12
    assert win.find_bar._label.text() == f"2 of {PAGES} · 1 covered"
    win.undo_stack.undo()
    assert panel.item(2).text() == "p. 3   alpha 3"
    assert win.find_bar._label.text() == f"2 of {PAGES}"


def test_a_mark_made_while_the_bar_is_closed_is_found_when_it_opens(pages):
    win = pages
    win.find_bar.hide_bar()
    win.undo_stack.push(AddAnnotationCommand(win.vdoc, 4, TextBox((72, 200, 200, 220), "alpha typed")))
    win.find_bar.show_bar()
    assert win.find_bar._label.text() == f"1 of {PAGES + 1}"


def test_an_edit_to_every_page_is_read_in_steps(pages, monkeypatch):
    """A watermark changes every page. Read at once, they would hold up the window of a long document. The count
    stays while they are read."""
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", True)
    win, search = pages, pages.view.search
    read = []
    real = search._read_page
    monkeypatch.setattr(search, "_read_page", lambda index: (read.append(index), real(index))[1])
    before = win.vdoc.snapshot()
    for index in range(PAGES):
        win.vdoc.add_annotation(index, Stamp((60, 160, 300, 300), "alpha"))
    win.find_bar.refresh_after_edit()
    assert (read, search.running()) == ([0], True)
    assert win.find_bar._label.text() == f"1 of {PAGES + 1}"
    win.vdoc.restore(before)          # Undo, before they are all read
    win.find_bar.refresh_after_edit()
    while search.running():
        search._step()
    assert sorted(set(read)) == list(range(PAGES))
    assert search.position() == (0, PAGES)


# ---- the note a match is in ---------------------------------------------------------------


def test_the_match_is_marked_after_line_ends_and_emoji(opener, tmp_path):
    """The popup counts a line end as one character and an emoji as two. The file can have two for a line end, and
    Python counts an emoji as one."""
    doc = fitz.open()
    doc.new_page().add_text_annot((72, 72), "one\r\ntwo \U0001f44d alpha three")
    doc.save(tmp_path / "note.pdf")
    win = opener(tmp_path / "note.pdf")
    win.view.search.search("alpha")
    (marked,) = win.view.annotations.notes._popup.extraSelections()
    assert marked.cursor.selectedText() == "alpha"


def test_going_on_keeps_what_was_typed_in_the_note(pages, qapp):
    """The note find opened is an ordinary note once the reader clicks in it. Next saves it, as clicking away does."""
    win, notes = pages, pages.view.annotations.notes
    win.undo_stack.push(AddAnnotationCommand(win.vdoc, 0, Highlight(rects=((72, 90, 100, 104),), note="alpha noted")))
    win.find_bar.find_next()
    assert win.find_bar._label.text() == f"2 of {PAGES + 1} · Comment"
    notes._popup.setFocus()
    notes._popup.setPlainText("alpha noted again")
    win.find_bar.find_next()
    assert win.vdoc.page_annotations(0)[0].note == "alpha noted again"
    assert (win.find_bar._label.text(), notes.is_open) == (f"3 of {PAGES + 1}", False)


def test_a_note_saved_by_the_reader_does_not_open_again(pages):
    """Saving the note reads its page again, and the match in it is still the current one."""
    win, notes = pages, pages.view.annotations.notes
    win.undo_stack.push(AddAnnotationCommand(win.vdoc, 0, Highlight(rects=((72, 90, 100, 104),), note="alpha noted")))
    win.find_bar.find_next()
    notes._popup.setPlainText("alpha noted again")
    notes.commit()
    assert win.find_bar._label.text() == f"2 of {PAGES + 1} · Comment"
    assert not notes.is_open
