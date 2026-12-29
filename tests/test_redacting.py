"""Files that the app writes with its marks applied, what it says after, and its marks over pages and thumbnails
(M216.3, M216.5)."""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QLabel, QListWidget, QMessageBox

from app import PdfApp
from klarpdf.model import flattened_copy, redacted_copy
from klarpdf.model.flattened_copy import Flattened, Thing
from klarpdf.model.page_edits import Highlight, Redaction, Searched, TextBox
from klarpdf.model.redacted_copy import as_saved
from klarpdf.model.redaction_checks import Fault
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from store.settings import Settings
from tests.built_pdf import sealed_pdf
from ui.flatten_message import summary
from ui.redaction_message import AfterExport
from ui.redaction_question import RedactionQuestion
from ui.reduce_dialog import ReduceSizeDialog
from viewer import search
from viewer.redacting import Done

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


def groups(places):
    """The headings of a list, each with its rows."""
    tops = [places.topLevelItem(row) for row in range(places.topLevelItemCount())]
    return {top.text(0): [top.child(row).text(0) for row in range(top.childCount())] for top in tops}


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

    win._say_applied(Done(1, 0, ((0, MARK),), (Searched("SECRET"), Searched("Page"))), str(out))
    shape = "1 drawn shape was left whole, because it crosses the edge of a mark"
    assert groups(agree[-1]._stays) == {shape: ["p. 1  A drawn shape"], "\u201cSECRET\u201d\nnothing is left": [],
                                        "\u201cPage\u201d\nmatches with no mark (1)": ["p. 1  Page 2"]}
    assert not any(row.text(1) for rows in agree[-1]._stays._rows.values() for row in rows)


def test_an_export_asks_only_about_its_own_pages(qapp, out, agree, tmp_path):
    """Another program's mark is on page 2."""
    doc = fitz.open()
    for number in (1, 2):
        doc.new_page().insert_text((72, 100), f"Page {number}")
    page = doc[1]
    page.add_redact_annot(MARK)
    doc.save(tmp_path / "marked.pdf")
    window = qapp.open_document(str(tmp_path / "marked.pdf"))
    window._export_selected_pages()
    assert out.exists() and not agree
    window.view.goto_page(1)
    window._export_selected_pages()
    assert [one.windowTitle() for one in agree] == ["Apply redactions?", "Redactions applied"]
    window.close()


@pytest.mark.parametrize(("write", "stopped_by"), [
    ("save_as", "a check"), ("save_as", "the reader"), ("_export_flattened_pdf", "a check"),
    ("_export_flattened_pdf", "the check of the flattened file"), ("_export_flattened_pdf", "the reader")])
def test_nothing_is_written(win, out, write, stopped_by, monkeypatch):
    """In Save As, the check stops a save to the other name that the reader chose in the question. KlarPDF does not ask
    for one more."""
    said = []

    def show(_window, _title, text):
        assert not said
        said.append(text)

    monkeypatch.setattr(QMessageBox, "critical", show)
    if stopped_by == "a check":
        if write == "save_as":
            monkeypatch.setattr(RedactionQuestion, "exec", lambda _question: RedactionQuestion.ELSEWHERE)
        monkeypatch.setattr(redacted_copy, "faults_in", lambda *_asked: [Fault("text under a mark", 1)])
    elif stopped_by == "the check of the flattened file":
        monkeypatch.setattr(flattened_copy, "faults_in_file", lambda *_asked: [Fault("text under a mark", 1)])
    else:
        monkeypatch.setattr(RedactionQuestion, "exec", lambda _question: QDialog.DialogCode.Rejected)
    assert not getattr(win, write)()
    assert [("Page 2: there is still text under a mark." in one, "Nothing was saved." in one) for one in said] == [
        (True, True)] * (stopped_by != "the reader")
    assert not list(out.parent.iterdir()) and win.vdoc.has_redactions()


# ---- the message ------------------------------------------------------------------------------------------


