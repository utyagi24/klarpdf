"""The window of File ▸ Export ▸ Sanitized PDF… while it works, and when something goes wrong (M219.3). What it shows
and writes has the functional cases in ``functional_tests/cases/SANITIZE.md``."""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFileDialog, QLabel, QMessageBox
from shiboken6 import isValid

from app import PdfApp
from klarpdf.model import sanitized_copy
from klarpdf.model.hidden_data import NeedsFlatten
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from klarpdf.model.sanitized_copy import Sanitized, SanitizedCopy
from store.settings import Settings
from tests.built_pdf import sealed_pdf
from ui import sanitize_window
from ui.sanitize_window import AfterSanitize, SanitizeWindow, summary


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
    monkeypatch.setattr(sanitize_window, "_A_MOMENT", -1)   # Qt has a turn at every step
    for one in (SanitizeWindow, AfterSanitize):   # it locks every document, and here it would wait for ever
        monkeypatch.setattr(one, "exec", None)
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


def opened(win, new_file):
    window = SanitizeWindow(win, win.vdoc, win.view.shown_place, lambda make: win._put_in_place(str(new_file), make))
    window.open()
    return window


def cancel_when(window, part):
    """Click Cancel once the bar is past ``part`` of a hundred."""
    button = window.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Cancel)
    window._bar.valueChanged.connect(lambda now: now > part and QTimer.singleShot(0, button.click))


@pytest.mark.parametrize(("while_it", "part", "less_than"), [
    ("reads", 30, 100), ("writes", 5, 33), ("writes", 60, 100)]
)
def test_cancel_while_it_works(win, new_file, while_it, part, less_than, monkeypatch):
    """It stops there. A file with the name stays as it was, and no message says that something failed. The window goes
    when the work has ended, and not before: Qt still works in it."""
    copies, failed, there = [], [], []
    step = SanitizeWindow._step

    def stepped(window, part):
        try:
            step(window, part)
        finally:
            there.append(isValid(window))

    monkeypatch.setattr(SanitizeWindow, "_step", stepped)
    close = SanitizedCopy.close
    monkeypatch.setattr(SanitizedCopy, "close", lambda copy: copies.append(copy) or close(copy))
    monkeypatch.setattr(QMessageBox, "critical", lambda *said: failed.append(said))
    window = opened(win, new_file)
    if while_it == "writes":
        QApplication.processEvents()
    cancel_when(window, part)
    if while_it == "writes":
        window._go_on.click()
    else:
        QApplication.processEvents()
        assert not window._found.topLevelItemCount()
    assert not window.isVisible() and window._bar.value() < less_than and window.sanitized is None
    assert [one.read_text() for one in new_file.parent.iterdir()] == ["as it was"]
    assert not failed and len(copies) == (while_it == "writes")
    assert all(there)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(window)


def test_a_check_fails(win, new_file, monkeypatch):
    """The window stays, with the ticks as the reader left them. The next try works. Then the window goes, and the
    message after it locks only its own document."""
    failed = []
    monkeypatch.setattr(QMessageBox, "critical", lambda on, _title, text: failed.append((on, text)))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_asked: (str(new_file), ""))
    win._export_sanitized_pdf()
    window = win.findChild(SanitizeWindow)
    QApplication.processEvents()
    dict(window._kinds())["properties"].setCheckState(0, Qt.CheckState.Unchecked)
    with monkeypatch.context() as patched:
        patched.setattr(sanitized_copy, "remove", lambda *_asked: None)
        window._go_on.click()
    [(on, text)] = failed
    assert on is window and "White 1" in text and text.endswith("Nothing was saved.") and "checked the new file" in text
    assert new_file.read_text() == "as it was" and window.isVisible()
    bar = []
    window._bar.valueChanged.connect(bar.append)
    window._go_on.click()
    assert bar == [0, 11, 22, 33, 56, 78]   # it moves on with each page, and never back
    assert not window.isVisible() and {thing.kind for thing in window.sanitized.still} == {"properties"}
    with fitz.open(new_file) as doc:
        assert doc.metadata["title"] == "Plan" and not doc[0].get_text().strip()
    after = win.findChild(AfterSanitize)
    assert after.isVisible() and after.windowModality() == Qt.WindowModality.WindowModal
    after.close()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(window)


