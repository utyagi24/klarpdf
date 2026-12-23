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

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QPointF, QRect, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QColor,
    QDrag,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QImage,
    QKeySequence,
    QMouseEvent,
)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QApplication, QDialog, QListWidget, QMenu, QMessageBox

if TYPE_CHECKING:
    from app import PdfApp
    from main_window import MainWindow

#: How long a person waits after each step for the window to settle, in milliseconds. The app
#: rebuilds its pages on a short timer after an edit.
SETTLE_MS = 60

_LABEL = re.compile(r"\bPage (\d+)\b")

#: The blue the Pages tab draws a drag's count badge and its drop line in.
_ACCENT = QColor(0, 120, 215)


class DialogWatch:
    """Notices any window that opens and waits for an answer, such as a warning.

    A case says which windows it expects. Any other is closed at once, so the run cannot hang on it,
    and the case fails with its text.
    """

    def __init__(self) -> None:
        self.unexpected: list[str] = []
        self._timer = QTimer()
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._look)
        self._timer.start()

    def _look(self) -> None:
        dialog = QApplication.activeModalWidget()
        if dialog is None:
            return
        text = dialog.text() if isinstance(dialog, QMessageBox) else ""
        self.unexpected.append(f"{dialog.windowTitle()!r}: {text}".strip())
        if isinstance(dialog, QDialog):
            dialog.reject()
        else:
            dialog.close()

    def check(self) -> None:
        """Fail the case if a window opened that it did not expect."""
        found, self.unexpected = self.unexpected, []
        assert not found, f"a window opened that the case does not expect: {found}"

    def stop(self) -> None:
        self._timer.stop()


def settle(ms: int = SETTLE_MS) -> None:
    """Wait as a person does, while the window finishes what the last step started."""
    QTest.qWait(ms)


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
        qt = self.app.open_document(str(path))
        assert qt is not None, f"{path.name} did not open"
        qt.resize(1100, 900)
        self.step_done()
        return Window(self, qt, path)

    def step_done(self) -> None:
        """Wait after a step, as a person does, and fail the case if a window opened that it does
        not expect."""
        settle(SETTLE_MS + self.pause_ms)
        self.watch.check()


class Window:
    """One of the app's windows, worked as a person works it."""

    def __init__(self, user: User, qt: MainWindow, path: Path) -> None:
        self.user = user
        self.qt = qt
        self.path = path

    # ---- menus and keys -------------------------------------------------------------------

    def _menu_item(self, path: str) -> QAction:
        """The item at ``path``, such as "Edit ▸ Rotate Right", found by the names on screen.

        An item whose name grows with what it does, such as "Redo Move pages", is found by its
        first words, "Redo".
        """
        names = [part.strip() for part in path.split("▸")]
        actions = self.qt.menuBar().actions()
        for depth, name in enumerate(names):
            shown = {a: a.text().replace("&", "") for a in actions if not a.isSeparator() and a.isVisible()}
            found = [a for a, text in shown.items() if text == name] or [
                a for a, text in shown.items() if text.startswith(name + " ")
            ]
            assert len(found) == 1, f"{path}: the menu shows {sorted(shown.values())}"
            if depth == len(names) - 1:
                return found[0]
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
        self.user.step_done()

    def can_choose(self, path: str) -> bool:
        """Whether a menu item can be chosen, or is greyed out."""
        return self._menu_item(path).isEnabled()

    def press(self, keys: str) -> None:
        """Press a key or a shortcut, such as "Ctrl+S" or "Delete", in this window.

        It goes where the keyboard is: the part of the window last clicked.
        """
        self.qt.raise_()
        self.qt.activateWindow()
        QTest.qWaitForWindowActive(self.qt, 2000)
        combination = QKeySequence(keys)[0]
        target = self.qt.focusWidget() or self.qt
        QTest.keyClick(target, combination.key(), combination.keyboardModifiers())
        self.user.step_done()

    def save(self) -> None:
        """Save with Ctrl+S."""
        self.press("Ctrl+S")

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
        self.user.step_done()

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
        self.user.step_done()
        return held[0]

    # ---- what the window shows ---------------------------------------------------------------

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
