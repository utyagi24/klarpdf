"""The find bar's search starts where the reader is, and reads outward (M206).

It reads the page at the top of the view, then the pages after and before it in turn. The first
match at or below the top of the view is current, and matches found on earlier pages go in above it.
Find and Redact still reads from page 1. The owner's choices, 2026-12-10.

The tests read the pages one by one with ``_step``, as ``tests/test_search_steps.py`` does.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtWidgets import QGraphicsPolygonItem, QGraphicsRectItem

from app import PdfApp
from klarpdf.model.hidden_text import NO_INK
from main_window import MainWindow
from store.settings import Settings
from ui.redact_matches_dialog import RedactMatchesDialog
from viewer import search as search_mod

PAGES = 6
LINES = 12   # more than the list shows at once
STEP = 60    # points between two lines


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture(autouse=True)
def _in_steps(monkeypatch):
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", True)


@pytest.fixture
def win(qapp, tmp_path):
    """Six pages, each with "alpha" on 12 lines. "beta" is on pages 1 and 2 alone."""
    path = str(tmp_path / "pages.pdf")
    doc = fitz.open()
    for index in range(PAGES):
        page = doc.new_page()
        for line in range(LINES):
            page.insert_text((72, 60 + STEP * line), f"alpha {index + 1}.{line + 1}", fontsize=12)
        if index < 2:
            page.insert_text((300, 60), "beta", fontsize=12)
    doc.save(path)
    doc.close()
    qapp.settings = Settings(tmp_path / "vs.json")
    w = MainWindow(qapp, path, qapp.settings)
    w.resize(900, 700)
    w.show()
    qapp.processEvents()
    yield w
    w.view.search.clear()
    w.undo_stack.setClean()
    w.close()


def _find(win, text: str) -> search_mod.SearchController:
    """Type ``text`` in the find bar, and stop the timer, so the test reads each page."""
    win.find_bar.show_bar()
    win.find_bar._edit.setText(text)
    win.view.search._steps.stop()
    return win.view.search


def _current(search) -> str | None:
    """The current match's line, such as ``alpha 4.1``."""
    index, _total = search.position()
    return search.hits()[index][2] if index >= 0 else None


def _to_the_end(search) -> None:
    while search.running():
        search._step()


def _scroll_to(win, page_index: int, line: int) -> None:
    """Put the top of the view just above ``line`` (from 1) of the page."""
    top = win.view.scene_rect_for_box(page_index, (0, 60 + STEP * (line - 1) - 20, 1, 800)).top()
    win.view.verticalScrollBar().setValue(int(top))


def test_the_pages_are_read_outward_from_the_one_in_view(win):
    win.view.goto_page(2)
    search = _find(win, "alpha")
    _to_the_end(search)
    assert search.found_on() == [2, 3, 1, 4, 0, 5]
    assert [page for page, _boxes, _snippet in search.hits()] == sorted(list(range(PAGES)) * LINES)


def test_the_first_match_below_the_top_of_the_view_is_current(win):
    """The matches above it on the same page are passed, and the page does not move: the match is on
    screen."""
    win.find_bar.show_bar()                  # it takes some of the page's height
    _scroll_to(win, 3, line=5)
    at = win.view.verticalScrollBar().value()
    search = _find(win, "alpha")
    search._step()
    assert _current(search) == "alpha 4.5"
    assert win.find_bar._label.text() == f"5 of {LINES}"
    assert win.view.verticalScrollBar().value() == at


def test_with_no_match_after_the_closest_before_is_current(win):
    """It is known only once every page after has been read. Until then the bar gives the count
    alone."""
    win.view.goto_page(2)
    search = _find(win, "beta")
    for _ in range(5):                       # pages 3, 4, 2, 5 and 1
        search._step()
        assert search.position()[0] == -1
    assert win.find_bar._label.text() == "2 matches"
    search._step()                           # page 6, the last after
    assert [search.hits()[search.position()[0]][0], win.find_bar._label.text()] == [1, "2 of 2"]
    assert win.view.current_page == 1


def test_ticking_an_option_keeps_the_match_the_reader_is_on(win):
    """The owner's choice (2026-12-19). It went back to the first match from the top of the view.
    Nothing is current until the page of the match has been read: here the second, as the reader has
    scrolled back a page since."""
    win.view.goto_page(3)
    search = _find(win, "alpha")
    _to_the_end(search)
    for _ in range(3):
        win.find_bar.find_next()
    assert _current(search) == "alpha 4.4"
    win.view.goto_page(2)
    at = win.view.verticalScrollBar().value()
    win.find_bar._word_box.click()           # every "alpha" is a whole word
    search._steps.stop()
    search._step()
    assert _current(search) is None
    _to_the_end(search)
    assert (_current(search), search.position()) == ("alpha 4.4", (39, PAGES * LINES))
    assert win.view.verticalScrollBar().value() == at


def test_ticking_an_option_that_drops_the_match_goes_to_the_first_from_here(win):
    """Match case drops "Beta", on page 4. The reader has scrolled back to page 2 since, so the first
    match from there is the "beta" on page 2, read before page 4, and not the one on page 5."""
    for page, word in ((3, "Beta"), (4, "beta")):
        win.vdoc.sources[win.vdoc.ordered[page].source_id][page].insert_text((300, 60), word, fontsize=12)
    win.view.goto_page(3)
    search = _find(win, "beta")
    _to_the_end(search)
    assert search.hits()[search.position()[0]][0] == 3
    win.view.goto_page(1)
    win.find_bar._case_box.click()
    search._steps.stop()
    _to_the_end(search)
    assert [page for page, _boxes, _snippet in search.hits()] == [0, 1, 4]
    assert search.position() == (1, 3)


