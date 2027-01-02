"""The Sanitize panel while it works, and when something goes wrong (M219.3, M219.6). What it shows
and writes has the functional cases in ``functional_tests/cases/SANITIZE.md``."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import main_window
from app import PdfApp
from klarpdf.model import sanitized_copy
from klarpdf.model.hidden_data import NeedsFlatten
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from klarpdf.model.sanitized_copy import Sanitized, SanitizedCopy
from store.settings import Settings
from tests.built_pdf import sealed_pdf
from ui import sanitize_panel
from ui.asking import dialog_of
from ui.redact_parts import WarningBox
from ui.sanitize_panel import about_differing, summary


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    """A file of three pages, each with a line in white letters, and a field on the first."""
    with fitz.open() as doc:
        for number in (1, 2, 3):
            doc.new_page().insert_text((72, 100), f"White {number}", color=(1, 1, 1))
        field = fitz.Widget()
        field.field_name, field.field_type, field.rect = "boat", fitz.PDF_WIDGET_TYPE_TEXT, fitz.Rect(72, 200, 272, 220)
        page = doc[0]
        page.add_widget(field)
        doc.set_metadata({"title": "Plan"})
        doc.save(tmp_path / "source.pdf")
    qapp.settings = Settings(tmp_path / "settings.json")
    monkeypatch.setattr(sanitize_panel, "_A_MOMENT", -1)   # Qt has a turn at every step
    window = qapp.open_document(str(tmp_path / "source.pdf"))
    yield window
    window.undo_stack.setClean()
    window.close()


@pytest.fixture
def new_file(tmp_path):
    """A file that is there already, in a folder with nothing else."""
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "new.pdf").write_text("as it was")
    return tmp_path / "out" / "new.pdf"


@pytest.fixture
def panel(win, new_file, answers):
    """Open, and about to read the pages. It writes to ``new_file``."""
    answers["Export Sanitized PDF"] = str(new_file)
    win._export_sanitized_pdf()
    return win.sanitize_panel


def once_past(panel, part, do):
    """``do`` something once the bar is past ``part`` of a hundred."""
    todo = [do]
    panel._bar.valueChanged.connect(lambda now: now > part and todo and QTimer.singleShot(0, todo.pop()))


def says(panel):
    return panel._says.text()


@pytest.mark.parametrize(("while_it", "part", "less_than"), [
    ("reads", 30, 100), ("writes", 5, 33), ("writes", 60, 100)]
)
def test_closed_while_it_works(win, new_file, panel, answers, while_it, part, less_than, monkeypatch):
    """It stops there. A file with the name stays as it was, and no message says that something failed. Open the panel
    again, and it has its list, with the ticks as they were."""
    answers["Sanitize is not finished"] = "Close"
    copies = []
    close = SanitizedCopy.close
    monkeypatch.setattr(SanitizedCopy, "close", lambda copy: copies.append(copy) or close(copy))
    if while_it == "writes":
        QApplication.processEvents()
        dict(panel._kinds())["properties"].setCheckState(0, Qt.CheckState.Unchecked)
    once_past(panel, part, panel.close)   # KlarPDF asks first, but only while it writes
    if while_it == "writes":
        panel._go_on.click()
    else:
        QApplication.processEvents()
    assert not panel.isVisible() and not panel._found.topLevelItemCount() and panel._bar.value() < less_than
    assert [one.read_text() for one in new_file.parent.iterdir()] == ["as it was"]
    assert len(copies) == len(answers.said) == (while_it == "writes")
    assert all("this panel" in text for text in answers.said)
    win._export_sanitized_pdf()
    QApplication.processEvents()
    ticks = {kind: row.checkState(0) == Qt.CheckState.Checked for kind, row in panel._kinds()}
    assert panel.is_ready() and ticks == {"hidden_text": True, "properties": while_it == "reads"}


def test_a_change_while_it_reads(win, panel):
    """It stops, and waits until the reader wants it to look again."""
    once_past(panel, 30, lambda: win._set_field_value("boat", "Northern Light"))
    QApplication.processEvents()
    assert says(panel) == "The document has changed." and not panel._found.topLevelItemCount()
    assert panel._again_button.isVisible() and not panel._bar.isVisible() and not panel._go_on.isEnabled()
    panel._again_button.click()
    QApplication.processEvents()
    assert panel.is_ready() and not panel._again_button.isVisible()


@pytest.mark.parametrize("replaces", [False, True])
def test_a_change_while_it_writes(win, new_file, panel, replaces, answers):
    """The new file holds the document as it was. When it replaces the one that is open, the change would be lost, so
    there is no new file."""
    if replaces:
        new_file = Path(win.vdoc.path)
        answers["Export Sanitized PDF"] = str(new_file)
    before = new_file.read_bytes()
    QApplication.processEvents()
    once_past(panel, 5, lambda: win._set_field_value("boat", "Northern Light"))
    panel._go_on.click()
    assert win.vdoc.field_value("boat") == "Northern Light" and win.undo_stack.canUndo()
    if replaces:
        assert new_file.read_bytes() == before and says(panel).endswith("KlarPDF stopped, and the file is as it was.")
        assert panel._again_button.isVisible() and not panel._bar.isVisible()
        return
    assert says(panel) == "KlarPDF wrote new.pdf."
    with fitz.open(new_file) as doc:
        page = doc[0]
        assert next(page.widgets()).field_value == "" and not page.get_text().strip()


def test_a_change_while_it_asks_for_the_name(win, new_file, panel, answers):
    """A text that was still being typed gets into the document then. The list is not about it."""
    QApplication.processEvents()
    answers["Export Sanitized PDF"] = lambda _window: win._set_field_value("boat", "Northern Light") or str(new_file)
    panel._go_on.click()
    assert new_file.read_text() == "as it was" and says(panel) == "The document has changed."


def test_the_file_is_read_again(win, panel):
    """Another program changed it, and nothing in the window differs."""
    QApplication.processEvents()
    assert panel.is_ready()
    win._reset_to_file(win.vdoc.path)
    assert says(panel) == "The document has changed." and not panel.is_ready()


@pytest.mark.parametrize("answer", ["Cancel", "Close"])
def test_the_document_is_closed_while_it_writes(win, new_file, panel, answer, answers):
    """KlarPDF asks first, because the new file would be missing."""
    answers["Sanitize is not finished"] = answer
    QApplication.processEvents()
    once_past(panel, 5, win.close)
    panel._go_on.click()
    assert win.isVisible() == (answer == "Cancel") and (new_file.read_bytes() == b"as it was") == (answer == "Close")


def test_the_file_is_finished_before_the_reader_answers(win, new_file, panel, answers):
    """KlarPDF writes on while it asks. The question goes then, and the document stays, with what the panel says."""
    answers["Sanitize is not finished"] = lambda _box: None
    QApplication.processEvents()
    once_past(panel, 5, win.close)
    panel._go_on.click()
    assert answers.said and dialog_of(win) is None and win.isVisible() and says(panel) == "KlarPDF wrote new.pdf."


def test_the_panel_stays_while_it_writes(win, new_file, panel, answers):
    """The reader chose Find and Redact, and then Cancel. So the file is written, and the panel says so. Find and Redact
    still comes back when the panel is closed, as before."""
    answers["Sanitize is not finished"] = "Cancel"
    win._back_to_redact = True
    shown = []
    QApplication.processEvents()
    once_past(panel, 5, lambda: (win._find_and_redact(), shown.append((panel.writes, win.redact_panel.isVisible()))))
    panel._go_on.click()
    assert shown == [(True, False)]
    assert panel.isVisible() and says(panel) == "KlarPDF wrote new.pdf." and new_file.read_bytes() != b"as it was"
    panel.close()
    assert win.redact_panel.isVisible()


def test_a_check_fails(win, new_file, panel, answers, monkeypatch):
    """The list comes back, with the ticks as the reader left them. The next try works."""
    QApplication.processEvents()
    dict(panel._kinds())["properties"].setCheckState(0, Qt.CheckState.Unchecked)
    answers["Export failed"] = "OK"
    with monkeypatch.context() as patched:
        patched.setattr(sanitized_copy, "remove", lambda *_asked: None)
        panel._go_on.click()
    [text] = answers.said
    assert "White 1" in text and text.endswith("Nothing was saved.") and "checked the new file" in text
    assert new_file.read_text() == "as it was"
    QApplication.processEvents()
    bar = []
    panel._bar.valueChanged.connect(bar.append)
    panel._go_on.click()
    assert bar == [0, 11, 22, 33, 56, 78]   # it moves on with each page, and never back
    assert panel._summary.text().endswith("\nDocument properties: 1")
    with fitz.open(new_file) as doc:
        assert doc.metadata["title"] == "Plan" and not doc[0].get_text().strip()


def test_the_new_file_does_not_get_its_name(panel, answers, monkeypatch):
    """Another program holds the file with that name. The list comes back."""
    def refused(*_asked):
        raise PermissionError

    monkeypatch.setattr(main_window, "atomic_replace", refused)
    answers["Export failed"] = "OK"
    QApplication.processEvents()
    panel._go_on.click()
    QApplication.processEvents()
    assert len(answers.said) == 1 and panel.is_ready() and not panel._bar.isVisible()


def test_the_outline_follows_the_page(win, panel):
    """It is there again at the new size when the pages are laid out again. Full Screen takes it away with the panel. A
    click on the same finding shows it once more."""
    QApplication.processEvents()
    panel._found.setCurrentItem(dict(panel._kinds())["hidden_text"].child(0))
    [before] = [item.boundingRect().width() for item in win.view.shown_place._items]
    win.view.set_zoom(2 * win.view.zoom)
    [item] = win.view.shown_place._items
    assert item.scene() is win.view.scene() and item.boundingRect().width() > 1.8 * before
    win.view.goto_page(2)
    row = panel._found.visualItemRect(panel._found.currentItem()).center()
    QTest.mouseClick(panel._found.viewport(), Qt.MouseButton.LeftButton, pos=row)
    assert win.view.current_page == 0
    [item] = win.view.shown_place._items
    win._enter_chromeless(slideshow=False)
    assert item.scene() is None and not panel.isVisible()
    win._exit_chromeless()
    assert panel.isVisible() and panel.is_ready() and panel._found.currentItem() is None


def test_which_panel_is_open(win):
    """Sanitize and Find and Redact are never both open. The find bar and Find and Redact are not either."""
    win._find_and_redact()
    win._export_sanitized_pdf()
    win._find_and_redact()
    assert win.redact_panel.isVisible() and not win.sanitize_panel.isVisible()
    win._export_sanitized_pdf()
    win.find_bar.show_bar()
    win.sanitize_panel.close()
    assert win.find_bar.isVisible() and not win.redact_panel.isVisible()


def test_a_file_that_it_cannot_read(win, monkeypatch):
    """There is nothing to agree to."""
    monkeypatch.setattr(sanitize_panel, "SanitizedCopy", lambda *_asked: 1 / 0)
    panel = win.sanitize_panel
    monkeypatch.setattr(panel, "_look", lambda: None)
    win._export_sanitized_pdf()
    with pytest.raises(ZeroDivisionError):
        panel._read(sanitize_panel._Work(None), lambda _part: None)
    assert not panel._go_on.isEnabled()
    assert says(panel) == "KlarPDF could not read all of the document, so it cannot sanitize it."


def test_which_questions_a_text_box_waits_for(qapp, win, tmp_path):
    """While it is being typed, a click beside it does not finish it when a question locks its document."""
    fitz.open(win.vdoc.path).save(tmp_path / "other.pdf")
    other = qapp.open_document(str(tmp_path / "other.pdf"))
    for on, waits in ((win, True), (other, False)):
        question = QDialog(on)
        question.open()
        assert win.view.annotations._bar_is_interacting() == waits
        question.close()
    other.close()


def test_an_answer_that_is_still_being_typed(win):
    """It is in the document before KlarPDF reads it. On some systems the keyboard leaves the field only later."""
    win.view.form.handle_press(win.view.scene_rect_for_box(0, (72, 200, 272, 220)).center())
    win.view.form._editor.setText("Northern Light")
    win._export_sanitized_pdf()
    assert win.vdoc.field_value("boat") == "Northern Light" and win.sanitize_panel._work is not None


def test_a_file_that_adobe_sealed(qapp, panel, tmp_path):
    """Nobody signed it by name."""
    sealed = qapp.open_document(sealed_pdf(tmp_path))
    sealed._export_sanitized_pdf()
    QApplication.processEvents()
    panel = sealed.sanitize_panel
    assert panel._signed.text().startswith("Adobe signed this file, so that Adobe Reader can save the form.")
    panel._go_on.click()
    assert f"Signature removed: {ADOBES_SEAL}" in panel._summary.text()
    sealed.close()


def test_what_the_message_says_of_two_signatures_and_many_fields():
    many = tuple(NeedsFlatten("form field", f"f{n}", (n,)) for n in range(7))
    boxes = (NeedsFlatten("text box", "Two\nlines", (0, 2)),)
    assert list(summary(Sanitized((), (), ("Edda Varn", ""), False))) == [
        "Nothing was removed.", "Signatures removed: Edda Varn and no name"]
    assert about_differing((*many, *boxes)) == (
        "7 form fields show something else than they hold: “f0” on page 1, “f1” on page 2, “f2” on page 3, “f3” on "
        "page 4, “f4” on page 5 and 2 others. 1 text box shows only in part: “Two lines” on pages 1 and 3. To keep "
        "only what shows, use Flattened PDF first, and sanitize the file that it writes.")


def test_a_warning_can_be_read_in_a_dark_theme(qapp):
    """The letters are light there, so the ground has to be dark. It still has a colour."""
    box, theme = WarningBox(), QPalette()
    theme.setColor(QPalette.ColorRole.WindowText, QColor("#f0f0f0"))
    box.setPalette(theme)
    box.resize(200, 60)
    ground = box.grab().toImage().pixelColor(100, 50)
    assert ground.lightnessF() < 0.3 and ground.hsvSaturationF() > 0.5
