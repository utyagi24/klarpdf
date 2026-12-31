"""What KlarPDF says after a save that applied the marks and closed the window (M216.5).

After any other save, the Find and Redact panel says it, because the document in the window is then the new file
(:mod:`ui.redact_panel`). Here, the panel is gone with its window. This one says how many marks were applied, which
drawn shapes were left whole, and what the same searches still find in the file.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout, QWidget

from klarpdf.model.virtual_document import VirtualDocument
from ui.redact_parts import (
    CHECKED,
    LongText,
    PlaceTree,
    groups_of_what_stays,
    not_checked,
    said_of_marks,
    shapes_left_whole,
    wrapped_text,
)
from viewer import search
from viewer.redact_finds import Found, LeftWhole, Look, Place

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_edits import Searched
    from viewer.redacting import Done


#: How high the window is when something stays in the file.
_WITH_A_LIST = 420


class AfterClosing(QDialog):
    def __init__(self, parent: QWidget, done: Done, path: str, password: str | None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Redactions applied")
        self._new = VirtualDocument.from_path(path, lambda _path, again: None if again else password)
        self._whole = Found(None, done=True, reports=[Place(page, LeftWhole(box)) for page, box in done.left_whole])
        self._to_do = list(done.searches)
        self._looks: dict[Searched, Look] = {}
        self._again = wrapped_text()   # how the search in the new file goes
        self._stays = PlaceTree("Stays in the file")
        self._notes = LongText()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        column = QVBoxLayout(self)
        for line in (said_of_marks(done), CHECKED):
            text = wrapped_text(bold=line is not CHECKED)
            text.setText(line)
            column.addWidget(text)
        column.addWidget(self._again)
        column.addWidget(self._stays, 1)
        column.addWidget(self._notes)
        column.addWidget(buttons)
        column.insertStretch(column.count() - 1)   # it takes the space while there is no list
        self._stays.hide()
        self._steps = QTimer(self)
        self._steps.setInterval(0)
        self._steps.timeout.connect(self._step)
        self._again.setText("Looking for the words again…" if self._to_do else "")
        self._show_all()
        self.setMinimumSize(520, column.totalHeightForWidth(520))   # Qt leaves room for lines of a few words
        self.resize(520, self.minimumHeight() if self._stays.isHidden() else _WITH_A_LIST)
        if search.SEARCH_IN_STEPS:
            self._steps.start()
        else:
            while self._to_do:
                self._step()

    def _step(self) -> None:
        """Read one more page."""
        if not self._to_do:
            self._steps.stop()
            return
        asked = self._to_do[0]
        if asked not in self._looks:
            self._looks[asked] = Look(self._new, asked)
        try:
            self._looks[asked].step()
        except Exception:
            self._to_do = []
            self._again.setText("KlarPDF could not look for all the words again. Open the file, and search for them "
                                "yourself.")
            self._show_all()
            raise
        if self._looks[asked].found.done:
            del self._to_do[0]
            if not self._to_do:
                self._again.setText("")
        self._show_all()

    def _show_all(self) -> None:
        self._again.setVisible(bool(self._again.text()))
        found = {asked: look.found for asked, look in self._looks.items()}
        groups = shapes_left_whole(self._whole)
        for asked, one in found.items():
            groups += groups_of_what_stays(asked, one)
        self._stays.show_groups([replace(group, button="") for group in groups])   # the file is not open to be marked
        if groups and self._stays.isHidden():
            self._stays.show()
            self.resize(self.width(), max(self.height(), _WITH_A_LIST))
        self._notes.setText(not_checked(sorted({page for one in found.values() for page in one.not_checked})))

    def done(self, result: int) -> None:
        self._steps.stop()   # it may still read pages of the file
        self._to_do = []
        self._new.close()
        super().done(result)
