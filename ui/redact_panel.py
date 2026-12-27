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
from PySide6.QtGui import QCloseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QDockWidget,
    QLineEdit,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from klarpdf.model.page_edits import Searched
from ui.redact_parts import (
    ENTER,
    PLACE,
    LongText,
    PlaceList,
    count,
    not_checked,
    not_included,
    pages_named,
    push_button,
    row_of,
    wrapped_text,
)
from ui.redaction_message import RedactionMessage
from viewer.redact_finds import RedactFinds

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.virtual_document import State
    from viewer.pdf_view import PdfView
    from viewer.redacting import Done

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
        self._is_picture: dict[tuple[str, int, bool], bool] = {}   # by file, page, and shown whole or not

        self.words = QLineEdit()
        self.words.setPlaceholderText("Words to redact")
        self._search_button = push_button("Search", "Find every place that holds the words (Enter)")
        self._match_case = QCheckBox("Match case")
        self._whole_words = QCheckBox("Whole words")
        self._about = wrapped_text()
        self._about.setText(_ABOUT)
        #: What the last save did, and what is still in the file. Another search takes its place.
        self.message = RedactionMessage()
        self._saved: State | None = None   # the document that the message is about
        self._found = wrapped_text(bold=True)
        self._matches = PlaceList("Matches")
        self._all_button = push_button("Select All")
        self._none_button = push_button("Select None")
        self._left_out = LongText()
        self._names_button = push_button("Show All", "Name all the words that the options leave out")
        self._not_marked = wrapped_text(bold=True)
        self._reports = PlaceList("Places that will not be redacted")
        self._notes = LongText()
        self._mark_button = push_button("Mark for Redaction", "Put a mark on each match that is ticked.\n"
                                    "Saving then removes what is under the marks. Until then, you can undo it")

        body = _Body()
        column = QVBoxLayout(body)
        column.addLayout(row_of(self.words, self._search_button))
        column.addLayout(row_of(self._match_case, self._whole_words, None))
        column.addWidget(self._about)
        column.addWidget(self.message, 5)
        column.addWidget(self._found)
        column.addWidget(self._matches, 3)
        column.addLayout(row_of(self._all_button, self._none_button, None))
        column.addWidget(self._left_out)
        column.addLayout(row_of(self._names_button, None))
        column.addWidget(self._not_marked)
        column.addWidget(self._reports, 2)
        column.addWidget(self._notes)
        column.addLayout(row_of(None, self._mark_button))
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
        self.message.placeClicked.connect(self.finds.point_at)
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
        self.message.clear()
        self._show_finds()
        super().closeEvent(event)
        self._view.setFocus()

    def document_changed(self) -> None:
        """Call this after every change to the document, and after Undo."""
        self.finds.document_changed()
        if self.message.about is not None and self._view._vdoc.without_redactions().snapshot() != self._saved:
            self.message.clear()
            self.finds.clear()
            self.finds.outdated = True
        if self.isVisible():
            self._look_for_pictures()
            self._show_finds()

    def show_done(self, done: Done, *, show: bool) -> None:
        """Show what a save did. The document in the window is the new file. ``show``: open the panel now."""
        self.finds.clear()
        vdoc = self._view._vdoc
        self._saved = vdoc.without_redactions().snapshot()
        self.message.show_done(done, vdoc)
        self._look_for_pictures()
        self._show_finds()
        if show:
            self.show()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """The keys that nothing in the panel took."""
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif event.key() in ENTER and self.focusWidget() in (self._match_case, self._whole_words):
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
        self.message.clear()
        self.finds.search(Searched(self.words.text().strip(), self._match_case.isChecked(),
                                   self._whole_words.isChecked()))
        self._show_finds()

    def _on_words_changed(self) -> None:
        self.finds.clear()
        self.message.clear()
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
        after_save = self.message.about is not None
        self._about.setVisible(not finds.searched and not finds.outdated and not after_save)
        self._space.setVisible(not (finds.matches or finds.reports or finds.is_running() or after_save))
        done = finds.searched and not finds.is_running()
        self._matches.show_places(finds.matches)
        self._reports.show_places(finds.reports)
        self._found.setText(self._about_matches())
        self._not_marked.setText(self._about_reports())
        said, others = not_included(finds.left_out, all_names=self._all_names)
        self._left_out.setText(said)
        self._names_button.setVisible(bool(others))
        self._notes.setText("\n\n".join(filter(None, self._about_pages())))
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
            return "Press Enter or click Search." if self.words.text().split() and self.message.about is None else ""
        if finds.is_running():
            return f"Searching… {count(many, 'match')} so far"
        if many:
            marked = sum(match.marked for match in finds.matches)
            return count(many, "match") + (f", {marked} marked" if marked else "")
        if finds.reports:
            return "No matches"
        options = "With these options, the" if self._match_case.isChecked() or self._whole_words.isChecked() else "The"
        return f"{options} file does not hold “{self.words.text().strip()}”."

    def _about_reports(self) -> str:
        """How many places will still hold the words, and how many only until the marks are applied."""
        marked = sum(report.marked for report in self.finds.reports)
        left = len(self.finds.reports) - marked
        return ", and ".join(filter(None, (
            f"{count(left, 'place')} that will not be redacted" if left else "",
            f"{count(marked, 'place')} marked" if marked else "")))

    def _about_pages(self) -> list[str]:
        """What the reader has to look at themselves."""
        said = []
        if self._pictures:
            are = "is a picture" if len(self._pictures) == 1 else "are pictures"
            said.append(f"{pages_named(self._pictures).capitalize()} {are}, with no text in the file. KlarPDF cannot "
                        "find words there. To remove something, choose Tools ▸ Redact, and drag over it.")
        said.append(not_checked(self.finds.not_checked))
        return said

    def _look_for_pictures(self) -> None:
        """Find the pages that have a picture and no text in the file: a scan that no program has read. No search can
        say anything about them. A page with neither is empty, and needs no word."""
        vdoc = self._view._vdoc
        self._pictures = []
        for number, ref in enumerate(vdoc.ordered):
            where = ref.source_id, ref.source_page_index, ref.uncropped
            if where not in self._is_picture:
                page = vdoc.page_of(ref)
                self._is_picture[where] = bool(page.get_images()) and not page.get_text().strip()
            if self._is_picture[where]:
                self._pictures.append(number)

    # ---- what the reader does with it ----------------------------------------------------------

    def _go_to(self, item: QListWidgetItem) -> None:
        self.finds.go_to(item.data(PLACE))

    def _on_tick(self, item: QListWidgetItem) -> None:
        item.data(PLACE).ticked = item.checkState() == Qt.CheckState.Checked
        self._allow_marking()

    def _tick_all(self, ticked: bool) -> None:
        for match in self.finds.matches:
            if not match.marked:   # a marked match has no tick box
                match.ticked = ticked
        self._show_finds()

    def _name_all(self) -> None:
        self._all_names = True
        self._show_finds()


class _Body(QWidget):
    """What is in the panel. It asks for the same width whatever it shows, so the page beside it stays where it is."""

    def sizeHint(self) -> QSize:
        return QSize(340, 480)
