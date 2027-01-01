"""Files that the app writes with its marks applied, what it says after, and its marks over pages and thumbnails
(M216.3, M216.5)."""

from __future__ import annotations

import shutil

import pymupdf as fitz
import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLabel, QListWidget, QMessageBox

from app import PdfApp
from klarpdf.model import flattened_copy, redacted_copy
from klarpdf.model.content_marks import Stamp
from klarpdf.model.flattened_copy import Flattened, Thing
from klarpdf.model.page_edits import Highlight, Redaction, Searched, TextBox
from klarpdf.model.redacted_copy import RedactedCopy
from klarpdf.model.redaction_checks import Fault
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from klarpdf.util.paths import normalize_path
from store.settings import Settings
from tests.built_pdf import sealed_pdf
from ui.flatten_message import summary
from ui.redaction_message import AfterClosing
from ui.redaction_question import RedactionQuestion
from ui.reduce_dialog import ReduceSizeDialog
from viewer import search
from viewer.edited_page import marks_not_applied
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
def out(tmp_path, monkeypatch, answers, agree):
    """Where the next save or export goes, in a folder with nothing else."""
    folder = tmp_path / "out"
    folder.mkdir()
    out = folder / "out.pdf"
    answers["Save PDF As"] = str(out)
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


def test_the_marks_of_a_folded_list(qapp, win, tmp_path, monkeypatch):
    """The window about the marks shows the list of them, also when the reader has folded it. Another program has
    written a mark into the page's own list, so the mark has no number (#677)."""
    path = tmp_path / "listed.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        doc.xref_set_key(page.xref, "Annots", "[<</Type/Annot/Subtype/Redact/Rect[60 190 330 250]>>]")
        doc.save(path)
    said = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: said.append(box.text()))
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: box.defaultButton())
    listed = qapp.open_document(str(path))
    assert marks_not_applied(listed.view) == 1
    listed.close()
    win.redact_panel.open()
    part = win.redact_panel._marks_part
    part.heading.click()
    assert not win.redact_panel._marks.isVisibleTo(part)
    win._print()
    assert said == ["This document has 1 redaction mark that is not applied."]
    assert win.redact_panel._marks.isVisibleTo(part)


@pytest.mark.parametrize(("write", "stopped_by"), [
    ("save_as", "a check"), ("save_as", "the reader"), ("_export_flattened_pdf", "a check")])
def test_nothing_is_written(win, out, write, stopped_by, monkeypatch, answers):
    """In Save As, the check stops a save to the other name that the reader chose in the question. KlarPDF does not ask
    for one more."""
    answers["Save failed"] = answers["Export failed"] = "OK"
    if write != "save_as":
        win.undo_stack.undo()   # the mark, which comes before every export
        monkeypatch.setattr(flattened_copy, "faults_in_file", lambda *_asked: [Fault("text under a mark", 1)])
    elif stopped_by == "a check":
        answers["Apply redactions?"] = RedactionQuestion.ELSEWHERE
        monkeypatch.setattr(redacted_copy, "faults_in", lambda *_asked: [Fault("text under a mark", 1)])
    else:
        answers["Apply redactions?"] = "Cancel"
    assert not getattr(win, write)()
    said = [box.text() for box in answers.asked if isinstance(box, QMessageBox)]
    assert [("Page 2: there is still text under a mark." in one, "Nothing was saved." in one) for one in said] == [
        (True, True)] * (stopped_by != "the reader")
    assert not list(out.parent.iterdir()) and win.vdoc.has_redactions() == (write == "save_as")


@pytest.mark.parametrize("title", ["Apply redactions?", "Bake stamps into the pages?"])
def test_another_window_opens_the_file_while_klarpdf_asks(qapp, win, out, answers, title):
    """KlarPDF looks again after the answer. Or it would have two windows for one file (M240.1)."""
    if title != "Apply redactions?":
        win.undo_stack.undo()   # the mark
        win._add_annotation(0, Stamp("DRAFT", (72, 200, 320, 240)))
    shutil.copy(win.vdoc.path, out)
    before, others = out.read_bytes(), []
    answers[title] = lambda box: others.append(qapp.open_document(str(out))) or (
        "Apply and Save" if title == "Apply redactions?" else "Save")
    answers["The file is open"] = "OK"
    assert win._app.window_for_key(normalize_path(str(out))) is None and win.save_as() is False
    assert out.read_bytes() == before and not win.undo_stack.isClean()
    others[0].close()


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
    assert [*groups(panel._stays)] == ["\u201cPage\u201d\nmatches with no mark (2)"]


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


def test_a_save_that_closes_the_window_has_its_message_in_a_window(win, out, agree, answers):
    """Or nobody would see it. It opens the new file, which has the password, and makes the searches again."""
    answers["Unsaved changes"] = "Save"
    win.vdoc.path = str(out)
    assert win.close()
    _question, after = agree
    assert after.windowTitle() == "Redactions applied" and "1 mark was applied." in says(after)
    assert not after._stays.isVisibleTo(after)
    after = AfterClosing(win, Done(1, 0, (), (Searched("SECRET"),)), str(out), "open")
    assert not after._stays.isVisibleTo(after), "the word is gone, so there is no list"
    after = AfterClosing(win, Done(1, 0, ((0, MARK),), (Searched("SECRET"), Searched("Page"))), str(out), "open")
    assert after._stays.isVisibleTo(after)
    shape = "1 drawn shape was left whole, because it crosses the edge of a mark"
    assert groups(after._stays) == {shape: ["p. 1  A drawn shape"],
                                    "\u201cPage\u201d\nmatches with no mark (2)": ["p. 1  Page 1", "p. 2  Page 2"]}
    assert not any(row.text(1) for rows in after._stays._rows.values() for row in rows)


def test_in_full_screen_the_message_waits(win, out):
    win._enter_chromeless(slideshow=False)
    assert win.save_as() and not win.redact_panel.isVisibleTo(win)
    win._exit_chromeless()
    assert win.redact_panel.isVisibleTo(win) and "1 mark was applied." in says(win.redact_panel)


def test_a_search_in_the_new_file_that_fails_says_so(win, out, monkeypatch):
    """Or the reader would take what is missing in the window for gone. That the panel says so is in
    ``test_redact_panel.py``."""
    assert win.save_as()
    monkeypatch.setattr(search, "SEARCH_IN_STEPS", True)
    after = AfterClosing(win, Done(1, 0, (), (Searched("Page"),)), str(out), "open")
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
    saved = RedactedCopy(win.vdoc).doc
    zoom = shown.width() / saved[1].rect.width
    right = saved[1].get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY)
    dark = [(x, y) for x in range(right.width) for y in range(right.height) if right.pixel(x, y)[0] < 128]
    wrong = [at for at in dark if shown.pixelColor(*at).red() >= 128]
    assert len(dark) > 1000 and len(wrong) < len(dark) / 50
    beside = fitz.Point(65 - 40, 305 - 60) * saved[1].rotation_matrix * zoom   # in the box around the slanted one
    assert shown.pixelColor(int(beside.x), int(beside.y)).red() >= 128
