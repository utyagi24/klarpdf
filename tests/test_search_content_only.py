"""What the find bar searches besides the page's own text, and what an edit does to its hits. Offscreen GUI.

A text box and a form field are searched, and say so (M213.3, the owner's choice, 2026-12-22). Until then
search left them out (M61), as Preview and Edge do.

An edit that changes only marks or form fields keeps every hit it does not touch: the list must not go
blank, and the current hit stays. Nor does a rotation move a hit (#553). A page added, removed or moved,
a crop, or Revert changes the hits, and the find bar searches again.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from app import PdfApp
from edit_commands import (
    AddAnnotationCommand,
    DeleteCommand,
    MovePagesCommand,
    RotatePagesCommand,
)
from klarpdf.model.page_edits import Highlight, Redaction
from klarpdf.util.atomic import atomic_replace
from store.settings import Settings
from ui.asking import start


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def opener(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    qapp.object_clipboard = []
    opened = []

    def _open(path):
        w = qapp.open_document(path)
        w.show()
        qapp.processEvents()
        opened.append(w)
        return w

    yield _open
    for w in opened:
        w.undo_stack.setClean()
        w.close()


def _pdf(tmp_path, name, build) -> str:
    doc = fitz.open()
    build(doc)
    path = str(tmp_path / name)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def multipage_pdf(tmp_path):
    """Three pages, the same body word on each."""
    def build(doc):
        for _ in range(3):
            doc.new_page().insert_text((72, 100), "alpha", fontsize=14)
    return _pdf(tmp_path, "multi.pdf", build)


# ---- results survive a content edit and a rotation; other page edits search again ------


def test_a_content_edit_keeps_the_results(opener, multipage_pdf):
    """A highlight (content-only) leaves every hit where it was — the results list must persist,
    not blank (the owner-reported #1). Its page is read again, and gives the same hits, so nothing is
    painted again and no row is made again (M213.3)."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    win.find_bar._list_btn.setChecked(True)
    row = win.search_results.item(0)
    ref = win.vdoc.ordered[0]
    page = win.vdoc.sources[ref.source_id][ref.source_page_index]
    rects = tuple(tuple(r) for r in page.search_for("alpha"))
    win.undo_stack.push(AddAnnotationCommand(win.vdoc, 0, Highlight(rects=rects)))
    assert win.view.search.position() == (0, 3)   # kept, not cleared
    assert win.search_results.item(0) is row


def _find(win, query: str) -> None:
    win.find_bar.show_bar()
    win.find_bar._edit.setText(query)


def _count_searches(win, monkeypatch) -> list[str]:
    """Every search the controller runs from now on, by its query."""
    searches: list[str] = []
    search = win.view.search.search

    def counted(query, *args, **kwargs):
        searches.append(query)
        return search(query, *args, **kwargs)

    monkeypatch.setattr(win.view.search, "search", counted)
    return searches


def _width_and_height(item) -> tuple[float, float]:
    return item.rect().width(), item.rect().height()


def test_a_rotation_keeps_the_search_and_its_current_hit(opener, multipage_pdf, monkeypatch):
    """#553: after a page edit the bar kept its count, though the search was gone. A rotation
    moves no hit: a hit is its page and its box on the unturned page, and the view turns the box."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "2 of 3"
    width, height = _width_and_height(win.view.search._items[1])
    assert width > height                         # "alpha" runs across the page
    searches = _count_searches(win, monkeypatch)
    win.undo_stack.push(RotatePagesCommand(win.vdoc, [1], 90))
    assert searches == []                         # kept, not searched again
    assert win.view.search.position() == (1, 3)
    assert win.find_bar._label.text() == "2 of 3"
    item = win.view.search._items[1]
    assert win.view.page_scene_rect(1).contains(item.rect())
    width, height = _width_and_height(item)
    assert height > width                         # …and down the turned page
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "3 of 3"


def _current_source_page(win) -> int:
    """The current hit's page, as its page number in the file, counted from 1."""
    idx, _total = win.view.search.position()
    page_index = win.view.search.hits()[idx][0]
    return win.vdoc.ordered[page_index].source_page_index + 1


@pytest.fixture
def five_pdf(tmp_path):
    """Five pages, one "alpha" on each."""
    def build(doc):
        for i in range(5):
            doc.new_page().insert_text((72, 100), f"alpha {i + 1}", fontsize=14)
    return _pdf(tmp_path, "five.pdf", build)


def test_deleting_the_current_hits_page_leaves_none_current(opener, five_pdf):
    """Its hit is gone, so none is current. Next starts from the page in view, and Previous from
    the page before it (the owner's choice, 2026-12-09)."""
    win = opener(five_pdf)
    _find(win, "alpha")
    win.find_bar.find_next()                    # the hit on page 2
    win.undo_stack.push(DeleteCommand(win.vdoc, [1]))
    assert win.find_bar._label.text() == "4 matches"
    assert win.view.search.position() == (-1, 4)
    in_view = win.view.current_page
    assert win.vdoc.ordered[in_view].source_page_index + 1 == 3   # the page that took its place
    win.find_bar.find_next()
    assert _current_source_page(win) == 3       # the first on or after the page in view
    win.undo_stack.undo()
    win.find_bar.find_prev()                    # back to the hit on page 2
    assert _current_source_page(win) == 2
    win.undo_stack.redo()                       # page 2 deleted again
    assert win.find_bar._label.text() == "4 matches"
    win.find_bar.find_prev()
    assert _current_source_page(win) == 1       # the last before the page in view


@pytest.fixture
def gaps_pdf(tmp_path):
    """Five pages; pages 3 and 5 have no "alpha"."""
    def build(doc):
        for i in range(5):
            doc.new_page().insert_text((72, 100), "beta" if i in (2, 4) else f"alpha {i + 1}",
                                       fontsize=14)
    return _pdf(tmp_path, "gaps.pdf", build)


def test_moving_the_page_in_view_keeps_its_hit_current(opener, gaps_pdf):
    """The view shows the page that takes its place (the owner's choice, 2026-12-09), and the hit
    stays current on the page that moved."""
    win = opener(gaps_pdf)
    _find(win, "alpha")
    win.find_bar.find_next()
    win.view.goto_page(1)
    moved_page = win.vdoc.ordered[1]
    win.undo_stack.push(MovePagesCommand(win.vdoc, [1], 5))   # page 2 to the end
    assert win.view.current_page == 1
    assert win.vdoc.ordered[1] is not moved_page
    assert _current_source_page(win) == 2
    assert win.find_bar._label.text() == "3 of 3"


def test_revert_searches_again_once(opener, multipage_pdf, monkeypatch, answers):
    win = opener(multipage_pdf)
    _find(win, "alpha")
    win.undo_stack.push(DeleteCommand(win.vdoc, [0]))
    assert win.view.search.position()[1] == 2
    answers["Revert to saved"] = "Discard"
    searches = _count_searches(win, monkeypatch)
    win.revert()
    assert win.find_bar._label.text() == "3 matches"   # the file was read again: none current
    assert searches == ["alpha"]


def test_after_saving_a_redaction_the_find_bar_searches_again_once(opener, multipage_pdf, monkeypatch, agree):
    """The save reads the file again. Its pages are the same, and the text under the redaction is
    gone, so only a new search can tell. The panel shows its message then, so the bar closes."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    (_page, boxes, _snippet) = win.view.search.hits()[0]
    win.undo_stack.push(AddAnnotationCommand(win.vdoc, 0, Redaction(rects=boxes)))
    assert win.view.search.position()[1] == 3      # a mark moves no page
    searches = _count_searches(win, monkeypatch)
    assert start(win._write_to(win.path))
    assert win.redact_panel.isVisibleTo(win) and not win.find_bar.isVisibleTo(win) and not searches
    win.find_bar.show_bar()
    assert win.find_bar._label.text() == "2 matches"
    assert searches == ["alpha"]


def test_a_file_changed_on_disk_and_read_again_searches_again(opener, multipage_pdf, monkeypatch):
    """With no edit to undo, reading the file again leaves the history as it was, so nothing but
    the reload itself can start the search."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "alpha", fontsize=14)
    doc.new_page().insert_text((72, 100), "bravo", fontsize=14)
    doc.save(win.path + ".new")
    doc.close()
    atomic_replace(win.path + ".new", win.path)   # a virus scanner on Windows can hold a new file for a moment
    searches = _count_searches(win, monkeypatch)
    start(win._reload_external())
    assert searches == ["alpha"]
    assert win.find_bar._label.text() == "1 match"


def test_a_closed_bar_does_not_search_after_an_edit(opener, multipage_pdf, monkeypatch, answers):
    win = opener(multipage_pdf)
    _find(win, "alpha")
    win.find_bar.hide_bar()
    searches = _count_searches(win, monkeypatch)
    win.undo_stack.push(DeleteCommand(win.vdoc, [0]))
    answers["Revert to saved"] = "Discard"
    win.revert()
    assert searches == []
    assert win.view.search._items == []
    win.find_bar.show_bar()        # the file was read again, so it searches when it opens (M205.4)
    assert searches == ["alpha"]
