"""The Find and Redact panel, on the right side of the window (M216.4, M216.9).

It has three sections, and each place in the document is in one of them only. **Search** looks for words, and lists the
matches that the reader has not decided on yet. **Marks** lists the marks for redaction in the document, and takes them
away. **Stays in the file** lists what no mark will remove, with what to do about it. Nothing is removed here: saving
applies the marks. What is found is the work of :class:`~viewer.redact_finds.RedactFinds`, and the marks are those of
:class:`~viewer.redact_marks.MarksInDocument`. ``functional_tests/cases/REDACT.md`` says all that the panel shows.

**It is a part of the window** (the owner, 2026-12-26). It never covers the page, and it cannot be taken out. So the
reader can scroll, draw a region or undo a step while it is open.

**It searches when asked, not with every letter** (M205.1, #558): Enter in the box or on an option, or the button.
Typing other words empties the list of matches. So it always has what the words in the box find.

**Nothing can be marked before every page is read** (M205.3): a redaction must cover all the matches that the reader
asked for. The same goes for ticking all or none, or matches found after it would have the wrong tick (TC-056 P1).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent, QHideEvent, QKeyEvent, QShowEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QDockWidget,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from klarpdf.model.page_edits import Searched
from klarpdf.model.reports import RUN_SANITIZE, Report
from ui.redact_parts import (
    CHECKED,
    ENTER,
    Group,
    LongText,
    PlaceTree,
    Section,
    Sections,
    count,
    groups_of_marks,
    groups_of_what_stays,
    not_checked,
    not_included,
    pages_named,
    push_button,
    row_of,
    said_of_marks,
    shapes_left_whole,
    wrapped_text,
)
from viewer.redact_finds import RedactFinds, edits_for
from viewer.redact_marks import MarksInDocument

if TYPE_CHECKING:  # named in annotations only
    from viewer.pdf_view import PdfView
    from viewer.redact_finds import Found
    from viewer.redacting import Done

#: What the panel says before there is a search.
_ABOUT = ("KlarPDF looks for the words in all of the file, also where they do not show. You choose which matches to "
          "mark. Saving then removes everything under the marks for good. Until then, you can undo it.\n\n"
          "A mark is as wide as the words it covers. So it gives a hint of how long they were.")


class RedactPanel(QDockWidget):
    #: The reader wants these marks: a dict of edits by page.
    marksWanted = Signal(object)
    #: The reader wants these marks gone: a list of places in :attr:`marks`.
    marksRefused = Signal(list)
    #: Apply and Save As… was clicked.
    saveWanted = Signal()
    #: Sanitize… was clicked.
    sanitizeWanted = Signal()

    def __init__(self, view: PdfView, parent: QWidget) -> None:
        super().__init__("Find and Redact", parent)
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        self._view = view
        self.finds = RedactFinds(view)
        self.finds.on_change = self._show_all
        self.marks = MarksInDocument(view)
        self.marks.on_change = self._show_all
        self._done: Done | None = None   # what the last save did, if it applied marks
        self._all_names = False   # the words left out are named in full
        self._pictures: list[int] = []   # the pages that are only a picture, counted from 0
        self._is_picture: dict[tuple[str, int, bool], bool] = {}   # by file, page, and shown whole or not

        self._not_read = wrapped_text(bold=True)
        self._not_read.setText("KlarPDF could not read all of the document, so it does not list what it found.")
        self._again_button = push_button("Look Again", "Make each search again")
        self._not_read_row = QWidget()
        not_read = row_of(self._not_read, self._again_button)
        not_read.setContentsMargins(6, 4, 6, 4)
        not_read.setStretch(0, 1)   # the text has all the room beside the button
        self._not_read_row.setLayout(not_read)

        self.words = QLineEdit()
        self.words.setPlaceholderText("Words to redact")
        self._search_button = push_button("Search", "Find every place that holds the words (Enter)")
        self._match_case = QCheckBox("Match case")
        self._whole_words = QCheckBox("Whole words")
        self._about = wrapped_text()
        self._about.setText(_ABOUT)
        self._found = wrapped_text(bold=True)
        self._left_out = LongText()
        self._names_button = push_button("Show All", "Name all the words that the options leave out")
        self._matches = PlaceTree("Matches", with_ticks=True)
        self._all_button = push_button("Select All")
        self._none_button = push_button("Select None")
        self._mark_button = push_button("Mark for Redaction", "Put a mark on each match that is ticked.\n"
                                        "Saving then removes what is under the marks. Until then, you can undo it")
        self._notes = LongText()
        self._applied = wrapped_text(bold=True)
        self._checked = wrapped_text()
        self._checked.setText(CHECKED)
        self._marks = PlaceTree("Marks")
        self._save_button = push_button("Apply and Save As…", "Save the document under a new name, without what is "
                                        "under the marks")
        self._looking = wrapped_text()
        self._stays = PlaceTree("Stays in the file")
        self._sanitize_button = push_button("Sanitize…", "Write a copy without what the file holds and does not show")

        self._search_part = Section("Search", self._matches)
        self._marks_part = Section("Marks", self._marks)
        self._stays_part = Section("Stays in the file", self._stays)
        column = self._search_part.column
        column.addLayout(row_of(self.words, self._search_button))
        column.addLayout(row_of(self._match_case, self._whole_words, None))
        for thing in (self._about, self._found, self._left_out):
            column.addWidget(thing)
        column.addLayout(row_of(self._names_button, None))
        column.addWidget(self._matches, 1)
        column.addLayout(row_of(self._all_button, self._none_button, None, self._mark_button))
        column.addWidget(self._notes)
        self._marks_part.column.addWidget(self._applied)
        self._marks_part.column.addWidget(self._checked)
        self._marks_part.column.addWidget(self._marks, 1)
        self._marks_part.column.addLayout(row_of(None, self._save_button))
        self._stays_part.column.addWidget(self._looking)
        self._stays_part.column.addWidget(self._stays, 1)
        self._stays_part.column.addLayout(row_of(None, self._sanitize_button))
        self._parts = Sections([self._search_part, self._marks_part, self._stays_part])
        body = _Body()
        outer = QVBoxLayout(body)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._not_read_row)
        outer.addWidget(self._parts, 1)
        outer.addStretch()   # below the sections, when they do not need all the height
        self.setWidget(body)
        for button in self.findChildren(QAbstractButton, "qt_dockwidget_closebutton"):
            button.setAccessibleName("Close")

        self.words.textChanged.connect(self._on_words_changed)
        self.words.returnPressed.connect(self._search)
        self._search_button.clicked.connect(self._search)
        self._again_button.clicked.connect(self._look_again)
        for option in (self._match_case, self._whole_words):
            option.toggled.connect(self._on_option_changed)
        self._matches.ticked.connect(self._allow_marking)
        for places in (self._matches, self._marks, self._stays):
            places.placeClicked.connect(self.finds.go_to)
        self._all_button.clicked.connect(lambda: self._tick_all(True))
        self._none_button.clicked.connect(lambda: self._tick_all(False))
        self._names_button.clicked.connect(self._name_all)
        self._mark_button.clicked.connect(lambda: self.marksWanted.emit(edits_for(self.finds.to_mark())))
        self._stays.buttonClicked.connect(lambda places: self.marksWanted.emit(edits_for(places)))
        self._marks.buttonClicked.connect(self.marksRefused)
        self._save_button.clicked.connect(self.saveWanted)
        self._sanitize_button.clicked.connect(self.sanitizeWanted)
        self._show_all()
        self.hide()

    # ---- opening and closing ------------------------------------------------------------------

    def open(self) -> None:
        """Show the panel, ready to type other words. Its lists are as they were when it was closed."""
        self.show()
        self.words.setFocus()
        self.words.selectAll()

    def show_marks(self) -> None:
        """Go to the list of the marks, also when the reader has folded it."""
        self._marks_part.open()
        self._marks.setFocus()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not event.spontaneous():   # not when the window comes back to the screen
            self.finds.show(True)
            self._search_again()
            self._catch_up()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        if not event.spontaneous():
            self.finds.show(False)

    def closeEvent(self, event: QCloseEvent) -> None:
        super().closeEvent(event)
        self._view.setFocus()

    def clear(self) -> None:
        """The window closes."""
        self.finds.clear()
        self.marks.forget()

    def _catch_up(self) -> None:
        """Bring all of the panel up to date with the document."""
        self._look_for_pictures()
        self.marks.refresh()
        self._show_all()

    def document_changed(self) -> None:
        """Call this after every change to the document, and after Undo, once the view shows it. A closed panel looks
        for nothing until it opens."""
        self.finds.document_changed()
        if self.isVisible():
            self._search_again()
            self._catch_up()

    def file_reloaded(self) -> None:
        """The file was read again. Nothing that is known about its pages is still so. Call :meth:`document_changed`
        when the view shows it."""
        self.finds.file_reloaded()
        self.marks.forget()
        self._is_picture = {}

    def show_done(self, done: Done, *, show: bool) -> None:
        """Say what a save did. The document in the window is the new file. ``show``: open the panel now."""
        self._done = done
        self.finds.show_saved(done.searches, done.left_whole)
        if show:
            self.show()
        if self.isVisible():
            self._catch_up()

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
        for places in (self._matches, self._stays):
            places.go_on()
            places.scrollToTop()
        self.finds.search(Searched(self.words.text().strip(), self._match_case.isChecked(),
                                   self._whole_words.isChecked()))
        self._show_all()

    def _look_again(self) -> None:
        self.words.setFocus()   # the button goes
        self.finds.look_again()
        self._show_all()

    def _search_again(self) -> None:
        """Make each search again that is out of date. The lists come back to where they were scrolled to."""
        if self.finds.is_behind():
            for places in (self._matches, self._stays):
                places.stay_there()
            self.finds.look_again()

    def _on_words_changed(self) -> None:
        self.finds.leave()
        self._search_again()   # for the words of the other searches
        self._show_all()

    def _on_option_changed(self) -> None:
        """An option changes what is found, so what is shown is looked for again."""
        if self.finds.last is not None:
            self._search()

    # ---- what it shows ------------------------------------------------------------------

    def _show_all(self) -> None:
        """Bring the three sections up to date."""
        self._not_read_row.setVisible(self.finds.has_failed())
        self._show_search()
        self._show_marks()
        self._show_what_stays()
        self._parts.share()

    def _show_search(self) -> None:
        finds = self.finds
        found = finds.up_to_date(finds.last)
        self._about.setVisible(not finds.shown() and finds.after_save is None)
        matches = [match for match in found.matches if not match.marked] if found is not None else []
        self._matches.show_groups([Group("matches", "", matches)])
        self._found.setText(self._about_matches(found))
        self._found.setVisible(bool(self._found.text()))
        said, others = not_included([place.left_out for place in found.left_out if not place.marked]
                                    if found is not None else [], all_names=self._all_names)
        self._left_out.setText(said)
        self._names_button.setVisible(bool(others))
        self._notes.setText("\n\n".join(filter(None, self._about_pages())))
        self._search_button.setEnabled(bool(self.words.text().split()))
        self._show_list(self._matches, bool(matches))
        for thing in (self._all_button, self._none_button):
            thing.setVisible(bool(matches))
        for button in (self._all_button, self._none_button):
            button.setEnabled(found is not None and found.done)
        self._mark_button.setVisible(found is not None)
        self._allow_marking()

    def _allow_marking(self) -> None:
        found = self.finds.up_to_date(self.finds.last)
        self._mark_button.setEnabled(found is not None and found.done and bool(self.finds.to_mark()))

    def _about_matches(self, found: Found | None) -> str:
        if self.finds.last is None:
            return "Press Enter or click Search." if self.words.text().split() else ""
        if found is None:
            return ""   # Look Again is there
        many = len(found.matches)
        if not found.done:
            return f"Searching… {count(many, 'match')} so far"
        if many:
            marked = sum(match.marked for match in found.matches)
            under = ("" if not marked else f", {marked} of them under a mark" if marked < many else
                     ", under a mark already" if many == 1 else ", all of them under a mark")
            return count(many, "match") + under
        if found.reports:
            return "No matches"
        options = "With these options, the" if self._match_case.isChecked() or self._whole_words.isChecked() else "The"
        return f"{options} file does not hold “{self.words.text().strip()}”."

    def _about_pages(self) -> list[str]:
        """What the reader has to look at themselves."""
        said = []
        if self._pictures:
            are = "is a picture" if len(self._pictures) == 1 else "are pictures"
            said.append(f"{pages_named(self._pictures).capitalize()} {are}, with no text in the file. KlarPDF cannot "
                        "find words there. To remove something, choose Tools ▸ Redact, and drag over it.")
        there = filter(None, map(self.finds.up_to_date, self.finds.shown()))
        said.append(not_checked(sorted({page for found in there for page in found.not_checked})))
        return said

    def _show_marks(self) -> None:
        places, after_save = self.marks.places, self.finds.after_save
        self._marks_part.heading.setText(f"Marks ({len(places)})")
        self._marks.show_groups(groups_of_marks(self.marks.groups()))
        for thing in (self._marks, self._save_button):
            thing.setVisible(bool(places))
        just_saved = self._done is not None and after_save is not None and not after_save.outdated and not places
        if just_saved and self._done is not None:
            self._applied.setText(said_of_marks(self._done))
        for text in (self._applied, self._checked):
            text.setVisible(just_saved)

    def _show_what_stays(self) -> None:
        finds = self.finds
        after_save = finds.after_save
        groups = shapes_left_whole(after_save) if after_save is not None and not after_save.outdated else []
        for asked in finds.shown():
            found = finds.up_to_date(asked)
            if found is not None:
                groups += groups_of_what_stays(asked, found, is_last=asked == finds.last)
        last = finds.of(finds.last)
        self._looking.setVisible(finds.is_running() and (last is None or last.done))
        self._looking.setText("Looking for the words again…")
        # With no number until the words are looked for again: "(0)" would say that nothing stays.
        many = "" if finds.has_failed() else f" ({sum(len(group.places) for group in groups)})"
        self._stays_part.heading.setText(f"Stays in the file{many}")
        self._stays.show_groups(groups)
        self._show_list(self._stays, bool(groups))
        self._sanitize_button.setVisible(any(
            isinstance(place.found, Report) and place.found.advice == RUN_SANITIZE
            for group in groups for place in group.places))

    def _show_list(self, places: PlaceTree, has_rows: bool) -> None:
        """A list with no rows does not show. One that has the focus waits for its new rows, or the focus would jump to
        another part of the window, such as the toolbar."""
        places.setVisible(has_rows or places.hasFocus() and self.finds.is_running())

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

    def _tick_all(self, ticked: bool) -> None:
        found = self.finds.of(self.finds.last)
        for match in found.matches if found is not None else []:
            if not match.marked:   # a match under a mark is not in the list
                match.ticked = ticked
        self._show_search()

    def _name_all(self) -> None:
        self._all_names = True
        self._show_all()


class _Body(QWidget):
    """What is in the panel. It asks for the same width whatever it shows, so the page beside it stays where it is."""

    def sizeHint(self) -> QSize:
        return QSize(340, 480)
