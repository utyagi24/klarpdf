"""What a person does to sanitize a file in the app, for the app's functional tests (M219).

The names of the windows, and what is in them, are in this file only.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QProgressBar, QPushButton, QTreeWidget, QTreeWidgetItem, QWidget

from functional_tests.app.highlights import PURPLE, Highlight, highlights
from functional_tests.app.window import Shown
from functional_tests.sanitize_expected import KINDS, Found, Says

if TYPE_CHECKING:
    from functional_tests.app.window import Window

ITEM = "File ▸ Export ▸ Sanitized PDF…"
#: The button in the Find and Redact panel that opens the same window.
IN_THE_PANEL = "Sanitize…"
MESSAGE = "File sanitized"
GO_ON, CANCEL = "Sanitize and Save As…", "Cancel"

_KIND_OF = {name: kind for kind, name in KINDS.items()}
_HEADING = re.compile(r"^(?P<name>.*) \((?P<count>\d+)\)$")
_ROW = re.compile(r"^(?:p\. (?P<page>\d+)|File)  (?P<text>.*)$", re.DOTALL)
_COUNTED = re.compile(r"^(?P<name>.*): (?P<count>\d+)$")
#: Where the tick box of a row is, from its left end.
_TICK_BOX = 8


@dataclass(frozen=True)
class Place:
    """What the document behind the window shows after a click on a finding."""

    page: int
    outlines: list[Highlight]
    #: The text of the finding that is chosen.
    chosen: str


@dataclass
class Kinds:
    """The window with the kinds. A case says what to do with it, and it then has what the window showed. With no
    ``button``, the window stays open, and is in ``dialog``."""

    name: str
    button: str = GO_ON
    tick: Collection[str] = ()
    untick: Collection[str] = ()
    #: The kinds, with the ticks that they had when the window opened, or when it showed again.
    found: list[Found] = field(default_factory=list)
    #: What the window says beside the list.
    says: str = ""
    #: What to click in the list first: findings, each by its kind and its text, or a key to press there. For
    #: SANITIZE-24, with the window whose document shows them.
    clicks: Sequence[tuple[str, str] | Qt.Key] = ()
    window: Window | None = None
    #: What the document showed after each of them.
    places: list[Place] = field(default_factory=list)
    dialog: QWidget | None = None

    def give(self, dialog: QWidget) -> bool | None:
        if dialog.windowTitle() != f"Sanitize {self.name}":
            return False
        buttons = {b.text().replace("&", ""): b for b in dialog.findChildren(QPushButton)}
        assert {GO_ON, CANCEL} <= buttons.keys(), f"the window has the buttons {sorted(buttons)}"
        if not buttons[GO_ON].isEnabled():
            return None   # it is still reading the pages
        self.says = "\n".join(label.text() for label in dialog.findChildren(QLabel) if label.isVisible())
        lists = [one for one in dialog.findChildren(QTreeWidget) if one.isVisible()]
        assert len(lists) <= 1, f"the window has {len(lists)} lists"
        rows = {kind: item for one in lists for item in _tops(one) if (kind := _heading(item)[0])}
        self.found = self.found or [_found(item) for item in rows.values()]
        if self.window is not None and len(self.places) < len(self.clicks):
            click = self.clicks[len(self.places)]
            if isinstance(click, Qt.Key):
                QTest.keyClick(lists[0], click)
            else:
                _click_finding(lists[0], rows[click[0]], click[1])
            chosen = [item.text(0).partition("  ")[2] for item in lists[0].selectedItems()]
            self.places.append(Place(self.window.page_shown(), highlights(self.window, (PURPLE,), lines=True),
                                     "".join(chosen)))
            return None   # a person looks at the page now
        if not self.button and self.window is not None:
            assert dialog.windowModality() == Qt.WindowModality.WindowModal, "it locks the other documents too"
            self.window.user.watch.left_open.append(dialog)
            self.dialog = dialog
            return True
        for kind in (*self.tick, *self.untick):
            _click_box(lists[0], rows[kind], ticked=kind in self.tick)
        # A moment later: the click opens the window that asks for a name, and waits until that one is closed.
        QTimer.singleShot(0, lambda: QTest.mouseClick(buttons[self.button], Qt.MouseButton.LeftButton))
        return True


@dataclass
class _After(Shown):
    """The message after. Until it comes, the window with the kinds shows how far KlarPDF is."""

    def give(self, dialog: QWidget) -> bool | None:
        busy = any(bar.isVisible() for bar in dialog.findChildren(QProgressBar))
        return None if busy and dialog.windowTitle().startswith("Sanitize ") else super().give(dialog)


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
             replaces: bool = False, from_the_panel: bool = False) -> tuple[Path, Kinds, Says]:
    """Choose File ▸ Export ▸ Sanitized PDF…, or click the button in the panel. Change the ticks, go on, and leave the
    name that KlarPDF suggests, or give another. ``replaces``: the file is there, and may be replaced. Gives the new
    file, the window with the kinds, and what the message says."""
    watch, kinds = window.user.watch, Kinds(window.path.name, tick=tick, untick=untick)
    out = to.with_suffix(".pdf") if to else window.path.with_name(f"{window.path.stem} (sanitized).pdf")
    watch.expect(kinds)
    watch.save_to(to)
    if replaces:
        watch.answer("Yes", "already exists")
    message = _After(MESSAGE, "Close")
    watch.expect(message)
    _open(window, from_the_panel)
    assert out.exists(), f"{out.name} was not written"
    return out, kinds, _says(message)


def look(window: Window, *, from_the_panel: bool = False, clicks: Sequence[tuple[str, str] | Qt.Key] = ()) -> Kinds:
    """Open the window with the kinds, click ``clicks`` in it, and choose Cancel."""
    kinds = Kinds(window.path.name, CANCEL, clicks=clicks, window=window)
    window.user.watch.expect(kinds)
    _open(window, from_the_panel)
    return kinds


def leave_open(window: Window) -> Kinds:
    """Open the window with the kinds, and leave it open."""
    kinds = Kinds(window.path.name, "", window=window)
    window.user.watch.expect(kinds)
    _open(window, from_the_panel=False)
    return kinds


def go_on(window: Window, kinds: Kinds) -> tuple[Path, str, Says]:
    """Go on in the window that was left open. Gives the new file, the title of the window that the question for its
    name lay over, and what the message says."""
    watch, message = window.user.watch, _After(MESSAGE, "Close")
    named = watch.save_to(None)
    watch.expect(message)
    _click(kinds, GO_ON)
    window.step_done()
    return window.path.with_name(f"{window.path.stem} (sanitized).pdf"), named.over, _says(message)


def cancel(window: Window, kinds: Kinds) -> None:
    """Choose Cancel in the window that was left open."""
    _click(kinds, CANCEL)
    window.step_done()


def _click(kinds: Kinds, name: str) -> None:
    assert kinds.dialog is not None and kinds.dialog.isVisible(), "the window with the kinds is not open"
    [button] = [b for b in kinds.dialog.findChildren(QPushButton) if b.text().replace("&", "") == name]
    spot = button.mapTo(kinds.dialog, button.rect().center())   # to the window, as a click with a mouse goes
    QTest.mouseClick(kinds.dialog.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)


def cancel_the_name(window: Window, *, untick: Collection[str], from_the_panel: bool) -> tuple[Kinds, Kinds]:
    """Take ticks off, go on, and choose Cancel where KlarPDF asks for the name. Then choose Cancel in the window with
    the kinds, which is still open. Gives what that window showed before and after."""
    watch = window.user.watch
    first, then = Kinds(window.path.name, untick=untick), Kinds(window.path.name, CANCEL)
    watch.expect(first)
    watch.save_to(None, "Cancel")
    watch.expect(then)
    _open(window, from_the_panel)
    return first, then


def _open(window: Window, from_the_panel: bool) -> None:
    if from_the_panel:
        window.panel.click(IN_THE_PANEL)
    else:
        window.choose(ITEM)


def _says(message: Shown) -> Says:
    """What the message says: a line for each kind that went, and after "Still in the file" one for each that stays."""
    counts: dict[str, dict[str, int]] = {"removed": {}, "still": {}}
    part, signed = "removed", ""
    for line in message.text.split("\n"):
        if line.startswith("Still in the file"):
            part = "still"
        elif line.startswith("Signature removed: "):
            signed = line.partition(": ")[2]
        elif (found := _COUNTED.match(line)) and found["name"] in _KIND_OF:
            counts[part][_KIND_OF[found["name"]]] = int(found["count"])
    return Says(counts["removed"], counts["still"], (signed,) if signed else (), text=message.text)
