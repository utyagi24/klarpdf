"""A form's text fields, worked on the page (M227.3).

Each opens in place, over its box, with the answer the field has. Enter, or going on to something else, ends it. In a
field of several lines, Enter starts a new line. Esc ends it too, and gives the first answer back.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QFocusEvent, QFont, QKeyEvent, QTextCursor
from PySide6.QtWidgets import QFrame, QLineEdit, QPlainTextEdit, QWidget

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable

#: The page is white, whatever colours the reader's desktop has.
_LOOK = "QPlainTextEdit { background: white; color: black; border: 1px solid rgb(90, 90, 90); }"


class Ending:
    """How the work on one field ends: once, and as a change only when the answer is another one."""

    def __init__(self, first: object, on_change: Callable[[object], None], on_leave: Callable[[], None]) -> None:
        self._first, self._on_change, self._on_leave = first, on_change, on_leave
        self._reached = False

    def reach(self, answer: object) -> None:
        """End with ``answer``. The keyboard leaves the field as it closes, which would end it a second time."""
        if self._reached:
            return
        self._reached = True
        self._on_leave()
        if answer != self._first:
            self._on_change(answer)


class LineEditor(QLineEdit):
    """The answer of a field of one line. ``max_len`` is the most characters it takes. ``secret`` shows a dot for each
    character."""

    def __init__(self, parent: QWidget, text: str, max_len: int | None, on_change: Callable[[object], None],
                 on_leave: Callable[[], None], *, secret: bool = False) -> None:
        super().__init__(parent)
        if secret:
            self.setEchoMode(QLineEdit.EchoMode.Password)
        if max_len:
            self.setMaxLength(max_len)
        self.setText(text)
        self.selectAll()
        self._first = self.text()  # as it is here: the box has one line, and takes no more than it may
        self._ending = Ending(self._first, on_change, on_leave)
        self.editingFinished.connect(self.commit)  # Enter, or the keyboard goes elsewhere

    def commit(self) -> None:
        """Take the answer as it is now."""
        self._ending.reach(self.text())

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._ending.reach(self._first)
        else:
            super().keyPressEvent(event)


class LinesEditor(QPlainTextEdit):
    """The answer of a field of several lines."""

    def __init__(self, parent: QWidget, text: str, max_len: int | None, on_change: Callable[[object], None],
                 on_leave: Callable[[], None]) -> None:
        super().__init__(parent)
        self.setStyleSheet(_LOOK)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(1)
        self.setPlainText(text)
        self._first, self._max_len, self._added_to = self.toPlainText(), max_len, 0
        self._ending = Ending(self._first, on_change, on_leave)
        self.document().contentsChange.connect(self._note_change)
        self.textChanged.connect(self._keep_to_limit)

    def fit(self, letters: float) -> None:
        """Give the letters their size on screen, in pixels, which changes with the zoom."""
        font = QFont("Helvetica")
        font.setPixelSize(max(1, round(letters)))
        self.setFont(font)

    def commit(self) -> None:
        """Take the answer as it is now."""
        self._ending.reach(self.toPlainText())

    def _note_change(self, at: int, _removed: int, added: int) -> None:
        self._added_to = at + added

    def _keep_to_limit(self) -> None:
        """Take out the end of what was just typed or pasted, when it is more than the field takes."""
        over = len(self.toPlainText()) - self._max_len if self._max_len else 0
        if over > 0:
            excess = QTextCursor(self.document())
            excess.setPosition(max(0, self._added_to - over))
            excess.setPosition(self._added_to, QTextCursor.MoveMode.KeepAnchor)
            excess.removeSelectedText()

    # ---- Qt events ---------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._ending.reach(self._first)
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:  # not for a menu, such as Edit ▸ Copy
            self.commit()
