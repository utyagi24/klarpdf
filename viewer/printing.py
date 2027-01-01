"""Printing render path (PLAN.md, M12 + M25).

Rendering is **edits-aware**: it rasterises the same in-memory output document a Save would write
(:meth:`PyMuPDFEngine.render_output`), so the printout shows the page order,
rotations, form values, highlights and text boxes exactly as they will be saved. The render copy is
a throwaway; the shared sources and the undo stack are never touched. A document with redaction
marks is not printed: the window has the reader apply or remove them first (M218.5).

The system print *dialog* can't run headless, but ``QPrinter`` can write to a PDF file, so the
render path (:func:`render_to_printer` + :func:`selected_pages`) is exercised headlessly by
pointing a ``QPrinter`` at a PDF output. The page->image step (:func:`_page_image`) is also the
engine the planned image-export feature reuses.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pymupdf as fitz
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtPrintSupport import QAbstractPrintDialog, QPrintDialog, QPrinter
from PySide6.QtWidgets import QWidget

from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.picture_size import MOST_PIXELS, zoom_within

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.virtual_document import VirtualDocument

# Raster render cap: printers report 600–1200 dpi, but rasterising a full page at that is huge
# (an A4 at 1200 dpi is ~70 MB) for no visible gain on a basic print. Render at most this, then let
# the painter smooth-scale up to the page.
_MAX_RENDER_DPI = 300


class CannotPrint(Exception):
    """Nothing was printed. It says why."""


class PrintWindow(QPrintDialog):
    """The system's window for printing ``vdoc``. Only one can be open at a time: on Windows, Cancel in the first one
    does nothing until the second one is answered (``docs/milestones/M240.md``)."""

    def __init__(self, vdoc: VirtualDocument, parent: QWidget) -> None:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        if vdoc.path:
            printer.setDocName(Path(vdoc.path).stem)
        printer.setFromTo(1, vdoc.page_count)  # advertise the valid range to the dialog
        super().__init__(printer, parent)
        self.to_print_on = printer   # Qt does not keep it
        self.setOption(QAbstractPrintDialog.PrintDialogOption.PrintPageRange, True)
        self.setOption(QAbstractPrintDialog.PrintDialogOption.PrintCurrentPage, True)


def selected_pages(printer: QPrinter, page_count: int, current_page: int) -> list[int]:
    """Resolve the dialog's range choice to a list of 0-based page indices."""
    rng = printer.printRange()
    if rng == QPrinter.PrintRange.PageRange:
        lo = max(1, printer.fromPage())
        hi = min(page_count, printer.toPage() or page_count)
        return list(range(lo - 1, hi))
    if rng == QPrinter.PrintRange.CurrentPage:
        return [current_page] if 0 <= current_page < page_count else []
    return list(range(page_count))  # AllPages (and Selection, which we treat as all)


def render_to_printer(printer: QPrinter, vdoc: VirtualDocument, current_page: int) -> None:
    """Paint the selected pages of ``vdoc`` (edits applied), fit to each printable page. Raises :class:`CannotPrint` if
    the document could not be rendered or the job could not start."""
    try:
        rendered = PyMuPDFEngine().render_output(vdoc)
    except Exception as exc:  # a malformed edit must not crash the app mid-print
        raise CannotPrint(f"Could not render the document:\n{exc}") from exc
    try:
        pages = selected_pages(printer, rendered.page_count, current_page)
        if not pages:
            return
        painter = QPainter()
        if not painter.begin(printer):
            raise CannotPrint("Could not start the print job.")
        try:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            dpi = min(printer.resolution(), _MAX_RENDER_DPI)
            area = QRectF(printer.pageLayout().paintRectPixels(printer.resolution()))
            paper = printer.pageLayout().fullRectPixels(dpi)
            most = min(paper.width() * paper.height(), MOST_PIXELS)
            for i, index in enumerate(pages):
                if i:
                    printer.newPage()
                _draw_centered(painter, area, _page_image(rendered, index, dpi / 72.0, most))
        finally:
            painter.end()
    finally:
        rendered.close()


def _page_image(doc: fitz.Document, index: int, zoom: float, most: int) -> QImage:
    """Rasterise ``doc[index]`` at ``zoom`` (1.0 == 72 dpi). A page larger than the paper is made smaller to fit it, so
    ``most`` is as many pixels as the paper has, and more of them would not show (M232). The doc is the edits-applied
    render output, so rotation and every page edit are already baked into the page."""
    page = doc[index]
    zoom = zoom_within(page.rect, zoom, most)
    pm = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    # .copy() detaches from the PyMuPDF sample buffer, which is freed when pm goes out of scope.
    return QImage(pm.samples, pm.width, pm.height, pm.stride, QImage.Format.Format_RGB888).copy()


def _draw_centered(painter: QPainter, area: QRectF, img: QImage) -> None:
    iw, ih = img.width(), img.height()
    if iw == 0 or ih == 0:
        return
    scale = min(area.width() / iw, area.height() / ih)  # fit to the printable area, keep aspect
    w, h = iw * scale, ih * scale
    x = area.x() + (area.width() - w) / 2
    y = area.y() + (area.height() - h) / 2
    painter.drawImage(QRectF(x, y, w, h), img)
