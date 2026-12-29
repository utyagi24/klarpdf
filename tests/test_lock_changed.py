"""M202.2: the opening password and the limits change separately, and new limits keep what they can.

A lock is a file's encryption: its passwords and its limits. ``tests/test_lock_kept.py`` checks
that a save keeps the lock when the reader changed nothing. This file checks what a save writes
when the reader changed the opening password, the limits, or both, in the Password Protection
window (``docs/milestones/M202.md``):

* The limits are read from the file, whichever password opened it (#544, #550).
* New limits on an AES-256 file are written into its lock, and both passwords keep working.
* New limits on an RC4 or AES-128 file need a new lock. It keeps the opening password, found from
  the owner password when that is what opened the file.
* Removing the opening password keeps the limits. A file can get limits without a password, and a
  file with no password and no limits gets no lock.

Each output is checked with pypdf as well as PyMuPDF: pypdf reports a second copy of the limits
(``/Perms``) that does not match the first (``/P``), which no PyMuPDF call shows.
The bridge's side is ``tests/test_mcp_lock_kept.py``, and the window's ``tests/test_encryption.py``.
"""

from __future__ import annotations

import logging
import pathlib

import pymupdf as fitz
import pytest
from pypdf import PdfReader, PdfWriter

from klarpdf.model import export
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.pdf_lock import limits_value
from klarpdf.model.virtual_document import VirtualDocument
from tests.built_pdf import flatten_to
from tests.conftest import LOCK_LIMITS, lock_entries, write_locked_pdf

AES256, AES128, RC4 = fitz.PDF_ENCRYPT_AES_256, fitz.PDF_ENCRYPT_AES_128, fitz.PDF_ENCRYPT_RC4_128

#: The limits the tests change to: copying is allowed too, changes still are not.
NEW_LIMITS = int(fitz.PDF_PERM_PRINT | fitz.PDF_PERM_ACCESSIBILITY | fitz.PDF_PERM_COPY)


def _provider(password):
    return (lambda _path, retry: None if retry else password) if password else None


def _pypdf_locked(path: str, algorithm: str, opening: str | None, owner: str) -> str:
    """A locked file written by pypdf, which writes the lock as an object of its own and ``/P``
    as a positive number (516 for printing and screen readers), unlike PyMuPDF."""
    doc = fitz.open()
    for n in (1, 2):
        doc.new_page().insert_text((72, 100), f"Page {n} Uniqueword{n}", fontsize=12)
    plain = path + ".plain.pdf"
    doc.save(plain)
    doc.close()
    writer = PdfWriter(clone_from=plain)
    writer.encrypt(user_password=opening or "", owner_password=owner, algorithm=algorithm,
                   permissions_flag=LOCK_LIMITS)
    writer.write(path)
    return path


def _locked(tmp_path, kind):
    """``(path, opening, owner, opened_with)`` for one kind of locked file."""
    maker, method, opening, owner, opened_with = KINDS[kind]
    path = str(tmp_path / "locked.pdf")
    if maker == "pymupdf":
        write_locked_pdf(path, method=method, opening=opening, owner=owner)
    else:
        _pypdf_locked(path, method, opening, owner)
    return path, opening, owner, opened_with


#: (writer, method, opening password, owner password, the password the file is opened with)
KINDS = {
    "aes256-opened-with-the-opening-password": ("pymupdf", AES256, "openpw", "ownerpw", "openpw"),
    "aes256-opened-with-the-owner-password": ("pymupdf", AES256, "openpw", "ownerpw", "ownerpw"),
    "aes256-opens-freely": ("pymupdf", AES256, None, "ownerpw", None),
    "aes256-one-password-for-both": ("pymupdf", AES256, "samepw", "samepw", "samepw"),
    "aes256-by-pypdf-opened-with-the-owner-password": ("pypdf", "AES-256", "openpw", "ownerpw",
                                                       "ownerpw"),
    "aes256-revision-5-opened-with-the-owner-password": ("pypdf", "AES-256-R5", "openpw",
                                                         "ownerpw", "ownerpw"),
    "aes256-revision-5-opens-freely": ("pypdf", "AES-256-R5", None, "ownerpw", None),
    "aes128-opened-with-the-owner-password": ("pymupdf", AES128, "openpw", "ownerpw", "ownerpw"),
    "rc4-opened-with-the-opening-password": ("pymupdf", RC4, "openpw", "ownerpw", "openpw"),
    "rc4-opened-with-the-owner-password": ("pymupdf", RC4, "openpw", "ownerpw", "ownerpw"),
    "rc4-opens-freely": ("pymupdf", RC4, None, "ownerpw", None),
}
AES256_KINDS = [kind for kind in KINDS if kind.startswith("aes256")]
OLDER_KINDS = [kind for kind in KINDS if not kind.startswith("aes256")]


