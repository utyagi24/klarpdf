"""What a person does with the app's window, for the app's functional tests (M212).

A test works the window as a person does: it chooses menu items by the names on screen, presses
keys, and clicks and drags with the mouse. It reads what the window shows: the page counter, the
pictures in the Pages tab and the pages' shapes. Where the screen cannot say which page is where, it
reads the text of each page the window holds, which is what a person reads on the page.

The one stand-in is the operating system's part of a drag. ``drag_selected_pages`` presses on a
page in the Pages tab and moves the mouse, and the app starts its own drag. A real drag then waits
for the operating system to say where the mouse let go, which cannot happen in a window nobody
sees. So the test says where it lets go, and the drop is delivered there, as the operating system
would deliver it.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast

import pymupdf as fitz
import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QColor,
    QContextMenuEvent,
    QCursor,
    QDrag,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QTextDocumentFragment,
)
from PySide6.QtGui import Qt as GuiQt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGraphicsSimpleTextItem,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QToolButton,
    QToolTip,
    QTreeWidget,
    QWidget,
)
from shiboken6 import isValid

from functional_tests.app.find_bar import FindBar
from functional_tests.app.highlights import BLACK, BLUE, Highlight, highlights
from functional_tests.app.redact_panel import QUESTION, RedactPanel
from functional_tests.app.sanitizing import SanitizePanel
from functional_tests.letters import opened
from viewer.text_format_bar import TextFormatBar

if TYPE_CHECKING:
    from app import PdfApp
    from main_window import MainWindow

#: How long a person waits after each step for the window to settle, in milliseconds. The app
#: rebuilds its pages on a short timer after an edit.
SETTLE_MS = 60
#: How long a click holds the button down, and how long passes between the two clicks of a double-click.
HELD_MS = 30

#: A page that is not drawn after this many seconds fails the case.
DRAWN_WITHIN_S = 30

_LABEL = re.compile(r"\bPage (\d+)\b")


#: The blue the Pages tab draws a drag's count badge and its drop line in.
_ACCENT = QColor(0, 120, 215)


@dataclass(frozen=True)
class _Answer:
    """What a case does with a window it expects: a message, or a form it fills in."""

    button: str
    says: str = ""
    title: str | None = None
    fields: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: The buttons and boxes to tick, and those to take the tick off.
    tick: tuple[str, ...] = ()
    untick: tuple[str, ...] = ()

    def give(self, dialog: QWidget) -> bool:
        """Fill in ``dialog`` and click the button. False if it is not the window expected."""
        if self.title is None:
            if not isinstance(dialog, QMessageBox) or self.says not in dialog.text():
                return False
        elif dialog.windowTitle() != self.title:
            return False
        buttons = [b for b in dialog.findChildren(QPushButton) if b.text().replace("&", "") == self.button]
        if not buttons:
            return False
        for name in (*self.tick, *self.untick):
            [box] = [b for b in dialog.findChildren(QAbstractButton) if b.text().replace("&", "") == name]
            if box.isChecked() != (name in self.tick):
                QTest.mouseClick(box, Qt.MouseButton.LeftButton, pos=QPoint(8, box.height() // 2))
        for label, values in self.fields.items():
            _fill_in(dialog, label, values)
        QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
        return True


@dataclass
class _FileName:
    """The window that asks where to save a file: type a name, and click Save. With no path, leave the name that it
    suggests."""

    path: Path | None
    button: str = "Save"
    #: The title of the window that it lies over.
    over: str = ""

    def give(self, dialog: QWidget) -> bool | None:
        if not isinstance(dialog, QFileDialog):
            return False
        if not dialog.isActiveWindow():   # with two of them open, the other one has the keyboard
            dialog.activateWindow()
            return None
        over = dialog.parentWidget()   # there is none at the start of KlarPDF
        self.over = "" if over is None else over.windowTitle()
        box = dialog.findChild(QLineEdit, "fileNameEdit")
        if self.path is not None:
            box.setFocus()
            box.setText(str(self.path))

        def click() -> None:
            [button] = [b for b in dialog.findChildren(QPushButton) if b.text().replace("&", "") == self.button]
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)

        # A moment later: the click can open a question about a file that is there, and waits until that is answered.
        QTimer.singleShot(0, click)
        return True


@dataclass
class _OneBox:
    """A window with one box to type in, such as the one that asks for a password. With no text, what is in the box
    stays."""

    title: str
    text: str
    button: str
    #: What the window said, and what was in the box.
    says: str = ""
    suggested: str = ""

    def give(self, dialog: QWidget) -> bool:
        buttons = [b for b in dialog.findChildren(QPushButton) if b.text().replace("&", "") == self.button]
        boxes = [box for box in dialog.findChildren(QLineEdit) if box.isVisible()]
        if self.title not in dialog.windowTitle() or not buttons or len(boxes) != 1:
            return False
        self.says = "\n".join(label.text() for label in dialog.findChildren(QLabel) if label.isVisible())
        self.suggested = boxes[0].text()
        if self.text:
            boxes[0].selectAll()
            QTest.keyClicks(boxes[0], self.text)
        QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
        return True


@dataclass
class Shown:
    """What a window said, for the case to read after its button was clicked."""

    title: str
    button: str
    text: str = ""
    #: The rows of its list.
    rows: list[str] = field(default_factory=list)
    #: The text in each of its boxes, such as the address of a link.
    boxes: list[str] = field(default_factory=list)
    #: The names of its buttons, and the one that Enter chooses.
    buttons: list[str] = field(default_factory=list)
    enter: str = ""

    def give(self, dialog: QWidget) -> bool | None:
        """Read the window, and click the button. False if it is not the window expected."""
        buttons = [b for b in dialog.findChildren(QPushButton) if b.text().replace("&", "") == self.button]
        if dialog.windowTitle() != self.title or not buttons:
            return False
        self.text = "\n".join(label.text() if label.textFormat() == Qt.TextFormat.PlainText else as_seen(label.text())
                              for label in dialog.findChildren(QLabel) if label.isVisible())
        self.rows = [listed.item(row).text() for listed in dialog.findChildren(QListWidget)
                     for row in range(listed.count())]
        self.boxes = [box.toPlainText() for box in dialog.findChildren(QTextEdit)]
        names = {b.text().replace("&", ""): b.isDefault() for b in dialog.findChildren(QPushButton)}
        self.buttons, self.enter = sorted(names), "".join(name for name, default in names.items() if default)
        QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
        return True


@dataclass
class LeftOpen:
    """A window that the case leaves open while it does something else. ``DialogWatch.go_back_to`` goes on with it."""

    title: str
    dialog: QWidget | None = None

    def give(self, dialog: QWidget) -> bool:
        if dialog.windowTitle() != self.title:
            return False
        assert isinstance(dialog, QDialog)
        self.dialog = dialog
        if (over := dialog.parentWidget()) is not None:
            dialog.finished.connect(over.activateWindow)   # as a desktop does once it is closed
        return True

    def is_open(self) -> bool:
        return self.dialog is not None and isValid(self.dialog) and self.dialog.isVisible()   # KlarPDF deletes it later

    def type_in(self, label: str, text: str) -> None:
        """Type ``text`` in the box of the row named ``label``."""
        assert self.dialog is not None
        _fill_in(self.dialog, label, (text,))

    def click(self, name: str) -> None:
        """Click a button, named by its text or by its row. The click goes to the window first, as a real one does, and
        Qt keeps it away from a window that another one locks."""
        assert self.dialog is not None
        named = [b for b in self.dialog.findChildren(QAbstractButton) if b.text().replace("&", "") == name]
        button = named[0] if named else _row(self.dialog, name)
        QTest.mouseClick(self.dialog.windowHandle(), Qt.MouseButton.LeftButton,
                         pos=button.mapTo(self.dialog, button.rect().center()))

    def says(self) -> str:
        """The text in the window."""
        assert self.dialog is not None
        return "\n".join(label.text() for label in self.dialog.findChildren(QLabel) if label.isVisible())

    def reads(self, label: str) -> str:
        """What is in the box of the row named ``label``."""
        assert self.dialog is not None
        return _row(self.dialog, label).text()

    def has_the_keys(self) -> bool:
        """Whether it is in front, and gets what is typed."""
        return self.dialog is not None and QApplication.activeWindow() is self.dialog


def _open_dialogs() -> list[QWidget]:
    """The windows on the screen that wait for an answer, the newest first. Each document can have its own."""
    newest = QApplication.activeModalWidget()
    return sorted((one for one in QApplication.topLevelWidgets() if one.isVisible() and one.isModal()),
                  key=lambda one: one is not newest)


def _row(dialog: QWidget, label: str) -> QWidget:
    """What is beside ``label`` in a form."""
    rows = [form.itemAt(row, QFormLayout.ItemRole.FieldRole).widget()
            for form in dialog.findChildren(QFormLayout) for row in range(form.rowCount())
            if (name := form.itemAt(row, QFormLayout.ItemRole.LabelRole)) is not None
            and getattr(name.widget(), "text", str)() == label]
    assert len(rows) == 1, f"the window has {len(rows)} rows named {label!r}"
    return rows[0]


def _fill_in(dialog: QWidget, label: str, values: tuple[str, ...]) -> None:
    """Fill in the row of a form named ``label``: choose each value from its list, or type it."""
    row = _row(dialog, label)
    for value in values:
        parts = [row, *row.findChildren(QWidget)]
        lists = [w for w in parts if isinstance(w, QComboBox) and w.findText(value) >= 0]
        if lists:
            lists[0].setCurrentIndex(lists[0].findText(value))
            continue
        boxes = [w for w in parts if isinstance(w, (QLineEdit, QPlainTextEdit)) and w.isVisible()]
        assert len(boxes) == 1, f"{label!r} has no choice {value!r}, and {len(boxes)} boxes to type in"
        boxes[0].clear()  # then as a paste does: QTest cannot type a character such as a long dash
        (boxes[0].insert if isinstance(boxes[0], QLineEdit) else boxes[0].insertPlainText)(value)


class Expected(Protocol):
    """A window that a case expects."""

    def give(self, dialog: QWidget) -> bool | None:
        """Do with ``dialog`` what the case says. False if it is another window, and None if it is not ready yet."""


class DialogWatch:
    """Notices any window that opens and waits for an answer, such as a warning.

    A case says which windows it expects, by the button it will click in each (``answer``), or by the
    form it will fill in (``fill_in``). Any other is closed at once, so the run cannot hang on it, and
    the case fails with its text.
    """

    def __init__(self) -> None:
        self.unexpected: list[str] = []
        self.errors: list[str] = []
        self._answers: list[Expected] = []
        self._left: list[LeftOpen] = []
        self._timer = QTimer()
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._look)
        self._timer.start()

    def _look(self) -> None:
        dialogs = self._waiting()
        if not dialogs:
            return
        dialog = dialogs[0]
        if self._answers:
            expected = self._answers.pop(0)  # before the click, which can open the next window
            try:
                given = expected.give(dialog)
                if given is None:   # the window is still busy, so look again in a moment
                    self._answers.insert(0, expected)
                if given is not False:
                    return
            except AssertionError as wrong:  # Qt would only print it, so keep it for ``check``
                self.unexpected.append(str(wrong))
            self._answers.insert(0, expected)
        text = dialog.text() if isinstance(dialog, QMessageBox) else ""
        self.unexpected.append(f"{dialog.windowTitle()!r}: {text}".strip())
        if isinstance(dialog, QDialog):
            dialog.reject()
        else:
            dialog.close()

    def _waiting(self) -> list[QWidget]:
        """The windows that wait for an answer, without those that the case has left open."""
        left = [one.dialog for one in self._left]
        return [dialog for dialog in _open_dialogs() if dialog not in left]

    def leave_open(self, title: str) -> LeftOpen:
        """Expect the next step to open the window named ``title``, and leave it open. The case can then work in another
        window. Answer it with :meth:`go_back_to`."""
        left = LeftOpen(title)
        self._left.append(left)
        self._answers.append(left)
        return left

    def go_back_to(self, left: LeftOpen) -> None:
        """Go on with a window that was left open. Say before what to do with it, as for a window that opens."""
        assert left.dialog is not None and left.dialog.isVisible(), f"{left.title} is not open any more"
        self._left.remove(left)

    def answer(self, button: str, says: str = "") -> None:
        """Expect the next step to open a message whose text holds ``says``, and click ``button``."""
        self._answers.append(_Answer(button, says=says))

    def fill_in(self, title: str, button: str, *, tick: tuple[str, ...] = (), untick: tuple[str, ...] = (),
                **fields: tuple[str, ...]) -> None:
        """Expect the next step to open the window named ``title``, fill in its rows, and click ``button``.

        A row is named as on screen, with "_" for a space: ``Apply_to=("Pages…", "2-4")`` chooses
        "Pages…" in the row "Apply to", then types "2-4" in the box that appears. ``tick`` and ``untick`` name
        the boxes to tick first, and to take the tick off.
        """
        rows = {name.replace("_", " "): values for name, values in fields.items()}
        self._answers.append(_Answer(button, title=title, fields=rows, tick=tick, untick=untick))

    def type_in(self, title: str, text: str, button: str) -> _OneBox:
        """Expect the next step to open the window named ``title``, with one box, and type ``text`` in it. What the
        window said is in the answer afterwards."""
        answer = _OneBox(title, text, button)
        self._answers.append(answer)
        return answer

    def expect(self, window: Expected) -> None:
        """Expect the next step to open a window that another module knows how to work."""
        self._answers.append(window)

    def save_to(self, path: Path | None, button: str = "Save") -> _FileName:
        """Expect the next step to ask where to save a file, and give ``path``, or leave the name that it suggests. The
        ``button`` can be Cancel. Which window it lay over is in the answer afterwards."""
        answer = _FileName(path, button)
        self._answers.append(answer)
        return answer

    def read(self, title: str, button: str) -> Shown:
        """Expect the next step to open the window named ``title``, and click ``button``. What the window said is in
        the answer afterwards."""
        shown = Shown(title, button)
        self._answers.append(shown)
        return shown

    def wait(self) -> None:
        """Wait until each window that the case expects has opened, and is closed again. Not every window makes the step
        that opens it wait. With none on the screen, it gives up after 10 seconds."""
        seen = time.monotonic()
        while not self.unexpected and not self.errors:
            if self._waiting():
                seen = time.monotonic()
            elif not self._answers or time.monotonic() - seen > 10:
                return
            settle()

    def check(self) -> None:
        """Fail the case if something in the app stopped with an error, if a window opened that the case did not
        expect, or if one it expected did not."""
        errors, self.errors = self.errors, []
        assert not errors, "an error in the app:\n" + "\n".join(errors)
        found, self.unexpected = self.unexpected, []
        missing, self._answers = self._answers, []
        assert not found, f"a window opened that the case does not expect: {found}"
        assert not missing, f"no window opened for {missing}"

    def stop(self) -> None:
        self._timer.stop()


def as_seen(text: str) -> str:
    """What a reader sees of a text that Qt reads as HTML if it looks like HTML."""
    return QTextDocumentFragment.fromHtml(text).toPlainText() if GuiQt.mightBeRichText(text) else text


def settle(ms: int = SETTLE_MS) -> None:
    """Wait as a person does, while the window finishes what the last step started."""
    QTest.qWait(ms)


def _comes_true(asked: Callable[[], bool]) -> bool:
    """Whether it does within 3 seconds."""
    for _ in range(3000 // SETTLE_MS):
        if asked():
            return True
        settle()
    return asked()


class User:
    """A person using the app: opens files, and works each window.

    ``pause_ms`` is how long to wait after each step on top of ``SETTLE_MS``. It is 0 unless the run
    shows its windows (``--show``), so a person watching can follow each step.
    """

    def __init__(self, app: PdfApp, watch: DialogWatch, pause_ms: int = 0) -> None:
        self.app = app
        self.watch = watch
        self.pause_ms = pause_ms

    def open(self, path: Path) -> Window:
        """Open ``path``, as a double-click in File Explorer or File ▸ Open does."""
        self.double_click(path)
        window = self.window_of(path)
        assert window is not None, f"{path.name} did not open"
        window.qt.resize(1100, 900)
        window.step_done()
        return window

    def double_click(self, path: Path) -> None:
        """Double-click ``path`` in File Explorer. KlarPDF can ask something before it opens the file."""
        self.app.open_document(str(path))
        self.step_done()

    def window_of(self, path: Path) -> Window | None:
        """The window on the screen that shows ``path``, if there is one."""
        found = [one for one in self.app.topLevelWidgets()
                 if one.isVisible() and one.windowTitle().startswith(f"{path.name} ")]
        assert len(found) < 2, f"{path.name} is open in {len(found)} windows"
        return Window(self, cast("MainWindow", found[0]), path) if found else None

    def answer_left_open(self, left: LeftOpen) -> None:
        """Go back to a window that was left open, and do with it what the case has just said."""
        self.watch.go_back_to(left)
        self.step_done()

    def start_klarpdf(self, path: Path | None, *steps: Callable[[], None]) -> None:
        """Start KlarPDF with a double-click on ``path``, or without a file, and do ``steps``. What it shows first is
        there when the first step begins. It has to end as in :meth:`ends_klarpdf`."""
        import launcher

        with pytest.MonkeyPatch.context() as patch:   # this process is already KlarPDF, and no other one is to answer
            patch.setattr(launcher, "PdfApp", lambda _argv: self.app)
            patch.setattr(launcher, "send_path_to_running_instance", lambda _name, _path: False)
            patch.setattr(self.app, "start_server", lambda _name: True)
            patch.setattr(launcher, "acquire_app_mutex", lambda: None)
            self._until_it_ends(partial(launcher.main, ["klarpdf", *([] if path is None else [str(path)])]),
                                [self.step_done, *steps])

    def ends_klarpdf(self, *steps: Callable[[], None]) -> None:
        """Do ``steps``. KlarPDF has to end by itself after the last one, and not before."""
        self._until_it_ends(self.app.exec, steps)   # Qt ends only what was started like this

    def _until_it_ends(self, run: Callable[[], int], steps: Sequence[Callable[[], None]]) -> None:
        left, wrong = list(steps), []
        turn = QTimer()
        turn.setSingleShot(True)

        def next_step() -> None:
            if not left:   # the last step was some time ago
                self.app.exit(1)
                return
            try:
                left.pop(0)()
            except BaseException as error:  # noqa: BLE001 — Qt would only print it. It is raised again below
                wrong.append(error)
                self.app.exit(1)
            turn.start(SETTLE_MS if left else 5_000)

        turn.timeout.connect(next_step)
        turn.start(0)
        code = run()
        turn.stop()
        if wrong:
            raise wrong[0]
        assert not left, f"KlarPDF ended by itself {len(left)} steps too soon"
        assert code == 0, "no document is open, nothing is asked, and KlarPDF goes on"

    def step_done(self) -> None:
        """Wait after a step, as a person does, and fail the case if a window opened that it does
        not expect."""
        settle(SETTLE_MS + self.pause_ms)
        self.watch.wait()
        self.watch.check()


class Window:
    """One of the app's windows, worked as a person works it."""

    def __init__(self, user: User, qt: MainWindow, path: Path) -> None:
        self.user = user
        self.qt = qt
        self.path = path
        self.find_bar = FindBar(self)
        self.panel = RedactPanel(self)
        self.sanitize = SanitizePanel(self)
        self._above: list[QAction] = []

    def step_done(self) -> None:
        """Wait after a step, as a person does. An edit can make an open find bar search again, page
        by page, so wait for that too: how long it takes depends on the computer. So does drawing a page. One that is
        slow to draw comes a moment later, or piece by piece (M152), and on a busy computer every page is slow."""
        self.user.step_done()
        started, view = time.monotonic(), self.qt.view
        while self.is_open() and (view._settle_timer.isActive() or view._pieces_on_screen_pending()):
            assert time.monotonic() - started < DRAWN_WITHIN_S, "the page is not drawn"
            settle()
        if QApplication.activeWindow() is None:   # after a dialog, a desktop makes the window active again
            self.qt.activateWindow()
        self.find_bar.wait_until_searched()
        self.panel.wait_until_searched()

    def to_front(self) -> None:
        """Click the window, so that the keyboard is there. The other clicks here go straight to a part of the window,
        which does not bring it to the front."""
        self.qt.activateWindow()
        self.step_done()

    def make_narrow(self) -> None:
        """Drag the edge of the window, to make it as narrow as it goes."""
        self.qt.resize(1, self.qt.height())
        self.step_done()

    # ---- menus and keys -------------------------------------------------------------------

    def _menu_item(self, path: str) -> QAction:
        """The item at ``path``, such as "Edit ▸ Rotate Right", found by the names on screen.

        An item whose name grows with what it does, such as "Redo Move pages", is found by its
        first words, "Redo".
        """
        names = [part.strip() for part in path.split("▸")]
        self._above = []  # the items that open the menus on the way. PySide6 drops a menu when nothing holds its item
        actions = self.qt.menuBar().actions()
        for depth, name in enumerate(names):
            shown = {a: a.text().replace("&", "") for a in actions if not a.isSeparator() and a.isVisible()}
            found = [a for a, text in shown.items() if text == name] or [
                a for a, text in shown.items() if text.startswith(name + " ")
            ]
            assert len(found) == 1, f"{path}: the menu shows {sorted(shown.values())}"
            if depth == len(names) - 1:
                return found[0]
            self._above.append(found[0])
            menu = found[0].menu()
            assert isinstance(menu, QMenu), f"{path}: {name} is not a menu"
            menu.aboutToShow.emit()  # as opening it does: some menus fill themselves then
            actions = menu.actions()
        raise AssertionError(f"{path}: no item")

    def choose(self, path: str) -> None:
        """Choose a menu item, such as "Edit ▸ Rotate Right"."""
        item = self._menu_item(path)
        assert item.isEnabled(), f"{path} cannot be chosen"
        item.trigger()
        self.step_done()

    def open_recent(self, path: Path) -> Window:
        """Choose ``path`` under File ▸ Open Recent. Gives the window that shows it then."""
        [menu] = [one for one in self.qt.findChildren(QMenu) if one.title().replace("&", "") == "Open Recent"]
        menu.aboutToShow.emit()   # it fills itself then
        [item] = [one for one in menu.actions() if one.text().endswith(f"  {path.name}")]
        item.trigger()
        self.user.step_done()
        window = self.user.window_of(path)
        assert window is not None, f"{path.name} did not open"
        return window

    def recent(self) -> list[str]:
        """The names of the files under File ▸ Open Recent."""
        [menu] = [one for one in self.qt.findChildren(QMenu) if one.title().replace("&", "") == "Open Recent"]
        menu.aboutToShow.emit()   # it fills itself then
        return [one.text().split("  ", 1)[1] for one in menu.actions() if "  " in one.text()]

    def title(self) -> str:
        """What the title bar says, without KlarPDF's name."""
        return self.qt.windowTitle().partition(" — ")[0]

    def is_changed(self) -> bool:
        """Whether the title bar says that there are changes that are not saved."""
        return self.qt.isWindowModified()

    def click_in_toolbar(self, name: str) -> None:
        """Click a button of the toolbar. The click goes to the window first, as a real one does, and Qt keeps it away
        from a window that a dialog locks."""
        [button] = [b for b in self.qt.findChildren(QToolButton)
                    if b.isVisible() and b.defaultAction() is not None and b.defaultAction().text() == name]
        QTest.mouseClick(self.qt.windowHandle(), Qt.MouseButton.LeftButton,
                         pos=button.mapTo(self.qt, button.rect().center()))
        self.step_done()

    def choose_custom_border(self) -> None:
        """Choose Custom Border… under the colours in the toolbar, which show while a shape is being drawn."""
        [item] = [one for menu in self.qt.findChildren(QMenu) for one in menu.actions()
                  if one.text() == "Custom Border…"]
        [button] = [b for b in self.qt.findChildren(QToolButton) if b.menu() is item.parent()]
        assert button.isVisible() and item.isEnabled()
        item.trigger()
        self.step_done()

    def click_text_colour(self) -> None:
        """Click the button for the text's colour, in the bar that shows while a text box is being typed."""
        [button] = [b for b in self.qt.view.viewport().findChildren(QToolButton) if b.toolTip() == "Text colour"]
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.step_done()

    def can_choose(self, path: str) -> bool:
        """Whether a menu item can be chosen, or is greyed out."""
        return self._menu_item(path).isEnabled()

    def press(self, keys: str) -> None:
        """Press a key or a shortcut, such as "Ctrl+S" or "Delete", in this window.

        It goes where the keyboard is: the part of the window last clicked.
        """
        self.qt.raise_()
        self.qt.activateWindow()
        # Not qWaitForWindowActive: a question that has just closed counts as this window for it.
        started = time.monotonic()
        while QApplication.activeWindow() != self.qt and time.monotonic() - started < 2:
            QTest.qWait(5)
        combination = QKeySequence(keys)[0]
        target = self.qt.focusWidget() or self.qt
        QTest.keyClick(target, combination.key(), combination.keyboardModifiers())
        self.step_done()

    def type(self, text: str) -> None:
        """Type ``text`` where the keyboard is, such as a form field just clicked."""
        target = self.qt.focusWidget()
        assert target is not None, "nothing in the window takes what is typed"
        for letter in text:
            if letter.isascii():
                QTest.keyClicks(target, letter)
                continue
            for kind in (QKeyEvent.Type.KeyPress, QKeyEvent.Type.KeyRelease):  # QTest crashes on a letter such as ř
                QApplication.sendEvent(target, QKeyEvent(kind, 0, Qt.KeyboardModifier.NoModifier, letter))
        self.step_done()

    def save(self) -> None:
        """Save with Ctrl+S."""
        self.press("Ctrl+S")

    def is_open(self) -> bool:
        """Whether the window is still on the screen."""
        return self.qt.isVisible()

    # ---- the page ------------------------------------------------------------------------------

    def go_to_page(self, number: int) -> None:
        """Type a page number in the page box in the toolbar, and press Enter."""
        box = self.qt.page_widget.field
        QTest.mouseClick(box, Qt.MouseButton.LeftButton)
        box.selectAll()
        QTest.keyClicks(box, str(number))
        QTest.keyClick(box, Qt.Key.Key_Return)
        self.step_done()
        assert self.page_shown() == number, f"the page box shows {self.page_shown()}, not {number}"

    def page_shown(self) -> int:
        """The number in the page box in the toolbar."""
        return int(self.qt.page_widget.field.text())

    def scrolled_to(self) -> int:
        """How far down the document the window is scrolled. It stays the same if the page does not
        move."""
        return self.qt.view.verticalScrollBar().value()

    def top_of_window_on(self, position: int) -> float:
        """How far down a page the top of the window is, in points."""
        with self.sheet(position) as sheet:
            return sheet.to_points(self.qt.view.mapToScene(0, 0))[1]

    @contextmanager
    def sheet(self, position: int) -> Iterator[Sheet]:
        """The page at ``position``, to tell which place on it a place on screen is."""
        ref = self.qt.vdoc.ordered[position - 1]
        with opened(self.path) as doc:
            page = doc[ref.source_page_index]
            if ref.rotation_override is not None:
                page.set_rotation(ref.rotation_override)
            in_file = page.cropbox_position
            if ref.uncropped:
                page.set_cropbox(page.mediabox)
            if ref.crop_override is not None:
                corner = page.cropbox_position
                page.set_cropbox(fitz.Rect(ref.crop_override) + (corner.x, corner.y, corner.x, corner.y))
            yield Sheet(page, self.qt.view.page_scene_rect(position - 1), page.cropbox_position - in_file)

    def page_at(self, place: QPointF) -> int | None:
        """The position of the page that is at a place in the main view, or None in a gap."""
        for number in range(1, len(self.qt.vdoc.ordered) + 1):
            if self.qt.view.page_scene_rect(number - 1).adjusted(-1, -1, 1, 1).contains(place):
                return number
        return None

    def _on_screen(self, position: int, x: float, y: float) -> QPoint:
        """Where a place on a page is in the window. ``x`` and ``y`` are in points on the unturned
        page. The place has to be on screen, as a person can only click what shows."""
        with self.sheet(position) as sheet:
            spot = self.qt.view.mapFromScene(sheet.to_scene(x, y))
        assert self.qt.view.viewport().rect().contains(spot), f"that place on page {position} is not on screen"
        return spot

    def shows(self, position: int, area: fitz.Rect) -> bool:
        """Whether all of an area of a page is on screen."""
        view = self.qt.view
        with self.sheet(position) as sheet:
            corners = [view.mapFromScene(sheet.to_scene(p.x, p.y)) for p in (area.tl, area.br)]
        return all(view.viewport().rect().contains(c) for c in corners)

    def has_ink(self, position: int, area: fitz.Rect) -> bool:
        """Whether something dark is drawn in an area of a page, all of which is on screen."""
        return self.ink_in(position, area) is not None

    def ink_in(self, position: int, area: fitz.Rect) -> tuple[int, int, int, int] | None:
        """Where the dark part of an area of a page begins and ends, in pixels from the area's top left corner on the
        screen: left, top, right and bottom. ``None`` if nothing dark is there."""
        ends = [self._on_screen(position, *corner) for corner in (area.tl, area.br)]
        picture = self.qt.view.viewport().grab(QRect(*ends).normalized()).toImage()
        dark = [(x, y) for x in range(picture.width()) for y in range(picture.height())
                if picture.pixelColor(x, y).lightness() < 100]
        across, down = [x for x, _y in dark], [y for _x, y in dark]
        return (min(across), min(down), max(across), max(down)) if dark else None

    def _rows_shown(self, area: QRectF) -> Iterator[bytes]:
        """The colours in an area of the main view, row by row: four bytes for each pixel."""
        picture = self.qt.view.viewport().grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
        scale = picture.devicePixelRatio()
        inside = QRectF(area.topLeft() * scale, area.size() * scale).toRect().intersected(picture.rect())
        colours, width = bytes(picture.constBits()), picture.bytesPerLine()
        for y in range(inside.top(), inside.bottom() + 1):
            yield colours[y * width + 4 * inside.left():y * width + 4 * (inside.right() + 1)]

    def bare_around(self, position: int) -> bool:
        """Whether nothing is drawn on the grey around a page: beside it, and in the gaps above and below it."""
        view = self.qt.view
        page, window = (view.mapFromScene(view.page_scene_rect(position - 1)).boundingRect().adjusted(-2, -2, 2, 2),
                        view.viewport().rect())   # two pixels, for the line around the page
        gap = 6
        sides = [QRectF(window.left(), page.top(), page.left() - window.left(), page.height()),
                 QRectF(page.right() + 1, page.top(), window.right() - page.right(), page.height()),
                 QRectF(window.left(), page.top() - gap, window.width(), gap),
                 QRectF(window.left(), page.bottom() + 1, window.width(), gap)]
        rows = [row for side in sides if side.width() > 0 for row in self._rows_shown(side) if row]
        assert rows, f"page {position} has no grey around it on screen"
        return all(row == rows[0][:4] * (len(row) // 4) for row in rows)

    def in_colour(self, position: int) -> bool:
        """Whether something on a page is in colour, in the part of it on screen."""
        view = self.qt.view
        rows = list(self._rows_shown(QRectF(view.mapFromScene(view.page_scene_rect(position - 1)).boundingRect())))
        assert rows, f"page {position} is not on screen"
        return any(not row[0::4] == row[1::4] == row[2::4] for row in rows)

    def size_in_colour(self, position: int) -> tuple[float, float]:
        """How wide and how high what is in colour on a page is, as it shows, in points of the page. All of the page has
        to be on screen."""
        page = self.qt.view.mapFromScene(self.qt.view.page_scene_rect(position - 1)).boundingRect()
        assert self.qt.view.viewport().rect().contains(page), f"page {position} is not all on screen"
        rows, columns = [], []
        for y, row in enumerate(self._rows_shown(QRectF(page))):
            pixels = [row[at:at + 3] for at in range(0, len(row), 4)]
            found = [x for x, pixel in enumerate(pixels) if max(pixel) - min(pixel) > 60]
            if found:
                rows.append(y)
                columns += [found[0], found[-1]]
        assert rows, f"nothing on page {position} is in colour"
        with self.sheet(position) as sheet:
            points = sheet.width / len(pixels)
        return (max(columns) - min(columns) + 1) * points, (rows[-1] - rows[0] + 1) * points

    def highlight(self, position: int, line: fitz.Rect) -> None:
        """Drag over the words in ``line``, right-click them, and choose Highlight Selection."""
        middle = (line.y0 + line.y1) / 2
        self.drag_on_page(position, (line.x0 + 1, middle), (line.x1 - 1, middle))
        self.right_click_on_page(position, line.x0 + 5, middle, "Highlight Selection")

    def click_on_page(self, position: int, x: float, y: float) -> None:
        """Click a place on a page."""
        self._click(self._on_screen(position, x, y))
        self.step_done()

    def _click(self, spot: QPoint, *, second: bool = False) -> None:
        """Press the button at ``spot`` in the main view, and let go a moment later. The window does its work in
        between, as it does when a person clicks. ``second`` is the second click of a double-click."""
        viewport, left, none = self.qt.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        (QTest.mouseDClick if second else QTest.mousePress)(viewport, left, none, spot)
        settle(HELD_MS)
        QTest.mouseRelease(viewport, left, none, spot)

    def double_click_on_page(self, position: int, x: float, y: float) -> None:
        """Double-click a place on a page."""
        spot = self._on_screen(position, x, y)
        self._click(spot)
        settle(HELD_MS)
        self._click(spot, second=True)
        self.step_done()

    def right_click_on_page(self, position: int, x: float, y: float, choose: str) -> list[str]:
        """Right-click a place on a page, and choose an item of the menu that opens. Gives all that the menu says. A
        highlight's menu has dots, and the tip of each says what it does, such as "Remove highlight"."""
        spot, viewport = self._on_screen(position, x, y), self.qt.view.viewport()
        offered: list[str] = []

        def pick() -> None:
            menu = QApplication.activePopupWidget()
            if not isinstance(menu, QMenu):
                return
            # A hidden window tells the app a moment later that the menu has the keyboard. On a busy computer, a click
            # before that closes the menu first, and the keyboard then goes to a menu that is gone (M247).
            settle(HELD_MS)
            # In a menu, "&" underlines the next letter, and "&&" shows as one "&".
            items = {re.sub("&(.)", r"\1", a.text()): a for a in menu.actions() if not a.isSeparator()}
            offered.extend(items)
            dots = {dot.toolTip(): dot for dot in menu.findChildren(QAbstractButton)}
            if choose in items:
                QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(items[choose]).center())
            elif choose in dots:
                offered.append(choose)
                QTest.mouseClick(dots[choose], Qt.MouseButton.LeftButton)
            else:
                menu.close()

        QTimer.singleShot(HELD_MS, pick)
        event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, spot, viewport.mapToGlobal(spot))
        QApplication.sendEvent(viewport, event)
        assert choose in offered, f"a right-click there offers {offered}, not {choose!r}"
        self.step_done()
        return offered

    def tip_on_page(self, position: int, x: float, y: float) -> str:
        """Rest the mouse on a place on a page, and read the tip that shows."""
        return self.tip_over(self.qt.view.viewport(), self._on_screen(position, x, y))

    def tip_over(self, part: QWidget, spot: QPoint) -> str:
        """Rest the mouse on a place in a part of the window, and read the tip that shows."""
        QTest.mouseMove(part, spot - QPoint(3, 0))
        QTest.mouseMove(part, spot)
        assert _comes_true(QToolTip.isVisible), "no tip shows there"
        tip = as_seen(QToolTip.text())
        QToolTip.hideText()   # Qt waits a moment before it does. Until then, the next place would seem to have this tip
        assert _comes_true(lambda: not QToolTip.isVisible()), "the tip stays"
        self.step_done()
        return tip

    def draw_region(self, position: int, box: tuple[float, float, float, float]) -> None:
        """Choose Tools ▸ Redact, and drag over ``box``, in points on the unturned page. The drag starts at a corner
        where there is no word: from a word, it would select text."""
        self.go_to_page(position)
        self.choose("Tools ▸ Redact")
        x0, y0, x1, y1 = box
        with self.sheet(position) as sheet:
            words = [fitz.Rect(word[:4]) for word in sheet.words()]
        drags = [((x0, y0), (x1, y1)), ((x1, y0), (x0, y1)), ((x0, y1), (x1, y0)), ((x1, y1), (x0, y0))]
        free = [drag for drag in drags if not any(drag[0] in word for word in words)]
        assert free, f"there is a word at each corner of {box} on page {position}"
        self.drag_on_page(position, *free[0])

    def add_text_box(self, position: int, at: tuple[float, float], lines: list[str],
                     then_click: tuple[float, float]) -> None:
        """Choose Tools ▸ Add Text Box, click a page, and type. A click somewhere else ends typing."""
        self.choose("Tools ▸ Add Text Box")
        self.click_on_page(position, *at)
        for number, line in enumerate(lines):
            if number:
                self.press("Return")
            self.type(line)
        self.click_on_page(position, *then_click)

    @contextmanager
    def pointer_on_font_bar(self) -> Iterator[None]:
        """Rest the pointer on the bar with the font and the colours, which shows while a text box is being typed."""
        [bar] = [one for one in self.qt.view.viewport().findChildren(TextFormatBar) if one.isVisible()]
        was = QCursor.pos()
        QCursor.setPos(bar.mapToGlobal(bar.rect().center()))
        self.step_done()
        yield
        QCursor.setPos(was)

    def typing(self) -> tuple[str, bool]:
        """The words in the text box or the field open for typing, and whether all of them show, on one line."""
        [box] = [one for kind in (QPlainTextEdit, QLineEdit) for one in self.qt.view.viewport().findChildren(kind)
                 if one.isVisible()]
        if isinstance(box, QLineEdit):
            return box.text(), box.fontMetrics().horizontalAdvance(box.text()) <= box.contentsRect().width()
        one_line = box.blockCount() == 1 and box.document().firstBlock().lineCount() == 1
        return box.toPlainText(), one_line and box.horizontalScrollBar().maximum() == 0

    def text_boxes(self, position: int) -> list[tuple[str, str]]:
        """Each line of the text boxes that the window draws on a page, and how it reads, as ``saved_file.as_shown``
        has it."""
        page, found = self.qt.view.page_scene_rect(position - 1), []
        for item in self.qt.view.scene().items(page):
            if isinstance(item, QGraphicsSimpleTextItem) and item.isVisible():
                along = item.mapToScene(QPointF(1, 0)) - item.mapToScene(QPointF(0, 0))
                angle = round(math.degrees(math.atan2(-along.y(), along.x()))) % 360
                found.append((item.text(), {0: "upright", 270: "down", 180: "upside down", 90: "up"}[angle]))
        return found

    def add_field(self, position: int, kind: str, start: tuple[float, float], end: tuple[float, float],
                  **rows: tuple[str, ...]) -> None:
        """Add a form field of a ``kind``, such as "Dropdown…", with these ``rows`` of its window filled in. Its box is
        dragged from ``start`` to ``end``."""
        self.user.watch.fill_in("Add Form Field", "OK", **rows)
        self.choose(f"Tools ▸ Add Form Field ▸ {kind}")
        self.drag_on_page(position, start, end)

    def add_stamp(self, position: int, preset: str, at: tuple[float, float] | None = None, pages: str = "") -> None:
        """Stamp a page where it is clicked. With no place, add a watermark to the page the window is at. ``pages`` is
        for more pages at once."""
        place = "Watermark (whole page)" if at is None else "Stamp (click to place)"
        rows = {"Preset": (preset,), "Place": (place,)}
        if pages:
            rows["Apply to"] = ("Pages…", pages)
        self.user.watch.fill_in("Add Stamp or Watermark", "OK", **rows)
        self.choose("Tools ▸ Stamp / Watermark…")
        if at is not None:
            self.click_on_page(position, *at)

    def short_message(self) -> str:
        """What the short message over the page says. Empty when there is none."""
        shown = [label.text() for label in self.qt.view.viewport().findChildren(QLabel) if label.isVisible()]
        assert len(shown) <= 1, f"{len(shown)} messages lie over the page"
        return shown[0] if shown else ""

    def picture_of(self, position: int, area: fitz.Rect | None = None) -> bytes:
        """What shows of a page, or of an ``area`` of it, to tell whether anything there changed."""
        view = self.qt.view
        if area is None:
            shown = view.mapFromScene(view.page_scene_rect(position - 1)).boundingRect()
        else:
            shown = QRect(*(self._on_screen(position, *corner) for corner in (area.tl, area.br))).normalized()
        return b"".join(self._rows_shown(QRectF(shown)))

    def crop(self, position: int, box: tuple[float, float, float, float]) -> None:
        """Choose Tools ▸ Crop Pages, drag over ``box``, in points on the unturned page, and choose This Page."""
        self.go_to_page(position)
        self.choose("Tools ▸ Crop Pages")
        self.user.watch.answer("This Page")
        self.drag_on_page(position, box[:2], box[2:])

    def marks(self, page: int | None = None) -> list[Highlight]:
        """The black shapes over the pages: the marks that wait. With ``page``, only those on the page at that place
        in the window."""
        return highlights(self, (BLACK,), page)

    def save_as(self, path: Path) -> Shown:
        """Choose File ▸ Save As…, type a name, and choose Apply and Save in the question about the marks. Gives what
        the question said. The panel then has its message, once it has looked for the words again."""
        self.user.watch.save_to(path)
        said = self.user.watch.read(QUESTION, "Apply and Save")
        self.choose("File ▸ Save As…")
        assert path.exists(), f"{path.name} was not saved"
        self.path = path
        self.panel.wait_until_searched()
        return said

    def copied(self) -> str:
        """Press Ctrl+C, and give what a text editor would then paste."""
        QGuiApplication.clipboard().clear()
        self.press("Ctrl+C")
        return self.clipboard()

    def clipboard(self) -> str:
        """What a text editor would paste now."""
        return QGuiApplication.clipboard().text()

    def selected(self) -> list[Highlight]:
        """The blue shapes over the pages: the selected text, one for each line or drawing it is on."""
        return highlights(self, (BLUE,))

    def drag_on_page(self, position: int, start: tuple[float, float], end: tuple[float, float], *,
                     after_click: bool = False) -> None:
        """Press on one place on a page, move to another, and let go. What is open over the page there gets the drag,
        such as a field. ``after_click`` is for a quick click at the same place just before."""
        viewport, left, none = self.qt.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        first, last = self._on_screen(position, *start), self._on_screen(position, *end)
        if after_click:
            QTest.mouseClick(viewport, left, none, first)
        there = viewport.childAt(first) or viewport
        first, last = there.mapFrom(viewport, first), there.mapFrom(viewport, last)
        (QTest.mouseDClick if after_click else QTest.mousePress)(there, left, none, first)
        QTest.mouseMove(there, (first + last) / 2)
        QTest.mouseMove(there, last)
        QTest.mouseRelease(there, left, none, last)
        self.step_done()

    def _note(self) -> QPlainTextEdit | None:
        notes = [n for n in self.qt.view.findChildren(QPlainTextEdit) if n.isVisible()]
        assert len(notes) <= 1, f"{len(notes)} notes are open"
        return notes[0] if notes else None

    def open_note(self) -> OpenNote | None:
        """The note open over the page, or None."""
        note = self._note()
        if note is None:
            return None
        marked = [s.cursor.selectedText() for s in note.extraSelections()
                  if 15 <= s.format.background().color().hue() <= 45]  # orange, whichever shade
        return OpenNote(note.toPlainText(), marked)

    def click_in_note(self) -> None:
        """Click in the note open over the page."""
        note = self._note()
        assert note is not None, "no note is open"
        QTest.mouseClick(note.viewport(), Qt.MouseButton.LeftButton, pos=note.viewport().rect().center())
        self.step_done()

    # ---- the sidebar ------------------------------------------------------------------------

    def sidebar_tabs(self) -> tuple[list[str], str]:
        """The names of the sidebar's tabs, and the one that is open."""
        tabs = self._tabs()
        return [tabs.tabText(place) for place in range(tabs.count())], tabs.tabText(tabs.currentIndex())

    def _tabs(self) -> QTabWidget:
        tabs = self.qt.pages_dock.widget()
        assert isinstance(tabs, QTabWidget) and tabs.isVisible(), "the sidebar shows no tabs"
        return tabs

    def has_tab(self, name: str) -> bool:
        """Whether the sidebar has this tab. With only the pages in it, it shows no tabs."""
        tabs = self.qt.pages_dock.widget()
        return isinstance(tabs, QTabWidget) and name in self.sidebar_tabs()[0]

    def click_tab(self, name: str) -> None:
        """Click a tab of the sidebar."""
        bar, (names, _open) = self._tabs().tabBar(), self.sidebar_tabs()
        QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=bar.tabRect(names.index(name)).center())
        self.step_done()

    def tip_in_annotations(self, row: int) -> str:
        """Rest the mouse on a row of the Annotations tab, counting from 1, and read the tip that shows."""
        rows = self._tabs().currentWidget()   # the Pages tab holds a list too
        assert self.sidebar_tabs()[1] == "Annotations" and isinstance(rows, QListWidget), "the tab is not open"
        line = rows.visualItemRect(rows.item(row - 1))   # it can be wider than the tab
        return self.tip_over(rows.viewport(), QPoint(line.left() + 20, line.center().y()))

    def add_tab(self, name: str) -> None:
        """Click the small arrow beside the Sidebar button in the toolbar, and choose a tab."""
        sidebar = self._menu_item("View ▸ Sidebar")
        [button] = [b for b in self.qt.findChildren(QToolButton) if b.isVisible() and b.defaultAction() == sidebar]
        [item] = [a for a in button.menu().actions() if a.isVisible() and a.text() == name]
        item.trigger()
        self.step_done()

    def outline(self) -> list[str]:
        """The entries that show in the Outline tab, from the top."""
        tree = self._outline()
        item, shown = tree.topLevelItem(0), []
        while item is not None:
            shown.append(item.text(0))
            item = tree.itemBelow(item)
        return shown

    def _outline(self) -> QTreeWidget:
        tree = self._tabs().currentWidget()
        assert isinstance(tree, QTreeWidget) and tree.isVisible(), "the Outline tab is not open"
        return tree

    def click_arrow_in_outline(self, name: str) -> None:
        """Click the arrow before an entry of the Outline tab, which hides or shows the entries below it."""
        tree = self._outline()
        [item] = tree.findItems(name, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive)
        row = tree.visualItemRect(item)
        spot = QPoint(row.left() - tree.indentation() // 2, row.center().y())
        QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=spot)
        self.step_done()

    # ---- the Pages tab ----------------------------------------------------------------------

    def _row_centre(self, position: int) -> QPoint:
        thumbs = self.qt.thumbs
        assert thumbs.isVisible(), "the Pages tab is not on screen: choose View ▸ Sidebar"
        assert 1 <= position <= thumbs.count(), f"the Pages tab has {thumbs.count()} pages, not {position}"
        item = thumbs.item(position - 1)
        thumbs.scrollToItem(item)
        settle()
        return thumbs.visualItemRect(item).center()

    def click_page(self, position: int, *, ctrl: bool = False) -> None:
        """Click the page at ``position`` in the Pages tab, counting from 1. With Ctrl, it is added
        to the pages already chosen."""
        modifier = Qt.KeyboardModifier.ControlModifier if ctrl else Qt.KeyboardModifier.NoModifier
        QTest.mouseClick(self.qt.thumbs.viewport(), Qt.MouseButton.LeftButton, modifier, self._row_centre(position))
        self.step_done()

    def page_marked(self) -> int:
        """The page marked in the Pages tab. Only one is."""
        thumbs = self.qt.thumbs
        marked = {thumbs.currentRow() + 1} | {row.row() + 1 for row in thumbs.selectedIndexes()}
        assert len(marked) == 1, f"the Pages tab marks pages {sorted(marked)}"
        return marked.pop()

    def drag_selected_pages(self, onto: Window, *, below: int | None = None, above: int | None = None) -> Held:
        """Drag the pages chosen in the Pages tab, and drop them in ``onto``'s Pages tab, just below
        or just above the page at that position. Gives what the screen showed while they were held.
        """
        assert (below is None) != (above is None), "drop the pages below a page, or above one"
        source = self.qt.thumbs
        rows = source.selected_rows()
        assert rows, "no page is chosen to drag"
        start = self._row_centre(rows[0] + 1)
        target = onto.qt.thumbs
        position = below if below is not None else above
        assert position is not None

        def drop_point() -> QPoint:
            # As a list scrolls when a drag nears its edge: the place the pages land comes into view.
            item = target.item(position - 1)
            target.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)
            settle()
            rect = target.visualItemRect(item)
            return QPoint(rect.center().x(), rect.bottom() + 3 if below is not None else rect.top() - 3)

        viewport = source.viewport()
        held: list[Held] = []
        with _drop_where_the_mouse_lets_go(target, drop_point, held):
            press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(start), QPointF(viewport.mapToGlobal(start)),
                                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(viewport, press)
            for step in (8, 24, 48):  # past the distance at which a press becomes a drag
                if held:
                    break  # the drag is over: a real drop ends the mouse's moves, and lets go
                at = QPointF(start + QPoint(0, step))
                move = QMouseEvent(QMouseEvent.Type.MouseMove, at, QPointF(viewport.mapToGlobal(at.toPoint())),
                                   Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
                QApplication.sendEvent(viewport, move)
        assert held, "the press and the move did not start a drag"
        self.step_done()
        return held[0]

    # ---- what the window shows ---------------------------------------------------------------

    def drop_file(self, *paths: Path, below: int) -> None:
        """Drag ``paths`` from File Explorer, and drop them in the Pages tab just below the page at that position."""
        self._row_centre(below)   # it comes into view
        viewport = self.qt.thumbs.viewport()
        picture = self.qt.thumbs.visualItemRect(self.qt.thumbs.item(below - 1))
        spot = QPoint(picture.center().x(), picture.bottom() + 3)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
        copy, none = Qt.DropAction.CopyAction, Qt.KeyboardModifier.NoModifier
        for kind in (QDragEnterEvent, QDragMoveEvent):
            QApplication.sendEvent(viewport, kind(spot, copy, mime, Qt.MouseButton.LeftButton, none))
        drop = QDropEvent(QPointF(spot), copy, mime, Qt.MouseButton.NoButton, none)
        QApplication.sendEvent(viewport, drop)
        assert drop.isAccepted(), "the Pages tab takes no file"
        self.step_done()

    def page_count_shown(self) -> str:
        """What the page counter says after the page number, such as "of 6"."""
        return self.qt.page_widget.total.text()

    def page_labels(self) -> list[str]:
        """The label each page shows, such as "Page 3", in the order the window holds them."""
        vdoc = self.qt.vdoc
        labels = []
        for ref in vdoc.ordered:
            match = _LABEL.search(vdoc.sources[ref.source_id][ref.source_page_index].get_text())
            labels.append(match[0] if match else "?")
        return labels

    def looks(self, position: int) -> int:
        """Which way the page's picture in the Pages tab is turned, from upright: 0, 90 (a quarter
        turn to the right), 180 or 270.

        It finds where the page's text is in the picture. The test PDFs print their text at the top
        left, so upright it is there, and a quarter turn to the right takes it to the top right.
        """
        self._row_centre(position)  # the Pages tab draws a page's picture when it comes into view
        icon = self.qt.thumbs.item(position - 1).icon()
        sizes = icon.availableSizes()
        assert sizes, f"page {position} has no picture in the Pages tab"
        return _turn_of_text(icon.pixmap(sizes[0]).toImage())

    def shape_on_page(self, position: int) -> str:
        """The shape of the page at ``position`` in the main view: "tall" or "wide"."""
        rect = self.qt.view.page_scene_rect(position - 1)
        return "wide" if rect.width() > rect.height() else "tall"


class Sheet:
    """A page in the main view. It turns a place on screen into a place on the page, and back.

    The place on the page is in points on the unturned page of the file, as PyMuPDF gives the place of
    text. The turn is worked out here with PyMuPDF, and not with the app's own code, so a case can
    check where the app draws.
    """

    def __init__(self, page: fitz.Page, on_screen: QRectF, corner: fitz.Point) -> None:
        #: The page's number in the file, counting from 1.
        self.number = page.number + 1
        self._page = page
        #: The top left corner of what shows, on the page as the file has it. The reader can have cropped it since.
        self._corner = corner
        self._left, self._top = on_screen.left(), on_screen.top()
        #: How wide the page is as it shows, in points.
        self.width: float = page.rect.width
        self._scale = on_screen.width() / self.width

    def words(self) -> list[tuple[Any, ...]]:
        """The words of the page, each with its box first."""
        x, y = self._corner
        return [(x0 + x, y0 + y, x1 + x, y1 + y, *more) for x0, y0, x1, y1, *more in self._page.get_text("words")]

    def to_points(self, place: QPointF) -> tuple[float, float]:
        """A place in the main view, as a place on the unturned page."""
        shown = fitz.Point((place.x() - self._left) / self._scale, (place.y() - self._top) / self._scale)
        point = shown * self._page.derotation_matrix + self._corner
        return point.x, point.y

    def to_scene(self, x: float, y: float) -> QPointF:
        """A place on the unturned page, as a place in the main view."""
        shown = (fitz.Point(x, y) - self._corner) * self._page.rotation_matrix
        return QPointF(self._left + shown.x * self._scale, self._top + shown.y * self._scale)


@dataclass(frozen=True)
class OpenNote:
    """A note open over the page: its text, and the parts of it marked in orange."""

    text: str
    marked: list[str]


def _turn_of_text(image: QImage) -> int:
    """Where the dark pixels are in a page's picture, as a turn: top left 0, top right 90, bottom
    right 180, bottom left 270."""
    image = image.convertToFormat(QImage.Format.Format_Grayscale8)
    width, height = image.width(), image.height()
    xs = ys = count = 0
    for y in range(0, height, 2):
        for x in range(0, width, 2):
            if image.pixelColor(x, y).value() < 128:
                xs += x
                ys += y
                count += 1
    assert count, "the page's picture is blank"
    right, low = xs / count > width / 2, ys / count > height / 2
    return {(False, False): 0, (True, False): 90, (True, True): 180, (False, True): 270}[(right, low)]


@dataclass(frozen=True)
class Held:
    """What the screen showed while pages were held over a Pages tab, before they were dropped."""

    #: The picture under the pointer.
    picture: QImage
    #: The Pages tab they were held over, as drawn then.
    panel: QImage
    #: Where each page of that tab was then, in the tab's own coordinates.
    pages: list[QRect]

    def badge_shown(self) -> bool:
        """Whether the picture has the blue count badge in its top right corner."""
        scale = self.picture.devicePixelRatio()
        corner = QRect(round(self.picture.width() - 24 * scale), 0, round(24 * scale), round(24 * scale))
        return _blue_pixels(self.picture, corner) >= 40 * scale * scale

    def line_between(self, upper: int, lower: int) -> bool:
        """Whether a blue line, at least half a page wide, is drawn between the pages at positions
        ``upper`` and ``lower``."""
        scale = self.panel.devicePixelRatio()
        top, bottom = self.pages[upper - 1].bottom(), self.pages[lower - 1].top()
        width = self.pages[upper - 1].width()
        for y in range(round(top * scale), round(bottom * scale) + 1):
            row = QRect(0, y, self.panel.width(), 1)
            if _blue_pixels(self.panel, row) >= width * scale / 2:
                return True
        return False


def _blue_pixels(image: QImage, area: QRect) -> int:
    """How many pixels in ``area`` are the Pages tab's blue, give or take the edges' smoothing."""
    area = area.intersected(image.rect())
    count = 0
    for y in range(area.top(), area.bottom() + 1):
        for x in range(area.left(), area.right() + 1):
            colour = image.pixelColor(x, y)
            if (abs(colour.red() - _ACCENT.red()) < 40 and abs(colour.green() - _ACCENT.green()) < 40
                    and abs(colour.blue() - _ACCENT.blue()) < 40):
                count += 1
    return count


@contextmanager
def _drop_where_the_mouse_lets_go(target: QListWidget, drop_point: Callable[[], QPoint],
                                  held: list[Held]) -> Iterator[None]:
    """Stand in for the operating system's part of a drag. The pages are carried to ``target``,
    held over the place ``drop_point`` gives, and dropped there. What the screen shows while they
    are held goes into ``held``."""
    real_exec = QDrag.exec

    def deliver(drag: QDrag, *_args: object) -> Qt.DropAction:
        point = drop_point()
        viewport = target.viewport()
        mime = drag.mimeData()
        actions = Qt.DropAction.MoveAction | Qt.DropAction.CopyAction
        pressed, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        QApplication.sendEvent(viewport, QDragEnterEvent(point, actions, mime, pressed, none))
        QApplication.sendEvent(viewport, QDragMoveEvent(point, actions, mime, pressed, none))
        held.append(Held(drag.pixmap().toImage(), viewport.grab().toImage(),
                         [target.visualItemRect(target.item(row)) for row in range(target.count())]))
        drop = QDropEvent(QPointF(point), actions, mime, Qt.MouseButton.NoButton, none)
        QApplication.sendEvent(viewport, drop)
        return drop.dropAction() if drop.isAccepted() else Qt.DropAction.IgnoreAction

    QDrag.exec = deliver  # the stand-in, for this drag only
    try:
        yield
    finally:
        QDrag.exec = real_exec
