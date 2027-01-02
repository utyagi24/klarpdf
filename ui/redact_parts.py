"""What the Find and Redact panel, the question before a save and the window after an export share: the list of places,
the sections, and small parts (M216.5, M216.9)."""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QModelIndex, QPersistentModelIndex, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPalette, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionViewItem,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from klarpdf.model.redaction_marks import Mark
from viewer.match_rows import SAID, MatchRows, Said
from viewer.redact_finds import LeftWhole
from viewer.redact_marks import Made
from viewer.search import LABEL_SENTENCES
from viewer.tips import as_written

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Sequence

    from klarpdf.model.page_edits import Searched
    from viewer.redact_finds import Found, Place
    from viewer.redacting import Done

#: How many of the words that the options leave out are named at first.
NAMED = 10
ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
#: What the button at the end of a row does.
MARK, REMOVE = "Mark", "\u00d7"
#: The ground and the edge of a warning, by whether the letters are light, as in a dark theme.
WARNS = {False: (QColor("#fff1c2"), QColor("#d9a300")), True: (QColor("#4d3d0c"), QColor("#b88a00"))}
#: The longest text of a row, in letters. An area can cover a whole page.
_LONGEST = 300


# ---- the lists of places ------------------------------------------------------------------------------


@dataclass
class Group:
    """Some rows of a list, under a heading. The heading and each row can have a button at the end."""

    #: What it is known by, as long as the list shows it.
    key: Hashable
    heading: str
    places: Sequence[Place]
    button: str = ""

    def with_button(self) -> list[Place]:
        """The places that the button is for. A report can get no mark."""
        return [place for place in self.places if self.button == REMOVE or isinstance(place.found, Mark)]


