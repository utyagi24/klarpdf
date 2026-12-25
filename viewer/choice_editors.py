"""A form's dropdowns and lists, worked on the page (M227.2, #636, #637).

Each opens in place, over its box, and shows the answer the field has. It closes when the reader goes on to something
else, and nothing changes unless they chose something.

A click on a list chooses the row under it. From then on the list is an ordinary one: Ctrl and Shift choose several
rows where the form allows it, and the mouse wheel scrolls it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from itertools import pairwise
from typing import TYPE_CHECKING

import pymupdf as fitz
from PySide6.QtCore import QEvent, QItemSelectionModel, QObject, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QFocusEvent, QFont, QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyleOptionComboBox,
    QWidget,
)

from klarpdf.model.form_choices import Chosen

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.form_choices import Choices

#: The page is white, and a row chosen is white on blue, as a save draws it (klarpdf/model/form_choices.py).
_LOOK = """
QListWidget { background: white; color: black; border: 1px solid rgb(90, 90, 90); outline: 0; }
QListWidget::item { padding: 0; border: 0; }
QListWidget::item:selected { background: rgb(0, 51, 112); color: white; }
"""


class DropdownEditor(QComboBox):
    """The rows of a dropdown, with the row of its answer selected, or none. ``on_choose`` gets a new answer, and
    ``on_leave`` is called when the reader is done with it."""

    def __init__(self, parent: QWidget, choices: Choices, answer: Chosen | str,
                 on_choose: Callable[[Chosen | str], None], on_leave: Callable[[], None]) -> None:
        super().__init__(parent)
        self._choices, self._answer, self._on_choose, self._on_leave = choices, answer, on_choose, on_leave
        self._done, self._shown = False, "".join(choices.shown(answer))
        self.addItems(choices.words)
        self.setCurrentIndex(answer.rows[0] if isinstance(answer, Chosen) and answer.rows else -1)
        if choices.other_allowed:
            self.setEditable(True)
            self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            self.setCompleter(None)  # type: ignore[arg-type]  # none: it would turn "Dies" into "Diesel"
            self.setEditText(self._shown)
            box = self.lineEdit()
            assert box is not None, "a dropdown that can be typed in has a box to type in"
            box.returnPressed.connect(self.commit)
        elif isinstance(answer, str):
            self.setPlaceholderText(answer)
        self.activated.connect(self._pick)
        self._open = False
        self.view().installEventFilter(self)  # its list hides however the reader closes it

    def begin(self, press: QPoint) -> None:
        """Open the list. A dropdown that takes an answer of one's own opens its text, unless the click at ``press`` is
        on the arrow."""
        self.setFocus()
        box = self.lineEdit()
        if box is not None:
            box.selectAll()
            option = QStyleOptionComboBox()
            self.initStyleOption(option)
            arrow = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                                QStyle.SubControl.SC_ComboBoxArrow, self)
            if not arrow.contains(press):
                return
        self.showPopup()

    def commit(self) -> None:
        """Take what was typed, if this dropdown takes an answer of one's own."""
        if self.isEditable():
            text = self.currentText()  # when it is as it was, so is the answer: two choices can have the same words
            self._finish(self._answer if text == self._shown else self._choices.answer(text))

    def _pick(self, row: int) -> None:
        self._finish(self._choices.pick([row]))

    def _finish(self, answer: Chosen | str) -> None:
        if self._done:
            return
        self._done = True  # Enter and the loss of the focus both end here
        self._on_leave()
        if answer != self._answer:
            self._on_choose(answer)

    def _leave(self) -> None:
        self._done = True
        self._on_leave()

    # ---- Qt events ---------------------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Show:
            self._open = True
        elif event.type() == QEvent.Type.Hide:
            self._open = False
            # Qt hides the list first and says which row was chosen after that. The timer goes when this does.
            QTimer.singleShot(0, self, self._leave_unless_chosen)
        return super().eventFilter(watched, event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        # Not while its own list has the focus, and not for a menu. Qt's `editingFinished` does not tell them apart.
        if not self._open and event.reason() != Qt.FocusReason.PopupFocusReason:
            self.commit()

    def _leave_unless_chosen(self) -> None:
        if not self._done and not self._open and not self.isEditable():
            self._leave()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._leave()
        elif event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.showPopup()  # Qt would take the next row at once
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()  # Qt would choose another row. The wheel scrolls the page.


class ListEditor(QListWidget):
    """The rows of one list. ``on_choose`` gets the answer after each click or key that changes it."""

    def __init__(self, parent: QWidget, choices: Choices, answer: Chosen, on_choose: Callable[[Chosen], None],
                 on_leave: Callable[[], None]) -> None:
        super().__init__(parent)
        self._choices, self._on_choose, self._on_leave = choices, on_choose, on_leave
        self._answer = answer
        self.setStyleSheet(_LOOK)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerItem)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if choices.several
                              else QAbstractItemView.SelectionMode.SingleSelection)
        for words in choices.words:
            self.addItem(QListWidgetItem(" ".join(words.split())))
        self.show_answer(answer)

    def show_answer(self, answer: Chosen) -> None:
        """Mark the rows of ``answer``: when the list opens, and after an undo."""
        self._answer = answer
        for row in range(self.count()):
            self.item(row).setSelected(row in answer.rows)
        if answer.rows:
            self.selectionModel().setCurrentIndex(self.model().index(answer.rows[0], 0),
                                                  QItemSelectionModel.SelectionFlag.NoUpdate)

    def fit(self, letters: float, row: float) -> None:
        """Give the rows their size on screen, in pixels, which changes with the zoom."""
        font = QFont("Helvetica")
        font.setPixelSize(max(1, round(letters)))
        self.setFont(font)
        for n in range(self.count()):
            self.item(n).setSizeHint(QSize(0, max(1, round(row))))

    def scroll_to(self, top: int) -> None:
        """Make ``top`` the first row that shows."""
        self.doItemsLayout()
        self.verticalScrollBar().setValue(top)

    def click_row(self, row: int, keys: Qt.KeyboardModifier) -> None:
        """Click ``row``: the press that opened the list went to the page under it."""
        place = self.visualItemRect(self.item(row)).center().toPointF()
        for kind, held in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                           (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
            QApplication.sendEvent(self.viewport(), QMouseEvent(
                kind, place, self.viewport().mapToGlobal(place), Qt.MouseButton.LeftButton, held, keys))

    def _tell(self) -> None:
        """Pass on the answer, once for each click or key that changed it. A drag over rows is one change too."""
        answer = self._choices.pick((index.row() for index in self.selectedIndexes()), self.verticalScrollBar().value())
        if answer != self._answer:
            self._answer = answer
            self._on_choose(answer)

    # ---- Qt events ---------------------------------------------------------------

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        self._tell()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._on_leave()
            return
        super().keyPressEvent(event)
        self._tell()

    def wheelEvent(self, event: QWheelEvent) -> None:
        super().wheelEvent(event)
        if self.verticalScrollBar().maximum() > 0:
            event.accept()  # at its last row too, so the page does not move under the pointer

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:  # not for a menu, such as Edit ▸ Undo
            self._on_leave()


def row_drawn_at(page: fitz.Page, name: str, box: Sequence[float], choices: Choices,
                 press: fitz.Point) -> tuple[int, int | None] | None:
    """The first row the page shows in the list ``name``, and the row it shows at ``press``, on the unturned page. That
    one is None below the last row.

    Programs draw a list with rows of different heights, so a click is compared with the words that are there. The
    answer is None when they are not the list's own words, row by row.
    """
    widget = next((w for w in page.widgets() if w.field_name == name and w.rect == fitz.Rect(box)), None)
    if widget is None:
        return None
    lines = []  # the words of each, and how far down it is from the press
    for block in widget._annot.get_text("dict")["blocks"]:
        for line in block.get("lines", ()):
            text = " ".join("".join(span["text"] for span in line["spans"]).split())
            x0, y0, x1, y1 = line["bbox"]
            along_x, along_y = line["dir"]  # the form can turn its list, so "down" can be across the page
            if text:
                lines.append((text, ((x0 + x1) / 2 - press.x) * -along_y + ((y0 + y1) / 2 - press.y) * along_x))
    rows = [(row, text) for row, words in enumerate(choices.words) if (text := " ".join(words.split()))]
    starts = [start for start in range(len(rows) - len(lines) + 1)
              if [text for _, text in rows[start:start + len(lines)]] == [text for text, _ in lines]]
    if not lines or not starts:
        return None
    # The same words can come twice, so first the row the file says is at the top.
    start = next((start for start in starts if rows[start][0] == choices.top), starts[0])
    down = [far for _, far in lines]
    between = min((below - above for above, below in pairwise(down)), default=0.0)
    if between and down[-1] < -between / 2:
        return rows[start][0], None
    nearest = min(range(len(lines)), key=lambda n: abs(down[n]))
    return rows[start][0], rows[start + nearest][0]
