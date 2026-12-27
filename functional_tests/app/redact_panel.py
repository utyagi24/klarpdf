"""What a person does with the Find and Redact panel, for the app's functional tests (M216).

A test types in the box, ticks the options and the matches, clicks the buttons by the names on them, and reads what
the panel then shows: the matches, the reports, what the options leave out, and the message after saving. The top of
``cases/REDACT.md`` says what is in the panel. A list is found by the name that a screen reader says for it.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QDockWidget,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
)

from functional_tests.app.highlights import ORANGE, PURPLE, YELLOW, Highlight, highlights

if TYPE_CHECKING:
    from functional_tests.app.window import Window

#: The names of the three lists.
MATCHES = "Matches"
REPORTS = "Places that will not be redacted"
LEFT = "Still in the file"

#: What the panel says while it reads the pages, before the marks and after a save.
_BUSY = ("Searching", "Looking for the words again")

#: A search that takes longer than this has hung.
_TIME_LIMIT_S = 200

_ROW = re.compile(r"^(?:p\. (?P<page>\d+)|File)  (?P<text>[^\n]*)(?:\n +(?P<more>.*))?$", re.DOTALL)
_HEADING = re.compile(r"^\u201c(?P<words>.*)\u201d(?P<options>, [^:]*)?: (?P<said>.*)$", re.DOTALL)


@dataclass(frozen=True)
class Listed:
    """One row of a list: a match, a report, or a place in the message."""

    #: The page, counting from 1, or None for the whole file.
    page: int | None
    text: str
    #: What the second line says, in its parts: a match's label and flags, or a report's kind and its advice.
    says: tuple[str, ...]
    #: Whether it has a tick. None for a row with no tick box.
    ticked: bool | None

    @property
    def marked(self) -> bool:
        return "Marked" in self.says


@dataclass
class Left:
    """What the message after saving says about one search."""

    words: str
    #: The options that were ticked, such as "whole words".
    options: str
    #: The rest of its heading.
    said: str
    rows: list[Listed] = field(default_factory=list)


class RedactPanel:
    """The Find and Redact panel of one window, worked as a person works it."""

    def __init__(self, window: Window) -> None:
        self.window = window

    # ---- finding it --------------------------------------------------------------------------

    def _open_one(self) -> QDockWidget | None:
        found = [d for d in self.window.qt.findChildren(QDockWidget)
                 if d.windowTitle() == "Find and Redact" and d.isVisible()]
        return found[0] if found else None

    @property
    def qt(self) -> QDockWidget:
        panel = self._open_one()
        assert panel is not None, "the Find and Redact panel is not open"
        return panel

    def is_open(self) -> bool:
        return self._open_one() is not None

    def open(self) -> None:
        """Choose Tools ▸ Find and Redact…, if the panel is closed."""
        if not self.is_open():
            self.window.choose("Tools ▸ Find and Redact…")
        assert self.is_open(), "Tools ▸ Find and Redact… opened no panel"

    def close(self) -> None:
        """Close the panel with the button in its corner."""
        self.click("Close")
        assert not self.is_open(), "the panel is still open"

    # ---- the box, the options and the buttons ------------------------------------------------

    @property
    def _box(self) -> QLineEdit:
        return self.qt.findChild(QLineEdit)

    def search_for(self, words: str) -> None:
        """Open the panel, type ``words`` in place of what the box holds, press Enter, and wait for the search."""
        self.start_search(words)
        self.window.step_done()

    def start_search(self, words: str) -> None:
        """The same, without the wait."""
        self.open()
        self._box.selectAll()
        self._box.insert(words)   # as a paste does: QTest cannot type a letter such as ř
        self.press_enter()

    def press_enter(self) -> None:
        """Press Enter in the box."""
        QTest.keyClick(self._box, Qt.Key.Key_Return)

    def _button(self, name: str) -> QAbstractButton:
        found = [b for b in self.qt.findChildren(QAbstractButton)
                 if b.isVisible() and name in (b.text().replace("&", ""), b.accessibleName())]
        assert len(found) == 1, f"the panel has {len(found)} buttons named {name}"
        return found[0]

    def click(self, name: str) -> None:
        """Click a button, such as "Mark for Redaction" or "Select None"."""
        button = self._button(name)
        assert button.isEnabled(), f"{name} cannot be clicked"
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.window.step_done()

    def can_click(self, name: str) -> bool:
        return self._button(name).isEnabled()

    def tick_only(self, options: tuple[str, ...]) -> None:
        """Tick these options and no others."""
        self.open()
        boxes = {b.text(): b for b in self.qt.findChildren(QCheckBox) if b.isVisible()}
        assert set(options) <= set(boxes), f"the panel offers {sorted(boxes)}"
        for name, box in boxes.items():
            if box.isChecked() != (name in options):
                QTest.mouseClick(box, Qt.MouseButton.LeftButton, pos=QPoint(8, box.height() // 2))
                self.window.step_done()

    # ---- waiting for the search --------------------------------------------------------------

    def is_searching(self) -> bool:
        """Whether the panel says that it is reading the pages."""
        return self.is_open() and any(text.startswith(_BUSY) for text in self._labels())

    def wait_until_searched(self) -> None:
        """Wait, as a person does, until every page is read."""
        started = time.monotonic()
        while self.is_searching():
            assert time.monotonic() - started < _TIME_LIMIT_S, "the search did not end"
            QTest.qWait(5)

    # ---- what the panel shows ----------------------------------------------------------------

    def _labels(self) -> list[str]:
        return [label.text() for label in self.qt.findChildren(QLabel) if label.isVisible() and label.text()]

    def says(self) -> str:
        """All that the panel says beside its lists and buttons."""
        return "\n".join(self._labels())

    def _lists(self, name: str) -> list[QListWidget]:
        """The list of this name, or nothing. A list with nothing in it need not show."""
        found = [li for li in self.qt.findChildren(QListWidget) if li.isVisible() and li.accessibleName() == name]
        assert len(found) <= 1, f"the panel shows {len(found)} lists named {name}"
        return found

    def _rows(self, name: str) -> list[QListWidgetItem]:
        return [rows.item(n) for rows in self._lists(name) for n in range(rows.count())]

    def matches(self) -> list[Listed]:
        """The matches, from the top."""
        return [_listed(item) for item in self._rows(MATCHES)]

    def reports(self) -> list[Listed]:
        """The places that will not be redacted, from the top."""
        return [_listed(item) for item in self._rows(REPORTS)]

    def not_included(self) -> tuple[int, tuple[str, ...]]:
        """How many places the panel says the options leave out, and the words it names."""
        said = re.search(r"(\d+) more (?:is|are) not included: (.*?)\.?$", self.says(), re.MULTILINE)
        if said is None:
            return 0, ()
        return int(said[1]), tuple(re.sub(r" and \d+ others?$", "", said[2]).split(", "))

    def marks_applied(self) -> int:
        """How many marks the message after saving says were applied."""
        said = re.search(r"^(\d+) marks? (?:was|were) applied", self.says(), re.MULTILINE)
        assert said is not None, f"the panel does not say how many marks were applied: {self.says()!r}"
        return int(said[1])

    def shapes_left_whole(self) -> list[Listed]:
        """The drawn shapes that the message after saving says were left whole."""
        rows = iter(self._rows(LEFT))
        shapes = []
        for heading in rows:
            if "left whole" in heading.text():
                for row in rows:
                    if _ROW.match(row.text()) is None:
                        break
                    shapes.append(_listed(row))
        return shapes

    def left(self) -> dict[str, Left]:
        """What the message after saving says about each search, by its words."""
        searches: dict[str, Left] = {}
        last: Left | None = None
        for item in self._rows(LEFT):
            heading = _HEADING.match(item.text())
            if heading is not None:
                last = Left(heading["words"], (heading["options"] or "").removeprefix(", "), heading["said"])
                searches[last.words] = last
            elif last is not None:
                last.rows.append(_listed(item))
        return searches

    def click_row(self, name: str, text: str) -> None:
        """Click the row of a list that holds ``text``."""
        rows = [item for item in self._rows(name) if text in item.text()]
        assert len(rows) == 1, f"{len(rows)} rows of {name} hold {text!r}"
        self._click_item(self._lists(name)[0], rows[0])
        self.window.step_done()

    def tick(self, text: str) -> None:
        """Click the tick box of the match whose row holds ``text``."""
        rows = [item for item in self._rows(MATCHES) if text in item.text()]
        assert len(rows) == 1, f"{len(rows)} matches hold {text!r}"
        assert _listed(rows[0]).ticked is not None, f"{text!r} has no tick box"
        self._click_item(self._lists(MATCHES)[0], rows[0], on_the_box=True)
        self.window.step_done()

    @staticmethod
    def _click_item(rows: QListWidget, item: QListWidgetItem, *, on_the_box: bool = False) -> None:
        rows.scrollToItem(item)
        place = rows.visualItemRect(item)
        spot = QPoint(place.left() + 10, place.center().y()) if on_the_box else place.center()
        QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=spot)

    # ---- what the pages show -----------------------------------------------------------------

    def highlights(self, page: int | None = None) -> list[Highlight]:
        """The shapes over the matches."""
        return highlights(self.window, (YELLOW, ORANGE), page)

    def outlines(self, page: int | None = None) -> list[Highlight]:
        """The outlines around the reports that have a place on the page."""
        return highlights(self.window, (PURPLE,), page, lines=True)


def _listed(item: QListWidgetItem) -> Listed:
    row = _ROW.match(item.text())
    assert row is not None, f"a row reads {item.text()!r}"
    says = tuple(re.split(r"[;.] ", row["more"])) if row["more"] else ()
    box = item.data(Qt.ItemDataRole.CheckStateRole)
    ticked = None if box is None else Qt.CheckState(box) == Qt.CheckState.Checked
    return Listed(int(row["page"]) if row["page"] else None, row["text"], says, ticked)