class _Row(QTreeWidgetItem):
    """The heading of a group, or one of its places."""

    def __init__(self, places: list[Place], *, is_heading: bool = False) -> None:
        super().__init__()
        self.places = places
        self.is_heading = is_heading
        self._shown: tuple[object, ...] = ()

    def show(self, text: str, tip: str, button: str, *, ticked: bool | None, said: Said | None = None) -> None:
        """``text`` is what a screen reader says, and what shows of a heading. ``said`` is what shows of a place."""
        shown = (text, tip, button, ticked)
        if shown == self._shown:
            return
        self._shown = shown
        self.setText(0, text)
        self.setData(0, SAID, said)
        self.setToolTip(0, as_written(tip))
        self.setText(1, button)
        self.setData(1, Qt.ItemDataRole.AccessibleTextRole, "Remove the mark" if button == REMOVE else button)
        flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        if ticked is not None:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
            self.setCheckState(0, Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
        self.setFlags(flags)


class PlaceTree(QTreeWidget):
    """A list of places in the document, in groups. A click on a row goes to its place, and so does Enter. The arrow
    keys only move along the rows (M204). A click on the heading of a group folds it. The button at the end of a row
    has a key too: Delete to take a mark away, and Space to make one."""

    placeClicked = Signal(object)
    #: The button of a row, or that of a group: the places that it is for.
    buttonClicked = Signal(list)
    #: The reader ticked a row, or took the tick off.
    ticked = Signal()

    def __init__(self, name: str, *, with_ticks: bool = False) -> None:
        """``with_ticks``: each row has a tick box, and there is one group, with no heading."""
        super().__init__()
        self.setAccessibleName(name)
        self._with_ticks = with_ticks
        self._headings: dict[Hashable, _Row] = {}
        self._rows: dict[Hashable, list[_Row]] = {}
        self._back_to: int | None = None   # how far it was scrolled before its rows were looked for again
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(not with_ticks)
        self.setIndentation(0 if with_ticks else 14)
        self.setAllColumnsShowFocus(True)
        self.setExpandsOnDoubleClick(False)   # each of its two clicks folds the group or opens it
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)   # a long row ends in "\u2026"
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setMinimumHeight(70)
        self.setItemDelegateForColumn(0, MatchRows(self, second_line=True))
        self.setItemDelegateForColumn(1, _Buttons(self))
        header = self.header()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(0)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.itemClicked.connect(self._on_click)
        self.itemChanged.connect(self._on_change)
        self.verticalScrollBar().actionTriggered.connect(self.go_on)   # by the reader, not by the list

    # ---- what it shows ------------------------------------------------------------------

    def show_groups(self, groups: Sequence[Group]) -> None:
        """Show these. A place that was there keeps its row, and a group that was folded stays folded.

        Each row says how high it is, or Qt works out the text of every row to know: 1 s for 4,164 rows."""
        before = self.blockSignals(True)   # only what the reader does is a change
        wide = max((self.fontMetrics().horizontalAdvance(group.button) for group in groups if group.button), default=0)
        self.header().resizeSection(1, wide and wide + 18)
        wanted = {group.key for group in groups}
        for key in [key for key in self._rows if key not in wanted]:
            del self._rows[key]
            if key in self._headings:
                self.takeTopLevelItem(self.indexOfTopLevelItem(self._headings.pop(key)))
        for number, group in enumerate(groups):
            self._show_group(number, group)
        self.blockSignals(before)

    def _show_group(self, number: int, group: Group) -> None:
        parent = self.invisibleRootItem()
        if not self._with_ticks:
            heading = self._headings.get(group.key)
            if heading is None:
                heading = self._headings[group.key] = _Row([], is_heading=True)
                heading.setFont(0, in_bold(self.font()))
                self.insertTopLevelItem(number, heading)
                heading.setExpanded(True)
            heading.places = group.with_button() if group.button else []
            heading.show(group.heading, group.heading, group.button if heading.places else "", ticked=None)
            heading.setSizeHint(0, QSize(0, len(group.heading.splitlines()) * self.fontMetrics().lineSpacing() + 6))
            parent = heading
        rows = self._rows.setdefault(group.key, [])
        same = next((n for n, (row, place) in enumerate(zip(rows, group.places, strict=False))
                     if row.places[0] is not place), min(len(rows), len(group.places)))
        # One row went, as after a click on its button. Or else all that follow are others.
        ends = same + 1 if [row.places[0] for row in rows[same + 1:]] == list(group.places[same:]) else len(rows)
        for row in rows[same:ends]:
            parent.removeChild(row)
        del rows[same:ends]
        new = [_Row([place]) for place in group.places[len(rows):]]
        rows += new
        with_button = set(map(id, group.with_button())) if group.button else set()
        high = self.fontMetrics().lineSpacing()
        for row, place in zip(rows, group.places, strict=True):
            said, tip = said_of(place)
            lines = [f"{said.where}  {said.words}", *filter(None, (said.about(),))]
            row.show("\n".join(lines), "\n".join(tip), group.button if id(place) in with_button else "",
                     ticked=place.ticked if self._with_ticks else None, said=said)
            row.setSizeHint(0, QSize(0, len(lines) * high + 6))
        parent.addChildren(new)

    # ---- where it is scrolled to ----------------------------------------------------------------

    def stay_there(self) -> None:
        """Its rows go now, and come again one page at a time. The list is then to be scrolled to where it is now."""
        if self._back_to is None:
            self._back_to = self.verticalScrollBar().value()

    def go_on(self, _action: int = 0) -> None:
        """The reader scrolled the list, or did something else with it. Its old place does not count any more."""
        self._back_to = None

    def updateGeometries(self) -> None:
        super().updateGeometries()   # it works out how far the list can scroll
        # Each time, because the room for the list changes while the rows come.
        if self._back_to is not None:
            self.verticalScrollBar().setValue(self._back_to)

    def height_of_all(self) -> int:
        """How high the list is with all its rows on screen."""
        rows = list(self._headings.values())
        for key, of_group in self._rows.items():
            if self._with_ticks or self._headings[key].isExpanded():
                rows += of_group
        return max(self.minimumHeight(), sum(row.sizeHint(0).height() for row in rows) + 2 * self.frameWidth())

    # ---- what the reader does with it ----------------------------------------------------------

    def _on_click(self, item: QTreeWidgetItem, column: int) -> None:
        assert isinstance(item, _Row)
        if column == 1 and item.text(1):
            self.buttonClicked.emit(item.places)
        elif item.is_heading:
            item.setExpanded(not item.isExpanded())
        else:
            self.placeClicked.emit(item.places[0])

    def _on_change(self, item: QTreeWidgetItem, _column: int) -> None:
        assert isinstance(item, _Row)
        item.places[0].ticked = item.checkState(0) == Qt.CheckState.Checked
        self.ticked.emit()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.go_on()
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        self.go_on()
        item, key = self.currentItem(), event.key()
        button = {Qt.Key.Key_Delete: REMOVE, Qt.Key.Key_Space: MARK}.get(Qt.Key(key))
        if isinstance(item, _Row) and (key in ENTER or button and item.text(1) == button):
            self._on_click(item, 0 if key in ENTER else 1)
            event.accept()
            return
        super().keyPressEvent(event)


