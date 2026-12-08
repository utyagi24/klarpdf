"""Password Protection dialog (PLAN.md §GUI feature roadmap, M54; M202.2).

Two parts, each changed on its own (M202.2, #545). **Password to open**: a document that opens
freely can get one; a document that has one can keep it, change it or remove it, and changing or
removing it asks for the current one. **Limits**: three boxes, which need no password, so a
document that opens freely can get limits or lose them and still open freely. The boxes show the
limits written in the file, whichever password opened it (#544).

The dialog only validates and *stages*: :meth:`PasswordDialog.staged` is a
:class:`~edit_commands.LockChange`, or ``None`` when nothing changed, and the caller turns it into
one undoable command. The save writes it. Passwords stay in widget memory only. Lazy-imported by
``main_window``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QRadioButton,
    QWidget,
)

from edit_commands import LockChange
from klarpdf.model.pdf_lock import limits_value
from klarpdf.model.pymupdf_constants import (
    PDF_PERM_ACCESSIBILITY,
    PDF_PERM_ANNOTATE,
    PDF_PERM_ASSEMBLE,
    PDF_PERM_COPY,
    PDF_PERM_FORM,
    PDF_PERM_MODIFY,
    PDF_PERM_PRINT,
    PDF_PERM_PRINT_HQ,
)

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.virtual_document import VirtualDocument

# The limits a box stands for. Screen readers (accessibility) get no box: restricting them hurts
# real people and stops no determined copier. A limit no box covers stays as the file has it.
FLAG_GROUPS = (
    ("Allow printing", int(PDF_PERM_PRINT | PDF_PERM_PRINT_HQ)),
    ("Allow copying text and images", int(PDF_PERM_COPY)),
    (
        "Allow editing and form filling",
        int(PDF_PERM_MODIFY | PDF_PERM_ANNOTATE | PDF_PERM_FORM | PDF_PERM_ASSEMBLE),
    ),
)
_COVERED = FLAG_GROUPS[0][1] | FLAG_GROUPS[1][1] | FLAG_GROUPS[2][1]

_LOSS_WARNING = (
    "If you lose the password, the document cannot be opened again. KlarPDF does not keep a copy "
    "of it."
)
_LIMITS_NOTE = (
    "Most PDF apps respect these limits, but nothing enforces them, and KlarPDF ignores them. A "
    "document can have limits without a password to open."
)
_PART_NOTE = (
    "A half-ticked box means the document allows only part of it. Tick it to allow all of it, or "
    "untick it to allow none of it."
)
_SCREEN_READER_NOTE = (
    "This document also asks apps not to let screen readers read it. No box here changes that, so "
    "the saved file keeps that limit."
)


def _heading(text: str, space_above: int = 0) -> QLabel:
    label = QLabel(text)
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    label.setContentsMargins(0, space_above, 0, 0)
    return label


class PasswordDialog(QDialog):
    """Add, change or remove the password to open, and set the limits, each on its own."""

    def __init__(self, vdoc: VirtualDocument, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Password Protection")
        self._vdoc = vdoc
        self._staged: LockChange | None = None
        form = QFormLayout(self)

        protected = vdoc.password is not None
        form.addRow(_heading("Password to open"))
        form.addRow(QLabel(
            "This document needs a password to open." if protected
            else "This document opens without a password."
        ))
        self._keep = QRadioButton("Keep the password" if protected else "No password")
        self._set = QRadioButton("Change the password" if protected else "Add a password")
        self._remove = QRadioButton("Remove the password") if protected else None
        self._keep.setChecked(True)
        for button in (self._keep, self._set, self._remove):
            if button is not None:
                form.addRow(button)
                button.toggled.connect(self._on_choice)

        self._current = QLineEdit() if protected else None
        if self._current is not None:
            self._current.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow("Current password:", self._current)
        self._new = QLineEdit()
        self._new.setEchoMode(QLineEdit.EchoMode.Password)
        self._confirm = QLineEdit()
        self._confirm.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("New password:", self._new)
        form.addRow("Confirm:", self._confirm)
        warning = QLabel(_LOSS_WARNING)
        warning.setWordWrap(True)
        form.addRow(warning)

        # The limits the document has, and how each box started, so an untouched box passes the
        # document's own limits through rather than overwriting them: see _limits().
        form.addRow(_heading("Limits", space_above=10))
        self._original = vdoc.permissions
        self._flags: list[QCheckBox] = []
        for label, bits in FLAG_GROUPS:
            box = QCheckBox(label)
            allowed = self._original & bits
            if allowed == bits:
                box.setCheckState(Qt.CheckState.Checked)
            elif allowed:
                # Part of the box is allowed (TC-053, P1). It shows half-ticked. A click ticks it, and
                # from then on it is on or off like the others.
                box.setCheckState(Qt.CheckState.PartiallyChecked)
                box.clicked.connect(lambda _checked, box=box: box.setTristate(False))
            else:
                box.setCheckState(Qt.CheckState.Unchecked)
            self._flags.append(box)
            form.addRow(box)
        self._initial = [box.checkState() for box in self._flags]
        notes = [_LIMITS_NOTE]
        if Qt.CheckState.PartiallyChecked in self._initial:
            notes.append(_PART_NOTE)
        if self._original != -1 and not self._original & PDF_PERM_ACCESSIBILITY:
            notes.append(_SCREEN_READER_NOTE)
        for text in notes:
            note = QLabel(text)
            note.setWordWrap(True)
            form.addRow(note)

        self._error = QLabel("")
        self._error.setWordWrap(True)
        self._error.setStyleSheet("color: #c33;")
        form.addRow(self._error)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self._on_choice()

    def _removing(self) -> bool:
        return self._remove is not None and self._remove.isChecked()

    def _on_choice(self) -> None:
        """Enable the boxes the chosen action uses: the current password to change or remove it,
        and the new one twice to add or change it."""
        if self._current is not None:
            self._current.setEnabled(not self._keep.isChecked())
        for field in (self._new, self._confirm):
            field.setEnabled(self._set.isChecked())

    def _limits(self) -> int:
        """The limits to write: the reader's choices, with **untouched boxes left as the document
        had them**.

        A box stands for several PDF limits. A document allowing annotation and form filling while
        denying modification and assembly — one real form did exactly that — arrived with the box
        ticked and left with two limits silently lifted, from a dialog nobody had touched (M93,
        owner-reported). So an untouched box passes the document's own limits through.

        That box showed ticked, though, so ticking every box left those limits in place: a
        document allowing printing but not at high quality kept its lock however the boxes were
        set (TC-053, P1). Such a box now shows half-ticked, and a ticked box always means all of it.
        The window accepted unchanged still changes nothing. Limits no box covers stay as the
        document has them, and the window says so.
        """
        bits = self._original & ~_COVERED
        for box, initial, (_label, group) in zip(self._flags, self._initial, FLAG_GROUPS, strict=True):
            state = box.checkState()
            if state == initial:
                bits |= self._original & group      # untouched → whatever the document said
            elif state == Qt.CheckState.Checked:
                bits |= group                       # ticked → the whole group
        return limits_value(bits)

    def _validate_and_accept(self) -> None:
        """OK: validate in place (the dialog stays open on an error) and stage the change."""
        limits = self._limits()
        if self._keep.isChecked():
            same = limits == limits_value(self._original)
            self._staged = None if same else LockChange(limits)
            self.accept()
            return
        if self._current is not None and not self._vdoc.is_password(self._current.text()):
            self._error.setText("The current password is not correct.")
            return
        if self._removing():
            self._staged = LockChange(limits, remove_password=True)
            self.accept()
            return
        if not self._new.text():
            self._error.setText("Enter a password.")
            return
        if self._new.text() != self._confirm.text():
            self._error.setText("The passwords do not match. Type the same password twice.")
            return
        self._staged = LockChange(limits, password=self._new.text())
        self.accept()

    def staged(self) -> LockChange | None:
        """After an accepted exec: the change, or ``None`` when nothing changed."""
        return self._staged
