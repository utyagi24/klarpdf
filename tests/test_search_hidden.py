"""The app's find and Find and Redact find text the page does not show, and say why (M200, #526).
Offscreen GUI.

The owner's choice (2026-12-04): both find it, and a hit the reader cannot see says why. The core
half is ``test_hidden_text.py``; the bridge's is in ``test_mcp_queries.py``. The words of each label are
the scope table's (M213.3, ``docs/redaction-scope.md``).

A hit with no letter in the part of the page a viewer shows is left out of the find bar. Find and Redact
has it, so that it is removed.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QGraphicsRectItem

from app import PdfApp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.hidden_text import all_text
from klarpdf.model.page_edits import Redaction
from main_window import MainWindow
from store.settings import Settings
from tests.conftest import covered_doc, grounded_doc, record_drawings, write_hidden_text_pdf
from ui.redact_matches_dialog import RedactMatchesDialog


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    for w in list(qapp._windows.values()):
        w.close()
    qapp._windows.clear()
    yield qapp
    for w in list(qapp._windows.values()):
        w.undo_stack.setClean()
        w.close()
    qapp._windows.clear()


@pytest.fixture
def win(app, tmp_path):
    """Page 1 shows part of itself, with text outside it. Page 2 cuts off "Ca" of "Cash"."""
    w = MainWindow(app, write_hidden_text_pdf(str(tmp_path / "hidden.pdf")), app.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


@pytest.fixture
def cash_win(app, tmp_path):
    """Opens a file with "Cash" on ``lines`` of page 1, and partly cut off on page 2."""
    opened = []

    def open_with(*lines: str) -> MainWindow:
        w = MainWindow(app, write_hidden_text_pdf(str(tmp_path / "cash.pdf"), lines), app.settings)
        opened.append(w)
        return w

    yield open_with
    for w in opened:
        w.undo_stack.setClean()
        w.close()


def _find(win, qapp, query: str) -> None:
    win.find_bar.show_bar()
    win.find_bar._edit.setText(query)
    qapp.processEvents()


def test_the_find_bar_leaves_out_text_with_no_letter_in_view(win, qapp):
    """"o" is in "Shown alpha", and in three lines outside the page."""
    _find(win, qapp, "o")
    assert win.find_bar._label.text() == "1 of 1"


def test_the_find_bar_says_from_the_first_hit_that_some_are_hidden(cash_win, qapp):
    """The owner tested the first version on the 10-K: "Cash" found 150 hits, and nothing said two
    were cut off until hit 99. The count says so from hit 1 (2026-12-04)."""
    win = cash_win("Shown Cash")
    _find(win, qapp, "Cash")
    assert win.find_bar._label.text() == "1 of 2 · 1 partly cut off"   # "sh" of the second shows
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "2 of 2 · Partly cut off"


def test_the_find_bar_count_is_plain_when_nothing_is_hidden(win, qapp):
    win.find_bar.show_bar()
    win.find_bar._edit.setText("alpha")
    qapp.processEvents()
    assert win.find_bar._label.text() == "1 of 1"


def test_a_hidden_row_in_the_list_says_why(cash_win, qapp):
    win = cash_win("Shown Cash")
    win.find_bar.show_bar()
    win.find_bar._edit.setText("Cash")
    win.find_bar._list_btn.setChecked(True)
    qapp.processEvents()
    rows = [win.search_results.item(i) for i in range(win.search_results.count())]
    assert [row.text() for row in rows] == [
        "p. 1   Shown Cash", "p. 2   Cash equivalents   [Partly cut off]"]
    assert "the page shows only part of it" in rows[1].toolTip()


def test_no_highlight_lands_off_the_page(win):
    """A match outside the page has no highlight: drawn, it would cover the gap or the next page."""
    assert win.view.search.search("o", to_redact=True) == 4
    page = win.view.page_scene_rect(0)
    items = win.view.search._items
    assert len(items) == 1                                   # the one in "Shown" alone is on the page
    assert all(page.contains(item.rect()) for item in items)


def test_going_to_a_hit_outside_the_page_stays_on_its_page(win, monkeypatch):
    shown = []
    monkeypatch.setattr(win.view, "ensure_box_visible", lambda page, box: shown.append((page, box)))
    win.view.search.search("bravo", to_redact=True)
    win.view.search.goto(0)
    ((page, (x0, y0, x1, y1)),) = shown[-1:]
    assert page == 0
    assert 0 <= x0 <= x1 <= 300 and 0 <= y0 <= y1 <= 400     # the part shown is 300 x 400


def test_a_crop_not_yet_saved_hides_what_it_cuts_off(win):
    """The app's crop (M48) shows less of the page until it is saved."""
    win.vdoc.set_crop([0], (100.0, 0.0, 300.0, 400.0))   # cuts off "Shown" and "al" of "alpha"
    assert win.view.search.search("Shown alpha") == 1
    assert win.view.search.label(0) == "Partly cut off"
    assert win.view.search.search("Shown") == 0


