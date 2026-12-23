"""What a person does with the find bar, for the app's functional tests (M213).

A test types in the box, ticks the options, clicks the buttons by the names on them, and reads what the
window then shows: the count and its label, the rows of List All, and the yellow and orange highlights
over the page.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QGuiApplication, QPolygonF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractGraphicsShapeItem,
    QCheckBox,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QLabel,
    QLineEdit,
    QPushButton,
)

from functional_tests.letters import letters_under

if TYPE_CHECKING:
    from functional_tests.app.window import Window

#: The colours of the highlights over the page: every match, and the current one.
_YELLOW = (255, 235, 59)
_ORANGE = (255, 138, 0)

#: A search that takes longer than this has hung.
_SEARCH_TIME_LIMIT_S = 60

_ROW = re.compile(r"^p\. (?P<page>\d+) {3}(?P<text>.*?)(?: {3}\[(?P<label>[^\]]+)\])?$", re.DOTALL)


@dataclass(frozen=True)
class Listed:
    """One row of List All."""

    page: int
    text: str
    label: str | None


@dataclass(frozen=True)
class Highlight:
    """One coloured shape over the page. A match that runs over two lines has two."""

    #: The place of the page in the window, counting from 1.
    page: int
    #: Orange, for the current match. The others are yellow.
    current: bool
    #: Its corners, in points on the unturned page.
    corners: list[tuple[float, float]]
    #: The letters it covers, without spaces.
    covers: str
    #: Whether all of it is inside the window.
    on_screen: bool

    def left(self) -> float:
        """Its left edge."""
        return min(x for x, _y in self.corners)

    def right(self) -> float:
        """Its right edge."""
        return max(x for x, _y in self.corners)

    def width(self) -> float:
        return self.right() - self.left()

    def height(self) -> float:
        return max(y for _x, y in self.corners) - min(y for _x, y in self.corners)


class FindBar:
    """The find bar of one window, worked as a person works it."""

    def __init__(self, window: Window) -> None:
        self.window = window
        self.qt = window.qt.find_bar

    # ---- the box, the options and the buttons ------------------------------------------------

    @property
    def _box(self) -> QLineEdit:
        return self.qt.findChild(QLineEdit)

    def is_open(self) -> bool:
        return self.qt.isVisible()

    def has_keyboard(self) -> bool:
        """Whether what a person types next goes into the box."""
        return self.window.qt.focusWidget() is self._box

    def text_in_box(self) -> str:
        return self._box.text()

    def search_for(self, text: str) -> None:
        """Press Ctrl+F, type ``text`` in place of what the box holds, and wait for the search. Text that
        the keyboard has no keys for, such as a curly quote, is pasted."""
        if text.isascii():
            self.window.press("Ctrl+F")
            QTest.keyClicks(self._box, text)
            self._wait_for_the_search()
        else:
            QGuiApplication.clipboard().setText(text)
            self.paste()

    def paste(self) -> None:
        """Press Ctrl+F, paste what was copied in place of what the box holds, and wait for the search."""
        self.window.press("Ctrl+F")
        self.window.press("Ctrl+V")
        self._wait_for_the_search()

    def add(self, text: str) -> None:
        """Click in the box, after what it holds, and type more."""
        self._click_after_the_text()
        QTest.keyClicks(self._box, text)
        self._wait_for_the_search()

    def press_in_box(self, keys: str) -> None:
        """Click in the box, after what it holds, and press a key, such as "Backspace"."""
        self._click_after_the_text()
        self.window.press(keys)
        self._wait_for_the_search()

    def empty(self) -> None:
        """Take everything out of the box."""
        self._click_after_the_text()
        self.window.press("Ctrl+A")
        self.window.press("Delete")
        self._wait_for_the_search()

    def _click_after_the_text(self) -> None:
        QTest.mouseClick(self._box, Qt.MouseButton.LeftButton)
        QTest.keyClick(self._box, Qt.Key.Key_End)

    def open(self) -> None:
        """Open the find bar with Ctrl+F, if it is closed."""
        if not self.is_open():
            self.window.press("Ctrl+F")

    def _tick_boxes(self) -> dict[str, QCheckBox]:
        assert self.is_open(), "the find bar is closed, so its options cannot be read or ticked"
        return {b.text(): b for b in self.qt.findChildren(QCheckBox) if b.isVisible()}

    def options(self) -> list[str]:
        """The names of the tick boxes, from left to right."""
        return sorted(self._tick_boxes(), key=lambda name: self._tick_boxes()[name].x())

    def tick(self, *names: str) -> None:
        """Tick these options."""
        for name in names:
            self._switch(name, on=True)

    def untick(self, *names: str) -> None:
        """Take the tick off these options."""
        for name in names:
            self._switch(name, on=False)

    def _switch(self, name: str, *, on: bool) -> None:
        box = self._tick_boxes()[name]
        assert box.isChecked() != on, f"{name} is already {'ticked' if on else 'not ticked'}"
        self._click(box, name)
        self._wait_for_the_search()

    def tick_only(self, names: tuple[str, ...]) -> None:
        """Tick these options and no others."""
        for name, box in self._tick_boxes().items():
            if box.isChecked() != (name in names):
                self._switch(name, on=name in names)

    def _button(self, name: str) -> QPushButton:
        found = [b for b in self.qt.findChildren(QPushButton) if b.text() == name and b.isVisible()]
        assert len(found) == 1, f"the find bar has {len(found)} buttons named {name}"
        return found[0]

    def click(self, name: str) -> None:
        """Click a button: "Next", "Previous" or "List All"."""
        self._click(self._button(name), name)
        self.window.step_done()

    def click_quickly(self, *names: str) -> None:
        """Click these buttons one after another, without waiting for the window in between."""
        for name in names:
            self._click(self._button(name), name)

    def can_click(self, name: str) -> bool:
        return self._button(name).isEnabled()

    @staticmethod
    def _click(button: QAbstractButton, name: str) -> None:
        assert button.isEnabled(), f"{name} cannot be clicked"
        spot = button.rect().center()
        if isinstance(button, QCheckBox):
            spot.setX(8)  # on the square itself: a click beside a short name can miss it
        QTest.mouseClick(button, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)

    # ---- waiting for the search --------------------------------------------------------------

    def is_searching(self) -> bool:
        """Whether a search is waiting to start, or has pages left to read. A closed find bar does
        not search: it stops where it is."""
        search = self.window.qt.view.search
        assert search is not None
        return self.is_open() and (self.qt._pending.isActive() or search.running())

    def _wait_for_the_search(self) -> None:
        self.wait_until_searched()
        self.window.step_done()  # and for the page to settle

    def wait_until_searched(self) -> None:
        """Wait, as a person does, until the search has read every page."""
        self._wait_while(self.is_searching, "the search did not end")

    def start_search(self, text: str) -> None:
        """Type ``text``, and wait only until the count shows a number."""
        self.window.press("Ctrl+F")
        QTest.keyClicks(self._box, text)
        self._wait_while(lambda: " of " not in self.count(), "the count never showed a number")

    @staticmethod
    def _wait_while(busy: object, what_went_wrong: str) -> None:
        assert callable(busy)
        started = time.monotonic()
        while busy():
            assert time.monotonic() - started < _SEARCH_TIME_LIMIT_S, what_went_wrong
            QTest.qWait(5)

    # ---- what the window shows ---------------------------------------------------------------

    def _said(self) -> list[str]:
        labels = [label.text() for label in self.qt.findChildren(QLabel) if label.isVisible()]
        assert len(labels) == 1, f"the find bar shows {labels} beside its buttons"
        return labels[0].split(" · ")

    def count(self) -> str:
        """The count, such as "4 of 6" or "No results"."""
        return self._said()[0]

    def label(self) -> str | None:
        """What the find bar says after the count, such as "Hidden text"."""
        return " · ".join(self._said()[1:]) or None

    def list_is_open(self) -> bool:
        panel = self.qt.results_panel
        return panel is not None and panel.isVisible()

    def rows(self) -> list[Listed]:
        """The rows of List All, from the top."""
        panel = self.qt.results_panel
        assert panel is not None and panel.isVisible(), "the list is not open: click List All"
        rows = []
        for n in range(panel.count()):
            match = _ROW.match(panel.item(n).text())
            assert match is not None, f"row {n + 1} reads {panel.item(n).text()!r}"
            rows.append(Listed(int(match["page"]), match["text"], match["label"]))
        return rows

    def chosen_row(self) -> int:
        """The row that is chosen, counting from 1."""
        assert self.qt.results_panel is not None
        return self.qt.results_panel.currentRow() + 1

    def click_row(self, number: int) -> None:
        """Click a row of List All, counting from 1."""
        panel = self.qt.results_panel
        assert panel is not None and panel.isVisible(), "the list is not open: click List All"
        spot = panel.visualItemRect(panel.item(number - 1)).center()
        QTest.mouseClick(panel.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)
        self.window.step_done()

    def highlights(self, page: int | None = None) -> list[Highlight]:
        """The yellow and orange shapes over the pages, in the order of the pages. With ``page``, only
        those on the page at that place in the window."""
        return self._shapes((_YELLOW, _ORANGE), page)

    def current(self) -> list[Highlight]:
        """The orange shapes: the current match, one for each line it is on."""
        return self._shapes((_ORANGE,), None)

    def _shapes(self, colours: tuple[tuple[int, int, int], ...], page: int | None) -> list[Highlight]:
        view = self.window.qt.view
        by_page: dict[int, list[tuple[QPolygonF, bool]]] = {}
        for item in view.scene().items(Qt.SortOrder.AscendingOrder):
            if not isinstance(item, QAbstractGraphicsShapeItem) or not item.isVisible():
                continue
            colour = item.brush().color().getRgb()[:3]
            if item.brush().style() == Qt.BrushStyle.NoBrush or colour not in colours:
                continue
            outline = item.mapToScene(_filled(item))
            place = self.window.page_at(outline.boundingRect().center())
            assert place is not None, "a highlight lies on no page"
            if page in (None, place):
                by_page.setdefault(place, []).append((outline, colour == _ORANGE))
        on_screen = view.mapToScene(view.viewport().rect()).boundingRect()
        found = []
        for place in sorted(by_page):
            with self.window.sheet(place) as sheet:
                for outline, current in by_page[place]:
                    corners = [sheet.to_points(QPointF(p)) for p in outline.toList()]
                    if corners[0] == corners[-1]:
                        corners.pop()
                    covers = letters_under(self.window.path, sheet.number, [corners])
                    found.append(Highlight(place, current, corners, covers,
                                           on_screen.contains(outline.boundingRect())))
        return found

    def current_page(self) -> int:
        """The page of the current match, which is on screen."""
        shapes = self.current()
        assert shapes, "no match is orange"
        assert all(s.on_screen for s in shapes), "the current match is not on screen"
        return shapes[0].page


def _filled(item: QAbstractGraphicsShapeItem) -> QPolygonF:
    """The part of a shape that is coloured in, without the outline around it."""
    if isinstance(item, QGraphicsPolygonItem):
        return item.polygon()
    if isinstance(item, QGraphicsRectItem):
        return QPolygonF(item.rect())
    return QPolygonF(item.boundingRect())


def tilted(corners: list[tuple[float, float]]) -> bool:
    """Whether a shape's edges are at an angle to the page's."""
    (x0, y0), (x1, y1) = corners[0], corners[1]
    return abs(x1 - x0) > 1 and abs(y1 - y0) > 1
