"""Files that the app writes with its marks applied, and its marks over pages and thumbnails (M216.3)."""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from app import PdfApp
from klarpdf.model import redacted_copy
from klarpdf.model.page_edits import Highlight, Redaction, TextBox
from klarpdf.model.redacted_copy import as_saved
from klarpdf.model.redaction_checks import Fault
from store.settings import Settings
from ui.reduce_dialog import ReduceSizeDialog

#: Over the text box below.
MARK = (60, 190, 330, 250)


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    """A file that a password opens, with a text box and a mark over it on page 2."""
    doc = fitz.open()
    for number in (1, 2):
        doc.new_page().insert_text((72, 100), f"Page {number}")
    doc.save(tmp_path / "source.pdf", encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="open", owner_pw="own")
    qapp.settings = Settings(tmp_path / "settings.json")
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *_asked, **_more: ("open", True)))
    window = qapp.open_document(str(tmp_path / "source.pdf"))
    window._add_annotation(1, TextBox((72, 200, 320, 240), "SECRET"))
    window._add_annotation(1, Redaction((MARK,)))
    yield window
    window.undo_stack.setClean()
    window.close()


@pytest.fixture
def out(tmp_path, monkeypatch):
    """Where the next save or export goes, in a folder with nothing else."""
    folder = tmp_path / "out"
    folder.mkdir()
    out = folder / "out.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *_asked, **_more: (str(out), "")))
    monkeypatch.setattr(QMessageBox, "warning", lambda *_asked, **_more: QMessageBox.StandardButton.Save)
    monkeypatch.setattr(QMessageBox, "information", lambda *_asked, **_more: None)
    monkeypatch.setattr(ReduceSizeDialog, "exec", lambda _dialog: True)
    return out


def reads(path):
    with fitz.open(path) as doc:
        assert doc.authenticate("open")
        return " ".join("".join(page.get_text() for page in doc.pages()).split())


@pytest.mark.parametrize(("export", "text"), [
    ("_export_flattened_pdf", "Page 1 Page 2"), ("_export_reduced_pdf", "Page 1 Page 2"),
    ("_export_selected_pages", "Page 2")])
def test_an_export_has_the_marks_applied(win, out, export, text):
    """The mark covers something that only the app holds. The window keeps both."""
    win.view.goto_page(1)
    getattr(win, export)()
    assert reads(out) == text
    assert [path.name for path in out.parent.iterdir()] == ["out.pdf"]
    assert win.vdoc.has_redactions() and len(win.vdoc.page_annotations(1)) == 2


@pytest.mark.parametrize("write", ["save_as", "_export_flattened_pdf"])
def test_nothing_is_written_when_a_check_finds_something(win, out, write, monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _window, _title, text: said.append(text))
    monkeypatch.setattr(redacted_copy, "faults_in", lambda *_asked: [Fault("text under a mark", 1)])
    getattr(win, write)()
    assert "Page 2: there is still text under a mark." in said[0]
    assert not list(out.parent.iterdir()) and win.vdoc.has_redactions()


def test_a_mark_lies_on_top_of_everything(win):
    """A right-click on the mark is about the mark, also where a later highlight has the same place."""
    mark = win.vdoc.page_annotations(1)[1]
    win._add_annotation(1, Highlight((MARK,)))
    on_page = win.view.scene_rect_for_box(1, MARK)
    assert win.view.annotations.annotation_at(on_page.center()) == (1, mark)


def test_a_mark_on_a_thumbnail(win):
    """On a page that is turned, and cropped a moment ago, each mark is where a save paints it. One is at an angle."""
    slanted = (80, 300), (200, 400), (60, 330), (180, 430)
    win.vdoc.add_annotation(1, Redaction(((60, 300, 200, 430),), outlines=(slanted,)))
    win.vdoc.set_crop([1], (40, 60, 500, 600))
    win.vdoc.rotate_pages([1], 90)
    win.thumbs.populate()
    win.thumbs._ensure_rendered(1)
    icon = win.thumbs.item(1).icon()
    shown = icon.pixmap(icon.availableSizes()[0]).toImage().convertToFormat(QImage.Format.Format_Grayscale8)
    saved = as_saved(win.vdoc)
    zoom = shown.width() / saved[1].rect.width
    right = saved[1].get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY)
    dark = [(x, y) for x in range(right.width) for y in range(right.height) if right.pixel(x, y)[0] < 128]
    wrong = [at for at in dark if shown.pixelColor(*at).red() >= 128]
    assert len(dark) > 1000 and len(wrong) < len(dark) / 50
    beside = fitz.Point(65 - 40, 305 - 60) * saved[1].rotation_matrix * zoom   # in the box around the slanted one
    assert shown.pixelColor(int(beside.x), int(beside.y)).red() >= 128
