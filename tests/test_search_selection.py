"""Offscreen tests for M3 text selection + search (no real display)."""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtGui import QGuiApplication

from app import PdfApp
from klarpdf.model.virtual_document import VirtualDocument
from tests.conftest import drawn_doc
from viewer.pdf_view import PdfView
from viewer.search import FindBar, SearchController
from viewer.text_selection import TextSelection


@pytest.fixture(scope="session")
def qapp():
    app = PdfApp.instance() or PdfApp([])
    yield app


@pytest.fixture
def text_pdf(tmp_path) -> str:
    """A 2-page doc with known words; 'world' appears on both pages (2 search hits)."""
    path = str(tmp_path / "text.pdf")
    doc = fitz.open()
    p0 = doc.new_page()
    p0.insert_text((72, 100), "Hello world foo", fontsize=12)
    p0.insert_text((72, 140), "bar baz qux", fontsize=12)
    p1 = doc.new_page()
    p1.insert_text((72, 100), "world again here", fontsize=12)
    doc.save(path)
    doc.close()
    return path


def _view(qapp, path) -> PdfView:
    view = PdfView(VirtualDocument.from_path(path))
    view.selection = TextSelection(view)
    view.search = SearchController(view)
    return view


def _word_box(view: PdfView, page_index: int, word: str) -> tuple:
    ref = view._vdoc.ordered[page_index]
    page = view._vdoc.sources[ref.source_id][ref.source_page_index]
    for w in page.get_text("words"):
        if w[4] == word:
            return (w[0], w[1], w[2], w[3])
    raise AssertionError(f"word {word!r} not found on page {page_index}")


def _scene_center(view: PdfView, page_index: int, word: str) -> QPointF:
    return view.scene_rect_for_box(page_index, _word_box(view, page_index, word)).center()


def _word_point(view: PdfView, page_index: int, word: str, fx: float) -> QPointF:
    """A scene point at fraction ``fx`` across the word's box (0=left edge, 1=right edge)."""
    r = view.scene_rect_for_box(page_index, _word_box(view, page_index, word))
    return QPointF(r.left() + fx * r.width(), r.center().y())


def _drag(view: PdfView, start: QPointF, end: QPointF) -> None:
    """Simulate a press-drag-release selection gesture."""
    view.selection.begin(start)
    view.selection.update_to(end)
    view.selection.finish()


# ---- selection --------------------------------------------------------------


def test_drag_across_a_word_selects_it(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    _drag(view, _word_point(view, 0, "world", 0.1), _word_point(view, 0, "world", 0.9))
    assert view.selection.selected_text() == "world"


def test_a_drag_from_the_margin_starts_on_the_line_beside_it(qapp, tmp_path):
    """All of the second line is one piece, with replacement text. Its middle is further from the margin than the
    line above is."""
    path = str(tmp_path / "replaced.pdf")
    drawn_doc("BT /F1 12 Tf 72 700 Td (The first line) Tj 0 -14 Td /Span << /ActualText (Read it so) >> BDC "
              "(A line that is far longer than what is read for it) Tj EMC ET").save(path)
    view = _view(qapp, path)
    beside, end = (view.scene_rect_for_box(0, (x, 151, x + 1, 153)).center() for x in (60, 300))
    _drag(view, beside, end)
    assert view.selection.selected_text() == "Read it so"


def test_double_click_selects_word(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    assert view.selection.select_word_at(_scene_center(view, 0, "world")) is True
    assert view.selection.selected_text() == "world"


def test_double_click_selects_a_word_that_lies_on_a_drawing(qapp, tmp_path):
    """The drawing has replacement text, so it is a word too. It comes first in the file, and is far larger."""
    path = str(tmp_path / "map.pdf")
    drawn_doc("/Figure << /ActualText (Map) >> BDC 0.8 g 72 500 300 200 re f EMC "
              "0 g BT /F1 12 Tf 200 600 Td (Quay) Tj ET").save(path)
    view = _view(qapp, path)
    for (x, y), word in (((205, 238), "Quay"), ((100, 160), "Map")):
        assert view.selection.select_word_at(view.scene_rect_for_box(0, (x, y, x + 1, y + 1)).center())
        assert view.selection.selected_text() == word


def test_double_click_off_word_clears(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    view.selection.select_word_at(_scene_center(view, 0, "world"))
    # A point far below the text (still on the page) is not on any word.
    r = view.scene_rect_for_box(0, _word_box(view, 0, "world"))
    off = QPointF(r.center().x(), r.center().y() + 200)
    assert view.selection.select_word_at(off) is False
    assert view.selection.selected_text() == ""


def test_click_without_drag_selects_nothing(qapp, text_pdf):
    # Regression: a plain click must NOT select the nearest word.
    view = _view(qapp, text_pdf)
    view.selection.begin(_scene_center(view, 0, "world"))
    view.selection.finish()
    assert view.selection.selected_text() == ""


def test_click_deselects_existing_selection(qapp, text_pdf):
    # Regression: after selecting, clicking elsewhere clears the selection.
    view = _view(qapp, text_pdf)
    _drag(view, _word_point(view, 0, "Hello", 0.1), _word_point(view, 0, "foo", 0.9))
    assert view.selection.selected_text() == "Hello world foo"
    view.selection.begin(_word_point(view, 0, "qux", 0.5))  # a click elsewhere
    view.selection.finish()
    assert view.selection.selected_text() == ""
    assert view.selection._items == []


def test_select_across_lines_inserts_newline(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    _drag(view, _word_point(view, 0, "Hello", 0.2), _word_point(view, 0, "bar", 0.8))
    text = view.selection.selected_text()
    assert "\n" in text
    assert text.startswith("Hello") and text.endswith("bar")


def test_copy_puts_selection_on_clipboard(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    _drag(view, _word_point(view, 0, "Hello", 0.2), _word_point(view, 0, "foo", 0.8))
    assert view.selection.copy() is True
    assert QGuiApplication.clipboard().text() == "Hello world foo"


def test_copy_with_no_selection_is_noop(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    assert view.selection.copy() is False


def test_selection_highlights_rescale_on_zoom(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    _drag(view, _word_point(view, 0, "Hello", 0.2), _word_point(view, 0, "foo", 0.8))
    n = len(view.selection._items)
    assert n == 1  # "Hello world foo" is one line, so one bar — per word until M89.6
    view.set_zoom(2.0)  # triggers _build_scene -> overlay repaint
    assert len(view.selection._items) == n  # survived rebuild


# ---- search -----------------------------------------------------------------


def test_search_finds_all_and_navigates(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    count = view.search.search("world")
    assert count == 2
    assert view.search.position() == (0, 2)
    view.search.next()
    assert view.search.position() == (1, 2)
    view.search.next()  # wraps
    assert view.search.position() == (0, 2)
    view.search.prev()  # wraps backward
    assert view.search.position() == (1, 2)


def test_search_no_results(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    assert view.search.search("zzzznotpresent") == 0
    assert view.search.position() == (-1, 0)


def test_search_clear_removes_highlights(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    view.search.search("world")
    assert len(view.search._items) == 2
    view.search.clear()
    assert view.search._items == []


def test_findbar_label_reports_matches(qapp, text_pdf):
    view = _view(qapp, text_pdf)
    bar = FindBar(view)
    bar._edit.setText("world")  # textChanged → search + label
    assert bar._label.text() == "1 of 2"
    bar.find_next()
    assert bar._label.text() == "2 of 2"
    bar._edit.setText("nope")
    assert bar._label.text() == "No results"
