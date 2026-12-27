"""The Find and Redact panel, on the right side of the window (M216.4).

It looks for words in the document, lists the matches, and puts a mark for redaction on those that are ticked. Under
the matches it lists the places that hold the words and can get no mark, with what to do about each. Nothing is removed
here: saving applies the marks. What is found, and what lies under a mark, is the work of
:class:`~viewer.redact_finds.RedactFinds`. ``functional_tests/cases/REDACT.md`` says all that the panel shows.

**It is a part of the window** (the owner, 2026-12-26). It never covers the page, and it cannot be taken out. So the
reader can scroll, draw a region or undo a step while it is open.

**It searches when asked, not with every letter** (M205.1, #558): Enter in the box or on an option, or the button.
Typing other words empties the lists. So they always show what the words in the box find.

**Nothing can be marked before every page is read** (M205.3): a redaction must cover all the matches that the reader
asked for. The same goes for ticking all or none, or matches found after it would have the wrong tick (TC-056 P1).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from klarpdf.model.redaction_marks import Mark
from viewer.redact_finds import RedactFinds
from viewer.search import LABEL_SENTENCES

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Sequence

    from viewer.pdf_view import PdfView
    from viewer.redact_finds import Place

#: How many of the words that the options leave out are named at first.
_NAMED = 10
_ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
#: What the panel says before there is a search.
_ABOUT = ("KlarPDF looks for the words in all of the file, also where they do not show. You choose which matches to "
          "mark. Saving then removes everything under the marks for good. Until then, you can undo it.\n\n"
          "A mark is as wide as the words it covers. So it gives a hint of how long they were.")


class RedactPanel(QDockWidget):
    #: Mark for Redaction was clicked. :attr:`finds` has the marks to add.
    markRequested = Signal()

    def __init__(self, view: PdfView, parent: QWidget) -> None:
        super().__init__("Find and Redact", parent)
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        self._view = view
        self.finds = RedactFinds(view)
        self.finds.on_change = self._show_finds
        self._all_names = False   # the words left out are named in full
        self._pictures: list[int] = []   # the pages that are only a picture, counted from 0
        self._is_picture: dict[tuple[str, int], bool] = {}   # by file and page

        self.words = QLineEdit()
        self.words.setPlaceholderText("Words to redact")
        self._search_button = _button("Search", "Find every place that holds the words (Enter)")
        self._match_case = QCheckBox("Match case")
        self._whole_words = QCheckBox("Whole words")
        self._about = _text()
        self._about.setText(_ABOUT)
        self._found = _text(bold=True)
        self._matches = _PlaceList("Matches")
        self._all_button = _button("Select All")
        self._none_button = _button("Select None")
        self._left_out = _LongText()
        self._names_button = _button("Show All", "Name all the words that the options leave out")
        self._not_marked = _text(bold=True)
        self._reports = _PlaceList("Places that will not be redacted")
        self._notes = _LongText()
        self._mark_button = _button("Mark for Redaction", "Put a mark on each match that is ticked.\n"
                                    "Saving then removes what is under the marks. Until then, you can undo it")

        body = _Body()
        column = QVBoxLayout(body)
        column.addLayout(_row(self.words, self._search_button))
        column.addLayout(_row(self._match_case, self._whole_words, None))
        column.addWidget(self._about)
        column.addWidget(self._found)
        column.addWidget(self._matches, 3)
        column.addLayout(_row(self._all_button, self._none_button, None))
        column.addWidget(self._left_out)
        column.addLayout(_row(self._names_button, None))
        column.addWidget(self._not_marked)
        column.addWidget(self._reports, 2)
        column.addWidget(self._notes)
        column.addLayout(_row(None, self._mark_button))
        self._space = QWidget()   # in place of the lists, when there are none
        column.addWidget(self._space, 1)
        self.setWidget(body)
        for button in self.findChildren(QAbstractButton, "qt_dockwidget_closebutton"):
            button.setAccessibleName("Close")

        self.words.textChanged.connect(self._on_words_changed)
        self.words.returnPressed.connect(self._search)
        self._search_button.clicked.connect(self._search)
        for option in (self._match_case, self._whole_words):
            option.toggled.connect(self._on_option_changed)
        self._matches.itemChanged.connect(self._on_tick)
        for places in (self._matches, self._reports):
            places.itemClicked.connect(self._go_to)
        self._all_button.clicked.connect(lambda: self._tick_all(True))
        self._none_button.clicked.connect(lambda: self._tick_all(False))
        self._names_button.clicked.connect(self._name_all)
        self._mark_button.clicked.connect(self.markRequested)
        self._show_finds()
        self.hide()

    # ---- opening and closing ------------------------------------------------------------------

    def open(self) -> None:
        """Show the panel, ready to type other words."""
        self.show()
        self._look_for_pictures()
        self._show_finds()
        self.words.setFocus()
        self.words.selectAll()

    def closeEvent(self, event: QCloseEvent) -> None:
        """What was found goes, and its shapes on the pages too. The marks stay, and so do the words in the box."""
        self.finds.clear()
        self._show_finds()
        super().closeEvent(event)
        self._view.setFocus()

    def document_changed(self) -> None:
        """Call this after every change to the document, and after Undo."""
        self.finds.document_changed()
        if self.isVisible():
            self._look_for_pictures()
            self._show_finds()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """The keys that nothing in the panel took."""
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif event.key() in _ENTER and self.focusWidget() in (self._match_case, self._whole_words):
            self._search()
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    # ---- the search ------------------------------------------------------------------

    def _search(self) -> None:
        if not self.words.text().split():   # spaces alone find nothing (#537)
            return
        self._all_names = False
        self.finds.search(self.words.text(), match_case=self._match_case.isChecked(),
                          whole_words=self._whole_words.isChecked())
        self._show_finds()

    def _on_words_changed(self) -> None:
        self.finds.clear()
        self._show_finds()

    def _on_option_changed(self) -> None:
        """An option changes what is found, so what is shown is looked for again."""
        if self.finds.searched:
            self._search()

    # ---- what it shows ------------------------------------------------------------------

    def _show_finds(self) -> None:
        """Bring all of the panel up to date."""
        finds = self.finds
        for thing in (self._matches, self._all_button, self._none_button):
            thing.setVisible(bool(finds.matches) or finds.is_running())
        self._reports.setVisible(bool(finds.reports))
        self._mark_button.setVisible(finds.searched)
        self._about.setVisible(not finds.searched and not finds.outdated)
        self._space.setVisible(not (finds.matches or finds.reports or finds.is_running()))
        done = finds.searched and not finds.is_running()
        self._matches.show_places(finds.matches)
        self._reports.show_places(finds.reports)
        self._found.setText(self._about_matches())
        self._not_marked.setText(self._about_reports())
        names = list(dict.fromkeys(word for words in finds.left_out for word in words))
        shown = names if self._all_names else names[:_NAMED]
        others = len(names) - len(shown)
        many = len(finds.left_out)
        self._left_out.setText(f"{many} more {'is' if many == 1 else 'are'} not included: {', '.join(shown)}"
                               + (f" and {_count(others, 'other')}" if others else "") + "." if many else "")
        self._names_button.setVisible(bool(others))
        self._notes.setText("\n\n".join(self._about_pages()))
        for heading in (self._found, self._not_marked):
            heading.setVisible(bool(heading.text()))
        self._search_button.setEnabled(bool(self.words.text().split()))
        for button in (self._all_button, self._none_button):
            button.setEnabled(done and any(not match.marked for match in finds.matches))
        self._allow_marking()

    def _allow_marking(self) -> None:
        self._mark_button.setEnabled(self.finds.searched and not self.finds.is_running() and any(
            match.ticked and not match.marked for match in self.finds.matches))

    def _about_matches(self) -> str:
        finds = self.finds
        many = len(finds.matches)
        if finds.outdated:
            return "The document has changed. Search again to see what it holds now."
        if not finds.searched:
            return "Press Enter or click Search." if self.words.text().split() else ""
        if finds.is_running():
            return f"Searching… {_count(many, 'match')} so far"
        if many:
            marked = sum(match.marked for match in finds.matches)
            return _count(many, "match") + (f", {marked} marked" if marked else "")
        if finds.reports:
            return "No matches"
        options = "With these options, the" if self._match_case.isChecked() or self._whole_words.isChecked() else "The"
        return f"{options} file does not hold “{self.words.text().strip()}”."

    def _about_reports(self) -> str:
        """How many places will still hold the words, and how many only until the marks are applied."""
        marked = sum(report.marked for report in self.finds.reports)
        left = len(self.finds.reports) - marked
        return ", and ".join(filter(None, (
            f"{_count(left, 'place')} that will not be redacted" if left else "",
            f"{_count(marked, 'place')} marked" if marked else "")))

    def _about_pages(self) -> list[str]:
        """What the reader has to look at themselves."""
        said = []
        if self._pictures:
            are = "is a picture" if len(self._pictures) == 1 else "are pictures"
            said.append(f"{_pages(self._pictures).capitalize()} {are}, with no text in the file. KlarPDF cannot find "
                        "words there. To remove something, choose Tools ▸ Redact, and drag over it.")
        if self.finds.not_checked:
            said.append(f"The second check could not read {_pages(self.finds.not_checked)}. "
                        "Only KlarPDF looked for the words there.")
        return said

    def _look_for_pictures(self) -> None:
        """Find the pages that have a picture and no text in the file: a scan that no program has read. No search can
        say anything about them. A page with neither is empty, and needs no word."""
        vdoc = self._view._vdoc
        self._pictures = []
        for number, ref in enumerate(vdoc.ordered):
            where = ref.source_id, ref.source_page_index
            if where not in self._is_picture:
                page = vdoc.sources[ref.source_id][ref.source_page_index]
                self._is_picture[where] = bool(page.get_images()) and not page.get_text().strip()
            if self._is_picture[where]:
                self._pictures.append(number)

    # ---- what the reader does with it ----------------------------------------------------------

    def _go_to(self, item: QListWidgetItem) -> None:
        self.finds.go_to(item.data(_PLACE))

    def _on_tick(self, item: QListWidgetItem) -> None:
        item.data(_PLACE).ticked = item.checkState() == Qt.CheckState.Checked
        self._allow_marking()

    def _tick_all(self, ticked: bool) -> None:
        for match in self.finds.matches:
            if not match.marked:   # a marked match has no tick box
                match.ticked = ticked
        self._show_finds()

    def _name_all(self) -> None:
        self._all_names = True
        self._show_finds()


# ---- its lists ----------------------------------------------------------------------------------------

_PLACE = Qt.ItemDataRole.UserRole
_SHOWN = Qt.ItemDataRole.UserRole + 1   # whether the row shows its place as marked, and as ticked


class _PlaceList(QListWidget):
    """A list of matches or of reports. A click on a row goes to its place, and so does Enter. The arrow keys only move
    along the rows (M204)."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.setAccessibleName(name)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)   # a long row ends in "…"
        self.setMinimumHeight(60)

    def show_places(self, places: Sequence[Place]) -> None:
        """Show these. They are those shown before with more after them, or others altogether."""
        before = self.blockSignals(True)   # only what the reader ticks is a change
        if self.count() > len(places) or self.count() and self.item(0).data(_PLACE) is not places[0]:
            self.clear()
        for row, place in enumerate(places):
            state = (place.marked, place.ticked)
            if row < self.count():
                item = self.item(row)
                if item.data(_SHOWN) == state:
                    continue
            else:
                item = QListWidgetItem(self)
                item.setData(_PLACE, place)
            item.setData(_SHOWN, state)
            self._describe(item, place)
        self.blockSignals(before)

    def _describe(self, item: QListWidgetItem, place: Place) -> None:
        text, says, tip = _said_of(place)
        where = "File" if place.page is None else f"p. {place.page + 1}"
        lines = [f"{where}  {text}", *([f"        {says}"] if says else [])]
        item.setText("\n".join(lines))
        item.setToolTip("\n".join([text, *tip]))
        # Said here, or Qt works out the text of every row to know how high it is: 1 s for 4,164 rows.
        item.setSizeHint(QSize(0, len(lines) * self.fontMetrics().lineSpacing() + 6))
        can_tick = isinstance(place.found, Mark) and not place.marked
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                      | (Qt.ItemFlag.ItemIsUserCheckable if can_tick else Qt.ItemFlag.NoItemFlags))
        ticked = Qt.CheckState.Checked if place.ticked else Qt.CheckState.Unchecked
        item.setData(Qt.ItemDataRole.CheckStateRole, ticked if can_tick else None)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        item = self.currentItem()
        if event.key() in _ENTER and item is not None:
            self.itemClicked.emit(item)
            event.accept()
            return
        super().keyPressEvent(event)


