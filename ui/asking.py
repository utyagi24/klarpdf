"""Ask the reader something in one window, while all other windows go on (M240).

Qt's own ``exec()`` shows a dialog and waits in place until it is answered. With a dialog in two windows, the first one
then waits for the second: a Save As that was answered in A would write nothing before the reader had finished in B. So
nothing here waits like that. What the reader does, such as Save As, is an ``async`` function. Where it asks, it stops::

    async def _rename(self) -> bool:
        if not await ask(NameQuestion(self)):
            return False
        ...

:func:`start` runs such a function until it asks something, and comes back. Qt then goes on with everything else. When
that dialog is answered, the function goes on from the same line, whatever is open in another window. What a menu item
calls is marked with :func:`starts`.

A dialog locks the window that it was opened from, and no other. One that belongs to no window, such as the password to
open a file, locks none. Everything that other windows can change in the meantime, such as which files are open, has to
be read after the answer and not before.
"""

from __future__ import annotations

from collections.abc import Callable, Coroutine, Generator
from functools import wraps
from typing import Any, TypeVar

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QDialog, QFileDialog, QInputDialog, QMessageBox, QWidget

from klarpdf.model.tuples import Color

_Gives = TypeVar("_Gives")
_Window = TypeVar("_Window")

_Button = QMessageBox.StandardButton


class ask:
    """Show ``dialog``, and go on with its result when the reader has answered."""

    def __init__(self, dialog: QDialog) -> None:
        self._dialog = dialog

    def __await__(self) -> Generator[QDialog, int, int]:
        return (yield self._dialog)


def _show(dialog: QDialog) -> None:
    """Put it on screen. It locks its own window, and this comes back at once. The unit tests put an answer here."""
    QDialog.open(dialog)   # the window for printing has an ``open`` of its own, which takes other things


def start(work: Coroutine[QDialog, Any, _Gives], later: Callable[[_Gives], None] | None = None) -> _Gives | None:
    """Run ``work`` until it asks something. Gives what it gives when it asks nothing, and ``None`` while it still waits
    for an answer. ``later`` gets what it gives after it had to wait."""
    gave: list[_Gives] = []
    asked: list[QDialog] = []
    waited = False

    def go_on(answer: int | None = None) -> None:
        dialog = None
        try:
            dialog = work.send(answer)
        except StopIteration as done:
            gave.append(done.value)
        finally:
            if dialog is None:   # it is over, also with an error. Or the window would keep each dialog that it opened
                for one in asked:
                    one.deleteLater()
        if dialog is not None:
            asked.append(dialog)
            dialog.finished.connect(go_on)
            _show(dialog)
        elif waited and later is not None:
            later(gave[0])

    go_on()
    waited = True
    return gave[0] if gave else None


def starts(work: Callable[[_Window], Coroutine[QDialog, Any, _Gives]]) -> Callable[[_Window], _Gives | None]:
    """Mark an ``async`` method that a menu item or a button calls. Calling it then runs it with :func:`start`. It takes
    nothing else: to a function that can, a menu item passes whether it is checked."""
    @wraps(work)
    def started(self: _Window) -> _Gives | None:
        return start(work(self))

    return started


def dialog_of(window: QWidget) -> QDialog | None:
    """The dialog that locks ``window`` now. Qt's ``activeModalWidget`` knows only the newest one of all windows."""
    return next((one for one in reversed(window.findChildren(QDialog)) if one.isVisible() and one.isModal()), None)


async def choose(parent: QWidget, title: str, text: str, buttons: _Button, default: _Button,
                 icon: QMessageBox.Icon = QMessageBox.Icon.Warning) -> _Button:
    """Ask a question, and give the button that the reader chose."""
    box = QMessageBox(icon, title, text, buttons, parent)
    box.setDefaultButton(default)
    await ask(box)
    return box.standardButton(box.clickedButton())


async def say(parent: QWidget, title: str, text: str, icon: QMessageBox.Icon = QMessageBox.Icon.Information) -> None:
    """Show a message, and go on when the reader has closed it."""
    await ask(QMessageBox(icon, title, text, _Button.Ok, parent))


def tell(parent: QWidget, title: str, text: str, icon: QMessageBox.Icon = QMessageBox.Icon.Information) -> None:
    """Show a message. Nothing waits for it."""
    start(say(parent, title, text, icon))


async def number(parent: QWidget, title: str, text: str, suggested: int, least: int, most: int) -> int | None:
    """Ask for a whole number. ``None`` when the reader chose Cancel."""
    dialog = QInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(text)
    dialog.setInputMode(QInputDialog.InputMode.IntInput)
    dialog.setIntRange(least, most)
    dialog.setIntValue(suggested)
    return dialog.intValue() if await ask(dialog) else None


async def pick_color(parent: QWidget, title: str, now: Color) -> Color | None:
    """Ask for a colour, beginning with the one that it has ``now``. ``None`` when the reader chose Cancel."""
    dialog = QColorDialog(QColor.fromRgbF(*now), parent)
    dialog.setWindowTitle(title)
    if not await ask(dialog):
        return None
    chosen = dialog.selectedColor()
    return chosen.redF(), chosen.greenF(), chosen.blueF()


async def name_to_open(parent: QWidget | None, title: str, kinds: str) -> str:
    """Ask for a file to read. Empty when the reader chose Cancel. Without a ``parent``, no window is locked."""
    dialog = QFileDialog(parent, title, "", kinds)
    dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
    dialog.setSupportedSchemes(["file"])
    return dialog.selectedFiles()[0] if await ask(dialog) else ""


async def name_to_save(parent: QWidget, title: str, suggested: str, kinds: str) -> tuple[str, str]:
    """Ask for the name of a file to write, and which of the ``kinds`` it is. The name is empty when the reader chose
    Cancel."""
    dialog = QFileDialog(parent, title, suggested, kinds)
    dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
    dialog.setSupportedSchemes(["file"])   # a place on the network that is not a folder cannot be written to
    return (dialog.selectedFiles()[0], dialog.selectedNameFilter()) if await ask(dialog) else ("", "")
