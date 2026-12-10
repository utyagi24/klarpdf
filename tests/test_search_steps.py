"""A search reads one page at a time, and the window stays usable while it runs (M205.3, #558).

Find and Redact searched every page before the window could do anything else: 7.6 s for one
letter on a 128-page annual report. Now a search reads one page each time the window's event loop
runs. Its hits arrive page by page, the count grows, Next and Previous work on the hits found so
far, and Find and Redact's Mark for Redaction waits until every page is read. The owner chose the
count and Next and Previous on 2026-12-09.

The rest of the suite runs each search to the end at once (``tests/conftest.py``). These tests
turn the steps back on, and most of them read the pages one by one with ``_step``, so each step's
effect can be checked.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt, QTimer

from app import PdfApp
from main_window import MainWindow
from store.settings import Settings
from ui.redact_matches_dialog import RedactMatchesDialog
from viewer import search as search_mod

PAGES = 6


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture(autouse=True)
def _in_steps(monkeypatch):
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", True)


@pytest.fixture
def pages_pdf(tmp_path) -> str:
    """Six pages, each with "alpha" twice. "beta" is on page 4 alone."""
    path = str(tmp_path / "pages.pdf")
    doc = fitz.open()
    for index in range(PAGES):
        page = doc.new_page()
        page.insert_text((72, 100), f"alpha one on page {index + 1}", fontsize=12)
        page.insert_text((72, 140), "alpha two", fontsize=12)
        if index == 3:
            page.insert_text((72, 180), "beta", fontsize=12)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def win(qapp, pages_pdf, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    w = MainWindow(qapp, pages_pdf, qapp.settings)
    w.show()
    qapp.processEvents()
    yield w
    w.view.search.clear()
    w.undo_stack.setClean()
    w.close()


def _paused(win, query: str, **kwargs) -> search_mod.SearchController:
    """Start a search and stop its timer, so the test reads each page with ``_step``."""
    search = win.view.search
    search.search(query, **kwargs)
    search._steps.stop()
    return search


def _to_the_end(qapp, search) -> None:
    for _ in range(10 * PAGES):
        if not search.running():
            return
        qapp.processEvents()
    raise AssertionError("the search did not end")


# ---- the pages are read one at a time ------------------------------------------------------


def test_a_search_returns_before_it_reads_a_page(win):
    search = win.view.search
    assert search.search("alpha") == 0
    assert search.running()
    assert search.position() == (-1, 0)


def test_the_window_handles_events_while_the_search_runs(qapp, win):
    """The point of M205.3: an event that arrives during a search is handled before it ends."""
    search = win.view.search
    seen: list[tuple[bool, int]] = []
    search.search("alpha")
    QTimer.singleShot(0, lambda: seen.append((search.running(), len(search.hits()))))
    _to_the_end(qapp, search)
    assert seen and seen[0][0] is True
    assert seen[0][1] < 2 * PAGES
    assert len(search.hits()) == 2 * PAGES


def test_each_step_reads_one_page(win):
    search = _paused(win, "alpha")
    for index in range(PAGES):
        search._step()
        assert len(search.hits()) == 2 * (index + 1)
    assert not search.running()


def test_the_hits_are_those_of_a_search_read_at_once(qapp, win, monkeypatch):
    search = win.view.search
    search.search("alpha")
    _to_the_end(qapp, search)
    stepped = search.hits()
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", False)
    assert search.search("alpha") == 2 * PAGES
    assert search.hits() == stepped


def test_a_new_search_stops_the_one_before(qapp, win):
    calls: list[str] = []
    search = win.view.search
    search.search("alpha", on_change=lambda: calls.append("alpha"))
    search._step()
    search.search("beta", on_change=lambda: calls.append("beta"))
    _to_the_end(qapp, search)
    assert calls[-1] == "beta"
    assert calls.count("alpha") == 1                      # only the page read before "beta"
    assert [page for page, _boxes, _snippet in search.hits()] == [3]


def test_clearing_stops_the_search(qapp, win):
    calls: list[int] = []
    search = win.view.search
    search.search("alpha", on_change=lambda: calls.append(1))
    search.clear()
    for _ in range(5):
        qapp.processEvents()
    assert not search.running()
    assert search.hits() == [] and calls == []


def _count_repaints(search, monkeypatch) -> list[int]:
    full: list[int] = []
    real = search.repaint
    monkeypatch.setattr(search, "repaint", lambda: (full.append(1), real())[1])
    return full


def test_only_the_new_hits_are_painted_while_it_runs(win, monkeypatch):
    """Painting every hit again after each page made the work grow with every page read, and
    painting them all at the end paused the window for 0.6 s on the Cisco report."""
    search = _paused(win, "alpha")
    full = _count_repaints(search, monkeypatch)
    for index in range(PAGES):
        search._step()
        assert len(search._items) == 2 * (index + 1)
    assert not search.running()
    assert full == []


def test_next_changes_two_colours_and_paints_nothing_again(win, monkeypatch):
    """With 15,474 hits, painting them all again took half a second for each Next."""
    search = _paused(win, "alpha")
    while search.running():
        search._step()
    full = _count_repaints(search, monkeypatch)
    search.next()
    assert full == []
    colours = [item.brush().color() for item in search._items]
    assert colours[1] == search_mod._CURRENT
    assert all(colour == search_mod._HIT for i, colour in enumerate(colours) if i != 1)


# ---- the first hit, Next and Previous ------------------------------------------------------


def test_the_first_hit_found_is_current(win):
    search = _paused(win, "alpha")
    search._step()
    assert search.position() == (0, 2)


def test_next_and_previous_do_nothing_before_the_first_hit_is_found(win):
    """The owner's choice (2026-12-10): with no hit found yet, there is nothing to act on."""
    search = _paused(win, "alpha")
    search.next()
    search.prev()
    assert search.position() == (-1, 0)
    search._step()                      # the first hit found is current, as with no press
    assert search.position() == (0, 2)


