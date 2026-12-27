"""What Find and Redact says after the marks were applied (M216.5).

It says how many marks were applied, and which lines and boxes were left whole. Then it looks for the same words again
in the new file, and says what is still there: the matches with no mark on them, the places where no mark can go, and
what the options leave out. ``functional_tests/cases/REDACT.md`` says more ("The message after saving").

The panel shows it after a save. After an export the panel is about the file that is open, and not about the new one.
So :class:`AfterExport` shows it in a window of its own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QListWidgetItem, QVBoxLayout, QWidget

from klarpdf.model.virtual_document import VirtualDocument
from ui.redact_parts import PLACE, LongText, PlaceList, count, not_checked, not_included, wrapped_text
from viewer import search
from viewer.redact_finds import LeftWhole, Place, look_again

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from viewer.redact_finds import StillThere
    from viewer.redacting import Done


class RedactionMessage(QWidget):
    #: A row was clicked, and its place is on a page.
    placeClicked = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        #: What it is about, while it shows something.
        self.about: Done | None = None
        self._work: Iterator[StillThere | None] | None = None   # the search in the new file, until it is done
        self._unread: set[int] = set()   # the pages that the second check could not read, counted from 0
        self._done = wrapped_text(bold=True)
        self._checked = wrapped_text()
        self._again = wrapped_text()   # how the search in the new file goes
        self._left = PlaceList("Still in the file")
        self._notes = LongText()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        for thing in (self._done, self._checked, self._again):
            column.addWidget(thing)
        column.addWidget(self._left, 1)
        column.addWidget(self._notes)
        self._left.itemClicked.connect(self._on_click)
        self._steps = QTimer(self)
        self._steps.setInterval(0)
        self._steps.timeout.connect(self._step)
        self.clear()

    def clear(self) -> None:
        self._steps.stop()
        self.about = self._work = None
        self.hide()

    def show_done(self, done: Done, new: VirtualDocument) -> None:
        """Say what was ``done``, and look for the words in ``new``, the new file."""
        self.clear()
        self.about = done
        before = f", and {done.in_file} that {_were(done.in_file)} there before" if done.in_file else ""
        self._done.setText(f"{count(done.marks, 'mark')} {_were(done.marks)} applied{before}.")
        self._checked.setText("KlarPDF checked the new file. Nothing that was under the marks is left on its pages.")
        self._left.clear()
        if done.left_whole:
            many = len(done.left_whole)
            self._left.add_heading(f"{count(many, 'drawn shape')} {_were(many)} left whole, because "
                                   f"{'it crosses' if many == 1 else 'they cross'} the edge of a mark")
            for page, box in done.left_whole:
                self._left.add_place(Place(page, LeftWhole(box)))
        self._unread = set()
        self._work = look_again(new, done.searches, self._unread)
        self._again.setText("Looking for the words again…")
        self.show()
        self._show_progress()
        if search.SEARCH_IN_STEPS:
            self._steps.start()
        else:
            while self._work is not None:
                self._step()

    def _step(self) -> None:
        """Read one more page."""
        if self._work is None:
            self._steps.stop()
            return
        try:
            found = next(self._work)
        except StopIteration:
            self._work = None
            self._steps.stop()
            self._again.setText("")
        except Exception:
            self._work = None
            self._steps.stop()
            self._again.setText("KlarPDF could not look for all the words again. Search for them yourself, to see what "
                                "is still in the file.")
            raise
        else:
            if found is not None:
                self._add(found)
        self._show_progress()

    def _show_progress(self) -> None:
        self._again.setVisible(bool(self._again.text()))
        self._left.setVisible(bool(self._left.count()))
        self._notes.setText(not_checked(sorted(self._unread)))

    def _add(self, found: StillThere) -> None:
        """What one of the searches still finds."""
        asked = found.search
        options = "".join(name for ticked, name in ((asked.match_case, ", match case"),
                                                    (asked.whole_words, ", whole words")) if ticked)
        still = ", and ".join(filter(None, (
            f"{count(len(found.matches), 'match')} with no mark" if found.matches else "",
            f"{count(len(found.reports), 'place')} that {_were(len(found.reports))} not redacted" if found.reports
            else ""))) or "nothing is left in the file"
        left_out, _others = not_included(found.left_out)
        self._left.add_heading(f"“{asked.words}”{options}: {still}. {left_out}".rstrip())
        for place in (*found.matches, *found.reports):
            self._left.add_place(place)

    def _on_click(self, item: QListWidgetItem) -> None:
        place = item.data(PLACE)
        if place is not None and place.page is not None:
            self.placeClicked.emit(place)


class AfterExport(QDialog):
    """The message about a file that is not open in the window: an export, or a save that closes the window."""

    def __init__(self, parent: QWidget, done: Done, path: str, password: str | None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Redactions applied")
        self._new = VirtualDocument.from_path(path, lambda _path, again: None if again else password)
        self._message = RedactionMessage()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        column = QVBoxLayout(self)
        column.addWidget(self._message, 1)
        column.addWidget(buttons)
        self.resize(520, 420)
        self._message.show_done(done, self._new)

    def done(self, result: int) -> None:
        self._message.clear()   # it may still read pages of the file
        self._new.close()
        super().done(result)


def _were(many: int) -> str:
    return "was" if many == 1 else "were"
