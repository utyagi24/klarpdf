"""M196 (#501): adding a mark works on a file whose cross-reference table leaves a number out.

Brave saves files like this. It drops some objects and splits the table around their numbers,
instead of listing them as free. A save that only adds marks appends to the file it was given
(M116), and that append asked MuPDF for object streams. MuPDF's object-stream step reads every
object number, and the number with no entry stopped it: "cannot find object in xref (3 0 R)", on
every page, in the app and through the bridge. The append now writes no object streams
(``append_options``). The full rewrites never failed, because they renumber the objects first.

``write_gapped_xref_pdf`` builds the file in both forms a table can take. ``test_mcp_xref_gaps.py``
checks the same files through the bridge.
"""

from __future__ import annotations

import pathlib

import pymupdf as fitz
import pytest

from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.page_edits import Highlight
from klarpdf.model.virtual_document import VirtualDocument
from tests.conftest import GAPPED_XREF_TEXT, write_gapped_xref_pdf

_MARK = Highlight(((72.0, 70.0, 400.0, 95.0),))


@pytest.fixture(params=["plain", "stream"])
def gapped_pdf(request, tmp_path) -> str:
    return write_gapped_xref_pdf(str(tmp_path / "gapped.pdf"), request.param)


def _appended(vdoc: VirtualDocument, tmp_path: pathlib.Path) -> str:
    """Save ``vdoc`` by the route that failed, after checking that it is that route."""
    engine = PyMuPDFEngine()
    assert engine.appends(vdoc), "this save does not append, so it does not test the failure"
    out = str(tmp_path / "out.pdf")
    engine.materialize(vdoc, out)
    return out


def test_a_mark_is_appended_to_the_file(gapped_pdf, tmp_path):
    source = pathlib.Path(gapped_pdf).read_bytes()
    vdoc = VirtualDocument.from_path(gapped_pdf)
    vdoc.add_annotation(0, _MARK)

    out = _appended(vdoc, tmp_path)

    assert pathlib.Path(out).read_bytes()[: len(source)] == source
    with fitz.open(out) as doc:
        assert not doc.is_repaired
        page = doc[0]
        assert [annot.type[1] for annot in page.annots()] == ["Highlight"]
        assert page.get_text().strip() == GAPPED_XREF_TEXT


def test_an_outline_is_appended_to_the_file(gapped_pdf, tmp_path):
    """An outline written into a file that had none appends too (M139). It failed the same way."""
    source = pathlib.Path(gapped_pdf).read_bytes()
    vdoc = VirtualDocument.from_path(gapped_pdf)
    vdoc.set_outline_override([[1, "Fees", 1]])

    out = _appended(vdoc, tmp_path)

    assert pathlib.Path(out).read_bytes()[: len(source)] == source
    with fitz.open(out) as doc:
        assert [entry[:3] for entry in doc.get_toc()] == [[1, "Fees", 1]]


@pytest.mark.parametrize("table", ["plain", "stream"])
def test_the_appended_table_has_the_form_of_the_files_own(tmp_path, table):
    """With object streams on, MuPDF also wrote the appended table as a compressed stream, even
    after a plain table. Now the end of the file looks like the rest of it.

    The file here has a complete table, so the test checks the form of the table alone."""
    path = str(tmp_path / "complete.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), GAPPED_XREF_TEXT, fontsize=14)
    doc.save(path, use_objstms=int(table == "stream"))
    doc.close()
    size = pathlib.Path(path).stat().st_size
    vdoc = VirtualDocument.from_path(path)
    vdoc.add_annotation(0, _MARK)

    added = pathlib.Path(_appended(vdoc, tmp_path)).read_bytes()[size:]

    assert (b"/Type/XRef" in added) == (table == "stream")
    assert (b"\nxref\n" in added) == (table == "plain")


# ---- the app -----------------------------------------------------------------


@pytest.fixture(scope="session")
def qapp():
    from app import PdfApp

    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    from store.settings import Settings

    qapp.settings = Settings(tmp_path / "view_state.json")
    qapp.page_clipboard = []
    return qapp


def test_the_apps_own_save_adds_the_mark(app, tmp_path):
    """The app saved through the same append and showed the error in a "Save failed" box.
    ``_no_real_modals`` in ``conftest.py`` turns that box into a failure of this test."""
    from main_window import MainWindow

    path = write_gapped_xref_pdf(str(tmp_path / "gapped.pdf"), "plain")
    opened_as = pathlib.Path(path).read_bytes()
    win = MainWindow(app, path, app.settings)
    win.vdoc.add_annotation(0, _MARK)
    win.vdoc.dirty = True

    assert win.save() is True

    assert pathlib.Path(path).read_bytes()[: len(opened_as)] == opened_as
    with fitz.open(path) as doc:
        page = doc[0]
        assert [annot.type[1] for annot in page.annots()] == ["Highlight"]
