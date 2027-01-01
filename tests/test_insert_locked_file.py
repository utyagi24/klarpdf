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

import os

import pymupdf as fitz
import pytest

import main_window as mw
from app import PdfApp
from main_window import MainWindow
from store.settings import Settings
from tests.conftest import lock_entries, write_locked_pdf
from ui.asking import start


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
        asked.append(os.path.normpath(path))   # Qt gives it with "/" on Windows too
        return None if retry else password

    monkeypatch.setattr(mw, "_ask_pdf_password", prompt)
    return asked


@pytest.fixture
def told(answers) -> list[str]:
    """Every message that pages were added."""
    answers["Pages added"] = "OK"
    return answers.said


def test_insert_pages_asks_for_the_other_files_password(
    app, a_pdf, other, monkeypatch, tmp_path, told, answers
):
    """And says the pages will be saved without it (the owner, 2026-12-07, TC-052 note 1)."""
    asked = _answer(monkeypatch, "otherpw")
    win = MainWindow(app, a_pdf, app.settings)
    answers["Insert Pages from PDF"] = other
    win._insert_from_file()
    assert asked == [other]
    assert win.vdoc.page_count == 5
    assert len(told) == 1
    assert "“other.pdf” are added. That file needs a password to open" in told[0]
    assert "without a password and without limits" in told[0]
    out = str(tmp_path / "out.pdf")
    assert start(win._write_to(out)) is True
    assert lock_entries(out) == {}, "the saved file took the other file's lock"


def test_a_cancelled_password_adds_nothing(app, a_pdf, other, monkeypatch, answers):
    _answer(monkeypatch, None)
    win = MainWindow(app, a_pdf, app.settings)
    answers["Insert Pages from PDF"] = other
    win._insert_from_file()
    assert win.vdoc.page_count == 3
    assert win.undo_stack.count() == 0


def test_a_dropped_file_that_needs_a_password_is_asked_for_it(
    app, a_pdf, b_pdf, other, monkeypatch, told, answers, tmp_path
):
    """A cancelled prompt is not reported as a file that could not be opened, and the other files
    of the same drop still come in."""
    asked = _answer(monkeypatch, None)
    answers["Insert file"] = "OK"
    broken = tmp_path / "broken.pdf"
    broken.write_text("not a PDF")
    win = MainWindow(app, a_pdf, app.settings)
    win._on_files_dropped([other, str(broken), b_pdf], 3)
    assert asked == [other]
    assert win.vdoc.page_count == 5
    assert len(told) == 1 and told.pop().startswith("Could not open broken.pdf:")   # nothing protected came in

    _answer(monkeypatch, "otherpw")
    win._on_files_dropped([other], 0)
    assert win.vdoc.page_count == 7
    assert len(told) == 1 and "“other.pdf”" in told[0]


def test_inserted_pages_keep_the_lock_of_the_file_they_go_into(app, other, monkeypatch, tmp_path, answers):
    """Both files need a password. The saved file needs the target's, and has its limits."""
    target = write_locked_pdf(str(tmp_path / "target.pdf"), method=fitz.PDF_ENCRYPT_RC4_128,
                              opening="openpw", owner="ownerpw", pages=1, limits=-1)
    monkeypatch.setattr(mw, "_ask_pdf_password",
                        lambda path, retry: None if retry else
                        ("otherpw" if os.path.samefile(path, other) else "openpw"))
    win = MainWindow(app, target, app.settings)
    answers["Insert Pages from PDF"] = other
    win._insert_from_file()
    assert win.vdoc.page_count == 3
    out = str(tmp_path / "out.pdf")
    assert start(win._write_to(out)) is True
    assert lock_entries(out) == lock_entries(target)


def test_the_message_names_the_limits_of_the_file_they_go_into(
    app, other, monkeypatch, told, tmp_path, answers
):
    """TC-052, P1: into a file that opens freely and has limits, the message said the pages would
    be saved "without limits", and the saved file had this file's limits."""
    _answer(monkeypatch, "otherpw")
    target = write_locked_pdf(str(tmp_path / "target.pdf"), method=fitz.PDF_ENCRYPT_AES_256,
                              opening=None, owner="o", pages=1)
    win = MainWindow(app, target, app.settings)
    answers["Insert Pages from PDF"] = other
    win._insert_from_file()
    assert len(told) == 1
    assert "without a password and with this file's limits on printing, copying or changes, " \
           "not that file's" in told[0]
    assert "without limits" not in told[0]
    assert "set a password and the limits you want" in told[0]
    out = str(tmp_path / "out.pdf")
    assert start(win._write_to(out)) is True
    assert lock_entries(out) == lock_entries(target)


def test_no_message_when_the_file_they_go_into_has_a_password(
    app, other, monkeypatch, told, tmp_path, answers
):
    """The saved file needs this file's password, so the pages stay protected."""
    _answer(monkeypatch, "otherpw")
    target = write_locked_pdf(str(tmp_path / "target.pdf"), method=fitz.PDF_ENCRYPT_AES_256,
                              opening="otherpw", owner="o", pages=1, limits=-1)
    win = MainWindow(app, target, app.settings)
    answers["Insert Pages from PDF"] = other
    win._insert_from_file()
    assert win.vdoc.page_count == 3
    assert told == []


@pytest.mark.parametrize("how", ["paste", "drag"])
def test_pages_pasted_or_dragged_from_a_protected_file_are_said_to_lose_it(
    app, a_pdf, other, monkeypatch, told, how
):
    _answer(monkeypatch, "otherpw")
    source = app.open_document(other)
    target = app.open_document(a_pdf)
    if how == "paste":
        source._copy_pages([1])
        target._paste_pages(before_index=3)
    else:
        target._on_pages_dropped(source.thumbs.source_key, [1], 3)
    assert target.vdoc.page_count == 4
    assert len(told) == 1 and "“other.pdf”" in told[0]

    told.clear()                        # the other way round: no message
    target._copy_pages([0])
    source._paste_pages(before_index=0)
    assert source.vdoc.page_count == 3
    assert told == []
    for window in (source, target):
        window.undo_stack.setClean()
        window.close()
    app._windows.clear()
