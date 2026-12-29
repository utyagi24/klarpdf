"""M202: every save and export keeps the file's lock, its passwords and its limits.

A lock is a file's encryption. A file can have two passwords: the opening password opens it, and
the owner password also lifts its limits on printing, copying and changes. A file can also open
freely and still have an owner password and limits.

Before M202 a save rebuilt the lock from the password that opened the file, which lost the owner
password (#534) and, on a file with one password for both, the limits (#543). A save that changed
the page set, and the Flattened, Selected Pages and Reduced Size exports, wrote no lock at all
(#539, #540, #541). Now a save that keeps the lock writes from the origin's own file with
``PDF_ENCRYPT_KEEP`` (``docs/milestones/M202.md``).

The check is the strongest one available: the copy's encryption dictionary holds the same entries
as the original's. ``O`` and ``U`` check the two passwords and ``P`` holds the limits, so the same
entries mean the same passwords and the same limits. Each test also opens the copy with them.
The bridge's side is ``tests/test_mcp_lock_kept.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model import export
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.virtual_document import PageRef, VirtualDocument
from tests.built_pdf import flatten_to
from tests.conftest import LOCK_LIMITS, lock_entries, write_idless_pdf, write_locked_pdf

AES256, AES128, RC4 = fitz.PDF_ENCRYPT_AES_256, fitz.PDF_ENCRYPT_AES_128, fitz.PDF_ENCRYPT_RC4_128

#: (method, opening password, owner password, the password the file is opened with)
KINDS = {
    "aes256-two-passwords-opened-with-the-opening-one": (AES256, "openpw", "ownerpw", "openpw"),
    "aes256-two-passwords-opened-with-the-owner-one": (AES256, "openpw", "ownerpw", "ownerpw"),
    "aes256-opens-freely": (AES256, None, "ownerpw", None),
    "aes256-one-password-for-both": (AES256, "samepw", "samepw", "samepw"),
    "aes128-two-passwords": (AES128, "openpw", "ownerpw", "openpw"),
    "rc4-two-passwords-opened-with-the-owner-one": (RC4, "openpw", "ownerpw", "ownerpw"),
    "rc4-opens-freely": (RC4, None, "ownerpw", None),
}


def _provider(password):
    return (lambda _path, retry: None if retry else password) if password else None


def _other_pdf(tmp_path) -> str:
    path = str(tmp_path / "other.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "Other page", fontsize=12)
    doc.save(path)
    doc.close()
    return path


def _save(op, vdoc, out, tmp_path):
    """Run one of the app's save or export paths, as `MainWindow` calls it."""
    engine = PyMuPDFEngine()
    if op == "rotate":                  # the page set is unchanged: a copy of the origin
        vdoc.rotate_pages([0], 90)
        engine.materialize(vdoc, out)
    elif op == "move":                  # the page set changed: a rebuild
        vdoc.move_pages([2], 0)
        engine.materialize(vdoc, out)
    elif op == "delete":
        vdoc.delete_pages([1])
        engine.materialize(vdoc, out)
    elif op == "insert":
        source = vdoc.open_source(_other_pdf(tmp_path))
        vdoc.insert_pages(1, [PageRef(source, 0)])
        engine.materialize(vdoc, out)
    elif op == "export-flattened":
        flatten_to(vdoc, out)
    elif op == "export-selected-pages":
        export.export_selected_pages(vdoc, [0, 2], out)
    elif op == "export-reduced-size":
        export.export_reduced_pdf(vdoc, out, 72, 50)
    else:
        raise AssertionError(op)


def _assert_lock_kept(original, copy, opening, owner):
    assert lock_entries(copy) == lock_entries(original), "the copy's lock is not the original's"
    with fitz.open(copy) as doc:
        if opening is None:
            assert not doc.needs_pass, "a file that opened freely now needs a password"
            assert not doc.permissions & fitz.PDF_PERM_COPY, "the copy lost its limits"
            assert doc.permissions & fitz.PDF_PERM_PRINT, "the copy lost a permission"
        else:
            assert doc.needs_pass
            assert doc.authenticate(opening) & 2, "the opening password no longer opens the copy"
            if opening != owner:
                assert not doc.permissions & fitz.PDF_PERM_COPY, "the opening password lifts a limit"
    with fitz.open(copy) as doc:
        assert doc.authenticate(owner) & 4, "the owner password is no longer the owner password"


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "op",
    ["rotate", "move", "delete", "insert", "export-flattened", "export-selected-pages",
     "export-reduced-size"],
)
def test_every_save_and_export_keeps_the_lock(tmp_path, kind, op):
    """#534, #539, #540, #541 and #543, on every route a save or an export takes."""
    method, opening, owner, opened_with = KINDS[kind]
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=method, opening=opening,
                            owner=owner)
    vdoc = VirtualDocument.from_path(path, password_provider=_provider(opened_with))
    out = str(tmp_path / "out.pdf")
    _save(op, vdoc, out, tmp_path)
    _assert_lock_kept(path, out, opening, owner)


