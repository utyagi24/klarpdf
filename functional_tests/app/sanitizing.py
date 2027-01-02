"""What a person does to sanitize a file in the app, for the app's functional tests (M219).

The names of the panel and its buttons, and what is in it, are in this file only.
"""

from __future__ import annotations

import re
import time
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QDockWidget,
    QLabel,
    QProgressBar,
    QTreeWidget,
    QTreeWidgetItem,
)

from functional_tests.app.highlights import PURPLE, Highlight, highlights
from functional_tests.sanitize_expected import KINDS, Found, Says

if TYPE_CHECKING:
    from functional_tests.app.window import Window

ITEM = "File ▸ Export ▸ Sanitized PDF…"
#: The button in the Find and Redact panel that opens the same panel.
IN_THE_PANEL = "Sanitize…"
GO_ON, AGAIN = "Sanitize and Save As…", "Look Again"

_KIND_OF = {name: kind for kind, name in KINDS.items()}
_HEADING = re.compile(r"^(?P<name>.*) \((?P<count>\d+)\)$")
_ROW = re.compile(r"^(?:p\. (?P<page>\d+)|File)  (?P<text>.*)$", re.DOTALL)
_NOT_CHECKED = re.compile(
    r"^Page (\d+): KlarPDF looked for covered text and pictures, but not for covered drawings such as a signature, "
    r"because too many shapes lie on top of each other\.$", re.MULTILINE)
#: What the panel warns about.
_WARNING = re.compile(r"signed this file|but not for covered drawings|use Flattened PDF first, and sanitize")
_COUNTED = re.compile(r"^(?P<name>.*): (?P<count>\d+)$")
#: Where the tick box of a row is, from its left end.
_TICK_BOX = 8
#: Work that takes longer than this has hung.
_TIME_LIMIT_S = 200


@dataclass(frozen=True)
class Place:
    """What the document shows after a click on a finding."""

    page: int
    outlines: list[Highlight]
    #: The text of the finding that is chosen.
    chosen: str


@dataclass(frozen=True)
class Closed:
    """How the panel closed while KlarPDF was reading."""

    #: How many seconds after the click, or after the key, the panel was gone.
    took_s: float
    #: What the panel said before, and how far its bar was, from 0 to 100.
    said: str
    bar: int


@dataclass
class Kinds:
    """What the panel showed once it had its list."""

    #: The kinds, with their ticks.
    found: list[Found]
    #: What the panel said beside the list.
    says: str
    #: The pages on which the panel says that KlarPDF did not look for covered shapes.
    not_checked: tuple[int, ...]
    #: What the document showed after each click on a finding.
    places: list[Place] = field(default_factory=list)