def test_find_and_redact_marks_and_removes_hidden_text(win, monkeypatch, tmp_path):
    counts = []

    def fake_exec(self):
        self.query.setText("o")
        self.search_button.click()   # typing alone does not search (M205.1)
        counts.append(self.count_label.text())
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(RedactMatchesDialog, "exec", fake_exec)
    win._redact_matches()
    assert counts == ["4 matches — untick any you want to keep. Not all of them show on the page: 3 outside the page."]
    (mark,) = [a for a in win.vdoc.page_annotations(0) if isinstance(a, Redaction)]
    assert len(mark.rects) == 4
    out = str(tmp_path / "redacted.pdf")
    PyMuPDFEngine().materialize(win.vdoc, out)
    import pymupdf as fitz

    with fitz.open(out) as saved:
        text = all_text(saved[0])
    assert "o" not in text
    assert "alpha" in text and "Left" in text


def test_a_pending_redaction_outside_the_page_paints_nothing_off_it(win, monkeypatch):
    monkeypatch.setattr(RedactMatchesDialog, "exec",
                        lambda self: (self.query.setText("bravo"), self.search_button.click(),
                                     QDialog.DialogCode.Accepted)[2])
    win._redact_matches()
    win.view._build_scene()
    page = win.view.page_scene_rect(0)
    black = [item for item in win.view.scene().items()
             if isinstance(item, QGraphicsRectItem) and item.brush().color() == Qt.GlobalColor.black]
    assert all(page.contains(item.sceneBoundingRect().adjusted(1, 1, -1, -1)) for item in black)


# ---- text drawn so that nothing shows (M201) -------------------------------------------------


@pytest.fixture
def covered_win(app, tmp_path):
    """The shapes of the owner's `f11_covered.pdf` and `f14_half_ink.pdf`: see `covered_doc`."""
    path = str(tmp_path / "covered.pdf")
    covered_doc().save(path)
    w = MainWindow(app, path, app.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


def test_the_find_bar_counts_covered_and_hidden_hits_apart(covered_win, qapp):
    """#533: the app's find bar gave no label for text under a box. "white" is in "Whitecovered", in the half of
    "Halfwhite" under a box, and in "Whiteword", white on white."""
    _find(covered_win, qapp, "white")
    assert covered_win.find_bar._label.text() == "1 of 3 · Covered text"
    assert covered_win.view.search.unseen_summary() == "1 hidden, 2 covered"


def test_a_match_partly_drawn_in_white_is_hidden_text(covered_win, qapp):
    """#536: "Visibleword Whiteword" shows in part, and the row says so."""
    covered_win.find_bar.show_bar()
    covered_win.find_bar._word_box.setChecked(True)
    covered_win.find_bar._edit.setText("Visibleword Whiteword")
    covered_win.find_bar._list_btn.setChecked(True)
    qapp.processEvents()
    assert covered_win.find_bar._label.text() == "1 of 1 · Hidden text"
    (row,) = [covered_win.search_results.item(i) for i in range(covered_win.search_results.count())]
    assert "at least part of it does not show" in row.toolTip()


# ---- a page with a ground under its text is drawn once (M205.2, #558) ---------------------------


def test_search_draws_a_page_with_a_ground_under_its_text_once(app, tmp_path, monkeypatch):
    """#558: Find and Redact took 7.6 s to find "c" in a 128-page annual report, against 2.1 s in
    v0.21.0. M201 drew every match on a page with a white box under its text at 288 dpi. Now the
    page is drawn once at its own size, and only the white "c" at 288 dpi. The search is the one
    the find bar and Find and Redact both run."""
    path = str(tmp_path / "grounded.pdf")
    grounded_doc().save(path)
    w = MainWindow(app, path, app.settings)
    try:
        zooms = record_drawings(monkeypatch)
        assert w.view.search.search("c") == 16
        assert zooms == [1.0, 4.0]
        assert w.view.search.unseen_summary() == "1 hidden"
    finally:
        w.undo_stack.setClean()
        w.close()


def test_search_draws_a_page_too_large_to_draw_whole_at_288_dpi_alone(app, tmp_path, monkeypatch):
    """TC-055 P1: a page 200 inches square took 1.3 GB for two matches in the app. A page larger
    than 2048 by 2048 points is drawn at 288 dpi alone, as before M205.2."""
    path = str(tmp_path / "large.pdf")
    grounded_doc(3000, 3000).save(path)
    w = MainWindow(app, path, app.settings)
    try:
        zooms = record_drawings(monkeypatch)
        assert w.view.search.search("c") == 16
        assert zooms == [4.0] * 16
        assert w.view.search.unseen_summary() == "1 hidden"
    finally:
        w.undo_stack.setClean()
        w.close()
