"""A mark for redaction in the document (PLAN.md, M21). Headless.

A redaction rides the PageRef like an annotation, so it follows the page, and undo and redo work. What becomes of it in
the file is in ``test_redacted_copy.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtGui import QUndoStack

from edit_commands import AddAnnotationCommand, RemoveAnnotationCommand
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.page_edits import Redaction
from klarpdf.model.virtual_document import VirtualDocument

# Distinct, single-token strings so a word box is exact and a leak is unambiguous.
SECRET = "SECRETDATA"
PUBLIC = "PUBLICINFO"


@pytest.fixture
def secret_pdf(tmp_path) -> str:
    path = str(tmp_path / "secret.pdf")
    doc = fitz.open()
    for _ in range(2):
        page = doc.new_page()
        page.insert_text((72, 100), SECRET, fontsize=14)   # to be redacted
        page.insert_text((72, 200), PUBLIC, fontsize=14)   # must survive
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def vdoc(secret_pdf) -> VirtualDocument:
    return VirtualDocument.from_path(secret_pdf)


def _word_box(vdoc, page_index: int, token: str) -> tuple:
    ref = vdoc.ordered[page_index]
    page = vdoc.sources[ref.source_id][ref.source_page_index]
    return next(tuple(w[:4]) for w in page.get_text("words") if w[4] == token)


# ---- model plumbing (rides the PageRef, undo/redo, snapshot) --------------------


def test_redaction_rides_the_pageref(vdoc):
    r = Redaction((_word_box(vdoc, 0, SECRET),))
    vdoc.add_annotation(0, r)
    assert vdoc.page_annotations(0) == (r,)


def test_redaction_undo_redo(vdoc):
    stack = QUndoStack()
    r = Redaction((_word_box(vdoc, 0, SECRET),))
    stack.push(AddAnnotationCommand(vdoc, 0, r))
    assert vdoc.page_annotations(0) == (r,)
    stack.undo()
    assert vdoc.page_annotations(0) == ()
    stack.redo()
    assert vdoc.page_annotations(0) == (r,)


def test_remove_redaction_undo_redo(vdoc):
    stack = QUndoStack()
    r = Redaction((_word_box(vdoc, 0, SECRET),))
    vdoc.add_annotation(0, r)
    stack.push(RemoveAnnotationCommand(vdoc, 0, r))
    assert vdoc.page_annotations(0) == ()
    stack.undo()
    assert vdoc.page_annotations(0) == (r,)


def test_redaction_snapshot_roundtrips(vdoc):
    r = Redaction((_word_box(vdoc, 0, SECRET),))
    vdoc.add_annotation(0, r)
    snap = vdoc.snapshot()
    vdoc.set_annotations(0, ())
    vdoc.restore(snap)
    assert vdoc.page_annotations(0) == (r,)


def test_the_engine_refuses_a_document_with_marks(vdoc, tmp_path):
    """Only ``RedactedCopy`` applies marks. A file with the marks gone and the words still there must never be
    written."""
    vdoc.add_annotation(0, Redaction((_word_box(vdoc, 0, SECRET),)))
    with pytest.raises(ValueError, match="redaction marks that are not applied"):
        PyMuPDFEngine().materialize(vdoc, str(tmp_path / "out.pdf"))
    assert not (tmp_path / "out.pdf").exists()


def test_has_redactions(vdoc):
    assert vdoc.has_redactions() is False
    vdoc.add_annotation(0, Redaction((_word_box(vdoc, 0, SECRET),)))
    assert vdoc.has_redactions() is True
