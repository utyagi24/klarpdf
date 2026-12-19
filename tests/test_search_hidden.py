"""The app's find and Find and Redact find text the page does not show, and say why (M200, #526).
Offscreen GUI.

The owner's choice (2026-12-04): both find it, and a hit the reader cannot see says why. The core
half is ``test_hidden_text.py``; the bridge's is in ``test_mcp_queries.py``.

Since M203 (#532), the find bar finds a hit the page does not show at all only when its Hidden text
box is ticked. Find and Redact always finds it.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QGraphicsRectItem

from app import PdfApp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.hidden_text import CLIPPED, OUTSIDE, Hidden, all_text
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


def _search(win, qapp, query: str, *, hidden: bool = True) -> None:
    """Type ``query`` in the find bar, then tick Hidden text, as a reader would: the box is greyed
    out until a search finds a hidden hit."""
    win.find_bar.show_bar()
    win.find_bar._edit.setText(query)
    qapp.processEvents()
    if hidden:
        win.find_bar._hidden_box.click()
        qapp.processEvents()


def _found(win) -> dict[str, object]:
    search = win.view.search
    return {snippet: search.hidden(i) for i, (_page, _boxes, snippet) in enumerate(search.hits())}


def test_find_finds_text_the_page_does_not_show_and_says_why(win):
    found = {}
    for word in ("alpha", "bravo", "Cash"):
        win.view.search.search(word)
        found |= _found(win)
    assert found == {"Shown alpha": None, "Left bravo": Hidden(OUTSIDE, partly=False),
                     "Cash equivalents": Hidden(CLIPPED, partly=True)}   # "sh" shows


def test_the_find_bar_count_says_why(win, qapp):
    _search(win, qapp, "o")   # in "Shown alpha", and in the three lines outside the page
    assert win.find_bar._label.text() == "1 of 4 · 3 not shown"
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "2 of 4 · not shown: outside the page"


def test_the_find_bar_says_from_the_first_hit_that_some_are_hidden(cash_win, qapp):
    """The owner tested the first version on the 10-K: "Cash" found 150 hits, and nothing said two
    were cut off until hit 99. The count says so from hit 1 (2026-12-04)."""
    win = cash_win("Shown Cash")
    win.find_bar.show_bar()
    win.find_bar._edit.setText("Cash")
    qapp.processEvents()
    assert win.find_bar._label.text() == "1 of 2 · 1 partly shown"   # "sh" of the second shows
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "2 of 2 · partly shown: cut off"


def test_the_find_bar_counts_hidden_and_partly_shown_hits_apart(cash_win, qapp):
    """TC-048 N1: a hit partly shown is not called "not shown"."""
    win = cash_win("Shown Cash", "Left Cash")
    _search(win, qapp, "Cash")
    assert win.find_bar._label.text() == "1 of 3 · 1 not shown, 1 partly shown"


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
        "p. 1   Shown Cash", "p. 2   Cash equivalents   [partly shown: cut off]"]
    assert "the page cuts part of it off" in rows[1].toolTip()


# ---- Hidden text, ticked only when asked (M203, #532) ----------------------------------------


def test_the_find_bar_leaves_out_hidden_hits_and_says_how_many(win, qapp):
    """The owner's choice (2026-12-09): unticked, the count says how many it left out."""
    _search(win, qapp, "o", hidden=False)
    win.find_bar._list_btn.setChecked(True)
    assert not win.find_bar._hidden_box.isChecked()
    assert win.find_bar._hidden_box.isEnabled()
    assert win.find_bar._label.text() == "1 of 1 · 3 hidden left out"
    assert [win.search_results.item(i).text() for i in range(win.search_results.count())] == [
        "p. 1   Shown alpha"]
    win.find_bar._hidden_box.click()
    assert win.find_bar._label.text() == "1 of 4 · 3 not shown"
    assert win.search_results.count() == 4


def test_a_hit_that_partly_shows_is_found_with_hidden_text_unticked(cash_win, qapp):
    """The owner's choice (2026-12-09): the reader can see part of it. With no hit wholly hidden,
    ticking the box would change nothing, so it is greyed out."""
    win = cash_win("Shown Cash")
    _search(win, qapp, "Cash", hidden=False)
    assert win.find_bar._label.text() == "1 of 2 · 1 partly shown"
    assert not win.find_bar._hidden_box.isEnabled()
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "2 of 2 · partly shown: cut off"


def test_a_search_whose_hits_are_all_hidden_says_so(win, qapp):
    _search(win, qapp, "bravo", hidden=False)
    assert win.find_bar._label.text() == "No results · 1 hidden left out"
    assert not win.find_bar._next_btn.isEnabled()
    assert win.find_bar._hidden_box.isEnabled()
    win.find_bar._hidden_box.click()
    assert win.find_bar._label.text() == "1 of 1 · not shown: outside the page"
    assert win.find_bar._next_btn.isEnabled()


