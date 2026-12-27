"""What the Find and Redact panel shares with its message after a save: the list of places, and small parts (M216.5)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QWidget,
)

from klarpdf.model.redaction_marks import Mark
from viewer.redact_finds import LeftWhole
from viewer.search import LABEL_SENTENCES

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Sequence

    from viewer.redact_finds import Place

#: How many of the words that the options leave out are named at first.
NAMED = 10
ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
PLACE = Qt.ItemDataRole.UserRole
_SHOWN = Qt.ItemDataRole.UserRole + 1   # whether the row shows its place as marked, and as ticked


class PlaceList(QListWidget):
    """A list of places in the document. A click on a row goes to its place, and so does Enter. The arrow keys only move
    along the rows (M204)."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.setAccessibleName(name)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)   # a long row ends in "…"
        self.setMinimumHeight(60)

    def add_heading(self, text: str) -> None:
        """Add a row that names what comes under it. It can take several lines."""
        self.setWordWrap(True)
        item = QListWidgetItem(text, self)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        font = item.font()
        font.setBold(True)
        item.setFont(font)

    def add_row(self, where: str, text: str) -> None:
        item = QListWidgetItem(self)
        self._fill(item, where, text, "", [])
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

    def add_place(self, place: Place) -> None:
        """Add a row for a place that can only be looked at."""
        item = QListWidgetItem(self)
        item.setData(PLACE, place)
        self._describe(item, place, can_tick=False)

    def show_places(self, places: Sequence[Place]) -> None:
        """Show these. They are those shown before with more after them, or others altogether."""
        before = self.blockSignals(True)   # only what the reader ticks is a change
        if self.count() > len(places) or self.count() and self.item(0).data(PLACE) is not places[0]:
            self.clear()
        for row, place in enumerate(places):
            state = (place.marked, place.ticked)
            if row < self.count():
                item = self.item(row)
                if item.data(_SHOWN) == state:
                    continue
            else:
                item = QListWidgetItem(self)
                item.setData(PLACE, place)
            item.setData(_SHOWN, state)
            self._describe(item, place, can_tick=isinstance(place.found, Mark) and not place.marked)
        self.blockSignals(before)

    def _describe(self, item: QListWidgetItem, place: Place, *, can_tick: bool) -> None:
        text, says, tip = said_of(place)
        self._fill(item, "File" if place.page is None else f"p. {place.page + 1}", text, says, tip)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                      | (Qt.ItemFlag.ItemIsUserCheckable if can_tick else Qt.ItemFlag.NoItemFlags))
        ticked = Qt.CheckState.Checked if place.ticked else Qt.CheckState.Unchecked
        item.setData(Qt.ItemDataRole.CheckStateRole, ticked if can_tick else None)

    def _fill(self, item: QListWidgetItem, where: str, text: str, says: str, tip: Sequence[str]) -> None:
        lines = [f"{where}  {on_one_line(text)}", *([f"        {says}"] if says else [])]
        item.setText("\n".join(lines))
        item.setToolTip("\n".join([on_one_line(text), *tip]))
        # Said here, or Qt works out the text of every row to know how high it is: 1 s for 4,164 rows.
        item.setSizeHint(QSize(0, len(lines) * self.fontMetrics().lineSpacing() + 6))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        item = self.currentItem()
        if event.key() in ENTER and item is not None:
            self.itemClicked.emit(item)
            event.accept()
            return
        super().keyPressEvent(event)


def said_of(place: Place) -> tuple[str, str, list[str]]:
    """The words of a match or a report with those around them, what its second line says, and what its tip adds."""
    found = place.found
    if isinstance(found, LeftWhole):
        return "A drawn shape", "", ["It crosses the edge of a mark, and all of it still shows."]
    if not isinstance(found, Mark):
        says = f"{found.kind}. {'Marked' if place.marked else found.advice}"
        return found.text, says, [says]
    assert found.found is not None
    label = found.found.label
    says = "; ".join(filter(None, (
        "Marked" if place.marked else "",
        label or "",
        f"Inside a longer word: {found.inside}" if found.inside else "",
        f"Also covers {' / '.join(found.also_covers)}" if found.also_covers else "")))
    return found.found.snippet, says, [*([says] if says else []),
                                                     *([LABEL_SENTENCES[label]] if label else [])]


class LongText(QScrollArea):
    """Text that can be long, such as a hundred words. It scrolls then, and leaves room for the lists. With no text, it
    does not show."""

    _HIGHEST = 110

    def __init__(self) -> None:
        super().__init__()
        self._label = wrapped_text()
        self._label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(self._label)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def setText(self, text: str) -> None:
        self._label.setText(text)
        self.setVisible(bool(text))
        self._fit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        """As high as the text, up to a limit. Above it, there is a scroll bar."""
        if not self._label.text():
            return
        height = self._label.heightForWidth(self.contentsRect().width())
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn if height > self._HIGHEST
                                        else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFixedHeight(min(height, self._HIGHEST))


def on_one_line(text: str) -> str:
    return " ".join(text.split())


def not_included(left_out: Sequence[Sequence[str]], *, all_names: bool = False) -> tuple[str, int]:
    """What the options of a search leave out, in a sentence, and how many words it does not name."""
    if not left_out:
        return "", 0
    names = list(dict.fromkeys(word for words in left_out for word in words))
    shown = names if all_names else names[:NAMED]
    others = len(names) - len(shown)
    return (f"{len(left_out)} more {'is' if len(left_out) == 1 else 'are'} not included: {', '.join(shown)}"
            + (f" and {count(others, 'other')}" if others else "") + "."), others


def not_checked(pages: Sequence[int]) -> str:
    """What to say about pages that the second check could not read, counted from 0."""
    return (f"The second check could not read {pages_named(pages)}. Only KlarPDF looked for the words there."
            if pages else "")


def count(many: int, thing: str) -> str:
    """``1 match``, ``12 matches``."""
    return f"{many} {thing}{'' if many == 1 else 'es' if thing.endswith('ch') else 's'}"


def pages_named(numbers: Iterable[int]) -> str:
    """``page 3``, ``pages 3, 5–7 and 9``, for pages counted from 0."""
    said = ranges(sorted(number + 1 for number in numbers))
    listed = " and ".join(filter(None, (", ".join(said[:-1]), said[-1])))
    return f"page{'' if said == [listed] and listed.isdigit() else 's'} {listed}"


def ranges(numbers: Iterable[int]) -> list[str]:
    """``3`` and ``5–7``, for 3, 5, 6 and 7."""
    runs: list[list[int]] = []
    for number in numbers:
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return [str(run[0]) if len(run) == 1 else f"{run[0]}–{run[-1]}" for run in runs]


def wrapped_text(*, bold: bool = False) -> QLabel:
    label = QLabel()
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)   # it can hold words from the file
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    font = label.font()
    font.setBold(bold)
    label.setFont(font)
    return label


def push_button(name: str, tip: str = "") -> QPushButton:
    button = QPushButton(name)
    button.setAutoDefault(True)   # Enter clicks the button that has the focus
    button.setToolTip(tip)
    return button


def row_of(*things: QWidget | None) -> QHBoxLayout:
    """``things`` side by side. ``None`` takes the space that is left."""
    row = QHBoxLayout()
    for thing in things:
        if thing is None:
            row.addStretch(1)
        else:
            row.addWidget(thing)
    return row
