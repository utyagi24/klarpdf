"""The window after an export that changed what a file holds: Flatten (M218.3) and Sanitize (M219.3)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout, QWidget

from ui.redact_parts import wrapped_text

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable


class AfterExport(QDialog):
    """Says which file was written, and then ``said``, a paragraph for each."""

    def __init__(self, parent: QWidget, title: str, path: str, said: Iterable[str]) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        column = QVBoxLayout(self)
        for number, words in enumerate((f"KlarPDF wrote {os.path.basename(path)}.", *said)):
            text = wrapped_text(bold=not number)
            text.setText(words)
            column.addWidget(text)
        column.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)
        self.setMinimumSize(520, column.totalHeightForWidth(520))   # Qt leaves room for lines of a few words
        self.resize(self.minimumSize())
