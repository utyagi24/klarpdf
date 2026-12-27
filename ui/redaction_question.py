"""The question before the marks for redaction are applied (M216.5).

Applying them cannot be undone, so the reader is asked first, for a save and for an export. The window says how many
marks there are and which file is written. Under that is a list of all that they should know before
(:mod:`klarpdf.model.redaction_warnings`): the words that go with a mark, the fields that turn into plain text, a
signature that breaks. Each kind has a heading that says what it means.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from klarpdf.model.redaction_warnings import MEANS
from ui.redact_parts import count, in_bold, on_one_line, ranges, wrapped_text

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Sequence

    from klarpdf.model.redaction_warnings import Warned


class RedactionQuestion(QDialog):
    def __init__(self, parent: QWidget, marks: int, said: Sequence[Warned], path: str, *, export: bool = False,
                 stamps: bool = False) -> None:
        """``path`` is the file to write. ``export``: the document in the window stays as it is. ``stamps``: it has
        stamps, signatures or watermarks, which a save makes a part of their pages."""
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
        cancel.setDefault(True)   # Enter does not remove anything
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)
        self.resize(620, 420 if said else self.sizeHint().height())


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
