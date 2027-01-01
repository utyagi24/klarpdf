"""Asking the reader something without waiting for the answer in place (``ui/asking.py``, M240).

The SAVE cases of the functional tests check that a dialog locks only its own window, and that an answer counts at once.
Here is what nobody sees there.
"""

from __future__ import annotations

import pytest
import shiboken6
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QDialog, QWidget

from app import PdfApp
from ui.asking import ask, start


@pytest.mark.parametrize("fails", [False, True])
def test_its_windows_are_gone_afterwards(answers, fails):
    """Or a document would keep each dialog that it ever opened."""
    PdfApp.instance() or PdfApp([])
    parent, dialogs = QWidget(), []
    answers["one"] = answers["two"] = QDialog.DialogCode.Accepted

    async def work() -> int:
        for title in ("one", "two"):
            dialogs.append(QDialog(parent, windowTitle=title))
            await ask(dialogs[-1])
        return 1 // (not fails)

    if fails:
        with pytest.raises(ZeroDivisionError):
            start(work())
    else:
        assert start(work()) == 1
    assert all(shiboken6.isValid(dialog) for dialog in dialogs)   # the code after the question can still read them
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not any(shiboken6.isValid(dialog) for dialog in dialogs)