def test_a_file_with_one_password_for_both_keeps_its_limits(tmp_path):
    """#543. PyMuPDF reads such a password as the owner's, so the save wrote the copy with no
    limits: ``/P`` -3388 became -4, and Poppler listed copying and changes as allowed."""
    path = write_locked_pdf(str(tmp_path / "same.pdf"), method=AES256, opening="samepw",
                            owner="samepw")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("samepw"))
    vdoc.rotate_pages([0], 90)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out)["P"] == str(LOCK_LIMITS | -4096 | 0xC0) == "-3388"


def test_a_rebuild_of_a_file_with_no_id_keeps_its_lock(tmp_path):
    """An RC4 or AES-128 key is made from the first element of ``/ID``, and a file with none was
    keyed on an empty one (M161). A rebuild writes inside a copy of the file, which needs the same
    pin as every other copy, or the output opens for nobody."""
    path = write_idless_pdf(str(tmp_path / "noid.pdf"), ["One", "Two", "Three"],
                            encryption=fitz.PDF_ENCRYPT_RC4_128)
    vdoc = VirtualDocument.from_path(path)
    vdoc.move_pages([2], 0)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    with fitz.open(out) as doc:
        assert not doc.needs_pass
        assert [page.get_text().strip() for page in doc] == ["Three", "One", "Two"]
        assert doc.metadata["encryption"]
        assert doc.authenticate("owner") & 4


def _every_object(path, password):
    """Every object of ``path``, unlocked and with its streams decoded, as one byte string."""
    with fitz.open(path) as doc:
        if doc.needs_pass:
            assert doc.authenticate(password)
        parts = []
        for xref in range(1, doc.xref_length()):
            parts.append(doc.xref_object(xref).encode("latin-1", "replace"))
            if doc.xref_is_stream(xref):
                parts.append(doc.xref_stream(xref) or b"")
        return b"\n".join(parts)


@pytest.mark.parametrize("method", [AES256, RC4])
def test_a_deleted_page_leaves_nothing_in_a_rebuild_that_keeps_the_lock(tmp_path, method):
    """A rebuild that keeps the lock starts from a copy of the old file with its pages removed.
    The old file's outline, form and names would keep the removed pages' objects alive, so the
    catalog is cut back to what a new document has. A deleted page's note, form value and
    bookmark must be in no object of the output."""
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=method, opening="openpw",
                            owner="ownerpw")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("openpw"))
    vdoc.delete_pages([1])
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    everything = _every_object(out, "openpw")
    for gone in (b"Secretnote2", b"Secretvalue2", b"field2", b"Chapter 2"):
        assert gone not in everything, f"{gone!r} from the deleted page is still in the file"
    for kept in (b"Secretnote1", b"Secretnote3", b"Secretvalue1", b"Secretvalue3"):
        assert kept in everything, f"{kept!r} from a kept page is missing"
    with fitz.open(out) as doc:
        doc.authenticate("openpw")
        assert doc.get_toc() == [[1, "Chapter 1", 1], [1, "Chapter 3", 2]]
        assert sorted(w.field_name for page in doc for w in page.widgets()) == ["field1", "field3"]


def test_a_new_lock_is_aes_256_revision_6(tmp_path):
    """Every new lock is the method of PDF 2.0 (the owner, 2026-12-06), whatever lock the file
    arrived with. Checked here on a file that arrived with RC4: a new opening password set in the
    Password Protection window writes ``Standard V5 R6 256-bit AES``."""
    path = write_locked_pdf(str(tmp_path / "rc4.pdf"), method=RC4, opening="openpw",
                            owner="ownerpw")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("openpw"))
    vdoc.set_opening_password("newpw")
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    with fitz.open(out) as doc:
        assert doc.authenticate("newpw")
        assert doc.metadata["encryption"] == "Standard V5 R6 256-bit AES"
    entries = lock_entries(out)
    assert (entries["V"], entries["R"], entries["Length"]) == ("5", "6", "256")


