"""Pages that arrive from another file keep the marks KlarPDF made on them (M195, #493).

Opening a file reads our marks back into the model, and a save draws them from there after it
strips the baked ones from every source page. Inserting pages from a file, or dropping one on the
Pages panel, used to bring the pages without reading their marks, so the marks vanished from the
screen at once and from the file at the next save. The bridge's ``merge`` lost them the same way;
its tests are in ``tests/test_mcp_transforms.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

import main_window as mw
from app import PdfApp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.page_edits import KLARPDF_AUTHOR, Highlight
from klarpdf.model.virtual_document import VirtualDocument
from klarpdf.util.paths import normalize_path
from main_window import MainWindow
from store.settings import Settings
from ui.asking import start

BOX = (70.0, 60.0, 200.0, 76.0)  # over A.pdf's first line of text on page 1


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def marked_pdf(a_pdf, tmp_path) -> str:
    """A copy of A.pdf (3 pages) with one KlarPDF highlight on its first page, saved by the core."""
    vdoc = VirtualDocument.from_path(a_pdf)
    vdoc.add_annotation(0, Highlight((BOX,)))
    path = str(tmp_path / "A_marked.pdf")
    PyMuPDFEngine().materialize(vdoc, path)
    vdoc.close()
    return path


@pytest.fixture
def win(qapp, a_pdf, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    w = MainWindow(qapp, a_pdf, qapp.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


def _our_highlights(path: str) -> list[int]:
    """How many of KlarPDF's highlights each page of ``path`` carries."""
    with fitz.open(path) as doc:
        counts = []
        for page in doc.pages():
            counts.append(sum(1 for annot in page.annots()
                              if annot.info.get("title") == KLARPDF_AUTHOR
                              and annot.type[0] == fitz.PDF_ANNOT_HIGHLIGHT))
        return counts


# ---- the core -------------------------------------------------------------------------------


def test_source_pages_reads_our_marks_back(a_pdf, marked_pdf):
    vdoc = VirtualDocument.from_path(a_pdf)
    source_id = vdoc.open_source(marked_pdf)
    pages = vdoc.source_pages(source_id)
    assert [len(ref.annotations) for ref in pages] == [1, 0, 0]
    (mark,) = pages[0].annotations
    assert isinstance(mark, Highlight)
    assert mark.rects == (BOX,)
    vdoc.close()


def test_appended_pages_keep_our_marks_through_a_save(a_pdf, marked_pdf, tmp_path):
    """One highlight on the added first page: not lost, and not drawn twice."""
    vdoc = VirtualDocument.from_path(a_pdf)
    source_id = vdoc.open_source(marked_pdf)
    vdoc.append_pages(vdoc.pages_with_new_ids(vdoc.source_pages(source_id)))
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    vdoc.close()
    assert _our_highlights(out) == [0, 0, 0, 1, 0, 0]


def test_a_file_added_to_itself_gives_the_second_copy_new_ids(marked_pdf, tmp_path):
    vdoc = VirtualDocument.from_path(marked_pdf)
    source_id = vdoc.open_source(marked_pdf)
    vdoc.append_pages(vdoc.pages_with_new_ids(vdoc.source_pages(source_id)))
    first, second = vdoc.ordered[0].annotations[0], vdoc.ordered[3].annotations[0]
    assert first.id != second.id
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    vdoc.close()
    assert _our_highlights(out) == [1, 0, 0, 1, 0, 0]


# ---- the app --------------------------------------------------------------------------------


def test_insert_pages_from_file_keeps_our_marks(win, marked_pdf, tmp_path, monkeypatch):
    monkeypatch.setattr(mw.QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (marked_pdf, "")))
    win._insert_from_file()
    inserted = win.vdoc.ordered[3]
    assert inserted.source_id == normalize_path(marked_pdf)
    assert [type(m) for m in inserted.annotations] == [Highlight]  # on screen, editable
    out = str(tmp_path / "out.pdf")
    assert start(win._write_to(out)) is True
    assert _our_highlights(out) == [0, 0, 0, 1, 0, 0]


def test_a_pdf_dropped_on_the_pages_panel_keeps_our_marks(win, marked_pdf, tmp_path):
    win._on_files_dropped([marked_pdf], 0)
    assert [type(m) for m in win.vdoc.ordered[0].annotations] == [Highlight]
    out = str(tmp_path / "out.pdf")
    assert start(win._write_to(out)) is True
    assert _our_highlights(out) == [1, 0, 0, 0, 0, 0]
