"""The question before the marks for redaction are applied (M216.5).

Applying them cannot be undone, so the reader is asked first, for a save and for an export. The window says how many
marks there are and which file is written. Under that is a list of all that they should know before
(:mod:`klarpdf.model.redaction_warnings`): the words that go with a mark, the fields that turn into plain text, a
signature that breaks. Each kind has a heading that says what it means.

When the save replaces the file that is open in the window, no copy of it is left. So the question then warns, and
offers another name (M216.11).
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from klarpdf.model.redaction_warnings import MEANS
from ui.redact_parts import count, in_bold, on_one_line, ranges, wrapped_text

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Sequence

    from klarpdf.model.redaction_warnings import Warned


class RedactionQuestion(QDialog):
    #: The answer of a reader who wants the marks applied, in a file of another name.
    ELSEWHERE = 2

    def __init__(self, parent: QWidget, marks: int, said: Sequence[Warned], path: str, *, export: bool = False,
                 stamps: bool = False, replaces: bool = False) -> None:
        """``path`` is the file to write. ``export``: the document in the window stays as it is. ``stamps``: it has
        stamps, signatures or watermarks, which a save makes a part of their pages. ``replaces``: it is the file that
        is open in the window."""
        super().__init__(parent)
        self.setWindowTitle("Apply redactions?")
        name, there = os.path.basename(path), os.path.exists(path)
        first = wrapped_text(bold=True)
        applies = count(marks, "mark") if marks else "the marks that were there before"
        first.setText(f"KlarPDF will apply {applies}, and {'replace' if there else 'write'} {name}.")
        more = wrapped_text()
        more.setText(" ".join(filter(None, (
            "Everything under a mark goes for good: text, pictures, drawings, comments, and what a form field holds.",
            "The document in this window keeps its marks." if export else "You cannot undo this afterwards.",
            "The stamps, signatures and watermarks that you added become a part of their pages." if stamps else ""))))
        column = QVBoxLayout(self)
        if replaces:
            column.addLayout(self._warning(first))
        else:
            column.addWidget(first)
        column.addWidget(more)
        if said:
            heading = wrapped_text(bold=True)
            heading.setText("Before you go on:")
            column.addWidget(heading)
            column.addWidget(_listed(said), 1)
        buttons = QDialogButtonBox()
        apply = buttons.addButton("Apply and Save", QDialogButtonBox.ButtonRole.AcceptRole)
        cancel = buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        apply.setAutoDefault(False)
        for_enter = cancel
        if replaces:
            for_enter = buttons.addButton("Apply and Save As\u2026", QDialogButtonBox.ButtonRole.ActionRole)
            for_enter.clicked.connect(lambda: self.done(self.ELSEWHERE))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)
        # Enter does not remove anything: Save As asks for a name first. Qt forgets this for a button in no window yet.
        for_enter.setDefault(True)
        self.setMinimumSize(620, column.totalHeightForWidth(620))   # Qt would leave room for lines of a few words
        self.resize(620, 420 if said else self.minimumHeight())

    def _warning(self, first: QLabel) -> QHBoxLayout:
        """What the save does to the file, with the sign that the system has for a warning."""
        sign, side = QLabel(), self.style().pixelMetric(QStyle.PixelMetric.PM_LargeIconSize)
        sign.setPixmap(self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxWarning).pixmap(side, side))
        warned = wrapped_text()
        warned.setText("This changes the file itself, and KlarPDF keeps no copy of it. To leave it as it is, choose "
                       "Apply and Save As\u2026, and give the new file another name.")
        words = QVBoxLayout()
        words.addWidget(first)
        words.addWidget(warned)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(sign, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(words, 1)
        return row


def _listed(said: Sequence[Warned]) -> QListWidget:
    listed = QListWidget()
    listed.setAccessibleName("What happens")
    listed.setWordWrap(True)
    before = None
    for one in said:
        if one.kind != before:
            heading = QListWidgetItem(f"{one.kind}. {MEANS[one.kind]}", listed)
            heading.setFlags(Qt.ItemFlag.ItemIsEnabled)
            heading.setFont(in_bold(heading.font()))
            before = one.kind
        if one.about:
            where = f"p{'' if len(one.pages) == 1 else 'p'}. {', '.join(ranges(one.pages))}" if one.pages else "File"
            marks = f" ({one.marks} marks)" if one.marks > 1 else ""
            row = QListWidgetItem(f"{where}  {on_one_line(one.about)}{marks}", listed)
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
    return listed