def test_hidden_text_is_greyed_out_and_unticked_when_nothing_is_hidden(win, qapp):
    """The owner's choice (2026-12-09): greyed out, the box is unticked too."""
    _search(win, qapp, "o")
    assert win.find_bar._hidden_box.isChecked()
    win.find_bar._edit.setText("alpha")
    assert not win.find_bar._hidden_box.isEnabled()
    assert not win.find_bar._hidden_box.isChecked()
    win.find_bar._edit.setText("o")
    assert win.find_bar._hidden_box.isEnabled()
    assert not win.find_bar._hidden_box.isChecked()
    assert win.find_bar._label.text() == "1 of 1 · 3 hidden left out"


def test_hidden_text_stays_ticked_when_the_bar_closes_and_opens(win, qapp):
    """The owner's choice (2026-12-09): it keeps its setting while the window is open, like Match
    case and Whole words."""
    _search(win, qapp, "o")
    win.find_bar.hide_bar()
    win.find_bar.show_bar()
    assert win.find_bar._hidden_box.isChecked()
    assert win.find_bar._label.text() == "1 of 4 · 3 not shown"


def test_find_and_redact_lists_hidden_hits_whatever_the_find_bar_says(win, qapp, monkeypatch):
    """The owner's choice (2026-12-09): Find and Redact has no such box, so a redaction removes the
    hidden copies too."""
    _search(win, qapp, "o", hidden=False)
    counts = []

    def fake_exec(self):
        self.query.setText("o")
        self.search_button.click()   # typing alone does not search (M205.1)
        counts.append(self.results.count())
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(RedactMatchesDialog, "exec", fake_exec)
    win._redact_matches()
    assert counts == [4]


def test_no_highlight_lands_off_the_page(win):
    """A match outside the page has no highlight: drawn, it would cover the gap or the next page."""
    assert win.view.search.search("o") == 4
    page = win.view.page_scene_rect(0)
    items = win.view.search._items
    assert len(items) == 1                                   # the one in "Shown" alone is on the page
    assert all(page.contains(item.rect()) for item in items)


def test_going_to_a_hit_outside_the_page_stays_on_its_page(win, monkeypatch):
    shown = []
    monkeypatch.setattr(win.view, "ensure_box_visible", lambda page, box: shown.append((page, box)))
    win.view.search.search("bravo")
    win.view.search.goto(0)
    ((page, (x0, y0, x1, y1)),) = shown[-1:]
    assert page == 0
    assert 0 <= x0 <= x1 <= 300 and 0 <= y0 <= y1 <= 400     # the part shown is 300 x 400


def test_a_crop_not_yet_saved_hides_what_it_cuts_off(win):
    """The app's crop (M48) shows less of the page until it is saved."""
    win.vdoc.set_crop([0], (100.0, 0.0, 300.0, 400.0))   # cuts off "Shown" and "al" of "alpha"
    win.view.search.search("Shown alpha")
    assert _found(win) == {"Shown alpha": Hidden(OUTSIDE, partly=True)}
    win.view.search.search("Shown")
    assert _found(win) == {"Shown alpha": Hidden(OUTSIDE, partly=False)}


def test_find_and_redact_marks_and_removes_hidden_text(win, monkeypatch, tmp_path):
    counts = []

    def fake_exec(self):
        self.query.setText("o")
        self.search_button.click()   # typing alone does not search (M205.1)
        counts.append(self.count_label.text())
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(RedactMatchesDialog, "exec", fake_exec)
    win._redact_matches()
    assert counts == ["4 matches — untick any you want to keep. Not all of them show on the page: 3 not shown."]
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


def test_the_find_bar_says_text_under_a_box_is_not_shown(covered_win, qapp):
    """#533: the app's find bar gave no "not shown" label for text under a box."""
    _search(covered_win, qapp, "Whitecovered")
    assert covered_win.find_bar._label.text() == "1 of 1 · not shown: white on white or covered"


def test_the_find_bar_says_a_match_partly_drawn_in_white_is_partly_shown(covered_win, qapp):
    """#536: the bar said `not shown: white on white or covered` for "Visibleword Whiteword"."""
    covered_win.find_bar.show_bar()
    covered_win.find_bar._word_box.setChecked(True)
    covered_win.find_bar._edit.setText("Visibleword Whiteword")
    covered_win.find_bar._list_btn.setChecked(True)
    qapp.processEvents()
    assert covered_win.find_bar._label.text() == "1 of 1 · partly shown: white on white or covered"
    (row,) = [covered_win.search_results.item(i) for i in range(covered_win.search_results.count())]
    assert "nothing shows where part of it is drawn" in row.toolTip()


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
        assert w.view.search.hidden_summary() == "1 not shown"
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
        assert w.view.search.hidden_summary() == "1 not shown"
    finally:
        w.undo_stack.setClean()
        w.close()
