"""No picture of a page is so large that it uses up the memory (M232, #691)."""

from __future__ import annotations

import math
import sys

import pymupdf as fitz
import pytest
from PySide6.QtGui import QPageSize
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QGraphicsPixmapItem

from app import PdfApp
from klarpdf.model import letters_shown, picture_size
from klarpdf.model.content_marks import Stamp
from klarpdf.model.find_text import Search
from klarpdf.model.hidden_text import COVERED, NO_INK
from klarpdf.model.page_parts import PageParts
from klarpdf.model.picture_size import check_picture, most_dpi
from klarpdf.model.virtual_document import VirtualDocument
from main_window import MainWindow
from store.settings import Settings
from viewer import annotations, pdf_view
from viewer.printing import render_to_printer

A0 = fitz.Rect(0, 0, 2384, 3370)
CHART = fitz.Rect(0, 0, 14400, 14400)        # 200 inches
STRIP = fitz.Rect(0, 0, 2, 14400)
SCALED = fitz.Rect(0, 0, 1080000, 1080000)   # the same, in a file that says it is 75 times as large
MILLION = 1_000_000


@pytest.fixture(scope="module")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.mark.parametrize(("shape", "best", "jpeg"), [
    (A0, 300, False), (A0, 254, True), (CHART, 59, False), (STRIP, 5004, False), (SCALED, 0, False)])
def test_the_most_dots_for_each_inch(shape, best, jpeg):
    assert most_dpi([A0, shape], jpeg=jpeg) == min(best, 300)
    if best:
        check_picture(1, shape, best, jpeg=jpeg)
    with pytest.raises(ValueError, match=f"{best} dpi or less" if best else "a small part"):
        check_picture(1, shape, best * 51 // 50 + 1, jpeg=jpeg)


class _TooLarge(Exception):
    """Raised in place of drawing, so that a mistake here does not use up the memory."""


@pytest.fixture
def drawn(monkeypatch):
    """How many pixels the largest picture has, for each function that asks for one."""
    sizes: dict[str, int] = {}

    def watched(real):
        def get_pixmap(self, matrix=fitz.Identity, clip=None, **how):
            pixels = math.prod(picture_size._pixels(fitz.Rect(clip) if clip else self.rect, matrix.a))
            by = sys._getframe(1).f_code.co_name
            sizes[by] = max(sizes.get(by, 0), pixels)
            if pixels > 150 * MILLION:
                raise _TooLarge
            return real(self, matrix=matrix, clip=clip, **how)
        return get_pixmap

    for kind in (fitz.Page, fitz.DisplayList):
        monkeypatch.setattr(kind, "get_pixmap", watched(kind.get_pixmap))
    return sizes


def test_the_windows_pictures_have_a_limit(qapp, tmp_path, monkeypatch, drawn):
    """Look at three pages of which the pictures were too large: one 2,000 inches wide, one a thread that is 200 inches
    high, and a poster with a stamp over the whole of it."""
    monkeypatch.setattr(picture_size, "MOST_PIXELS", 2 * MILLION)
    monkeypatch.setattr(pdf_view, "MOST_HELPER_PIXELS", MILLION)
    monkeypatch.setattr(annotations, "MOST_HELPER_PIXELS", MILLION)
    monkeypatch.setattr(annotations, "_MARK_PIXMAP_BYTES", 9 * MILLION)
    path = str(tmp_path / "large.pdf")
    with fitz.open() as doc:
        doc.xref_set_key(doc.new_page(width=14400, height=14400).xref, "UserUnit", "10")
        doc.new_page(width=STRIP.width, height=STRIP.height)
        doc.new_page(width=A0.width, height=A0.height)
        doc.save(path)
    qapp.settings = Settings(tmp_path / "view_state.json")
    win = MainWindow(qapp, path, qapp.settings)
    view = win.view
    for less in (0, 100, 200):
        win.vdoc.add_annotation(2, Stamp(rect=(0, 0, A0.width - less, A0.height), text="DRAFT"))
    view.reload()
    for page in range(3):
        win.thumbs._thumbnail(page)
    for zoom in (1.0, 2.0, 3.0, 4.0):
        view.set_zoom(zoom)
        for page in range(3):
            view._draw_rate[page] = 1e-9   # each page was drawn before
            view._draw_low_res(page)
            view._render_pixmap(page)
        view.annotations.repaint()

    assert drawn["_thumbnail"] <= 240 * 1008
    assert drawn["_draw_low_res"] <= MILLION
    assert drawn["_content_mark_pixmap"] <= MILLION
    assert drawn["_render_pixmap"] <= 2 * MILLION
    assert len(view.annotations._mark_pixmaps) == 2, "each is 4 MB, and at most 9 MB are kept"

    # A picture with fewer pixels covers the same place.
    page = view._render_pixmap(2).deviceIndependentSize()
    assert (page.width(), page.height()) == (pytest.approx(view._pages[2]["w"], rel=0.001),
                                             pytest.approx(view._pages[2]["h"], rel=0.001))
    stamps = [item.sceneBoundingRect().width() for item in view.annotations._items
              if isinstance(item, QGraphicsPixmapItem)]
    assert max(stamps) == pytest.approx(view.scene_rect_for_box(2, tuple(A0)).width(), rel=0.01)
    win.undo_stack.setClean()
    win.close()


def test_a_page_is_printed_with_no_more_pixels_than_the_paper_has(qapp, tmp_path, drawn):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setResolution(600)   # an ordinary page is drawn at 300 at the most
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.Letter))
    printed = {}
    for shape in (fitz.Rect(0, 0, 612, 792), CHART):
        path = str(tmp_path / "page.pdf")
        with fitz.open() as doc:
            doc.new_page(width=shape.width, height=shape.height)
            doc.save(path)
        printer.setOutputFileName(str(tmp_path / "printed.pdf"))
        assert render_to_printer(printer, VirtualDocument.from_path(path), current_page=0)
        printed[shape.width] = drawn.pop("_page_image")
    assert printed[612] == 2550 * 3300
    assert printed[14400] == pytest.approx(2550 * 3300, rel=0.01)


def test_large_letters_are_judged_on_smaller_pictures(monkeypatch, drawn):
    """Whether a word shows is seen on a picture of it, and a word can be a page wide."""
    with fitz.open() as doc:
        page = doc.new_page(width=3000, height=3000)
        page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
        page.insert_text((100, 900), "Harbour", fontsize=600)
        page.insert_text((100, 1900), "Harbour", fontsize=600, color=(1, 1, 1))
        page.insert_text((100, 2800), "Harbour", fontsize=600)
        page.draw_rect((50, 2200, 2900, 2950), color=None, fill=(0.2, 0.3, 0.4))
        # Small and pale letters, a page apart. One picture of both words would be too small to show them.
        page.insert_text((2900, 100), "Fish", fontsize=6, color=(0.93, 0.93, 0.93))
        page.insert_text((60, 2990), "quay", fontsize=6, color=(0.93, 0.93, 0.93))
        monkeypatch.setattr(letters_shown, "_PIECE_PIXELS", 200_000)
        words = PageParts(page)
        large, small = (Search(text).among(words) for text in ("harbour", "fish quay"))
    assert [match.hidden for match in large] == [None, NO_INK, COVERED]
    assert [match.hidden for match in small] == [None]
    assert drawn["_draw"] <= 201_000
