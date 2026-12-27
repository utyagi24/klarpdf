"""What a mark for redaction touches cannot be moved or changed (M216.8, ``viewer/redaction_lock.py``).

REDACT-45 moves, resizes and types in single items in the window. These check what it does not reach.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from app import PdfApp
from klarpdf.model.page_edits import Redaction, Shape, TextBox
from store.settings import Settings

#: Under the reader's mark, on page 1. Another program's mark is at the same height, further right.
MARK, THEIRS = (60, 190, 330, 250), (400, 190, 560, 250)
BOX, FREE = TextBox((72, 200, 320, 240), "SECRET"), Shape("rect", (72, 300, 200, 340))
TOGETHER = "One of these has a redaction mark on it. Remove the mark to move or change them."


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def win(qapp, tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Page 1")
    page.add_text_annot((300, 200), "a note")                       # under the reader's mark
    page.add_freetext_annot((80, 205, 200, 225), "their text")
    page.add_highlight_annot((80, 230, 200, 245))
    page.add_redact_annot(THEIRS)
    page.add_rect_annot((420, 200, 500, 240))                       # under their mark
    doc.save(tmp_path / "source.pdf")
    qapp.settings = Settings(tmp_path / "settings.json")
    window = qapp.open_document(str(tmp_path / "source.pdf"))
    for mark in (BOX, FREE, Redaction((MARK,))):
        window._add_annotation(0, mark)
    yield window
    window.undo_stack.setClean()
    window.close()


def message(win):
    said = win.view.lock.message
    text = "" if said.isHidden() else said.text()
    said.hide()
    return text


def test_items_chosen_together_stay_together(win):
    """One of them is under the mark. Alone, the other can be changed. Both can be deleted."""
    marks, under = win._overlay, Shape("rect", (80, 210, 120, 230))
    win._add_annotation(0, under)
    before = win.vdoc.page_annotations(0)
    marks.select_objects(0, [FREE, under])
    assert marks.nudge_selection(1, 0) and message(win) == TOGETHER
    assert not marks.restyle_selected_objects(width=5.0) and message(win) == TOGETHER
    assert win.vdoc.page_annotations(0) == before
    assert win.view.lock.why_fixed(0, (FREE,)) is None
    assert marks.remove_selected_objects()
    assert win.vdoc.page_annotations(0) == (BOX, Redaction((MARK,)))


def test_what_another_program_made(win):
    """Its text box is not made the reader's own, which can have the words elsewhere. Its mark holds what is under it
    too, and can itself be moved. A highlight is on the page's words, and stays there."""
    theirs = {mark.kind_name: mark for mark in win._overlay.foreign_annotations(0)}
    assert not win._adopt_foreign_annotation(0, theirs["FreeText"])
    assert message(win).startswith("This text box has a redaction mark on it.")
    why = {kind: win.view.lock.why_fixed(0, (mark,)) for kind, mark in theirs.items()}
    assert {kind: said and said.split(" has ")[0] for kind, said in why.items()} == {
        "Text": "This sticky note", "FreeText": "This text box", "Square": "This box", "Highlight": None,
        "Redact": None}


def test_the_message_is_beside_the_item(win):
    """Below it, or above it where there is no room. It stays there when the page scrolls. It goes after a while, and
    when something changes, such as when the mark is removed."""
    view, said = win.view, win.view.lock.message
    view.set_zoom(2.0)
    for box, below in ((72, 200, 320, 240), True), ((72, 800, 320, 840), False):
        said.show_beside(TOGETHER, 0, box)
        view.verticalScrollBar().setValue(300 if below else view.verticalScrollBar().maximum())
        item, shown = view.mapFromScene(view.scene_rect_for_box(0, box)).boundingRect(), said.geometry()
        assert 0 < (shown.top() - item.bottom() if below else item.top() - shown.bottom()) < 10
        assert not said.isHidden() and view.viewport().rect().contains(shown)
    said._timer.timeout.emit()
    assert said.isHidden()
    said.show_beside(TOGETHER, 0, BOX.rect)
    win.undo_stack.undo()
    assert said.isHidden()