def test_the_current_match_stays_and_its_number_grows(win):
    """Next and Previous move from the current match, whatever has gone in above it."""
    win.view.goto_page(3)
    search = _find(win, "alpha")
    seen = []
    while search.running():
        search._step()
        seen.append((_current(search), search.position()[0] + 1))
    first = "alpha 4.1"
    assert seen == [(first, 1), (first, 1), (first, 13), (first, 13), (first, 25), (first, 37)]
    win.find_bar.find_prev()
    assert _current(search) == "alpha 3.12"
    win.find_bar.find_next()
    win.find_bar.find_next()
    assert _current(search) == "alpha 4.2"
    (item,) = [item for item in search._items if item.brush().color() == search_mod._CURRENT]
    assert item.rect().top() == pytest.approx(win.view.scene_rect_for_box(3, search.hits()[37][1][0]).top())


def test_each_match_keeps_its_own_highlight_and_reason(qapp, tmp_path):
    """Page 1's "alpha" is level and black. Page 2's is tilted and white. Page 2 is read first."""
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "alpha", fontsize=12)
    tilt = (fitz.Point(72, 300), fitz.Matrix(30))
    doc.new_page().insert_text((72, 300), "alpha", fontsize=12, color=(1, 1, 1), morph=tilt)
    path = str(tmp_path / "tilted.pdf")
    doc.save(path)
    doc.close()
    w = MainWindow(qapp, path, qapp.settings)
    w.show()
    qapp.processEvents()
    w.view.goto_page(1)
    search = w.view.search
    search.search("alpha", from_view=True)
    _to_the_end(search)
    assert search.found_on() == [1, 0]
    assert [hidden and hidden.reason for hidden in (search.hidden(0), search.hidden(1))] == [None, NO_INK]
    search.repaint()
    assert [type(item) for item in search._items] == [QGraphicsRectItem, QGraphicsPolygonItem]
    w.close()


def test_rows_go_in_above_and_the_current_row_stays_where_it_is(qapp, win):
    win.view.goto_page(5)
    panel = win.search_results
    win.find_bar._list_btn.setChecked(True)
    search = _find(win, "alpha")
    search._step()
    win.find_bar.find_next()
    panel.setMaximumHeight(6 * panel.sizeHintForRow(0))   # fewer rows than a page has matches
    qapp.processEvents()
    place = panel.visualItemRect(panel.currentItem()).top()
    assert place > 0                   # the second row: one more shows above it
    while search.running():
        search._step()
        qapp.processEvents()
        assert panel.visualItemRect(panel.currentItem()).top() == place
    assert [panel.item(row).text().split()[2:] for row in (0, 61)] == [["alpha", "1.1"], ["alpha", "6.2"]]
    panel.itemClicked.emit(panel.item(0))    # a row still goes to its own match
    assert _current(search) == "alpha 1.1"


def test_a_list_opened_after_the_search_has_its_rows_in_order(win):
    win.view.goto_page(2)
    search = _find(win, "alpha")
    _to_the_end(search)
    win.find_bar._list_btn.setChecked(True)
    rows = [win.search_results.item(row).text() for row in range(win.search_results.count())]
    assert rows == [f"p. {page + 1}   {snippet}" for page, _boxes, snippet in search.hits()]


def test_a_facing_row_starts_from_the_top_of_the_view_on_both_pages(win):
    """Pages 3 and 4 lie side by side. With the first lines of both scrolled out of view, the
    matches there are behind the reader, on the right-hand page too."""
    win.view.set_page_layout("facing")
    win.find_bar.show_bar()
    _scroll_to(win, 2, line=5)
    search = _find(win, "alpha 4")
    _to_the_end(search)
    assert _current(search) == "alpha 4.5"


def test_on_a_last_page_that_cannot_reach_the_top_it_starts_there(win):
    """Zoomed out, the view cannot go down to the last page's top. The page counter still says the
    page the reader went to (M151), and the search starts from that page too."""
    win.view.set_zoom(0.25)
    win.find_bar.show_bar()
    win.view.goto_page(PAGES - 1)
    assert win.view.current_page == PAGES - 1
    search = _find(win, "alpha")
    search._step()
    assert _current(search) == "alpha 6.1"


def test_pages_removed_under_a_running_search_are_not_read(win):
    search = _find(win, "alpha")
    search._step()
    win.vdoc.delete_pages([4, 5])
    _to_the_end(search)
    assert search.found_on() == [0, 1, 2, 3]


def test_find_and_redact_still_reads_from_page_one(win):
    win.view.goto_page(3)
    dialog = RedactMatchesDialog(win, win.view)
    try:
        dialog.query.setText("alpha")
        dialog.search_button.click()
        search = win.view.search
        search._steps.stop()
        _to_the_end(search)
        assert search.found_on() == list(range(PAGES))
        assert search.position() == (0, PAGES * LINES)
    finally:
        dialog.deleteLater()