def _pypdf_limits(path: str, password: str | None, caplog) -> int:
    """``/P`` as pypdf reads it, after opening the file with ``password``. Fails when pypdf cannot
    open it, or finds that ``/Perms`` does not match ``/P``."""
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="pypdf"):
        reader = PdfReader(path)
        if reader.is_encrypted:
            assert reader.decrypt(password or ""), f"pypdf cannot open the copy with {password!r}"
        reader.pages[0].extract_text()
        limits = int(reader.trailer["/Encrypt"]["/P"]) if reader.is_encrypted else -1
    assert "Perms" not in caplog.text, "the second copy of the limits does not match the first"
    return limits_value(limits)


def _assert_opens(path: str, opening: str | None, limits: int) -> None:
    """``opening`` opens the copy, or it opens freely, and the copy has ``limits``."""
    with fitz.open(path) as doc:
        if opening is None:
            assert not doc.needs_pass, "the copy needs a password it should not"
        else:
            assert doc.needs_pass, "the copy opens without its password"
            assert doc.authenticate(opening) & 2, "the password to open no longer opens it"
        assert limits_value(int(doc.xref_get_key(-1, "Encrypt/P")[1])) == limits_value(limits)


# ---- the limits are read from the file (#544, #550) ----------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_the_limits_are_read_from_the_file_whichever_password_opened_it(tmp_path, kind):
    """#544 and #550: opened with the owner password, the limits read as none, because PyMuPDF's
    ``permissions`` answers for the password. ``/P`` answers for the file."""
    path, _opening, _owner, opened_with = _locked(tmp_path, kind)
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    assert vdoc.permissions == limits_value(LOCK_LIMITS) != -1
    assert vdoc.source_limits(vdoc.origin_source_id) == vdoc.permissions


# ---- the AES-256 password hash ------------------------------------------------------------------


@pytest.mark.parametrize(
    "password, salt, user_key",
    [("", "0d9ad723f52d16a8", ""), ("988361abade87299562a", "be43c78df21122a1", "")],
)
def test_the_password_hash_ends_on_the_round_the_standard_names(password, salt, user_key):
    """Two inputs on which the hash, counting rounds from 0, ran one round too many. That was
    about 4% of passwords and salts, so CI failed at random on the files' random salts. pypdf's
    hash, like qpdf's, is the reference here."""
    from pypdf._encryption import AlgV5

    from klarpdf.model.pdf_lock import _hash

    args = (bytes.fromhex(password), bytes.fromhex(salt), bytes.fromhex(user_key))
    assert _hash(6, *args) == AlgV5.calculate_hash(6, *args)


@pytest.mark.parametrize("revision", [5, 6])
def test_the_password_hash_matches_pypdfs(revision):
    """Many passwords, salts and user keys, the same every run, so a difference is not left to
    chance. With rounds counted from 0, 9 of these 300 differed at revision 6."""
    import random

    from pypdf._encryption import AlgV5

    from klarpdf.model.pdf_lock import _hash

    rng = random.Random(202)
    for n in range(300):
        password = rng.randbytes(rng.randint(0, 20))
        salt = rng.randbytes(8)
        user_key = rng.randbytes(48) if n % 2 else b""
        assert _hash(revision, password, salt, user_key) == AlgV5.calculate_hash(
            revision, password, salt, user_key
        ), (password.hex(), salt.hex(), user_key.hex())


# ---- new limits ----------------------------------------------------------------------------------


@pytest.mark.parametrize("op", ["rotate", "move", "export-flattened"])
@pytest.mark.parametrize("kind", AES256_KINDS)
def test_new_limits_keep_both_passwords_of_an_aes_256_file(tmp_path, kind, op, caplog):
    """The owner, 2026-12-06: "okay lets keep the owner password for AES-256 files". The entries
    that check the passwords are unchanged, and each password opens the copy as it did."""
    path, opening, owner, opened_with = _locked(tmp_path, kind)
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    vdoc.set_limits(NEW_LIMITS)
    out = str(tmp_path / "out.pdf")
    if op == "rotate":
        vdoc.rotate_pages([0], 90)
        PyMuPDFEngine().materialize(vdoc, out)
    elif op == "move":
        vdoc.move_pages([1], 0)
        PyMuPDFEngine().materialize(vdoc, out)
    else:
        flatten_to(vdoc, out)

    before, after = lock_entries(path), lock_entries(out)
    for key in ("O", "U", "OE", "UE", "R"):
        assert after[key] == before[key], f"/{key} changed, so a password may no longer work"
    _assert_opens(out, opening, NEW_LIMITS)
    with fitz.open(out) as doc:
        assert doc.authenticate(owner) & 4, "the owner password is no longer the owner password"
    assert _pypdf_limits(out, opening, caplog) == limits_value(NEW_LIMITS)
    assert _pypdf_limits(out, owner, caplog) == limits_value(NEW_LIMITS)


