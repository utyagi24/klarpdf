"""What a person does with the Find and Redact panel, for the app's functional tests (M216).

A test types in the box, ticks the options and the matches, clicks the buttons by the names on them, and reads what
the panel then shows in its three sections: the matches, the marks, and what stays in the file. The top of
``cases/REDACT.md`` says what is in the panel. A list is found by the name that a screen reader says for it.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QDockWidget,
    QLabel,
    QLineEdit,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
)

from functional_tests.app.highlights import ORANGE, PURPLE, YELLOW, Highlight, highlights
from functional_tests.app.tags import tags_of

if TYPE_CHECKING:
    from functional_tests.app.window import Shown, Window

#: The title of the question that a save with marks asks.
QUESTION = "Apply redactions?"
#: The names of the three lists. The last two are also the names of their sections.
MATCHES = "Matches"
MARKS = "Marks"
STAYS = "Stays in the file"
#: The groups that a search can have in the last list.
NO_MARK = "matches with no mark"
LEFT_OUT = "left out by the options"
NOT_POSSIBLE = "no mark possible"

#: What the panel says while it reads the pages, before the marks and after a save.
_BUSY = ("Searching", "Looking for the words again")

#: A search that takes longer than this has hung.
_TIME_LIMIT_S = 200

_ROW = re.compile(r"^(?:p\. (?P<page>\d+)|File)  (?P<text>[^\n]*)(?:\n(?P<more>.*))?$", re.DOTALL)
_SECTION = re.compile(r"^(?P<name>.*) \((?P<count>\d+)\)$")
#: The heading of a group in "Stays in the file": the words with the options, and on the next line what the group has.
_HEADING = re.compile(r"^\u201c(?P<words>.*)\u201d(?P<options>, .*)?\n(?P<said>.*?)(?: \((?P<count>\d+)\))?$",
                      re.DOTALL)
#: Where the arrow of a group is, or the tick box of a match.
_LEFT_END = 8


@dataclass(frozen=True)
class Listed:
    """One row of a list: a match, a mark, or a place that stays in the file."""

    #: The page, counting from 1, or None for the whole file.
    page: int | None
    text: str
    #: What the second line says, in its parts: a match's label and flags, or a report's kind and its advice.
    says: tuple[str, ...]
    #: Whether it has a tick. None for a row with no tick box.
    ticked: bool | None
    #: What is on the button at the end of the row, such as "Mark". Empty when it has none.
    button: str


@dataclass
class Left:
    """What "Stays in the file" has for one search."""

    words: str
    #: The options that were ticked, such as "whole words".
    options: str
    #: Its groups, by what their headings say.
    groups: dict[str, list[Listed]] = field(default_factory=dict)

    def counts(self) -> dict[str, int]:
        return {said: len(rows) for said, rows in self.groups.items()}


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

    def words_in_the_box(self) -> str:
        return self._box.text()

    def _buttons(self, name: str) -> list[QAbstractButton]:
        """The button of this name. One that is not needed need not show."""
        found = [b for b in self.qt.findChildren(QAbstractButton)
                 if b.isVisible() and name in (b.text().replace("&", ""), b.accessibleName())]
        assert len(found) <= 1, f"the panel has {len(found)} buttons named {name}"
        return found

    def click(self, name: str) -> None:
        """Click a button, such as "Mark for Redaction" or "Select None"."""
        assert self.can_click(name), f"{name} cannot be clicked"
        QTest.mouseClick(self._buttons(name)[0], Qt.MouseButton.LeftButton)
        self.window.step_done()

    def apply_and_save_as(self, suggested: Path) -> Shown:
        """Click Apply and Save As…, leave the name that KlarPDF suggests, which should be this one, and choose Apply
        and Save. Gives what the question said."""
        watch = self.window.user.watch
        watch.save_to(None)
        said = watch.read(QUESTION, "Apply and Save")
        self.click("Apply and Save As…")
        assert suggested.exists(), f"{suggested.name} was not saved"
        self.window.path = suggested
        self.wait_until_searched()
        return said

    def can_click(self, name: str) -> bool:
        return any(button.isEnabled() for button in self._buttons(name))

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

    def sections(self) -> dict[str, int]:
        """The numbers in the headings of Marks and of "Stays in the file"."""
        headings = [_SECTION.match(b.text()) for b in self.qt.findChildren(QToolButton) if b.isVisible()]
        return {found["name"]: int(found["count"]) for found in headings if found is not None}

    def space_above(self) -> int:
        """How much room is empty between the title of the panel and its first section, in pixels."""
        tops = [b.mapTo(self.qt, QPoint(0, 0)).y() for b in self.qt.findChildren(QToolButton) if b.isVisible()]
        return min(tops) - self.qt.widget().y()

    def shows(self, name: str) -> bool:
        """Whether the list shows. One with nothing in it does not."""
        return self._list(name) is not None

    def _list(self, name: str) -> QTreeWidget | None:
        found = [li for li in self.qt.findChildren(QTreeWidget) if li.isVisible() and li.accessibleName() == name]
        assert len(found) <= 1, f"the panel shows {len(found)} lists named {name}"
        return found[0] if found else None

    def _groups(self, name: str) -> list[tuple[QTreeWidgetItem, list[QTreeWidgetItem]]]:
        """The headings of a list, each with its rows. The matches have no heading, so each of them is one."""
        rows = self._list(name)
        tops = [rows.topLevelItem(n) for n in range(rows.topLevelItemCount())] if rows is not None else []
        return [(top, [top.child(n) for n in range(top.childCount())]) for top in tops]

    def _rows(self, name: str) -> list[QTreeWidgetItem]:
        groups = self._groups(name)
        return [top for top, _rows in groups] if name == MATCHES else [row for _top, rows in groups for row in rows]

    def matches(self) -> list[Listed]:
        """The matches in the list of the search: those that are not under a mark."""
        return [_listed(item) for item in self._rows(MATCHES)]

    def marks(self) -> dict[str, list[Listed]]:
        """The marks, by the heading of their group, without the number in it."""
        groups = {}
        for heading, rows in self._groups(MARKS):
            found = _SECTION.match(heading.text(0))
            assert found is not None and int(found["count"]) == len(rows), f"a heading reads {heading.text(0)!r}"
            groups[found["name"]] = [_listed(row) for row in rows]
        return groups

    def stays(self) -> dict[str, Left]:
        """What stays in the file of what was searched for, by the words."""
        searches: dict[str, Left] = {}
        for heading, rows in self._groups(STAYS):
            found = _HEADING.match(heading.text(0))
            if found is None:
                continue   # the shapes that were left whole
            words, options = found["words"], (found["options"] or "").removeprefix(", ")
            left = searches.setdefault(words, Left(words, options))
            assert int(found["count"] or 0) == len(rows), f"a heading reads {heading.text(0)!r}"
            left.groups[found["said"]] = [_listed(row) for row in rows]
        return searches

    def reports(self, words: str) -> list[Listed]:
        """The places where no mark is possible, for a search."""
        left = self.stays().get(words)
        return left.groups.get(NOT_POSSIBLE, []) if left is not None else []

    def not_included(self) -> tuple[int, tuple[str, ...]]:
        """How many places the panel says the options leave out, and the words it names."""
        said = re.search(r"(\d+) more (?:is|are) not included: (.*?)\.?$", self.says(), re.MULTILINE)
        if said is None:
            return 0, ()
        return int(said[1]), tuple(re.sub(r" and \d+ others?$", "", said[2]).split(", "))

    def marks_applied(self) -> int:
        """How many marks the panel says were applied, after saving."""
        said = re.search(r"^(\d+) marks? (?:was|were) applied", self.says(), re.MULTILINE)
        assert said is not None, f"the panel does not say how many marks were applied: {self.says()!r}"
        return int(said[1])

    def shapes_left_whole(self) -> list[Listed]:
        """The drawn shapes that the panel says were left whole, after saving."""
        return [_listed(row) for top, rows in self._groups(STAYS) if "left whole" in top.text(0) for row in rows]

    # ---- working with the rows ---------------------------------------------------------------

    def tags(self, name: str) -> list[int]:
        """How many blue tags each row of a list has."""
        rows = self._list(name)
        assert rows is not None, f"{name} shows no list"
        return [tags_of(rows, rows.indexFromItem(item, 0)) for item in self._rows(name)]

    def scrolled_to(self, name: str) -> int:
        """How far a list is scrolled down, in pixels."""
        rows = self._list(name)
        return rows.verticalScrollBar().value() if rows is not None else 0

    def scroll_past(self, name: str, *, page: int) -> None:
        """Turn the mouse wheel over a list until its rows for ``page`` are above what shows."""
        rows, item = self._list(name), [item for item in self._rows(name) if _listed(item).page == page][-1]
        assert rows is not None
        while rows.visualItemRect(item).bottom() > 0:
            before = self.scrolled_to(name)
            over = rows.viewport().mapTo(self.window.qt, rows.viewport().rect().center())
            QTest.wheelEvent(self.window.qt.windowHandle(), over, QPoint(0, -120))
            self.window.step_done()
            assert self.scrolled_to(name) > before, f"{name} cannot be scrolled past page {page}"

    def _item(self, name: str, text: str) -> QTreeWidgetItem:
        """The row that holds ``text``, or the heading that begins with it."""
        found = [item for item in self._rows(name) if text in item.text(0)]
        found += [top for top, _rows in self._groups(name) if name != MATCHES and top.text(0).startswith(text)]
        assert len(found) == 1, f"{len(found)} rows of {name} hold {text!r}"
        return found[0]

    def click_row(self, name: str, text: str) -> None:
        """Click the row of a list that holds ``text``, or the heading of a group."""
        self._click(name, text, 0)

    def click_button(self, name: str, text: str) -> None:
        """Click the button at the end of a row, or of the heading of a group: the \u00d7 or Mark."""
        assert self._item(name, text).text(1), f"{text!r} has no button"
        self._click(name, text, 1)

    def tick(self, text: str) -> None:
        """Click the tick box of the match whose row holds ``text``."""
        assert _listed(self._item(MATCHES, text)).ticked is not None, f"{text!r} has no tick box"
        self._click(MATCHES, text, 0, on_the_box=True)

    def _click(self, name: str, text: str, column: int, *, on_the_box: bool = False) -> None:
        rows, item = self._list(name), self._item(name, text)
        assert rows is not None
        rows.scrollToItem(item)
        place = rows.visualRect(rows.indexFromItem(item, column))
        spot = QPoint(place.left() + _LEFT_END, place.center().y()) if on_the_box else place.center()
        QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=spot)
        self.window.step_done()

    def tip(self, name: str, text: str) -> str:
        """Rest the mouse on the row of a list that holds ``text``, and read the tip that shows."""
        rows = self._list(name)
        assert rows is not None
        line = rows.visualItemRect(self._item(name, text))   # it can be wider than the panel
        return self.window.tip_over(rows.viewport(), QPoint(line.left() + 20, line.center().y()))

    def press_in(self, name: str, *keys: Qt.Key) -> None:
        """Press keys in a list."""
        for key in keys:
            QTest.keyClick(self._list(name), key)
            self.window.step_done()

    # ---- what the pages show -----------------------------------------------------------------

    def highlights(self, page: int | None = None) -> list[Highlight]:
        """The shapes over the matches."""
        return highlights(self.window, (YELLOW, ORANGE), page)

    def outlines(self, page: int | None = None) -> list[Highlight]:
        """The outlines around the reports that have a place on the page."""
        return highlights(self.window, (PURPLE,), page, lines=True)


def _listed(item: QTreeWidgetItem) -> Listed:
    row = _ROW.match(item.text(0))
    assert row is not None, f"a row reads {item.text(0)!r}"
    says = tuple(re.split(r"[;.] ", row["more"])) if row["more"] else ()
    box = item.data(0, Qt.ItemDataRole.CheckStateRole)
    ticked = None if box is None else Qt.CheckState(box) == Qt.CheckState.Checked
    return Listed(int(row["page"]) if row["page"] else None, row["text"], says, ticked, item.text(1))
