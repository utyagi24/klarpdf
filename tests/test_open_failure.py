"""A file that cannot be opened says so, and a launch that opens nothing exits (M149). Offscreen GUI.

Two halves of one story, filed as [#332](https://github.com/utyagi24/klarpdf/issues/332) and
[#374](https://github.com/utyagi24/klarpdf/issues/374):

* ``PdfApp.open_document`` caught only ``PasswordRequired``, so a 0-byte, damaged, vanished or
  unreadable file let ``pymupdf.EmptyFileError`` & co. out — a traceback on a console the reader
  never sees, and at a **cold start** the whole launch died before a window existed;
* ``launcher.main`` then ran ``app.exec()`` whatever came back. Qt quits when the *last window
  closes*, so with none ever opened there was nothing to close: the process stayed alive, invisible,
  as the resident instance holding the mutex the Inno installer reads.

The reason wording is asserted through :func:`app.unopenable_reason` — a plain function, so the
words are pinned without a dialog. The cases LOCK-01 and LOCK-04 start KlarPDF, and check that it ends when nothing is
open and nothing is asked any more (M240.4).
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app import PdfApp, unopenable_reason
from store.settings import Settings


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp._windows.clear()
    yield qapp
    for w in list(qapp._windows.values()):
        w.undo_stack.setClean()
        w.close()
    qapp._windows.clear()


@pytest.fixture
def said(answers) -> list[str]:
    """What KlarPDF says about files that it cannot open."""
    answers["Can't open document"] = "OK"
    return answers.said


@pytest.fixture
def empty_file(tmp_path) -> str:
    path = tmp_path / "empty.pdf"
    path.write_bytes(b"")
    return str(path)


@pytest.fixture
def not_a_pdf(tmp_path) -> str:
    path = tmp_path / "notes.pdf"
    path.write_bytes(b"Dear Bob,\nthis is a text file someone renamed.\n")
    return str(path)


@pytest.fixture
def truncated(tmp_path) -> str:
    """Half a real PDF — MuPDF will not repair a stream it cannot find a trailer in."""
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "HALF", fontsize=14)
    data = doc.tobytes()
    doc.close()
    path = tmp_path / "half.pdf"
    path.write_bytes(data[: len(data) // 2])
    return str(path)


@pytest.fixture
def good_pdf(tmp_path) -> str:
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "REAL", fontsize=14)
    path = tmp_path / "real.pdf"
    doc.save(str(path))
    doc.close()
    return str(path)


# ---- the reason, in words -------------------------------------------------------

@pytest.mark.parametrize(
    "fixture_name, expected",
    [
        ("empty_file", "The file is empty — there is nothing in it to show."),
        ("not_a_pdf", "It is damaged, or it is not a PDF."),
        ("truncated", "It is damaged, or it is not a PDF."),
    ],
)
def test_the_reason_names_what_is_wrong_with_the_file(request, fixture_name, expected):
    """Raised by the real open path, not by a hand-made exception — the point is that these three
    failures reach us as three different PyMuPDF errors and each gets its own sentence."""
    from klarpdf.model.virtual_document import VirtualDocument

    path = request.getfixturevalue(fixture_name)
    with pytest.raises((OSError, RuntimeError)) as caught:
        VirtualDocument.from_path(path)
    assert unopenable_reason(caught.value) == expected


def test_a_vanished_file_says_so(tmp_path):
    from klarpdf.model.virtual_document import VirtualDocument

    with pytest.raises(OSError) as caught:
        VirtualDocument.from_path(str(tmp_path / "gone.pdf"))
    assert unopenable_reason(caught.value) == "The file is no longer there."


def test_an_unrecognised_cause_still_reaches_the_reader_as_words():
    """The fallback arm. A cause nobody anticipated must produce a sentence, never an empty dialog."""
    assert unopenable_reason(RuntimeError("something new went wrong")) == "something new went wrong"
    assert unopenable_reason(RuntimeError()) == "RuntimeError"


# ---- the dialog, and the app staying up -----------------------------------------

def test_a_zero_byte_file_reports_and_opens_no_window(app, said, empty_file):
    assert app.open_document(empty_file) is None
    [text] = said
    assert "empty.pdf" in text                      # names the file, not just the failure
    assert "The file is empty" in text
    assert app._windows == {}                       # nothing registered...
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)   # the message, which is closed
    assert QApplication.topLevelWidgets() == []     # ...and no half-built window left alive


def test_the_window_that_it_was_chosen_in_is_closed_before_it_fails(app, good_pdf, tmp_path, answers):
    """The password locks no window, so the document can be closed while KlarPDF asks. The message then belongs to no
    window (M240.4)."""
    locked = tmp_path / "locked.pdf"
    with fitz.open(good_pdf) as doc:
        doc.save(locked, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    window = app.open_document(good_pdf)

    def close_it(_dialog):
        window.close()
        locked.unlink()
        return "pw"

    answers.update({"Password required": close_it, "Can't open document": "OK"})
    assert app.open_document(str(locked), window) is None
    assert "no longer there" in answers.said[0] and answers.asked[-1].parentWidget() is None


def test_an_unopenable_file_does_not_enter_the_recent_list(app, said, empty_file):
    app.open_document(empty_file)
    assert app.settings.recent_files() == []        # only a document we actually opened is recorded


def test_a_bug_in_our_own_code_is_not_reported_as_a_broken_document(app, said, good_pdf,
                                                                    monkeypatch):
    """The catch is ``(OSError, RuntimeError)`` on purpose. A ``TypeError`` from constructing the
    window is a defect in KlarPDF and must keep crashing loudly, not be shown to the reader as
    "this file can't be opened"."""
    import main_window

    def broken(*args, **kwargs):
        raise TypeError("MainWindow got an unexpected keyword argument")

    monkeypatch.setattr(main_window, "MainWindow", broken)
    with pytest.raises(TypeError):
        app.open_document(good_pdf)
    assert said == []