class SanitizePanel:
    """The Sanitize panel of one window, worked as a person works it."""

    def __init__(self, window: Window) -> None:
        self.window = window

    def _open_ones(self) -> list[QDockWidget]:
        return [d for d in self.window.qt.findChildren(QDockWidget) if d.windowTitle() == "Sanitize" and d.isVisible()]

    def is_open(self) -> bool:
        return bool(self._open_ones())

    @property
    def qt(self) -> QDockWidget:
        [panel] = self._open_ones()
        return panel

    def open(self, *, from_the_panel: bool = False) -> Kinds:
        """Choose File ▸ Export ▸ Sanitized PDF…, or click the button in Find and Redact. Gives what the panel shows
        when it has read the pages."""
        if from_the_panel:
            self.window.panel.click(IN_THE_PANEL)
        else:
            self.window.choose(ITEM)
        assert self.is_open(), "the Sanitize panel did not open"
        self._wait()
        return Kinds(self.found(), self.says(), _not_checked(self.says()))

    def close_while_it_reads(self, after_s: float, key: str = "") -> Closed:
        """Choose File ▸ Export ▸ Sanitized PDF…, and close the panel ``after_s`` seconds later, with the button in its
        corner or with ``key``. As long as KlarPDF reads, the click waits until the window takes it."""
        started, closed = time.monotonic(), []

        def close() -> None:
            [bar] = [one for one in self.qt.findChildren(QProgressBar) if one.isVisible()]
            says, done = self.says(), bar.value()
            if key:
                QTest.keySequence(QApplication.focusWidget(), key)
            else:
                QTest.mouseClick(self._buttons("Close")[0], Qt.MouseButton.LeftButton)
            assert not self.is_open(), "the panel is still open"
            closed.append(Closed(time.monotonic() - started - after_s, says, done))

        QTimer.singleShot(round(after_s * 1000), self.window.qt, close)
        self.window.choose(ITEM)   # this comes back when KlarPDF has stopped reading
        assert closed, f"KlarPDF did not read for {after_s} seconds"
        return closed[0]

    def close(self) -> None:
        """Close the panel with the button in its corner."""
        self.click("Close")
        assert not self.is_open(), "the panel is still open"

    def _wait(self) -> None:
        """Wait, as a person does, until KlarPDF has read or written the pages."""
        started = time.monotonic()
        while any(bar.isVisible() for bar in self.qt.findChildren(QProgressBar)):
            assert time.monotonic() - started < _TIME_LIMIT_S, "the work did not end"
            QTest.qWait(5)

    # ---- the buttons ---------------------------------------------------------------------------

    def _buttons(self, name: str) -> list[QAbstractButton]:
        found = [b for b in self.qt.findChildren(QAbstractButton)
                 if b.isVisible() and name in (b.text().replace("&", ""), b.accessibleName())]
        assert len(found) <= 1, f"the panel has {len(found)} buttons named {name}"
        return found

    def can_click(self, name: str) -> bool:
        return any(button.isEnabled() for button in self._buttons(name))

    def click(self, name: str) -> None:
        assert self.can_click(name), f"{name} cannot be clicked"
        QTest.mouseClick(self._buttons(name)[0], Qt.MouseButton.LeftButton)
        self.window.step_done()
        if self.is_open():
            self._wait()

    # ---- what it shows -------------------------------------------------------------------------

    def says(self) -> str:
        """All that the panel says beside its list and buttons."""
        said = "\n".join(label.text() for label in self._labels())
        plain = [line for line in said.split("\n") if _WARNING.search(line) and line not in self._warns().split("\n")]
        assert not plain, f"this does not stand out as a warning: {plain}"
        return said

    def _labels(self) -> list[QLabel]:
        return [label for label in self.qt.findChildren(QLabel) if label.isVisible()]

    def _warns(self) -> str:
        """What the panel says with a sign beside it, and on a yellow ground."""
        body = self.qt.widget()
        picture = body.grab().toImage()

        def is_yellow(label: QLabel) -> bool:
            corner = label.mapTo(body, QPoint(0, 0)) * picture.devicePixelRatio()
            colour = picture.pixelColor(corner)
            return colour.red() - colour.blue() > 40 and colour.green() - colour.blue() > 30

        signs = {label.parentWidget() for label in self._labels() if not label.pixmap().isNull()}
        return "\n".join(one.text() for one in self._labels() if one.parentWidget() in signs and is_yellow(one))

    def _list(self) -> QTreeWidget | None:
        lists = [one for one in self.qt.findChildren(QTreeWidget) if one.isVisible()]
        assert len(lists) <= 1, f"the panel has {len(lists)} lists"
        return lists[0] if lists else None

    def is_list_greyed_out(self) -> bool:
        rows = self._list()
        return rows is not None and not rows.isEnabled()

    def found(self) -> list[Found]:
        """The kinds in the list, with their ticks."""
        rows = self._list()
        return [_found(item) for item in _tops(rows)] if rows is not None else []

    def _rows(self) -> tuple[QTreeWidget, dict[str, QTreeWidgetItem]]:
        rows = self._list()
        assert rows is not None, "the panel has no list"
        return rows, {_heading(item)[0]: item for item in _tops(rows)}

    # ---- working with the list -----------------------------------------------------------------

    def change_ticks(self, tick: Collection[str] = (), untick: Collection[str] = ()) -> None:
        for kind in (*tick, *untick):
            rows, kinds = self._rows()
            _click_box(rows, kinds[kind], ticked=kind in tick)
            self.window.step_done()

    def choose_finding(self, which: tuple[str, str] | Qt.Key) -> Place:
        """Click a finding, given by its kind and its text, or press a key in the list. Gives what the document shows
        then."""
        rows, kinds = self._rows()
        if isinstance(which, Qt.Key):
            QTest.keyClick(rows, which)
        else:
            _click_finding(rows, kinds[which[0]], which[1])
        self.window.step_done()
        chosen = [item.text(0).partition("  ")[2] for item in rows.selectedItems()]
        return Place(self.window.page_shown(), highlights(self.window, (PURPLE,), lines=True), "".join(chosen))

    def write(self, to: Path | None = None, *, replaces: bool = False) -> tuple[Path, str, Says]:
        """Click Sanitize and Save As…, and leave the name that KlarPDF suggests, or give another. ``replaces``: the
        file is there, and may be replaced. Gives the new file, the title of the window that the question for its name
        lay over, and what the panel says then."""
        watch, path = self.window.user.watch, self.window.path
        out = to.with_suffix(".pdf") if to else path.with_name(f"{path.stem} (sanitized).pdf")
        named = watch.save_to(to)
        if replaces:
            watch.answer("Yes", "already exists")
        self.click(GO_ON)
        assert out.exists(), f"{out.name} was not written"
        assert out.name in self.says(), f"the panel says {self.says()!r}"
        return out, named.over, _says(self.says())


