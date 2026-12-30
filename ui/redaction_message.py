"""What KlarPDF says after an export with the marks applied, or a save that closes the window (M216.5), and after
Flatten (M218.3).

After a save, the Find and Redact panel says it, because the document in the window is then the new file
(:mod:`ui.redact_panel`). This is for a file that is not open in the window: how many marks were applied, which drawn
shapes were left whole, and what the same searches still find there. After Flatten, it is one window for all that was
changed (:mod:`ui.flatten_message`), and the marks are a part of that.
"""

from __future__ import annotations

import os
from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout, QWidget

from klarpdf.model.virtual_document import VirtualDocument
from ui.flatten_message import summary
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
    from klarpdf.model.flattened_copy import Flattened
    from klarpdf.model.page_edits import Searched
    from viewer.redacting import Done


class AfterExport(QDialog):
    def __init__(self, parent: QWidget, done: Done, path: str, password: str | None,
                 flattened: Flattened | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Redactions applied" if flattened is None else "File flattened")
        self._new = VirtualDocument.from_path(path, lambda _path, again: None if again else password)
        self._whole = Found(None, done=True, reports=[Place(page, LeftWhole(box)) for page, box in done.left_whole])
        self._to_do = list(done.searches)
        self._looks: dict[Searched, Look] = {}
        if flattened is None:
            says = [said_of_marks(done), CHECKED]
        else:
            says = [f"KlarPDF wrote {os.path.basename(path)}.", *summary(flattened), *([CHECKED] if done.any else [])]
        self._again = wrapped_text()   # how the search in the new file goes
        self._stays = PlaceTree("Stays in the file")
        self._notes = LongText()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        column = QVBoxLayout(self)
        for number, line in enumerate(says):
            text = wrapped_text(bold=not number)
            text.setText(line)
            column.addWidget(text)
        column.addWidget(self._again)
        column.addWidget(self._stays, 1)
        column.addWidget(self._notes)
        column.addWidget(buttons)
        has_list = bool(done.searches or done.left_whole)
        self._stays.setVisible(has_list)
        if not has_list:
            column.insertStretch(column.count() - 1)
        self._steps = QTimer(self)
        self._steps.setInterval(0)
        self._steps.timeout.connect(self._step)
        self._again.setText("Looking for the words again…" if self._to_do else "")
        self._show_all()
        self.setMinimumSize(520, column.totalHeightForWidth(520))   # Qt leaves room for lines of a few words
        self.resize(520, 420 if has_list else self.minimumHeight())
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
            groups += groups_of_what_stays(asked, one, was_saved=True)
        self._stays.show_groups([replace(group, button="") for group in groups])   # the file is not open to be marked
        self._notes.setText(not_checked(sorted({page for one in found.values() for page in one.not_checked})))

    def done(self, result: int) -> None:
        self._steps.stop()   # it may still read pages of the file
        self._to_do = []
        self._new.close()
        super().done(result)