def test_the_pages_are_laid_out_again(win, new_file):
    """The outline comes back, at the new size. Another screen can do that while the window is open."""
    window = opened(win, new_file)
    QApplication.processEvents()
    window._found.setCurrentItem(dict(window._kinds())["hidden_text"].child(0))
    [before] = [item.boundingRect().width() for item in win.view.shown_place._items]
    win.view.set_zoom(2 * win.view.zoom)
    [item] = win.view.shown_place._items
    assert item.scene() is win.view.scene() and item.boundingRect().width() > 1.8 * before
    window.reject()
    assert item.scene() is None


def test_a_file_that_it_cannot_read(win, new_file, monkeypatch):
    """There is nothing to agree to."""
    monkeypatch.setattr(sanitize_window, "SanitizedCopy", lambda *_asked: 1 / 0)
    window = SanitizeWindow(win, win.vdoc, win.view.shown_place, lambda make: None)
    with pytest.raises(ZeroDivisionError):
        window._read()
    assert not window._go_on.isEnabled()
    assert "KlarPDF could not read all of the document, so it cannot sanitize it." in [
        label.text() for label in window.findChildren(QLabel)]


def test_which_questions_a_text_box_waits_for(qapp, win, tmp_path):
    """While it is being typed, a click beside it does not finish it when a question locks its document."""
    fitz.open(win.vdoc.path).save(tmp_path / "other.pdf")
    other = qapp.open_document(str(tmp_path / "other.pdf"))
    for on, locks, waits in ((win, Qt.WindowModality.WindowModal, True), (other, Qt.WindowModality.WindowModal, False),
                             (other, Qt.WindowModality.ApplicationModal, True)):
        question = QDialog(on)
        question.setWindowModality(locks)
        question.show()
        assert win.view.annotations._waits_for_an_answer() == waits
        question.close()
    other.close()


def test_an_answer_that_is_still_being_typed(win, monkeypatch):
    """It is in the document before the window opens. On some systems the keyboard leaves the field only later."""
    seen = []
    monkeypatch.setattr(SanitizeWindow, "open", lambda _window: seen.append(win.vdoc.field_value("boat")))
    win.view.form.handle_press(win.view.scene_rect_for_box(0, (72, 200, 272, 220)).center())
    win.view.form._editor.setText("Northern Light")
    win._export_sanitized_pdf()
    assert seen == ["Northern Light"]


def test_a_file_that_adobe_sealed(qapp, win, new_file, tmp_path):
    """Nobody signed it by name."""
    sealed = qapp.open_document(sealed_pdf(tmp_path))
    window = opened(sealed, new_file)
    QApplication.processEvents()
    assert window._signed.text().startswith("Adobe signed this file, so that Adobe Reader can save the form.")
    window._go_on.click()
    assert f"Signature removed: {ADOBES_SEAL}" in list(summary(window.sanitized))
    sealed.close()


def test_what_the_message_says_of_two_signatures_and_many_fields():
    many = tuple(NeedsFlatten("form field", f"f{n}", (n,)) for n in range(7))
    boxes = (NeedsFlatten("text box", "Two\nlines", (0, 2)),)
    assert list(summary(Sanitized((), (), ("Edda Varn", ""), False, (*many, *boxes)))) == [
        "Nothing was removed.",
        "Signatures removed: Edda Varn and no name",
        "7 form fields show something else than they hold: “f0” on page 1, “f1” on page 2, “f2” on page 3, “f3” on "
        "page 4, “f4” on page 5 and 2 others. 1 text box shows only in part: “Two lines” on pages 1 and 3. To keep "
        "only what shows, use Flattened PDF first, and sanitize the file that it writes."]