@pytest.mark.parametrize("kind", OLDER_KINDS)
def test_new_limits_on_an_older_lock_keep_the_password_to_open(tmp_path, kind, caplog):
    """An RC4 or AES-128 key is made from the limits, so new limits need a new lock, AES-256. It
    keeps the password to open, found from the owner password when that opened the file. The
    owner password is new: it is made from the password to open."""
    path, opening, owner, opened_with = _locked(tmp_path, kind)
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    vdoc.set_limits(NEW_LIMITS)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)

    assert lock_entries(out)["R"] == "6"
    _assert_opens(out, opening, NEW_LIMITS)
    with fitz.open(out) as doc:
        assert not doc.authenticate(owner) & 4, "a new lock kept an owner password it cannot know"
    assert _pypdf_limits(out, opening, caplog) == limits_value(NEW_LIMITS)


def test_limits_removed_from_a_file_with_a_password_keep_both_passwords(tmp_path, caplog):
    path, opening, owner, _ = _locked(tmp_path, "aes256-opened-with-the-opening-password")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opening))
    vdoc.set_limits(-1)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out)["O"] == lock_entries(path)["O"]
    assert lock_entries(out)["P"] == "-4", "/P has its lowest two bits set"
    _assert_opens(out, opening, -1)
    with fitz.open(out) as doc:
        assert doc.authenticate(owner) & 4
    assert _pypdf_limits(out, opening, caplog) == -1


@pytest.mark.parametrize("kind", ["aes256-opens-freely", "aes256-revision-5-opens-freely",
                                  "rc4-opens-freely"])
def test_a_file_with_no_password_and_no_limits_gets_no_lock(tmp_path, kind):
    """Nothing is left to lock, so nothing is (M202.2)."""
    path, _opening, _owner, _ = _locked(tmp_path, kind)
    vdoc = VirtualDocument.from_path(path)
    vdoc.set_limits(-1)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out) == {}


def test_a_file_with_no_lock_can_get_limits_and_still_open_freely(tmp_path, a_pdf, caplog):
    """The owner, 2026-12-06: "I should be able to set/change/remove limits on document … without
    specifying a password if the document is unencrypted"."""
    vdoc = VirtualDocument.from_path(a_pdf)
    vdoc.set_limits(NEW_LIMITS)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out)["R"] == "6"
    _assert_opens(out, None, NEW_LIMITS)
    assert _pypdf_limits(out, None, caplog) == limits_value(NEW_LIMITS)


def test_an_extract_takes_the_new_limits(tmp_path):
    """Selected Pages writes the lock a save would (M202.1), new limits included."""
    path, opening, owner, opened_with = _locked(tmp_path, "aes256-opened-with-the-owner-password")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    vdoc.set_limits(NEW_LIMITS)
    out = str(tmp_path / "out.pdf")
    export.export_selected_pages(vdoc, [0], out)
    assert lock_entries(out)["U"] == lock_entries(path)["U"]
    _assert_opens(out, opening, NEW_LIMITS)


@pytest.mark.parametrize("change", ["limits", "password"])
def test_new_limits_allow_screen_readers(tmp_path, change):
    """The owner, 2026-12-08: limits KlarPDF writes always allow screen readers. The standard no
    longer lets a file deny them, and M54 never offered to. A save that keeps the file's lock
    unchanged keeps its own setting (``tests/test_lock_kept.py``)."""
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening="openpw",
                            owner="ownerpw", limits=int(fitz.PDF_PERM_PRINT))
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("openpw"))
    assert not vdoc.permissions & fitz.PDF_PERM_ACCESSIBILITY
    if change == "limits":
        vdoc.set_limits(int(fitz.PDF_PERM_PRINT | fitz.PDF_PERM_COPY))
    else:
        vdoc.set_opening_password("newpw")
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    written = int(lock_entries(out)["P"])
    assert written & fitz.PDF_PERM_ACCESSIBILITY, "new limits deny screen readers"
    assert written & fitz.PDF_PERM_PRINT