def test_a_removed_password_stays_removed(tmp_path):
    """Keeping the lock is what happens when the reader asked for nothing. Removing the password
    and the limits in the Password Protection window still writes a copy with no lock, on the
    rebuild too. Removing the password alone keeps the limits (M202.2): see
    ``tests/test_lock_changed.py``."""
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening="openpw",
                            owner="ownerpw")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("openpw"))
    vdoc.set_opening_password(None)
    vdoc.set_limits(-1)
    vdoc.move_pages([2], 0)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out) == {}
    with fitz.open(out) as doc:
        assert not doc.needs_pass
        assert doc.page_count == 3


# ---- pages from other files (the owner, 2026-12-07) ---------------------------------------------
#
# "opening password, owner passowrd and limits of file A should take precedence and be preserved
# and all three from the file B be ignored." File A is the one the pages go into.

NO_COPY = int(fitz.PDF_PERM_PRINT | fitz.PDF_PERM_ACCESSIBILITY)
NO_PRINT = int(fitz.PDF_PERM_COPY | fitz.PDF_PERM_ACCESSIBILITY)


def _plain(tmp_path, name="plain.pdf") -> str:
    path = str(tmp_path / name)
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "Plain page", fontsize=12)
    doc.save(path)
    doc.close()
    return path


def _insert(target, opened_with, other, other_password, out):
    """What Insert Pages from PDF does: the other file's pages after the target's."""
    vdoc = VirtualDocument.from_path(target, password_provider=_provider(opened_with))
    source = vdoc.open_source(other, _provider(other_password))
    vdoc.append_pages(vdoc.source_pages(source))
    PyMuPDFEngine().materialize(vdoc, out)
    return vdoc


@pytest.mark.parametrize("opened_with", ["openpw", "ownerpw"])
@pytest.mark.parametrize(
    "other_opening, other_limits",
    [(None, -1), (None, NO_PRINT), ("otherpw", NO_PRINT)],
    ids=["other-plain", "other-has-limits", "other-needs-a-password"],
)
def test_inserted_pages_take_the_lock_of_the_file_they_go_into(
    tmp_path, opened_with, other_opening, other_limits
):
    """The saved file has the target's opening password, owner password and limits, and nothing
    of the other file's lock, whichever of the target's passwords opened it."""
    target = write_locked_pdf(str(tmp_path / "a.pdf"), method=AES256, opening="openpw",
                              owner="ownerpw", limits=NO_COPY)
    other = write_locked_pdf(str(tmp_path / "b.pdf"), method=RC4, opening=other_opening,
                             owner="otherowner", limits=other_limits)
    out = str(tmp_path / "out.pdf")
    vdoc = _insert(target, opened_with, other, other_opening, out)
    assert vdoc.page_count == 6
    _assert_lock_kept(target, out, "openpw", "ownerpw")
    with fitz.open(out) as doc:
        assert not doc.authenticate("otherpw") and not doc.authenticate("otherowner")


def test_a_file_that_needs_a_password_goes_into_one_that_does_not(tmp_path):
    """The owner, 2026-12-07: its password is asked for when it is merged in, and nothing is
    refused. The saved file opens without a password, as the target does, and has no limits."""
    other = write_locked_pdf(str(tmp_path / "b.pdf"), method=AES256, opening="otherpw",
                             owner="otherowner", limits=NO_PRINT)
    out = str(tmp_path / "out.pdf")
    _insert(_plain(tmp_path), None, other, "otherpw", out)
    assert lock_entries(out) == {}
    with fitz.open(out) as doc:
        assert doc.page_count == 4
        assert "Uniqueword1" in doc[1].get_text()


def test_pages_from_another_window_take_the_lock_of_the_file_they_go_into(tmp_path):
    """A page dragged or pasted from a window holding a file with limits: the saved file keeps the
    target's lock, here none."""
    other = VirtualDocument.from_path(
        write_locked_pdf(str(tmp_path / "b.pdf"), method=AES256, opening=None, owner="x")
    )
    ref = other.ordered[0]
    vdoc = VirtualDocument.from_path(_plain(tmp_path))
    vdoc.register_source(ref.source_id, other.sources[ref.source_id])
    vdoc.insert_pages(1, [ref])
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out) == {}
