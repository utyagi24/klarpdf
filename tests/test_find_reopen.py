"""Closing the find bar keeps its hits, and reopening it shows them again (M205.4).

The owner's choices (2026-12-10). Reopening the bar used to search again for the text it kept
(M47, 2026-07-18). Now it shows the hits it had, and the current one, unless an edit since may
have changed them: a page added, removed, moved or cropped, or the file read again (#553). Then it
searches again. A search closed before it ended carries on from the page where it stopped.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from app import PdfApp
from edit_commands import AddAnnotationCommand, DeleteCommand, RotatePagesCommand
from klarpdf.model.page_edits import Highlight
from store.settings import Settings
from viewer import search as search_mod

PAGES = 4


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def win(qapp, tmp_path):
    """Four pages, each with "alpha" twice."""
    path = str(tmp_path / "pages.pdf")
    doc = fitz.open()
    for index in range(PAGES):
        page = doc.new_page()
        page.insert_text((72, 100), f"alpha on page {index + 1}", fontsize=12)
        page.insert_text((72, 140), "alpha again", fontsize=12)
    doc.save(path)
    doc.close()
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    w = qapp.open_document(path)
    w.show()
    qapp.processEvents()
    yield w
    w.view.search.clear()
    w.undo_stack.setClean()
    w.close()


def _searches(win, monkeypatch) -> list[str]:
    """Every search the controller starts from now on, by its query."""
    queries: list[str] = []
    real = win.view.search.search

    def counted(query, *args, **kwargs):
        queries.append(query)
        return real(query, *args, **kwargs)

    monkeypatch.setattr(win.view.search, "search", counted)
    return queries


def _find(win, query: str = "alpha") -> None:
    win.find_bar.show_bar()
    win.find_bar._edit.setText(query)


def test_closing_takes_the_highlights_off_and_keeps_the_hits(win):
    _find(win)
    win.find_bar.find_next()
    win.find_bar.hide_bar()
    assert win.view.search._items == []
    assert win.view.search.position() == (1, 2 * PAGES)


@pytest.mark.parametrize("edit", ["none", "mark", "rotation"])
def test_reopening_shows_the_kept_hits_without_a_search(win, monkeypatch, edit):
    """A mark or a rotation changes no hit (#553), so the kept hits are still the answer."""
    _find(win)
    win.find_bar.find_next()
    win.find_bar.hide_bar()
    if edit == "mark":
        win.undo_stack.push(AddAnnotationCommand(win.vdoc, 0, Highlight(rects=((72, 90, 100, 102),))))
    elif edit == "rotation":
        win.undo_stack.push(RotatePagesCommand(win.vdoc, [1], 90))
    searches = _searches(win, monkeypatch)
    win.find_bar.show_bar()
    assert searches == []
    assert win.view.search.position() == (1, 2 * PAGES)
    assert win.find_bar._label.text() == f"2 of {2 * PAGES}"
    assert len(win.view.search._items) == 2 * PAGES


def test_reopening_after_a_page_is_deleted_searches_again(win, monkeypatch):
    """The hits after a deleted page are on other pages now, so the bar searches again. The
    current hit stays current, as after any edit that searches again (#553)."""
    _find(win)
    for _ in range(3):
        win.find_bar.find_next()                     # hit 4: the second on page 2
    win.find_bar.hide_bar()
    win.undo_stack.push(DeleteCommand(win.vdoc, [0]))
    searches = _searches(win, monkeypatch)
    win.find_bar.show_bar()
    assert searches == ["alpha"]
    assert win.view.search.position() == (1, 2 * (PAGES - 1))   # the same hit, now on page 1


def test_hidden_text_the_bar_unticked_keeps_the_hits(win, monkeypatch):
    """Hidden text is unticked by the bar after a search that found no hidden hit (M203). The
    kept hits are still the answer, as such a search finds the same with the box on or off."""
    _find(win)
    win.find_bar._hidden_box.setChecked(True)
    assert not win.find_bar._hidden_box.isChecked()   # no hidden hit: unticked again (M203)
    win.find_bar.hide_bar()
    searches = _searches(win, monkeypatch)
    win.find_bar.show_bar()
    assert searches == []


def test_no_highlight_is_painted_while_the_bar_is_closed(win):
    """The view paints the search's highlights again after every rebuild, a zoom for one."""
    _find(win)
    win.find_bar.hide_bar()
    win.view._build_scene()
    assert win.view.search._items == []


def test_find_next_does_nothing_while_the_bar_is_closed(win):
    """F3 would move through hits the reader cannot see."""
    _find(win)
    win.find_bar.hide_bar()
    win.find_bar.find_next()
    assert win.view.search.position() == (0, 2 * PAGES)
    win.find_bar.find_prev()                  # each on its own: together they would cancel out
    assert win.view.search.position() == (0, 2 * PAGES)


def test_find_and_redact_drops_the_kept_hits(win, monkeypatch):
    """Find and Redact runs its own search with the same controller, so the bar's kept hits are
    gone, and the bar searches again when it opens."""
    from ui.redact_matches_dialog import RedactMatchesDialog

    _find(win)
    win.find_bar.hide_bar()
    monkeypatch.setattr(RedactMatchesDialog, "exec", lambda self: 0)
    win._redact_matches()
    searches = _searches(win, monkeypatch)
    win.find_bar.show_bar()
    assert searches == ["alpha"]


# ---- a search closed before it ended (the owner's choice, 2026-12-10) -----------------------


@pytest.fixture
def in_steps(monkeypatch):
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", True)


def _read_pages(win, monkeypatch) -> list[int]:
    """Every page the search reads from now on."""
    pages: list[int] = []
    real = win.view.search._read_page
    monkeypatch.setattr(win.view.search, "_read_page",
                        lambda index, run: (pages.append(index), real(index, run))[1])
    return pages


def test_a_search_closed_before_it_ended_carries_on_from_where_it_stopped(qapp, win, monkeypatch,
                                                                          in_steps):
    _find(win)
    search = win.view.search
    search._steps.stop()
    search._step()                                   # page 1 read
    win.find_bar.hide_bar()
    assert not search._steps.isActive()              # stopped while the bar is closed
    for _ in range(5):
        qapp.processEvents()
    assert search.position()[1] == 2                # nothing read while closed
    pages = _read_pages(win, monkeypatch)
    searches = _searches(win, monkeypatch)
    win.find_bar.show_bar()
    assert searches == []                            # carried on, not started again
    assert len(search._items) == 2                   # the hits found before are shown at once
    for _ in range(10 * PAGES):
        if not search.running():
            break
        qapp.processEvents()
    assert pages == list(range(1, PAGES))            # page 1 is not read again
    assert search.position() == (0, 2 * PAGES)
    assert win.find_bar._label.text() == f"1 of {2 * PAGES}"


def test_a_search_closed_before_it_ended_starts_again_after_an_edit(qapp, win, monkeypatch, in_steps):
    _find(win)
    search = win.view.search
    search._steps.stop()
    search._step()
    win.find_bar.hide_bar()
    win.undo_stack.push(DeleteCommand(win.vdoc, [0]))
    searches = _searches(win, monkeypatch)
    win.find_bar.show_bar()
    assert searches == ["alpha"]
    for _ in range(10 * PAGES):
        if not search.running():
            break
        qapp.processEvents()
    assert search.position()[1] == 2 * (PAGES - 1)