def _said_of(place: Place) -> tuple[str, str, list[str]]:
    """The words of a match or a report with those around them, what its second line says, and what its tip adds."""
    found = place.found
    if not isinstance(found, Mark):
        says = f"{found.kind}. {'Marked' if place.marked else found.advice}"
        return _on_one_line(found.text), says, [says]
    assert found.found is not None
    label = found.found.label
    says = "; ".join(filter(None, (
        "Marked" if place.marked else "",
        label or "",
        f"Inside a longer word: {found.inside}" if found.inside else "",
        f"Also covers {' / '.join(found.also_covers)}" if found.also_covers else "")))
    return _on_one_line(found.found.snippet), says, [*([says] if says else []),
                                                     *([LABEL_SENTENCES[label]] if label else [])]


# ---- small things ----------------------------------------------------------------------------------------


class _Body(QWidget):
    """What is in the panel. It asks for the same width whatever it shows, so the page beside it stays where it is."""

    def sizeHint(self) -> QSize:
        return QSize(340, 480)


class _LongText(QScrollArea):
    """Text that can be long, such as a hundred words. It scrolls then, and leaves room for the lists. With no text, it
    does not show."""

    _HIGHEST = 110

    def __init__(self) -> None:
        super().__init__()
        self._label = _text()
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