def _tops(rows: QTreeWidget) -> list[QTreeWidgetItem]:
    return [rows.topLevelItem(n) for n in range(rows.topLevelItemCount())]


def _heading(item: QTreeWidgetItem) -> tuple[str, int]:
    """The kind of a row, and its number."""
    found = _HEADING.match(item.text(0))
    assert found is not None and found["name"] in _KIND_OF, f"a row of the list reads {item.text(0)!r}"
    return _KIND_OF[found["name"]], int(found["count"])


def _found(item: QTreeWidgetItem) -> Found:
    things = []
    for text in (item.child(n).text(0) for n in range(item.childCount())):
        row = _ROW.match(text)
        assert row is not None, f"a row in {item.text(0)!r} reads {text!r}"
        things.append((int(row["page"]) if row["page"] else None, row["text"]))
    kind, count = _heading(item)
    return Found(kind, count, item.checkState(0) == Qt.CheckState.Checked, tuple(things))


def _click_box(rows: QTreeWidget, item: QTreeWidgetItem, *, ticked: bool) -> None:
    """Click the tick box of a row, and see that it changes."""
    assert (item.checkState(0) == Qt.CheckState.Checked) != ticked, f"{item.text(0)} has that tick already"
    rows.scrollToItem(item)
    place = rows.visualItemRect(item)
    QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton,
                     pos=QPoint(place.left() + _TICK_BOX, place.center().y()))
    assert (item.checkState(0) == Qt.CheckState.Checked) == ticked, f"a click did not change {item.text(0)}"


def _click_finding(rows: QTreeWidget, kind: QTreeWidgetItem, text: str) -> None:
    """Open a kind, and click the finding in it that has this text."""
    kind.setExpanded(True)
    [item] = [kind.child(n) for n in range(kind.childCount()) if kind.child(n).text(0).partition("  ")[2] == text]
    rows.scrollToItem(item)
    QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=rows.visualItemRect(item).center())


def sanitize(window: Window, to: Path | None = None, *, tick: Collection[str] = (), untick: Collection[str] = (),
             from_the_panel: bool = False) -> tuple[Path, Kinds, Says]:
    """Open the panel, change the ticks, write the new file, and close the panel. Gives the new file, what the panel
    showed at first, and what it says in the end."""
    panel = window.sanitize
    kinds = panel.open(from_the_panel=from_the_panel)
    panel.change_ticks(tick, untick)
    out, _over, says = panel.write(to)
    panel.close()
    return out, kinds, says


def look(window: Window, *, clicks: Sequence[tuple[str, str] | Qt.Key] = ()) -> Kinds:
    """Open the panel, click ``clicks`` in its list, and close it."""
    kinds = window.sanitize.open()
    kinds.places = [window.sanitize.choose_finding(which) for which in clicks]
    window.sanitize.close()
    return kinds


def _says(text: str) -> Says:
    """What the panel says afterwards: a line for each kind that went, and after "Still in the file" one for each that
    stays."""
    counts: dict[str, dict[str, int]] = {"removed": {}, "still": {}}
    part, signed = "removed", ""
    for line in text.split("\n"):
        if line.startswith("Still in the file"):
            part = "still"
        elif line.startswith("Signature removed: "):
            signed = line.partition(": ")[2]
        elif (found := _COUNTED.match(line)) and found["name"] in _KIND_OF:
            counts[part][_KIND_OF[found["name"]]] = int(found["count"])
    return Says(counts["removed"], counts["still"], (signed,) if signed else (), not_checked=_not_checked(text),
                text=text)


def _not_checked(text: str) -> tuple[int, ...]:
    return tuple(int(page) for page in _NOT_CHECKED.findall(text))
