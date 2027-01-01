"""Open a file that may need a password, and ask for it only then (M240.4).

The core opens a file in one go, and wants the password at once (:data:`PasswordProvider`). A question cannot wait in
place (:mod:`ui.asking`). So the file is tried first. When it turns out to need a password, KlarPDF asks, and tries
again with the answer.
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import TypeVar

from PySide6.QtWidgets import QDialog, QInputDialog, QLineEdit, QWidget

from klarpdf.model.virtual_document import PasswordProvider, PasswordRequired
from ui.asking import ask

_Opened = TypeVar("_Opened")


def _once(password: str | None) -> PasswordProvider:
    """Gives ``password`` to the core one time. When it is wrong, the core asks again, and then gets none."""
    left = [] if password is None else [password]
    return lambda _path, _again: left.pop() if left else None


async def unlocked(parent: QWidget | None, path: str, opening: Callable[[PasswordProvider], _Opened],
                   show: Callable[[QDialog], Awaitable[int]] = ask) -> _Opened:
    """What ``opening`` gives, which opens the file at ``path``. As long as that needs a password, ask for one and do it
    again. ``parent`` is the window that is locked meanwhile, or ``None`` for no window. ``show`` shows the question.
    Raises :class:`PasswordRequired` when the reader chose Cancel."""
    password: str | None = None
    while True:
        with suppress(PasswordRequired):   # not "except": what was begun has to be gone before the question is there
            return opening(_once(password))
        name = os.path.basename(path)
        dialog = QInputDialog(parent)
        dialog.setWindowTitle("Password required")
        dialog.setLabelText(f"“{name}” is password-protected.\n\nEnter password:" if password is None
                            else f"Incorrect password. Try again for “{name}”:")
        dialog.setTextEchoMode(QLineEdit.EchoMode.Password)
        if not await show(dialog):
            raise PasswordRequired(path)
        password = dialog.textValue()