def test_what_ends_the_message(win, out):
    """It is about the file that was saved. A mark changes nothing in it, and any other edit does."""
    panel = win.redact_panel
    panel.words.setText("Page")
    panel._search_button.click()
    panel._none_button.click()
    assert win.save_as()
    panel.show_done(Done(1, 2, ((0, MARK),), (Searched("Page"),)), show=True)
    applied = "1 mark was applied, and 2 marks that were there before."
    still = {"1 drawn shape was left whole, because it crosses the edge of a mark": ["p. 1  A drawn shape"],
             "\u201cPage\u201d\nmatches with no mark (2)": ["p. 1  Page 1", "p. 2  Page 2"]}
    assert applied in says(panel) and groups(panel._stays) == still
    panel._stays.placeClicked.emit(panel.finds.after_save.reports[0])
    assert panel.finds._items[panel.finds.after_save.reports[0]][0].scene() is win.view.scene()
    win._add_annotation(0, Redaction((MARK,)))
    assert "Marks (1)" == panel._marks_part.heading.text() and not panel._applied.isVisibleTo(panel)
    assert groups(panel._stays) == still
    win.undo_stack.undo()
    assert panel._applied.isVisibleTo(panel) and groups(panel._stays) == still
    win._add_annotation(1, Highlight((MARK,)))
    assert not panel._applied.isVisibleTo(panel) and not panel.finds._items
    assert groups(panel._stays) == {} and panel._stays_part.heading.text() == "Stays in the file"


def test_the_open_file_is_flattened_with_its_marks(win, out, agree):
    """Flatten replaces it, so the window has no marks any more, and the question does not say that it keeps them.
    Nobody searched for the text that was marked, so the message does not say that it looks for words again."""
    out.write_bytes(b"")
    win.vdoc.path = str(out)
    win._export_flattened_pdf()
    question, message = agree
    asked = " ".join(says(question))
    assert "and replace out.pdf." in asked and "You cannot undo this afterwards." in asked
    assert says(message) == [
        "KlarPDF wrote out.pdf.", "Part of the pages now: 1 text box", "Redaction marks applied: 1",
        "KlarPDF checked the new file. Nothing that was under the marks is left on its pages."]
    assert not win.vdoc.has_redactions() and not win.undo_stack.canUndo() and reads(out) == "Page 1 Page 2"
    left_whole = AfterExport(win, Done(1, 0, ((0, MARK),), ()), str(out), "open", Flattened(marks=1))
    assert left_whole._stays.isVisibleTo(left_whole) and not message._stays.isVisibleTo(message)


def test_a_file_that_adobe_sealed_is_flattened(qapp, win, out, agree, tmp_path):
    """The seal goes, as a signature does, and nobody signed it by name."""
    window = qapp.open_document(sealed_pdf(tmp_path))
    window._export_flattened_pdf()
    question, message = agree
    assert question.windowTitle() == "Flatten the file?"
    assert rows(question)[1:] == [f"File  {ADOBES_SEAL}"]
    assert f"Signature removed: {ADOBES_SEAL}" in says(message)
    window.close()


def test_what_the_summary_says_of_one_file_and_of_two_signatures():
    one = Thing("paperclip", "load.csv", (0,))
    assert list(summary(Flattened(files=(one,), signed_by=("Edda Varn", "")))) == [
        "Files moved: 1. It is attached to the whole document now.", "Signatures removed: Edda Varn and no name"]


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
    assert win.redact_panel.isVisibleTo(win) and "1 mark was applied." in says(win.redact_panel)


def test_a_search_in_an_exported_file_that_fails_says_so(win, out, agree, monkeypatch):
    """Or the reader would take what is missing in the window for gone. That the panel says so is in
    ``test_redact_panel.py``."""
    win.redact_panel.words.setText("Page")
    win.redact_panel._search_button.click()
    win.redact_panel._mark_button.click()
    monkeypatch.setattr(search, "SEARCH_IN_STEPS", True)
    monkeypatch.setattr(AfterExport, "exec", lambda one: agree.append(one) or 0)
    win._export_flattened_pdf()
    _question, after = agree
    assert "Looking for the words again\u2026" in says(after)
    monkeypatch.setattr("klarpdf.model.reports.RedactionSearch.on_page", lambda *_: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        after._step()
    after._step()
    assert any(text.startswith("KlarPDF could not look for all the words again.") for text in says(after))
    after.reject()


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