def test_previous_acts_on_the_hits_found_at_the_moment_of_the_press(win):
    """The owner's rule (2026-12-10, after TC-056 P3): with 100 of 1,000 matches found, Previous
    from the first goes to match 100, and the next Previous to match 99, though 800 are found by
    then. A first version waited for the last match, and jumped there when the search ended."""
    search = _paused(win, "alpha")
    search._step()
    search._step()                      # 4 hits found, the first current
    search.prev()
    assert search.position() == (3, 4)
    search._step()
    search._step()                      # 8 hits found
    search.prev()
    assert search.position() == (2, 8)
    while search.running():
        search._step()
    assert search.position() == (2, 2 * PAGES)


def test_each_press_moves_once(win):
    """TC-056 P3: three presses that had to wait moved once."""
    search = _paused(win, "alpha")
    search._step()
    search._step()
    for _ in range(3):
        search.next()
    assert search.position() == (3, 4)


def test_next_wraps_to_the_first_after_the_last_hit_found_so_far(win):
    search = _paused(win, "alpha")
    search._step()
    search._step()
    search.goto(3)
    search.next()
    assert search.position() == (0, 4)


def test_with_none_current_next_and_previous_start_from_the_page_in_view(win):
    """Among the hits found so far: Previous goes to the last before the page in view, and Next to
    the first on or after it, or to the first hit when none is found there yet."""
    win.view.goto_page(3)
    search = _paused(win, "alpha", keep_current=True)   # nothing was current: none is
    search._step()
    search._step()                                      # pages 1 and 2 read
    search.prev()
    assert search.position() == (3, 4)                  # the last hit before page 4
    search.clear()                                      # nothing current again
    win.view.goto_page(3)                               # Previous showed its hit on page 2
    search = _paused(win, "alpha", keep_current=True)
    search._step()
    search._step()
    search.next()
    assert search.position() == (0, 4)                  # none on or after page 4 yet


def test_going_to_a_hit_keeps_it_current_when_the_search_ends(qapp, win):
    """A search run again after an edit finds the old current hit again when it ends (#553). A hit
    the reader went to before then wins."""
    search = win.view.search
    search.search("alpha")
    _to_the_end(qapp, search)
    assert search.position()[0] == 0
    search = _paused(win, "alpha", keep_current=True)
    search._step()
    search._step()
    search.goto(3)
    for _ in range(PAGES - 2):
        search._step()
    assert search.position() == (3, 2 * PAGES)


def test_a_search_run_again_finds_the_old_hit_again_when_it_ends(qapp, win):
    search = win.view.search
    search.search("alpha")
    _to_the_end(qapp, search)
    search.goto(5)
    search = _paused(win, "alpha", keep_current=True)
    for _ in range(PAGES - 1):
        search._step()
        assert search.position()[0] == -1
    search._step()
    assert search.position() == (5, 2 * PAGES)


