"""Printing render path (PLAN.md, M12).

The system print *dialog* can't run headless, but ``QPrinter`` can write to a PDF file — so we
point a printer at a temp PDF and assert the render path produces the right pages. This exercises
``render_to_printer`` + ``selected_pages`` end to end (page count, range, current page, rotation)
without a real printer or dialog.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QDialog

from app import PdfApp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.virtual_document import VirtualDocument
from store.settings import Settings
from ui.asking import dialog_of
from viewer import printing
from viewer.printing import _page_image, render_to_printer, selected_pages


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def vdoc(a_pdf):
    return VirtualDocument.from_path(a_pdf)


def _pdf_printer(out_path: str) -> QPrinter:
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(out_path)
    return printer


def test_print_all_pages_to_pdf(qapp, vdoc, tmp_path):
    out = str(tmp_path / "out.pdf")
    printer = _pdf_printer(out)
    render_to_printer(printer, vdoc, current_page=0)
    with fitz.open(out) as doc:
        assert doc.page_count == vdoc.page_count == 3  # every page printed


def test_print_page_range_to_pdf(qapp, vdoc, tmp_path):
    out = str(tmp_path / "range.pdf")
    printer = _pdf_printer(out)
    printer.setPrintRange(QPrinter.PrintRange.PageRange)
    printer.setFromTo(2, 3)  # pages 2..3 (1-based)
    render_to_printer(printer, vdoc, current_page=0)
    with fitz.open(out) as doc:
        assert doc.page_count == 2


def test_selected_pages_resolves_each_range_mode(qapp):
    printer = QPrinter()
    printer.setPrintRange(QPrinter.PrintRange.AllPages)
    assert selected_pages(printer, 3, current_page=1) == [0, 1, 2]

    printer.setPrintRange(QPrinter.PrintRange.CurrentPage)
    assert selected_pages(printer, 3, current_page=1) == [1]

    printer.setPrintRange(QPrinter.PrintRange.PageRange)
    printer.setFromTo(2, 2)
    assert selected_pages(printer, 3, current_page=0) == [1]


def test_print_current_page_only(qapp, vdoc, tmp_path):
    out = str(tmp_path / "current.pdf")
    printer = _pdf_printer(out)
    printer.setPrintRange(QPrinter.PrintRange.CurrentPage)
    render_to_printer(printer, vdoc, current_page=2)
    with fitz.open(out) as doc:
        assert doc.page_count == 1


def test_print_honours_rotation_override(qapp, vdoc):
    """The rendered page image is rotated to match the page's override (swapped dimensions),
    so the print reflects what the viewer shows."""
    with PyMuPDFEngine().render_output(vdoc) as rendered:
        upright = _page_image(rendered, 0, zoom=1.0, most=10**7)
    vdoc.rotate_pages([0], 90)  # rotate page 0 a quarter turn
    with PyMuPDFEngine().render_output(vdoc) as rendered:
        rotated = _page_image(rendered, 0, zoom=1.0, most=10**7)
    assert (rotated.width(), rotated.height()) == (upright.height(), upright.width())


# ---- edits-aware render (M25): print/preview/export show the page-edit layer ----


def test_render_output_applies_edits(qapp, vdoc):
    """render_output bakes the page-edit layer in (delete + highlight), so print / preview / Save-as-PDF are
    WYSIWYG."""
    from klarpdf.model.page_edits import Highlight

    word = vdoc.sources[vdoc.ordered[0].source_id][0].get_text("words")[0]  # (x0,y0,x1,y1,text,..)
    vdoc.add_annotation(1, Highlight((tuple(word[:4]),)))  # highlight (non-destructive) on page 1
    vdoc.delete_pages([2])

    with PyMuPDFEngine().render_output(vdoc) as rendered:
        assert rendered.page_count == 2  # the delete is reflected
        assert any(a.type[0] == fitz.PDF_ANNOT_HIGHLIGHT for a in rendered[1].annots())


def test_print_reflects_the_edits(qapp, vdoc, tmp_path):
    """render_to_printer prints the edits-applied render, not the raw source pages."""
    from klarpdf.model.page_edits import TextBox

    vdoc.delete_pages([1])  # 3 -> 2 pages
    vdoc.add_annotation(0, TextBox((0, 0, 612, 792), "", fill_color=(0.0, 0.0, 0.0)))
    out = str(tmp_path / "edited.pdf")
    printer = _pdf_printer(out)
    render_to_printer(printer, vdoc, current_page=0)
    with fitz.open(out) as doc:
        assert doc.page_count == 2
        assert max(doc[0].get_pixmap(clip=(100, 220, 500, 680), colorspace=fitz.csGRAY).samples) < 60


def test_one_window_for_printing_at_a_time(qapp, a_pdf, b_pdf, answers, monkeypatch, tmp_path):
    """On Windows, two of them do not work (M240.2). There it is the system's own, which no test can answer, so the test
    shows it as an ordinary window. The case EXPORT-06 tries the real one, by hand."""
    printed = []

    def fails(*given):
        printed.append(given)
        raise printing.CannotPrint("Could not start the print job.")

    def as_an_ordinary_window(window, on):   # Qt calls a Python function here, and not ``QDialog.setVisible`` itself
        QDialog.setVisible(window, on)

    monkeypatch.setattr(printing, "render_to_printer", fails)
    monkeypatch.setattr(printing.PrintWindow, "setVisible", as_an_ordinary_window, raising=False)
    answers["Print"] = lambda window: None if isinstance(window, printing.PrintWindow) else "OK"
    qapp.settings = Settings(tmp_path / "settings.json")
    a, b = qapp.open_document(a_pdf), qapp.open_document(b_pdf)
    a.view.goto_page(1)
    a.view.annotations._open_editor(1, (100, 200, 260, 230), "Seen by Ms Abara")   # still being typed (M241)
    a._print()
    assert [box.text for box in a.vdoc.page_annotations(1)] == ["Seen by Ms Abara"]
    b._print()
    assert dialog_of(b) is None and "is open in “A.pdf”" in answers.said.pop()
    window = dialog_of(a)
    assert window.printer().toPage() == 3
    fronted = []
    monkeypatch.setattr(a, "activateWindow", lambda: fronted.append(a), raising=False)
    window.done(1)
    assert fronted == [a]   # Windows puts another document in front
    assert printed == [(window.printer(), a.vdoc, 1)] and answers.said == ["Could not start the print job."]
    b._print()
    dialog_of(b).reject()
    assert len(printed) == len(answers.said) == 1
    a.undo_stack.setClean()
    for window in (a, b):
        window.close()