class _Buttons(QStyledItemDelegate):
    """Draws the button at the end of a row. A button of its own for each of thousands of rows takes seconds."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex | QPersistentModelIndex) -> None:
        name = index.data()
        if not name:
            return
        button = QStyleOptionButton()
        button.text = name
        button.rect = option.rect.adjusted(1, 1, -1, 1 - max(0, option.rect.height() - option.fontMetrics.height() - 6))
        button.state = QStyle.StateFlag.State_Raised
        if index.flags() & Qt.ItemFlag.ItemIsEnabled:
            button.state |= QStyle.StateFlag.State_Enabled
        if option.state & QStyle.StateFlag.State_MouseOver:
            button.state |= QStyle.StateFlag.State_MouseOver
        button.palette, button.fontMetrics = option.palette, option.fontMetrics
        style = option.widget.style() if option.widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_PushButton, button, painter, option.widget)


def said_of(place: Place) -> tuple[Said, list[str]]:
    """What the row of a place says, and what its tip says."""
    found = place.found
    where = "File" if place.page is None else f"p. {place.page + 1}"
    if isinstance(found, LeftWhole):
        return Said(where, "A drawn shape"), ["It crosses the edge of a mark, and all of it still shows."]
    if isinstance(found, Made):
        text = "\u2026" if found.text is None else on_one_line(found.text)[:_LONGEST] or "No words under it"
        labels, inside, also, gone = found.labels, found.inside, found.also_covers, found.words_gone
    elif isinstance(found, Mark):
        assert found.found is not None
        text, labels = found.found.snippet, found.found.labels
        inside, also, gone = found.inside, found.also_covers, False
    else:
        said = Said(where, on_one_line(found.text), (found.kind,), found.advice)
        return said, [said.words, said.about()]
    said = Said(where, on_one_line(text), labels, "; ".join(filter(None, (
        "Its words are gone" if gone else f"Inside a longer word: {inside}" if inside else "",
        f"Also covers {' / '.join(also)}" if also else ""))))
    return said, [said.words, *filter(None, (said.about(),)), *(LABEL_SENTENCES[label] for label in labels)]


def name_of(asked: Searched) -> str:
    """The words of a search, and its options."""
    options = "".join(name for ticked, name in ((asked.match_case, ", match case"),
                                                (asked.whole_words, ", whole words")) if ticked)
    return f"\u201c{asked.words}\u201d{options}"


def groups_of_marks(groups: dict[Searched | str, list[Place]]) -> list[Group]:
    """The marks in the document, by what they are from."""
    return [Group(key, f"{key if isinstance(key, str) else name_of(key)} ({len(places)})", places, REMOVE)
            for key, places in groups.items()]


def groups_of_what_stays(asked: Searched, found: Found, *, is_last: bool = False) -> list[Group]:
    """What no mark will remove of the words that somebody searched for. ``is_last``: its matches are in the list of
    the search. With nothing left of the words, there is no group, also after a save (M235)."""
    name = name_of(asked)
    kinds = (("matches with no mark", [] if is_last else found.matches, MARK),
             ("left out by the options", found.left_out, MARK), ("no mark possible", found.reports, ""))
    groups = []
    for kind, places, button in kinds:
        there = [place for place in places if not place.marked]
        if there:
            groups.append(Group((asked, kind), f"{name}\n{kind} ({len(there)})", there, button))
    return groups


def shapes_left_whole(after_save: Found) -> list[Group]:
    many = len(after_save.reports)
    if not many:
        return []
    return [Group("left whole", f"{count(many, 'drawn shape')} {'was' if many == 1 else 'were'} left whole, because "
                                f"{'it crosses' if many == 1 else 'they cross'} the edge of a mark",
                  after_save.reports)]


def said_of_marks(done: Done) -> str:
    """How many marks were applied."""
    before = f"{count(done.in_file, 'mark')} that {_were(done.in_file)} there before" if done.in_file else ""
    if not done.marks:
        return f"{before} {_were(done.in_file)} applied."
    return f"{count(done.marks, 'mark')} {_were(done.marks)} applied{', and ' + before if before else ''}."


def _were(many: int) -> str:
    return "was" if many == 1 else "were"


#: What the check after applying the marks says, when it finds nothing.
CHECKED = "KlarPDF checked the new file. Nothing that was under the marks is left on its pages."


# ---- the sections of the panel ------------------------------------------------------------------------


class Section(QWidget):
    """A part of the panel with a heading. A click on the heading folds the part, and another one opens it. Its list
    takes the space that is left, and does not show when it has no rows."""

    #: It was folded or opened.
    folded = Signal()

    def __init__(self, name: str, places: PlaceTree) -> None:
        super().__init__()
        self.places = places
        self.heading = QToolButton()
        self.heading.setText(name)
        self.heading.setAutoRaise(True)
        self.heading.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.heading.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.heading.setFont(in_bold(self.heading.font()))
        self.heading.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.heading.setArrowType(Qt.ArrowType.DownArrow)
        self._body = QWidget()
        self.column = QVBoxLayout(self._body)
        self.column.setContentsMargins(6, 0, 6, 4)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(2)
        # As wide as its words: Windows 11 puts them in the middle of a wider button.
        outer.addWidget(self.heading, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addWidget(self._body, 1)
        self.heading.clicked.connect(self._fold)

    def open(self) -> None:
        if self._body.isHidden():
            self._fold()

    def _fold(self) -> None:
        folds = not self._body.isHidden()
        self._body.setHidden(folds)
        self.heading.setArrowType(Qt.ArrowType.RightArrow if folds else Qt.ArrowType.DownArrow)
        self.folded.emit()

    def heights(self) -> tuple[int, int]:
        """The least height for all that is in it, with a few rows of its list, and the height for all rows."""
        low = self.heading.sizeHint().height()
        if self._body.isHidden():
            return low, low
        self.column.activate()
        width = self.width()
        low += 2 + (self.column.minimumHeightForWidth(width) if self.column.hasHeightForWidth()
                    else self.column.minimumSize().height())
        return low, low if self.places.isHidden() else low + self.places.height_of_all() - self.places.minimumHeight()


class Sections(QSplitter):
    """The parts of the panel, one below the other. A list gets as much room as it has rows, and lists that are longer
    than that share the rest. The reader can drag the line between two parts. It then stays there until a list comes or
    goes."""

    def __init__(self, parts: Sequence[Section]) -> None:
        super().__init__(Qt.Orientation.Vertical)
        self._parts = parts
        self._lists: list[bool] = []   # which parts showed a list, when the room was last shared
        self._dragged = False
        self.setChildrenCollapsible(False)   # a click on its heading folds a part
        for part in parts:
            self.addWidget(part)
            part.folded.connect(self.share)
        self.splitterMoved.connect(self._on_drag)

    def _on_drag(self) -> None:
        self._dragged = True

    def share(self) -> None:
        """Share the height. Call this when what a part shows has changed."""
        heights = [part.heights() for part in self._parts]
        lists = [low < high for low, high in heights]
        if lists != self._lists:
            self._lists, self._dragged = lists, False
        for part, (low, high) in zip(self._parts, heights, strict=True):
            part.setMinimumHeight(low)
            part.setMaximumHeight(high)
        if self._dragged:
            return
        sizes = [low for low, _high in heights]
        left = self.height() - self.handleWidth() * (len(sizes) - 1) - sum(sizes)
        growing = [n for n, (low, high) in enumerate(heights) if high > low]
        while growing and left > 0:   # the list that needs the least is served first
            n = min(growing, key=lambda n: heights[n][1] - heights[n][0])
            more = min(heights[n][1] - heights[n][0], left // len(growing))
            sizes[n] += more
            left -= more
            growing.remove(n)
        self.setSizes(sizes)

    def event(self, event: QEvent) -> bool:
        done = super().event(event)
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest):
            self.share()   # text takes other lines at another width, and then a part has another height
        return done


class PanelBody(QWidget):
    """What is in a panel. It asks for the same width whatever it shows, so the page beside it stays where it is."""

    def sizeHint(self) -> QSize:
        return QSize(340, 480)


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
    return f"{many} {thing}{'' if many == 1 else 'es' if thing.endswith(('ch', 'x')) else 's'}"


def pages_named(numbers: Iterable[int]) -> str:
    """``page 3``, ``pages 3, 5–7 and 9``, for pages counted from 0."""
    said = ranges(sorted(number + 1 for number in numbers))
    return f"page{'' if len(said) == 1 and said[0].isdigit() else 's'} {listed(said)}"


def listed(things: Sequence[str]) -> str:
    """``a, b and c``."""
    return " and ".join(filter(None, (", ".join(things[:-1]), things[-1])))


def ranges(numbers: Iterable[int]) -> list[str]:
    """``3`` and ``5–7``, for 3, 5, 6 and 7."""
    runs: list[list[int]] = []
    for number in numbers:
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return [str(run[0]) if len(run) == 1 else f"{run[0]}–{run[-1]}" for run in runs]


def in_bold(font: QFont) -> QFont:
    font.setBold(True)
    return font


def wrapped_text(*, bold: bool = False) -> QLabel:
    label = QLabel()
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)   # it can hold words from the file
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    if bold:
        label.setFont(in_bold(label.font()))
    return label


class WarningBox(QWidget):
    """Something that the reader should know before they go on. It has the system's sign for a warning, and a ground of
    its own, so that it stands out from the text around it. Without a text, there is nothing to see (M249)."""

    def __init__(self) -> None:
        super().__init__()
        self._sign, self._words = QLabel(), wrapped_text()
        side = self.style().pixelMetric(QStyle.PixelMetric.PM_ToolBarIconSize)
        self._sign.setPixmap(self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxWarning).pixmap(side, side))
        self._sign.setAccessibleName("Warning")
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(8)
        row.addWidget(self._sign, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self._words, 1)
        self.hide()

    def text(self) -> str:
        return self._words.text()

    def say(self, text: str) -> None:
        self._words.setText(text)
        self.setVisible(bool(text))

    def paintEvent(self, _event: QPaintEvent) -> None:
        letters_are_light = self.palette().color(QPalette.ColorRole.WindowText).lightnessF() > 0.5
        ground, edge = WARNS[letters_are_light]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(edge)
        painter.setBrush(ground)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)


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