def _on_one_line(text: str) -> str:
    return " ".join(text.split())


def _count(many: int, thing: str) -> str:
    """``1 match``, ``12 matches``."""
    return f"{many} {thing}{'' if many == 1 else 'es' if thing.endswith('ch') else 's'}"


def _pages(numbers: Iterable[int]) -> str:
    """``page 3``, ``pages 3, 5\u20137 and 9``, for pages counted from 0."""
    runs: list[list[int]] = []
    for number in sorted(numbers):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    said = [str(run[0] + 1) if len(run) == 1 else f"{run[0] + 1}\u2013{run[-1] + 1}" for run in runs]
    listed = " and ".join(filter(None, (", ".join(said[:-1]), said[-1])))
    return f"page{'s' if len(runs) > 1 or len(runs[0]) > 1 else ''} {listed}"


def _text(*, bold: bool = False) -> QLabel:
    label = QLabel()
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)   # it can hold words from the file
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    font = label.font()
    font.setBold(bold)
    label.setFont(font)
    return label


def _button(name: str, tip: str = "") -> QPushButton:
    button = QPushButton(name)
    button.setAutoDefault(True)   # Enter clicks the button that has the focus
    button.setToolTip(tip)
    return button


def _row(*things: QWidget | None) -> QHBoxLayout:
    """``things`` side by side. ``None`` takes the space that is left."""
    row = QHBoxLayout()
    for thing in things:
        if thing is None:
            row.addStretch(1)
        else:
            row.addWidget(thing)
    return row