def test_an_unchanged_lock_keeps_its_screen_reader_limit(tmp_path):
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening="openpw",
                            owner="ownerpw", limits=int(fitz.PDF_PERM_PRINT))
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("openpw"))
    vdoc.rotate_pages([0], 90)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out) == lock_entries(path)


# ---- the opening password ------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["aes256-opened-with-the-opening-password",
                                  "rc4-opened-with-the-owner-password"])
def test_removing_the_password_keeps_the_limits(tmp_path, kind, caplog):
    """The owner, 2026-12-06: "it should be possible to add/remove/change both or only one"."""
    path, _opening, _owner, opened_with = _locked(tmp_path, kind)
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    vdoc.set_opening_password(None)
    assert vdoc.password is None
    assert vdoc.permissions == limits_value(LOCK_LIMITS)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    _assert_opens(out, None, LOCK_LIMITS)
    assert _pypdf_limits(out, None, caplog) == limits_value(LOCK_LIMITS)


def test_a_new_password_keeps_the_limits(tmp_path, caplog):
    path, _opening, _owner, opened_with = _locked(tmp_path, "aes256-opened-with-the-owner-password")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    vdoc.set_opening_password("newpw")
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    _assert_opens(out, "newpw", LOCK_LIMITS)
    with fitz.open(out) as doc:
        assert not doc.authenticate("openpw")
    assert _pypdf_limits(out, "newpw", caplog) == limits_value(LOCK_LIMITS)


def test_an_owner_password_the_lock_cannot_hold_is_reported(tmp_path):
    """An RC4 lock keeps the password to open encrypted with a key made from the owner password, in
    PDF's own single-byte encoding. KlarPDF reads that encoding as Latin-1, so an owner password
    with a character outside it cannot give the password to open back. The save refuses and says
    what to do, rather than writing a file whose password to open has changed."""
    path = write_locked_pdf(str(tmp_path / "euro.pdf"), method=RC4, opening="openpw",
                            owner="own€r")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("own€r"))
    vdoc.set_limits(NEW_LIMITS)
    with pytest.raises(ValueError, match="Open the file with its password to open"):
        PyMuPDFEngine().materialize(vdoc, str(tmp_path / "out.pdf"))


def test_an_aes_128_lock_without_a_key_length_keeps_its_password_to_open(tmp_path):
    """TC-053, P2: the standard makes ``/Length`` optional in an AES-128 lock, whose key is 128
    bits. Read as 40 bits when it was missing, the password to open came out wrong and the save
    stopped. Each length is now tried, and the answer checked by opening the file."""
    import re

    path = write_locked_pdf(str(tmp_path / "a128.pdf"), method=AES128, opening="openpw",
                            owner="ownerpw")
    data = pathlib.Path(path).read_bytes()
    found = re.compile(rb"/Length\s*128").search(data, data.rindex(b"/Filter/Standard"))
    pathlib.Path(path).write_bytes(
        data[: found.start()] + b" " * (found.end() - found.start()) + data[found.end():]
    )
    with fitz.open(path) as doc:
        assert doc.xref_get_key(-1, "Encrypt/Length")[0] == "null"
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("ownerpw"))
    vdoc.set_limits(NEW_LIMITS)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    _assert_opens(out, "openpw", NEW_LIMITS)


@pytest.mark.parametrize("given, accepted", [("openpw", True), ("ownerpw", True), ("other", False)])
def test_either_password_counts_as_the_current_one(tmp_path, given, accepted):
    """The window asks for the current password before it changes or removes it. A file opened
    with one of its two passwords accepts the other too."""
    path, _opening, _owner, opened_with = _locked(tmp_path, "aes256-opened-with-the-owner-password")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    assert vdoc.is_password(given) is accepted
    vdoc.set_opening_password("newpw")
    assert vdoc.is_password("newpw")
    assert not vdoc.is_password(given)


def test_a_revert_drops_a_staged_change(tmp_path):
    """Revert reloads the file, and the file's lock is the baseline again."""
    path, _opening, _owner, opened_with = _locked(tmp_path, "aes256-opened-with-the-opening-password")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    vdoc.set_opening_password(None)
    vdoc.set_limits(NEW_LIMITS)
    assert vdoc.lock_changed()
    vdoc.reload_from_file(path)
    assert not vdoc.lock_changed()
    assert vdoc.password == "openpw"
    assert vdoc.permissions == limits_value(LOCK_LIMITS)
