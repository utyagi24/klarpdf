"""The questions before a file is written that cannot be undone: the marks for redaction are applied (M216.5), or a
signed file is flattened (M218.3).

Applying them cannot be undone, so the reader is asked first, for a save and for an export. The window says how many
marks there are and which file is written. Under that is a list of all that they should know before
(:mod:`klarpdf.model.redaction_warnings`): the words that go with a mark, the fields that turn into plain text, a
signature that breaks. Each kind has a heading that says what it means.

When the save replaces the file that is open in the window, no copy of it is left. So the question then warns, and
offers another name (M216.11). An export always asks for a name first, so it has no such warning.

Selected Pages and Reduced Size can also be written without redacting (M218.4). The marks that the reader made are then
not in the new file, because KlarPDF never writes them without applying them.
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


class _Question(QDialog):
    """What KlarPDF will write, a list of what the reader should know before, and the buttons."""

    def __init__(self, parent: QWidget, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self._column = QVBoxLayout(self)

    def _finish(self, said: Sequence[Warned], go_on: str, elsewhere: str = "", without: str = "") -> None:
        """Add the list and the buttons. ``elsewhere`` is a button for a file of another name, and ``without`` one for a
        file that is not redacted."""
        if said:
            heading = wrapped_text(bold=True)
            heading.setText("Before you go on:")
            self._column.addWidget(heading)
            self._column.addWidget(_listed(said), 1)
        buttons = QDialogButtonBox()
        buttons.addButton(go_on, QDialogButtonBox.ButtonRole.AcceptRole).setAutoDefault(False)
        for_enter = buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        if elsewhere:
            for_enter = buttons.addButton(elsewhere, QDialogButtonBox.ButtonRole.ActionRole)
            for_enter.clicked.connect(lambda: self.done(RedactionQuestion.ELSEWHERE))
        if without:
            button = buttons.addButton(without, QDialogButtonBox.ButtonRole.ActionRole)
            button.clicked.connect(lambda: self.done(RedactionQuestion.WITHOUT))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self._column.addWidget(buttons)
        # Enter does not remove anything: Save As asks for a name first. Qt forgets this for a button in no window yet.
        for_enter.setDefault(True)
        self.setMinimumSize(620, self._column.totalHeightForWidth(620))   # Qt leaves room for lines of a few words
        self.resize(620, 420 if len(said) > 3 else 300 if said else self.minimumHeight())


class FlattenQuestion(_Question):
    """Before a signed file is flattened. A file with marks for redaction gets the question about those."""

    def __init__(self, parent: QWidget, said: Sequence[Warned], path: str) -> None:
        super().__init__(parent, "Flatten the file?")
        first, more = wrapped_text(bold=True), wrapped_text()
        first.setText(f"KlarPDF will {_writes(path)}.")
        more.setText("The file is signed. The new file will not have the signature.")
        self._column.addWidget(first)
        self._column.addWidget(more)
        self._finish(said, "Flatten and Save")


class RedactionQuestion(_Question):
    #: The answer of a reader who wants the marks applied, in a file of another name.
    ELSEWHERE = 2
    #: The answer of a reader who wants the file with nothing redacted in it.
    WITHOUT = 3

    def __init__(self, parent: QWidget, marks: int, said: Sequence[Warned], path: str, *, window: str = "",
                 stamps: bool = False, replaces: bool = False, without: bool = False) -> None:
        """``path`` is the file to write. ``window`` says what becomes of the marks in the window, when the save is not
        the end of them. ``stamps``: the document has stamps, signatures or watermarks, which a save makes a part of
        their pages. ``replaces``: it is the file that is open in the window. ``without``: offer to write it without
        redacting."""
        super().__init__(parent, "Apply redactions?")
        first = wrapped_text(bold=True)
        applies = count(marks, "mark") if marks else "the marks that were there before"
        first.setText(f"KlarPDF will apply {applies}, and {_writes(path)}.")
        more = wrapped_text()
        more.setText(" ".join(filter(None, (
            "Everything under a mark goes for good: text, pictures, drawings, comments, and what a form field holds.",
            window or "You cannot undo this afterwards.",
            "The stamps, signatures and watermarks that you added become a part of their pages." if stamps else ""))))
        if replaces:
            self._column.addLayout(self._warning(first))
        else:
            self._column.addWidget(first)
        self._column.addWidget(more)
        if without:
            self._column.addWidget(self._not_redacted(marks, said))
        self._finish(said, "Apply and Save", "Apply and Save As\u2026" if replaces else "",
                     "Save Without Redacting" if without else "")

    def _not_redacted(self, marks: int, said: Sequence[Warned]) -> QLabel:
        """What is in a file that is written without redacting."""
        own = f"Your {count(marks, 'mark')} {'is' if marks == 1 else 'are'} not in it." if marks else ""
        before = "The marks that were there before stay in it." if any(
            one.kind == "Marks that were there before" for one in said) else ""
        text = wrapped_text()
        text.setText(" ".join(filter(None, (
            "With Save Without Redacting, nothing is redacted, and all the words can still be read in the new file.",
            own, before))))
        return text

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


def _writes(path: str) -> str:
    return f"{'replace' if os.path.exists(path) else 'write'} {os.path.basename(path)}"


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
