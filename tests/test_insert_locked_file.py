"""M202 in the app: inserting a file that needs a password asks for it.

The owner, 2026-12-07: "When inserting from file B into file A, and file B needs an opening
password, ... we should ask for the opening password of the file B when merging into file A." And
"opening password, owner passowrd and limits of file A should take precedence and be preserved and
all three from the file B be ignored."

Before M202, Insert Pages from PDF raised in its handler on such a file and added nothing, and a
dropped one was reported as a file that could not be opened. The model's side is
``tests/test_lock_kept.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

import main_window as mw
from app import PdfApp
from main_window import MainWindow
from store.settings import Settings
from tests.conftest import lock_entries, write_locked_pdf


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "view_state.json")
    qapp.page_clipboard = []
    return qapp


@pytest.fixture
def other(tmp_path) -> str:
    """Two pages, opening password ``otherpw``, and limits."""
    return write_locked_pdf(str(tmp_path / "other.pdf"), method=fitz.PDF_ENCRYPT_AES_256,
                            opening="otherpw", owner="otherowner", pages=2)


def _answer(monkeypatch, password: str | None) -> list[str]:
    """Answer every password prompt with ``password`` (``None`` cancels); return the paths asked."""
    asked: list[str] = []

    def prompt(path, retry):
        asked.append(path)
        return None if retry else password

    monkeypatch.setattr(mw, "_ask_pdf_password", prompt)
    return asked


def _pick(monkeypatch, path):
    monkeypatch.setattr(mw.QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (path, "")))


def test_insert_pages_asks_for_the_other_files_password(app, a_pdf, other, monkeypatch, tmp_path):
    asked = _answer(monkeypatch, "otherpw")
    win = MainWindow(app, a_pdf, app.settings)
    _pick(monkeypatch, other)
    win._insert_from_file()
    assert asked == [other]
    assert win.vdoc.page_count == 5
    out = str(tmp_path / "out.pdf")
    assert win._write_to(out) is True
    assert lock_entries(out) == {}, "the saved file took the other file's lock"


def test_a_cancelled_password_adds_nothing(app, a_pdf, other, monkeypatch):
    _answer(monkeypatch, None)
    win = MainWindow(app, a_pdf, app.settings)
    _pick(monkeypatch, other)
    win._insert_from_file()
    assert win.vdoc.page_count == 3
    assert win.undo_stack.count() == 0


def test_a_dropped_file_that_needs_a_password_is_asked_for_it(app, a_pdf, b_pdf, other, monkeypatch):
    """A cancelled prompt is not reported as a file that could not be opened, and the other files
    of the same drop still come in."""
    asked = _answer(monkeypatch, None)
    win = MainWindow(app, a_pdf, app.settings)
    win._on_files_dropped([other, b_pdf], 3)
    assert asked == [other]
    assert win.vdoc.page_count == 5

    _answer(monkeypatch, "otherpw")
    win._on_files_dropped([other], 0)
    assert win.vdoc.page_count == 7


def test_inserted_pages_keep_the_lock_of_the_file_they_go_into(app, other, monkeypatch, tmp_path):
    """Both files need a password. The saved file needs the target's, and has its limits."""
    target = write_locked_pdf(str(tmp_path / "target.pdf"), method=fitz.PDF_ENCRYPT_RC4_128,
                              opening="openpw", owner="ownerpw", pages=1, limits=-1)
    monkeypatch.setattr(mw, "_ask_pdf_password",
                        lambda path, retry: None if retry else
                        ("otherpw" if path == other else "openpw"))
    win = MainWindow(app, target, app.settings)
    _pick(monkeypatch, other)
    win._insert_from_file()
    assert win.vdoc.page_count == 3
    out = str(tmp_path / "out.pdf")
    assert win._write_to(out) is True
    assert lock_entries(out) == lock_entries(target)
