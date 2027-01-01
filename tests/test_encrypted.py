"""Encrypted / password-protected PDFs (PLAN.md, M32; carry-through updated by M54).

On open, an encrypted source is authenticated via an injected password provider and stored
**decrypted** in memory, so everything downstream (render / materialise / export) is
password-free. Since M54 the password that opened the document is **carried through**: a save
re-encrypts with it (superseding M32's save-unencrypted deferral — the set/change/remove verbs
live in ``test_encryption.py``). Cancelling the prompt raises ``PasswordRequired`` and the GUI
simply opens no window. The cases LOCK-01 to LOCK-03 cover how the app asks.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from app import PdfApp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.foreign_annots import ForeignDeletion
from klarpdf.model.mark_ids import page_mark_ids
from klarpdf.model.virtual_document import PasswordRequired, VirtualDocument
from store.settings import Settings

_SECRET = "TOP SECRET payslip"


@pytest.fixture
def encrypted_pdf(tmp_path) -> str:
    path = str(tmp_path / "locked.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), _SECRET, fontsize=14)
    doc.set_toc([[1, "Cover", 1]])
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret")
    doc.close()
    return path


def _correct(path, retry):
    return "secret"


# ---- model: authenticate + decrypt-in-memory --------------------------------


def test_open_encrypted_with_correct_password(encrypted_pdf):
    vd = VirtualDocument.from_path(encrypted_pdf, password_provider=_correct)
    assert vd.page_count == 1
    src = vd.sources[vd.origin_source_id]
    assert not src.needs_pass                    # stored decrypted — no further password needed
    assert _SECRET in src[0].get_text()          # content is readable


def test_a_note_that_is_written_inside_the_page_is_deleted(encrypted_pdf, tmp_path):
    """Such a note has no number in the file (#677). The save of a file with a password starts from the bytes of the
    file, and not from the document in memory, where the note has one."""
    inside = str(tmp_path / "inside.pdf")
    with fitz.open(encrypted_pdf) as doc:
        doc.authenticate("secret")
        doc.xref_set_key(doc[0].xref, "Annots", "[<</Type/Annot/Subtype/Text/Rect[30 30 50 50]/Contents(Ask Sam)>>]")
        doc.save(inside, encryption=fitz.PDF_ENCRYPT_KEEP)
    vd = VirtualDocument.from_path(inside, password_provider=_correct)
    [note] = page_mark_ids(vd.page_of(vd.ordered[0])).values()
    vd.add_annotation(0, ForeignDeletion(note))
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vd, out)
    with fitz.open(out) as doc:
        assert doc.authenticate("secret") and "Ask Sam" not in doc.xref_object(doc[0].xref)


def test_open_encrypted_retries_after_wrong_password(encrypted_pdf):
    seen = []

    def provider(path, retry):
        seen.append(retry)
        return "nope" if len(seen) == 1 else "secret"

    vd = VirtualDocument.from_path(encrypted_pdf, password_provider=provider)
    assert vd.page_count == 1
    assert seen == [False, True]  # first call is not a retry; the second is, after the wrong pw


def test_open_encrypted_cancel_raises(encrypted_pdf):
    with pytest.raises(PasswordRequired):
        VirtualDocument.from_path(encrypted_pdf, password_provider=lambda path, retry: None)


def test_open_encrypted_without_provider_raises(encrypted_pdf):
    with pytest.raises(PasswordRequired):
        VirtualDocument.from_path(encrypted_pdf)


def test_unencrypted_open_never_consults_provider(a_pdf):
    def boom(path, retry):
        raise AssertionError("provider must not be called for an unencrypted file")

    vd = VirtualDocument.from_path(a_pdf, password_provider=boom)
    assert vd.page_count >= 1


def test_materialize_of_encrypted_carries_the_password_through(encrypted_pdf, tmp_path):
    """M54 supersedes M32's save-unencrypted deferral: the password that opened the document is
    the password the save writes (AES-256), and the content/outline survive the round trip."""
    vd = VirtualDocument.from_path(encrypted_pdf, password_provider=_correct)
    assert vd.password == "secret"                # carry-through seeded at open
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vd, out)
    doc = fitz.open(out)
    try:
        assert doc.needs_pass                     # the output is protected again…
        assert doc.authenticate("secret")         # …with the same password
        assert _SECRET in doc[0].get_text()       # content survived the decrypt + materialise
        assert doc.get_toc() == [[1, "Cover", 1]]  # outline preserved
    finally:
        doc.close()


def test_reload_tries_the_known_password_before_prompting(encrypted_pdf):
    """Revert / redaction-commit of an encrypted document re-reads the (still-encrypted) file.
    Since M54 the held carry-through password is tried silently first — no re-prompt for a
    password we know."""
    calls = []

    def provider(path, retry):
        calls.append(retry)
        return "secret"

    vd = VirtualDocument.from_path(encrypted_pdf, password_provider=_correct)
    vd.reload_from_file(encrypted_pdf, provider)
    assert vd.page_count == 1
    assert not calls                              # the known password opened it — no prompt
    assert vd.password == "secret"                # carry-through still armed


def test_reload_falls_back_to_the_provider_on_a_changed_password(encrypted_pdf, tmp_path):
    """If an external program re-encrypted the file with a different password, the known one
    fails and the provider is consulted (the ordinary retry loop)."""
    other = str(tmp_path / "rekeyed.pdf")
    doc = fitz.open(encrypted_pdf)
    doc.authenticate("secret")
    doc.save(other, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="changed", user_pw="changed")
    doc.close()
    calls = []

    def provider(path, retry):
        calls.append(retry)
        return "changed"

    vd = VirtualDocument.from_path(encrypted_pdf, password_provider=_correct)
    vd.reload_from_file(other, provider)
    assert vd.page_count == 1
    assert calls == [True]                        # the fallback ran as a retry after "secret" failed
    assert vd.password == "changed"               # re-baselined to what actually opened it


# ---- GUI: the password prompt wiring ----------------------------------------


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    for w in list(qapp._windows.values()):
        w.close()
    qapp._windows.clear()
    yield qapp
    for w in list(qapp._windows.values()):
        w.undo_stack.setClean()
        w.close()
    qapp._windows.clear()


def test_the_name_goes_to_another_document_while_its_password_is_asked(app, encrypted_pdf, tmp_path, answers):
    """A Save As gives another document the name of the file that KlarPDF asks about. There is one window for a file,
    and never a second one (M240.4)."""
    path = str(tmp_path / "other.pdf")
    with fitz.open() as doc:
        doc.new_page()
        doc.save(path)
    other = app.open_document(path)

    def save_as(_dialog):
        app.rename_window(path, encrypted_pdf, other)
        return "secret"

    answers["Password required"] = save_as
    assert app.open_document(encrypted_pdf) is other
    assert list(app._windows.values()) == [other]
