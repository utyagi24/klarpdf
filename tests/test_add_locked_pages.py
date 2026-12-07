"""M202 in the app: a whole password-protected file goes only into a file with a password.

The owner, 2026-12-07: "Merging a password protected file into a passwordless file should not be
allowed. User need to open the password protected file and merge the passwordless file into it."
And the same day: "dragging individual pages from a password protected file into a passwsord free
file should still be supported".

The app adds pages from another file four ways. Insert Pages from PDF and a file dropped on the
Pages panel add a whole file, and are refused. Paste and drag from another window add single
pages, and are not. Each is checked here. The rules themselves are the model's
(``VirtualDocument.refusal_for_pages_from``, ``tests/test_lock_kept.py``).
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
    yield qapp
    for window in list(qapp._windows.values()):
        window.undo_stack.setClean()
        window.close()
    qapp._windows.clear()


@pytest.fixture
def protected(tmp_path) -> str:
    """Two pages, opening password ``openpw``."""
    return write_locked_pdf(str(tmp_path / "protected.pdf"), method=fitz.PDF_ENCRYPT_AES_256,
                            opening="openpw", owner="ownerpw", pages=2, limits=-1)


@pytest.fixture
def asked(monkeypatch) -> list[str]:
    """Every password prompt, answered with ``openpw``."""
    paths: list[str] = []

    def answer(path, retry):
        paths.append(path)
        return None if retry else "openpw"

    monkeypatch.setattr(mw, "_ask_pdf_password", answer)
    return paths


@pytest.fixture
def warnings(monkeypatch) -> list[str]:
    shown: list[str] = []
    monkeypatch.setattr(mw.QMessageBox, "warning",
                        staticmethod(lambda _parent, _title, text: shown.append(text)))
    return shown


def _pick(monkeypatch, path):
    monkeypatch.setattr(mw.QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (path, "")))


def test_insert_pages_from_a_protected_file_into_a_plain_one_is_refused(
    app, a_pdf, protected, asked, warnings, monkeypatch
):
    """Refused before the password is asked for: it would not be used."""
    win = MainWindow(app, a_pdf, app.settings)
    _pick(monkeypatch, protected)
    win._insert_from_file()
    assert win.vdoc.page_count == 3
    assert asked == []
    assert len(warnings) == 1 and "open “protected.pdf” and add this file's pages" in warnings[0]


def test_insert_pages_from_a_plain_file_into_a_protected_one(
    app, a_pdf, protected, asked, monkeypatch, tmp_path
):
    """What the owner said to do instead. The saved file needs the protected file's password."""
    win = MainWindow(app, protected, app.settings)
    _pick(monkeypatch, a_pdf)
    win._insert_from_file()
    assert win.vdoc.page_count == 5
    out = str(tmp_path / "out.pdf")
    assert win._write_to(out) is True
    with fitz.open(out) as doc:
        assert doc.needs_pass and doc.authenticate("openpw")
        assert doc.page_count == 5


def test_insert_pages_from_a_protected_file_into_a_protected_one_asks_its_password(
    app, protected, asked, monkeypatch, tmp_path
):
    """Before M202 this raised in the menu's handler and added nothing. The other file's password
    is asked for, as at open, and the saved file needs this file's password."""
    other = write_locked_pdf(str(tmp_path / "other.pdf"), method=fitz.PDF_ENCRYPT_RC4_128,
                             opening="openpw", owner="x", pages=1, limits=-1)
    win = MainWindow(app, protected, app.settings)
    _pick(monkeypatch, other)
    win._insert_from_file()
    assert asked[-1] == other
    assert win.vdoc.page_count == 3


def test_a_dropped_protected_file_is_refused_in_a_plain_one(
    app, a_pdf, b_pdf, protected, asked, warnings
):
    """The other files of the same drop still come in."""
    win = MainWindow(app, a_pdf, app.settings)
    win._on_files_dropped([protected, b_pdf], 3)
    assert win.vdoc.page_count == 5
    assert asked == []
    assert len(warnings) == 1


@pytest.mark.parametrize("how", ["paste", "drag"])
def test_single_pages_of_a_protected_file_go_into_a_plain_one(
    app, a_pdf, asked, warnings, tmp_path, how
):
    """The saved file still opens without a password, and keeps the protected file's limits."""
    protected = write_locked_pdf(str(tmp_path / "protected.pdf"), method=fitz.PDF_ENCRYPT_AES_256,
                                 opening="openpw", owner="ownerpw", pages=2)
    source = app.open_document(protected)
    target = app.open_document(a_pdf)
    if how == "paste":
        source._copy_pages([1])
        target._paste_pages(before_index=3)
    else:
        target._on_pages_dropped(source.thumbs.source_key, [1], 3)
    assert target.vdoc.page_count == 4
    assert warnings == []
    out = str(tmp_path / "out.pdf")
    assert target._write_to(out) is True
    with fitz.open(out) as doc:
        assert not doc.needs_pass
        assert "Uniqueword2" in doc[3].get_text()
        assert not doc.permissions & fitz.PDF_PERM_COPY


def test_pasted_pages_bring_their_files_limits(app, a_pdf, tmp_path):
    """A page pasted from a file that opens freely but has limits brings them, and its owner
    password: the saved file keeps that file's lock (M202)."""
    limited = write_locked_pdf(str(tmp_path / "limited.pdf"), method=fitz.PDF_ENCRYPT_AES_256,
                               opening=None, owner="ownerpw", pages=1)
    source = app.open_document(limited)
    target = app.open_document(a_pdf)
    source._copy_pages([0])
    target._paste_pages(before_index=3)
    out = str(tmp_path / "out.pdf")
    assert target._write_to(out) is True
    assert lock_entries(out) == lock_entries(limited)
