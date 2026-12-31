"""Inline form-field filling in the viewer (PLAN.md, M14 — PR-B).

Click a fillable AcroForm field on the page and edit it in place:

* **text** → a :class:`~viewer.text_editors.LineEditor` over the field, or a
  :class:`~viewer.text_editors.LinesEditor` for several lines;
* **dropdown** → its choices, in a :class:`~viewer.choice_editors.DropdownEditor`;
* **list** → a :class:`~viewer.choice_editors.ListEditor` over its box, and the click chooses the row under it;
* **checkbox** → a single click toggles it (no editor);
* **radio button** → a click chooses it, and empties the others of its group.

Committing calls back into the MainWindow, which pushes a
:class:`~edit_commands.SetFieldValueCommand` (so fills are undoable). The value itself is
*displayed* by :class:`~viewer.pdf_view.PdfView`, which re-renders an edited page from a filled
copy — this controller only drives editing and paints faint highlights so fillable fields are
discoverable.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, TypeAlias

import pymupdf as fitz
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QGraphicsRectItem

from klarpdf.model.field_drawing import OPEN_SIZE_OF_SEVERAL
from klarpdf.model.form_choices import ROW_HEIGHT, Choices, Chosen
from klarpdf.model.page_edits import read_form_fields
from klarpdf.model.pymupdf_constants import (
    PDF_WIDGET_TYPE_CHECKBOX,
    PDF_WIDGET_TYPE_LISTBOX,
    PDF_WIDGET_TYPE_RADIOBUTTON,
    PDF_WIDGET_TYPE_TEXT,
)
from viewer.choice_editors import DropdownEditor, ListEditor, row_drawn_at
from viewer.text_editors import Ending, LineEditor, LinesEditor

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_edits import FormField
    from viewer.pdf_view import PdfView

#: What is open over a field while the reader works on it.
Editor: TypeAlias = LineEditor | LinesEditor | DropdownEditor | ListEditor

_FIELD_TINT = QColor(70, 130, 180, 40)  # faint steel-blue wash marking a fillable field
# "Off"/False/empty all read as unchecked; anything else is checked. 0 is in the set too, because
# it equals False.
_UNCHECKED = {None, "", "Off", "off", False}


class FormFiller:
    def __init__(self, view: PdfView, on_edit: Callable[[str, object], None]) -> None:
        self._view = view
        self._on_edit = on_edit          # callback(field_name, value) -> pushes the undo command
        self._read_fields()
        self._items: list[QGraphicsRectItem] = []
        self._editor: Editor | None = None  # the live inline editor, if any
        self._editor_field: FormField | None = None  # the field it edits — so it can follow zoom/scroll

    # ---- field lookup -----------------------------------------------------------

    def _current_value(self, field: FormField) -> object:
        v = self._view._vdoc.field_value(field.name)
        return field.current_value if v is None else v

    def _read_fields(self) -> None:
        #: Every copy of every field, on the pages as they are now.
        self._copies = read_form_fields(self._view._vdoc)
        #: Those a reader can fill in: not one the form locks, and not one the page does not show.
        self._fields = [field for field in self._copies if not field.read_only and not field.hidden]

    def field_at(self, scene_pt: QPointF) -> FormField | None:
        """The fillable field whose box contains ``scene_pt``, else None."""
        at = self._view.shown_point_at(scene_pt)
        if at is None:
            return None
        page_index, local = at
        lx, ly = local.x(), local.y()
        for f in self._fields:
            if f.page_index == page_index:
                x0, y0, x1, y1 = f.rect
                if x0 <= lx <= x1 and y0 <= ly <= y1:
                    return f
        return None

    # ---- click handling ---------------------------------------------------------

    def handle_press(self, scene_pt: QPointF,
                     keys: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier) -> bool:
        """Begin editing the field under the press. Returns True if it consumed the event."""
        field = self.field_at(scene_pt)
        if field is None:
            return False
        self._close_editor()
        if self._view.lock.refuses_answer(field, self._copies):
            return True
        if field.type in (PDF_WIDGET_TYPE_CHECKBOX, PDF_WIDGET_TYPE_RADIOBUTTON):
            self._press_button(field)
        elif field.choices is not None and field.type == PDF_WIDGET_TYPE_LISTBOX:
            self._open_list(field, field.choices, scene_pt, keys)
        elif field.choices is not None:
            self._open_dropdown(field, field.choices, scene_pt)
        elif field.type == PDF_WIDGET_TYPE_TEXT:
            self._open_text(field, scene_pt)
        return True

    def _press_button(self, field: FormField) -> None:
        """Choose a radio button or a tick box. A second press empties a tick box, and leaves a radio button chosen."""
        shown = self._current_value(field)
        # A tick box placed in this session has no state yet. Its answer is only yes or no.
        chosen = shown is True or (shown == field.on_state if field.on_state else shown not in _UNCHECKED)
        if field.on_state is None and field.type == PDF_WIDGET_TYPE_RADIOBUTTON:
            return  # the form does not say what it stands for
        if not chosen:
            self._on_edit(field.name, field.on_state or True)
        elif field.type == PDF_WIDGET_TYPE_CHECKBOX:
            self._on_edit(field.name, False)

    # ---- inline editors ---------------------------------------------------------

    def _editor_geometry(self, field: FormField) -> QRect:
        """Where an editor goes: over its field. A field that does not read upright on the page as it shows, because the
        page was turned later, gets one that is as wide and as high as the field would be upright (M238)."""
        scene_rect = self._view.scene_rect_for_box(field.page_index, field.rect)
        if (self._view.page_turn(field.page_index) - field.turn) % 180 == 90:
            scene_rect.setSize(scene_rect.size().transposed())
        top_left = self._view.mapFromScene(scene_rect.topLeft())
        bottom_right = self._view.mapFromScene(scene_rect.bottomRight())
        return QRect(top_left, bottom_right)

    def _open_text(self, field: FormField, scene_pt: QPointF) -> None:
        value = self._current_value(field)
        text = "" if value is None else str(value)

        def on_change(answer: object) -> None:
            self._on_edit(field.name, answer)

        def on_leave() -> None:
            self._leave(editor)

        editor: LineEditor | LinesEditor
        if field.multiline:
            editor = LinesEditor(self._view.viewport(), text, field.max_len, on_change, on_leave)
        else:
            editor = LineEditor(self._view.viewport(), text, field.max_len, on_change, on_leave, secret=field.password)
        self._place(editor, field)
        editor.setFocus()
        if isinstance(editor, LinesEditor):
            spot = editor.viewport().mapFrom(self._view.viewport(), self._view.mapFromScene(scene_pt))
            editor.setTextCursor(editor.cursorForPosition(spot))

    def _open_dropdown(self, field: FormField, choices: Choices, scene_pt: QPointF) -> None:
        answer = choices.answer(self._current_value(field))
        ending = Ending(answer, lambda new: self._on_edit(field.name, new), lambda: self._leave(editor))
        editor = DropdownEditor(self._view.viewport(), choices, answer, ending)
        self._place(editor, field)
        editor.begin(editor.mapFromParent(self._view.mapFromScene(scene_pt)))

    def _open_list(self, field: FormField, choices: Choices, scene_pt: QPointF, keys: Qt.KeyboardModifier) -> None:
        editor = ListEditor(self._view.viewport(), choices, self._rows_chosen(field, choices),
                            lambda answer: self._on_edit(field.name, answer), lambda: self._leave(editor))
        self._place(editor, field)
        editor.setFocus()
        ref = self._view._vdoc.ordered[field.page_index]
        page = self._view._render_source_page(ref) or self._view._vdoc.page_of(ref)
        _, press = self._view.page_and_local_at(scene_pt)
        found = press and row_drawn_at(page, field.name, field.rect, choices, fitz.Point(press.x(), press.y()))
        top, row = found or (choices.top, None)
        editor.scroll_to(top)
        if not found:  # the page does not show the list's own words, so go by the rows as they show now
            spot = editor.viewport().mapFrom(self._view.viewport(), self._view.mapFromScene(scene_pt))
            row = editor.indexAt(spot).row()
        if row is not None and row >= 0:
            editor.click_row(row, keys)

    def _rows_chosen(self, field: FormField, choices: Choices) -> Chosen:
        answer = choices.answer(self._current_value(field))
        return answer if isinstance(answer, Chosen) else Chosen()

    def _place(self, editor: Editor, field: FormField) -> None:
        self._editor, self._editor_field = editor, field
        self.reposition_editor()
        editor.show()

    def _leave(self, editor: Editor) -> None:
        """Close ``editor``. It can say so late, when another one is open already."""
        if self._editor is editor:
            self._close_editor()

    def commit_pending(self) -> None:
        """Commit an open inline text editor now (called before Save).

        Clicking the toolbar Save button does not move keyboard focus out of the editor, so its
        ``editingFinished`` would not fire and the typed value would be lost; the File-menu Save
        happens to move focus and commit. Forcing the commit here makes both paths consistent.
        """
        if self._editor is not None and not isinstance(self._editor, ListEditor):  # a list tells each change at once
            self._editor.commit()

    def reposition_editor(self) -> None:
        """Keep an open inline editor on its field after a zoom / scroll (the view geometry moved)."""
        if self._editor is not None and self._editor_field is not None:
            field, scale = self._editor_field, self._view.scene_scale
            self._editor.setGeometry(self._editor_geometry(field))
            if isinstance(self._editor, ListEditor) and field.choices is not None:
                letters = field.choices.size * scale
                self._editor.fit(letters, letters * ROW_HEIGHT)
            elif isinstance(self._editor, LinesEditor):
                self._editor.fit((field.size or OPEN_SIZE_OF_SEVERAL) * scale)

    def _close_editor(self) -> None:
        editor, self._editor, self._editor_field = self._editor, None, None
        if editor is not None:
            editor.hide()  # the focus leaves it, which can call this again
            editor.deleteLater()

    # ---- discoverability highlights ---------------------------------------------

    def _clear_items(self) -> None:
        scene = self._view.scene()
        for item in self._items:
            try:
                if item.scene() is scene:
                    scene.removeItem(item)
            except RuntimeError:
                pass  # already dropped by scene.clear() during a rebuild
        self._items.clear()

    def repaint(self) -> None:
        """Refresh field geometry + paint faint wash over each fillable field."""
        self._read_fields()  # page order may have changed
        self._refresh_list()
        self._clear_items()
        scene = self._view.scene()
        brush = QBrush(_FIELD_TINT)
        for f in self._fields:
            page = self._view.page_scene_rect(f.page_index)
            rect = self._view.scene_rect_for_box(f.page_index, f.rect).intersected(page)
            if rect.isEmpty():
                continue  # cut off by a crop
            item = QGraphicsRectItem(rect)
            item.setBrush(brush)
            item.setPen(QColor(0, 0, 0, 0))
            item.setZValue(5)  # below selection (10), above the page
            scene.addItem(item)
            self._items.append(item)

    def _refresh_list(self) -> None:
        """Show an undo or a redo in an open list. Close it if its field is gone."""
        if not isinstance(self._editor, ListEditor) or self._editor_field is None:
            return
        old = self._editor_field
        field = next((f for f in self._fields if (f.name, f.rect) == (old.name, old.rect)), None)
        if field is None or field.choices is None:
            self._close_editor()
            return
        self._editor_field = field
        self._editor.show_answer(self._rows_chosen(field, field.choices))
