"""What a person does with a form in the app's window, for the app's functional tests (M227)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

import pymupdf as fitz
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QWidget,
)

from functional_tests.app.window import settle
from functional_tests.form_page import ColourAt, Shown, blue, buttons_of, chosen, marked, shown_on

if TYPE_CHECKING:
    from functional_tests.app.window import Window

_LEFT, _NONE = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier


class Form:
    """The form on the pages of a window."""

    def __init__(self, window: Window) -> None:
        self.window = window

    # ---- what shows ----------------------------------------------------------------------------

    def _page(self, position: int) -> fitz.Page:
        """The page the window draws at ``position``, with the answers given so far."""
        qt = self.window.qt
        ref = qt.vdoc.ordered[position - 1]
        return qt.view._render_source_page(ref) or qt.vdoc.sources[ref.source_id][ref.source_page_index]

    def _field(self, name: str, page_number: int | None = None) -> Shown:
        for position in [page_number] if page_number else range(1, len(self.window.qt.vdoc.ordered) + 1):
            page = self._page(position)
            shown = shown_on(page, name)
            if shown is not None:
                return replace(shown, page=position)   # a page that was moved has another number in the file
        raise AssertionError(f"no page has a field {name!r}")

    def shows(self, name: str, page: int | None = None) -> str:
        """What the page shows in a field: the one on ``page``, or the first. Nothing may be open over it."""
        assert self.nothing_open(), "a field is open over the page"
        return self._field(name, page).words

    def is_blue(self, name: str) -> bool:
        """Whether a field has the light blue of one that can be filled in."""
        shown, view = self._field(name), self.window.qt.view
        corner = self.window._on_screen(shown.page, shown.box.x1 - 4, shown.box.y0 + 4)
        picture = view.viewport().grab().toImage()
        colour = picture.pixelColor(corner * picture.devicePixelRatio())
        return colour.blue() > colour.red() + 10

    def nothing_open(self) -> bool:
        """Whether no field is open over the page."""
        return all(self._open(kind) is None for kind in (QComboBox, QListWidget, QLineEdit, QPlainTextEdit))

    def line_open(self) -> str:
        """What the open field of one line shows. A field for a password shows a dot for each character."""
        editor = self._open(QLineEdit)
        assert isinstance(editor, QLineEdit), "no field of one line is open"
        return editor.displayText()

    def lines_open(self) -> list[str]:
        """The lines that show in the open field of several lines."""
        editor = self._open(QPlainTextEdit)
        assert isinstance(editor, QPlainTextEdit), "no field of several lines is open"
        lines, block = [], editor.firstVisibleBlock()
        while block.isValid():
            place = editor.blockBoundingGeometry(block).translated(editor.contentOffset())
            if place.bottom() <= editor.viewport().height() + 1:
                lines.append(block.text())
            block = block.next()
        return lines

    def replace(self, name: str, text: str) -> None:
        """Click a text field, and type ``text`` in place of its answer."""
        self.click(name)
        self.window.press("Ctrl+A")
        self.window.press("Backspace")
        self.window.type(text)

    def marked(self, name: str) -> list[str]:
        """The rows of a list that are white on blue on screen, open or not."""
        rows = self._open_list(name)
        if rows is not None:
            looks = rows.viewport().grab().toImage()
            return [rows.item(n).text() for n in range(rows.count()) if _is_blue(rows, n, looks)]
        shown = self._field(name)
        with self._screen(shown.page) as colour_at:
            return marked(shown, colour_at)

    @contextmanager
    def _screen(self, page_number: int) -> Iterator[ColourAt]:
        """The colours on screen, by their place on a page."""
        view = self.window.qt.view
        picture = view.viewport().grab().toImage()
        scale = picture.devicePixelRatio()
        with self.window.sheet(page_number) as sheet:

            def colour_at(x: float, y: float) -> tuple[int, int, int]:
                spot = view.mapFromScene(sheet.to_scene(x, y))
                colour = picture.pixelColor(round(spot.x() * scale), round(spot.y() * scale))
                return colour.red(), colour.green(), colour.blue()

            yield colour_at

    def chosen(self, name: str) -> list[str]:
        """The words beside the buttons of a field that have a dot or a cross on screen."""
        shown = self._field(name)
        with self._screen(shown.page) as colour_at:
            return chosen(self._page(shown.page), name, colour_at)

    def rows_in_sight(self, name: str) -> list[str]:
        """The rows of a list that show."""
        rows = self._open_list(name)
        if rows is None:
            return self._field(name).words.split("\n")
        return [rows.item(n).text() for n in range(rows.count())
                if rows.viewport().rect().contains(rows.visualItemRect(rows.item(n)).center())]

    # ---- clicking ------------------------------------------------------------------------------

    def middle_of(self, name: str) -> tuple[float, float]:
        """The middle of a field, in points on its page."""
        box = self._field(name).box
        return (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2

    def click(self, name: str) -> None:
        """Click in the middle of a field."""
        self.window.click_on_page(self._field(name).page, *self.middle_of(name))

    def click_button(self, name: str, answer: str) -> None:
        """Click the radio button or the tick box of a field that has the word ``answer`` beside it."""
        number = self._field(name).page
        box = buttons_of(self._page(number), name)[answer]
        self.window.click_on_page(number, (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)

    def click_beside(self, name: str) -> None:
        """Click the page to the right of a field. With a dropdown open, the click goes to its list, as Qt has it."""
        shown = self._field(name)
        x, y = shown.box.x1 + 20, (shown.box.y0 + shown.box.y1) / 2
        popup = QApplication.activePopupWidget()
        if popup is None:
            self.window.click_on_page(shown.page, x, y)
            return
        spot = self.window.qt.view.viewport().mapToGlobal(self.window._on_screen(shown.page, x, y))
        QTest.mouseClick(popup, _LEFT, _NONE, popup.mapFromGlobal(spot))
        self.window.step_done()

    # ---- a dropdown ----------------------------------------------------------------------------

    def _open(self, kind: type[QWidget]) -> QWidget | None:
        over = [w for w in self.window.qt.view.viewport().findChildren(kind) if w.isVisible()]
        assert len(over) <= 1, f"{len(over)} are open over the page"
        return over[0] if over else None

    def _open_list(self, name: str) -> QListWidget | None:
        """The list open over the field ``name``, or None. One can be open over another field."""
        rows, shown = self._open(QListWidget), self._field(name)
        middle = (shown.box.tl + shown.box.br) / 2
        if isinstance(rows, QListWidget) and rows.geometry().contains(
                self.window._on_screen(shown.page, middle.x, middle.y)):
            return rows
        return None

    def _dropdown(self) -> QComboBox:
        dropdown = self._open(QComboBox)
        assert dropdown is not None, "no dropdown is open"
        return dropdown

    def click_arrow(self) -> None:
        """Click the arrow at the right of the dropdown that is open."""
        dropdown = self._dropdown()
        QTest.mouseClick(dropdown, _LEFT, _NONE, QPoint(dropdown.width() - 6, dropdown.height() // 2))
        self.window.step_done()

    def _rows(self) -> QAbstractItemView:
        rows = self._dropdown().view()
        assert rows.isVisible(), "the dropdown's list is not open"
        return rows

    def rows_open(self) -> bool:
        """Whether the list of the dropdown is open. It then takes the keys."""
        return self._dropdown().view().isVisible()

    def rows(self) -> list[str]:
        """The rows of the dropdown's open list."""
        model = self._rows().model()
        return [model.index(n, 0).data() for n in range(model.rowCount())]

    def row_selected(self) -> int | None:
        """The row selected in the dropdown's open list, from 1, or None."""
        chosen = self._rows().selectionModel().selectedIndexes()
        return chosen[0].row() + 1 if chosen else None

    def text_open(self) -> str:
        """What the open dropdown shows in its own box."""
        return self._dropdown().currentText()

    def choose(self, row: int) -> None:
        """Click a row of the dropdown's open list, from 1."""
        rows = self._rows()
        settle(QApplication.doubleClickInterval())  # Qt takes no click at once, in case it is the one that opened it
        place = rows.visualRect(rows.model().index(row - 1, 0)).center()
        QTest.mouseMove(rows.viewport(), place)
        QTest.mouseClick(rows.viewport(), _LEFT, _NONE, place)
        self.window.step_done()

    def press_esc(self) -> None:
        """Press Esc. It goes to the dropdown's list while that is open."""
        dropdown = self._open(QComboBox)
        if isinstance(dropdown, QComboBox) and dropdown.view().isVisible():
            QTest.keyClick(dropdown.view(), Qt.Key.Key_Escape)
            self.window.step_done()
        else:
            self.window.press("Esc")

    # ---- a list --------------------------------------------------------------------------------

    def click_row(self, name: str, words: str, keys: Qt.KeyboardModifier = _NONE) -> None:
        """Click a row of a list, where its words are on screen."""
        rows = self._open_list(name)
        if rows is not None:
            found = [rows.item(n) for n in range(rows.count()) if rows.item(n).text() == words]
            place = rows.visualItemRect(found[0]).center()
            assert rows.viewport().rect().contains(place), f"{words} is not in sight"
            target, spot = rows.viewport(), place
        else:
            shown = self._field(name)
            where = next(where for text, where in shown.lines if text == words)
            target = self.window.qt.view.viewport()
            spot = self.window._on_screen(shown.page, (where.x0 + where.x1) / 2, (where.y0 + where.y1) / 2)
        QTest.mousePress(target, _LEFT, keys, spot)
        settle()
        QTest.mouseRelease(target, _LEFT, keys, spot)
        self.window.step_done()

    def turn_wheel(self, name: str, notches: int) -> None:
        """Turn the mouse wheel over a list, towards its end."""
        shown, qt = self._field(name), self.window.qt
        spot = self.window._on_screen(shown.page, (shown.box.x0 + shown.box.x1) / 2, (shown.box.y0 + shown.box.y1) / 2)
        for _ in range(notches):
            # Through the window, as the system does it. What a list does not take then goes to the page.
            QTest.wheelEvent(qt.windowHandle(), QPointF(qt.view.viewport().mapTo(qt, spot)), QPoint(0, -120))
            settle(20)
        self.window.step_done()


def _is_blue(rows: QListWidget, n: int, looks: QImage) -> bool:
    """Whether row ``n`` of an open list is on blue, in ``looks``, its picture."""
    place = rows.visualItemRect(rows.item(n))
    if not rows.viewport().rect().contains(place.center()):
        return False
    scale = looks.devicePixelRatio()
    colour = looks.pixelColor(round((place.right() - 12) * scale), round(place.center().y() * scale))
    return blue((colour.red(), colour.green(), colour.blue()))