# ---- the find bar -------------------------------------------------------------------------


def test_the_find_bar_count_grows_as_hits_are_found(win):
    """The owner's choice (2026-12-09): the total grows as matches are found."""
    win.find_bar.show_bar()
    win.find_bar._edit.setText("alpha")
    search = win.view.search
    search._steps.stop()
    assert win.find_bar._label.text() == "Searching…"
    search._step()
    assert win.find_bar._label.text() == "1 of 2"
    search._step()
    assert win.find_bar._label.text() == "1 of 4"
    while search.running():
        search._step()
    assert win.find_bar._label.text() == "1 of 12"


def test_the_find_bar_says_no_results_only_when_the_search_has_ended(win):
    win.find_bar.show_bar()
    win.find_bar._edit.setText("gamma")
    search = win.view.search
    search._steps.stop()
    search._step()
    assert win.find_bar._label.text() == "Searching…"
    while search.running():
        search._step()
    assert win.find_bar._label.text() == "No results"


def test_the_list_grows_as_hits_are_found(win):
    win.find_bar.show_bar()
    win.find_bar._list_btn.setChecked(True)
    win.find_bar._edit.setText("alpha")
    search = win.view.search
    search._steps.stop()
    search._step()
    search._step()
    assert win.search_results.count() == 4


def test_hidden_text_stays_ticked_while_the_search_runs(win):
    """M203: the box is unticked when the search found no hidden hit. That is known only once
    the search has ended."""
    win.find_bar.show_bar()
    win.find_bar._edit.setText("alpha")
    win.find_bar._hidden_box.setChecked(True)           # searches again, with hidden text
    search = win.view.search
    search._steps.stop()
    search._step()
    assert win.find_bar._hidden_box.isChecked()
    while search.running():
        search._step()
    assert not win.find_bar._hidden_box.isChecked()      # none of the hits is hidden


# ---- Find and Redact ----------------------------------------------------------------------


def test_find_and_redact_marks_only_when_every_page_is_read(win):
    """A redaction must cover every match the reader asked for, so Mark for Redaction waits for
    the last page. The rows arrive as found, and an unticked row stays unticked."""
    dialog = RedactMatchesDialog(win, win.view)
    try:
        dialog.query.setText("alpha")
        dialog.search_button.click()
        search = win.view.search
        search._steps.stop()
        assert dialog.count_label.text() == "Searching…"
        search._step()
        assert dialog.results.count() == 2
        assert not dialog.redact_button.isEnabled()
        dialog.results.item(0).setCheckState(Qt.CheckState.Unchecked)
        search._step()
        assert dialog.results.count() == 4
        assert dialog.results.item(0).checkState() == Qt.CheckState.Unchecked
        assert not dialog.redact_button.isEnabled()
        while search.running():
            search._step()
        assert dialog.redact_button.isEnabled()
        assert dialog.count_label.text() == "12 matches — untick any you want to keep."
        assert len(dialog.checked_hits()) == 2 * PAGES - 1
    finally:
        dialog.deleteLater()


def test_find_and_redact_greys_out_select_all_and_none_until_the_end(win):
    """TC-056 P1: rows found after Select None arrived ticked, so a reader who chose a few matches
    marked 22,060. Select All and Select None wait for the last page: the owner's choice
    (2026-12-10)."""
    dialog = RedactMatchesDialog(win, win.view)
    try:
        dialog.query.setText("alpha")
        dialog.search_button.click()
        search = win.view.search
        search._steps.stop()
        search._step()
        assert not dialog.select_all_button.isEnabled()
        assert not dialog.select_none_button.isEnabled()
        while search.running():
            search._step()
        assert dialog.select_all_button.isEnabled()
        assert dialog.select_none_button.isEnabled()
    finally:
        dialog.deleteLater()


def test_closing_the_window_stops_its_search(qapp, pages_pdf, tmp_path):
    """TC-056 P2: closing hides a window without destroying it, and its search read on to the last
    page, taking time from the windows still open."""
    qapp.settings = Settings(tmp_path / "close.json")
    w = qapp.open_document(pages_pdf)
    w.show()
    qapp.processEvents()
    search = w.view.search
    search.search("alpha")
    search._step()
    assert search.running() and search._steps.isActive()
    w.close()
    assert not search.running()
    assert not search._steps.isActive()
