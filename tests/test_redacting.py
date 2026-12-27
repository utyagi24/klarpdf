"""Files that the app writes with its marks applied, what it says after, and its marks over pages and thumbnails
(M216.3, M216.5)."""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QLabel, QListWidget, QMessageBox

from app import PdfApp
from klarpdf.model import redacted_copy
from klarpdf.model.page_edits import Highlight, Redaction, TextBox
from klarpdf.model.redacted_copy import as_saved
from klarpdf.model.redaction_checks import Fault
from store.settings import Settings
from ui.redaction_question import RedactionQuestion
from ui.reduce_dialog import ReduceSizeDialog
from viewer import search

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
def out(tmp_path, monkeypatch, agree):
    """Where the next save or export goes, in a folder with nothing else."""
    folder = tmp_path / "out"
    folder.mkdir()
    out = folder / "out.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *_asked, **_more: (str(out), "")))
    monkeypatch.setattr(QMessageBox, "information", lambda *_asked, **_more: None)
    monkeypatch.setattr(ReduceSizeDialog, "exec", lambda _dialog: True)
    return out


def reads(path):
    with fitz.open(path) as doc:
        assert doc.authenticate("open")
        return " ".join("".join(page.get_text() for page in doc.pages()).split())


def rows(widget):
    return [listed.item(row).text() for listed in widget.findChildren(QListWidget) for row in range(listed.count())]


def says(widget):
    return [label.text() for label in widget.findChildren(QLabel) if label.text()]


def test_an_export_of_a_page_with_marks(win, out, agree):
    """The mark covers something that only the app holds, and the window keeps both. The question has the page's number
    in the window. The message has to open the new file, which has the password."""
    win.view.goto_page(1)
    win._export_selected_pages()
    assert reads(out) == "Page 2" and [path.name for path in out.parent.iterdir()] == ["out.pdf"]
    assert win.vdoc.has_redactions() and len(win.vdoc.page_annotations(1)) == 2
    question, message = agree
    assert "p. 2  text box \u201cSECRET\u201d" in rows(question)
    assert "1 mark was applied." in says(message)


@pytest.mark.parametrize("write", ["save_as", "_export_flattened_pdf"])
@pytest.mark.parametrize("stopped_by", ["a check", "the reader"])
def test_nothing_is_written(win, out, write, stopped_by, monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _window, _title, text: said.append(text))
    if stopped_by == "a check":
        monkeypatch.setattr(redacted_copy, "faults_in", lambda *_asked: [Fault("text under a mark", 1)])
    else:
        monkeypatch.setattr(RedactionQuestion, "exec", lambda _question: QDialog.DialogCode.Rejected)
    assert not getattr(win, write)()
    assert ["Page 2: there is still text under a mark." in one for one in said] == [True] * (stopped_by == "a check")
    assert not list(out.parent.iterdir()) and win.vdoc.has_redactions()


# ---- the message ------------------------------------------------------------------------------------------


@pytest.fixture
def saved(win, out):
    """The window after a save. "Page" was searched for, and the match on page 1 has no mark."""
    win.redact_panel.words.setText("Page")
    win.redact_panel._search_button.click()
    win.redact_panel._matches.item(0).setCheckState(Qt.CheckState.Unchecked)
    win.redact_panel._mark_button.click()
    assert win.save_as()
    return win


def test_what_ends_the_message(saved):
    """It is about the file that was saved. A mark changes nothing in it, and any other edit does."""
    panel = saved.redact_panel
    assert rows(panel.message) == ["“Page”: 1 match with no mark.", "p. 1  Page 1"]
    panel.message._left.itemClicked.emit(panel.message._left.item(1))
    [item] = panel.finds._items[panel.finds._pointed[0]]
    assert item.scene() is saved.view.scene() and saved.view.current_page == 0
    saved._add_annotation(0, Redaction((MARK,)))
    assert panel.message.about is not None
    saved._add_annotation(0, Highlight((MARK,)))
    assert panel.message.about is None and "changed" in panel._found.text()
    assert not panel.finds._items


def test_another_search_takes_the_place_of_the_message(saved):
    saved.redact_panel._search_button.click()
    assert saved.redact_panel.message.about is None and len(saved.redact_panel.finds.matches) == 1


def test_a_save_that_closes_the_window_has_its_message_in_a_window(win, out, agree, monkeypatch):
    """Or nobody would see it."""
    monkeypatch.setattr(win, "_confirm_discard", lambda: QMessageBox.StandardButton.Save)
    win.vdoc.path = str(out)
    assert win.close()
    _question, after = agree
    assert after.windowTitle() == "Redactions applied" and "1 mark was applied." in says(after)


def test_in_full_screen_the_message_waits(win, out):
    win._enter_chromeless(slideshow=False)
    assert win.save_as() and not win.redact_panel.isVisibleTo(win)
    win._exit_chromeless()
    assert win.redact_panel.isVisibleTo(win) and win.redact_panel.message.about is not None


def test_a_search_in_the_new_file_that_fails_says_so(win, out, monkeypatch):
    """Or the reader would take what is missing in the message for gone."""
    win.redact_panel.words.setText("Page")
    win.redact_panel._search_button.click()
    win.redact_panel._mark_button.click()
    monkeypatch.setattr(search, "SEARCH_IN_STEPS", True)
    assert win.save_as()
    said = win.redact_panel.message
    said._steps.stop()
    monkeypatch.setattr("klarpdf.model.reports.RedactionSearch.on_page", lambda *_: 1 / 0)
    assert "Looking for the words again…" in says(said)
    with pytest.raises(ZeroDivisionError):
        said._step()
    said._step()
    assert any(text.startswith("KlarPDF could not look for all the words again.") for text in says(said))


# ---- the marks in the window ------------------------------------------------------------------------------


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
