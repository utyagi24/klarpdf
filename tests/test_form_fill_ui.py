"""Inline form-fill interaction in the viewer (PLAN.md, M14 — PR-B). Offscreen GUI.

Drives FormFiller through a real MainWindow: clicking a field hit-tests it, the right inline editor
appears, committing pushes an undoable SetFieldValueCommand, and an edited page renders from a
filled copy.
"""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pymupdf as fitz
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication

from app import PdfApp
from klarpdf.model.form_choices import Choices, Chosen
from klarpdf.model.page_edits import read_form_fields
from store.settings import Settings
from viewer.choice_editors import DropdownEditor, row_drawn_at
from viewer.text_editors import Ending


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


def _build_form(path: str) -> None:
    doc = fitz.open()
    page = doc.new_page()
    specs = [
        ("fullname", fitz.PDF_WIDGET_TYPE_TEXT, (72, 72, 272, 92), "", None),
        ("color", fitz.PDF_WIDGET_TYPE_COMBOBOX, (72, 110, 272, 130), "Red", ["Red", "Green", "Blue"]),
        ("agree", fitz.PDF_WIDGET_TYPE_CHECKBOX, (72, 150, 92, 170), None, None),
    ]
    for name, wtype, rect, value, choices in specs:
        w = fitz.Widget()
        w.field_name, w.field_type, w.rect = name, wtype, fitz.Rect(*rect)
        if choices is not None:
            w.choice_values = choices
        if value is not None:
            w.field_value = value
        page.add_widget(w)
    doc.save(path)
    doc.close()


@pytest.fixture
def win(qapp, tmp_path):
    path = str(tmp_path / "form.pdf")
    _build_form(path)
    qapp.settings = Settings(tmp_path / "vs.json")
    w = qapp.open_document(path)
    yield w
    w.undo_stack.setClean()  # avoid the dirty-close QMessageBox blocking headless teardown
    w.close()


def _field(win, name):
    return next(f for f in read_form_fields(win.vdoc) if f.name == name)


def _center(win, name) -> QPointF:
    return win.view.scene_rect_for_box(_field(win, name).page_index, _field(win, name).rect).center()


def test_click_off_field_is_not_a_field(win):
    assert win.view.form.field_at(QPointF(5, 2)) is None  # in the gap above page 0


def test_checkbox_click_toggles(win):
    win.view.form.handle_press(_center(win, "agree"))
    assert win.vdoc.field_value("agree") is True
    win.view.form.handle_press(_center(win, "agree"))
    assert win.vdoc.field_value("agree") is False


def test_fields_are_highlighted(win):
    win.view.form.repaint()
    assert len(win.view.form._items) == 3  # one wash per fillable field


# ---- dropdowns and lists (M227.2). The cases FORM-01 to FORM-04, FORM-15 and FORM-17 cover choosing. -------------


FUELS = Choices(("Diesel", "Petrol"), ("Diesel", "Petrol"), other_allowed=True)


def _dropdown(win, choices: Choices, answer: Chosen | str) -> tuple[DropdownEditor, list[object]]:
    given: list[object] = []
    return DropdownEditor(win, choices, answer, Ending(answer, given.append, lambda: None)), given


def test_a_dropdown_left_as_it_was_keeps_its_answer(win):
    """Two of its choices have the same words, and it takes typed answers. The words alone would be the first one."""
    choices = Choices(("Newport", "Newport"), ("GB-NWP", "US-NPT"), other_allowed=True)
    editor, given = _dropdown(win, choices, choices.pick([1]))
    editor.commit()
    assert given == []


def test_the_wheel_does_not_choose_from_a_dropdown(win):
    """The reader scrolls the page with the pointer over it. Qt would take the next row as the answer."""
    editor, given = _dropdown(win, FUELS, "Coal")
    wheel = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(editor, wheel)
    assert given == [] and not wheel.isAccepted()


def test_a_dropdown_shows_an_answer_that_is_not_a_choice(win):
    """Another program can store one. The box would be empty while its list is open."""
    editor, _ = _dropdown(win, replace(FUELS, other_allowed=False), "Coal")
    assert (editor.placeholderText(), editor.currentIndex()) == ("Coal", -1)


@pytest.fixture
def berth_form(qapp, tmp_path):
    """The form of the functional tests, with its lists and its dropdown for typed answers."""
    path = shutil.copy(Path(__file__).parents[1] / "functional_tests/pdfs/berth-form.pdf", tmp_path)
    qapp.settings = Settings(tmp_path / "vs.json")
    w = qapp.open_document(str(path))
    yield w
    w.undo_stack.setClean()
    w.close()


def test_inline_editor_follows_zoom(berth_form):
    """Regression: an open field editor must move/resize with the page on zoom, and so must its letters."""
    view = berth_form.view
    view.form.handle_press(_center(berth_form, "remarks"))
    before = view.form._editor.geometry()
    view.set_zoom(view.zoom * 2)
    assert view.form._editor is not None  # still open
    assert view.form._editor.geometry() != before  # tracked the zoom
    assert view.form._editor.font().pixelSize() == round(_field(berth_form, "remarks").size * view.scene_scale)


def test_a_save_takes_what_was_typed_in_a_dropdown(berth_form):
    """Save on the toolbar leaves the keyboard where it is, so the answer has to be asked for."""
    form = berth_form.view.form
    form.handle_press(_center(berth_form, "fuel"))
    form._editor.setEditText("Coal")
    form.commit_pending()  # what save() and save_as() call before they write
    assert berth_form.vdoc.field_value("fuel") == "Coal"


def test_an_open_list_shows_an_undo(berth_form):
    form = berth_form.view.form
    form.handle_press(_center(berth_form, "service"))  # Power, which is the answer already
    form._editor.click_row(0, Qt.KeyboardModifier.NoModifier)
    berth_form.undo_stack.undo()
    assert [item.text() for item in form._editor.selectedItems()] == ["Power"]


@pytest.mark.parametrize("turn", [0, 90])
def test_a_click_is_on_the_row_the_page_shows_there(turn):
    """Another program drew this list, with rows 20 points high and of different lengths. KlarPDF's are lower. The form
    can also turn its list on its side."""
    words, box = ("No", "A much longer row, up to the edge", "Yes"), fitz.Rect(50, 50, 250, 250)
    with fitz.open() as doc:
        page = doc.new_page()
        widget = fitz.Widget()
        widget.field_name, widget.field_type, widget.rect = "x", fitz.PDF_WIDGET_TYPE_LISTBOX, box
        widget.choice_values = list(words)
        page.add_widget(widget)
        rows = " ".join(f"BT /Helv 10 Tf 4 {180 - 20 * n} Td ({row}) Tj ET" for n, row in enumerate(words))
        drawing = int(doc.xref_get_key(page.first_widget.xref, "AP/N")[1].split()[0])
        doc.update_stream(drawing, rows.encode())
        if turn:
            doc.xref_set_key(drawing, "Matrix", "[0 1 -1 0 0 0]")
        page = doc.reload_page(page)
        choices = Choices(words, words)
        # Beside the words of each row, at its other end, and below the last.
        spots = [(240, 66 + 20 * n) if not turn else (66 + 20 * n, 60) for n in range(4)]
        found = [row_drawn_at(page, "x", tuple(box), choices, fitz.Point(*spot)) for spot in spots]
    assert found == [(0, 0), (0, 1), (0, 2), (0, None)]
