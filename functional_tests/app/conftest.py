"""The app's side of the functional tests (M212): a person using the app's window.

The app runs in this process, so a test can press its keys and read its window. Its windows are not
on screen: Qt draws them where nobody sees them (``offscreen``), so the run needs no display and
works in WSL and on CI. With ``--show``, they are on screen, and each step waits ``SHOW_PAUSE_MS`` so a
person can follow it. ``functional_tests/conftest.py`` chooses which, before the app starts.

Each case starts as the app does on a first start: its settings are new and empty, in the case's own
folder, so the sidebar is hidden and no recent files are listed. The person's own settings are never
read or changed.
"""

from __future__ import annotations

import gc
import sys
import traceback
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pymupdf as fitz
import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt
from PySide6.QtGui import QFont, QFontDatabase, QFontMetricsF

from functional_tests.app.window import DialogWatch, User
from functional_tests.conftest import SHOW_PAUSE_MS

if TYPE_CHECKING:
    from app import PdfApp


@pytest.fixture(scope="session")
def qt_app() -> PdfApp:
    """The app, started once for the run, with Qt's test folders in place of the person's own.

    GitHub's Windows computer has no letters for a window that is not on screen: each one is a wide, empty box, and
    words do not fit where they fit for a person. The app then gets letters from here (M233)."""
    QStandardPaths.setTestModeEnabled(True)
    # The window that asks where to save a file is then Qt's own, which a test can type in. The system's is not.
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    from app import PdfApp

    qt_app = PdfApp.instance() or PdfApp([])
    letters = QFontMetricsF(qt_app.font())
    if letters.horizontalAdvance("i") == letters.horizontalAdvance("W"):   # the empty boxes are all as wide
        helvetica = QFontDatabase.addApplicationFontFromData(fitz.Font("helv").buffer)
        qt_app.setFont(QFont(QFontDatabase.applicationFontFamilies(helvetica), qt_app.font().pointSize()))
    return qt_app


@pytest.fixture
def user(qt_app: PdfApp, tmp_path: Path, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
         ) -> Iterator[User]:
    """A person at the app, as on a first start. After the case, every window it opened is gone."""
    from store.settings import Settings

    qt_app.settings = Settings(tmp_path / "settings.json")
    qt_app.page_clipboard = []
    qt_app.object_clipboard = []
    qt_app.objects_from = None
    watch = DialogWatch()
    # Python prints an error in a menu item or a button, and the app goes on. A person sees that nothing happens.
    monkeypatch.setattr(sys, "excepthook", lambda _kind, error, _where: watch.errors.append(
        "".join(traceback.format_exception(error))))
    yield User(qt_app, watch, SHOW_PAUSE_MS if request.config.getoption("--show") else 0)
    watch.stop()
    _destroy_windows(qt_app)
    watch.check()


def _destroy_windows(qt_app: PdfApp) -> None:
    """Destroy every window the case left, without asking about unsaved changes.

    Closing a window would ask, and destroying it does not. As in ``tests/conftest.py``: closing a
    window does not free it, so the case's windows would pile up over a run. Its docstring says why
    each step is needed.
    """
    qt_app.processEvents()
    qt_app._windows.clear()
    for widget in qt_app.topLevelWidgets():
        widget.deleteLater()
    qt_app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
