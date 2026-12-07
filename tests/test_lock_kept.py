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
        export.export_flattened_pdf(vdoc, out)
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
    vdoc.set_encryption("newpw", vdoc.permissions)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    with fitz.open(out) as doc:
        assert doc.authenticate("newpw")
        assert doc.metadata["encryption"] == "Standard V5 R6 256-bit AES"
    entries = lock_entries(out)
    assert (entries["V"], entries["R"], entries["Length"]) == ("5", "6", "256")


def test_a_removed_password_stays_removed(tmp_path):
    """Keeping the lock is what happens when the reader asked for nothing. Remove Password in the
    Password Protection window still writes a copy with no lock, on the rebuild too."""
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening="openpw",
                            owner="ownerpw")
    vdoc = VirtualDocument.from_path(path, password_provider=_provider("openpw"))
    vdoc.set_encryption(None)
    vdoc.move_pages([2], 0)
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out) == {}
    with fitz.open(out) as doc:
        assert not doc.needs_pass
        assert doc.page_count == 3


# ---- pages from several files (M202, the owner's decisions of 2026-12-07) ----------------------

#: Printing allowed, copying not. And copying allowed, printing not. Together: neither.
NO_COPY = int(fitz.PDF_PERM_PRINT | fitz.PDF_PERM_ACCESSIBILITY)
NO_PRINT = int(fitz.PDF_PERM_COPY | fitz.PDF_PERM_ACCESSIBILITY)


def _p(flags: int) -> str:
    """How ``/P`` reads for permission ``flags``: the reserved bits set (ISO 32000-1, Table 22)."""
    return str(-4096 | 0xC0 | flags)


def _plain(tmp_path, name="plain.pdf") -> str:
    path = str(tmp_path / name)
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "Plain page", fontsize=12)
    doc.save(path)
    doc.close()
    return path


def _merge(first, others, out, provider=None):
    """What the bridge's `merge` and the app's Insert Pages do: pages of `others` after `first`'s."""
    vdoc = VirtualDocument.from_path(first, password_provider=provider)
    for other in others:
        source = vdoc.open_source(other)
        vdoc.append_pages(vdoc.source_pages(source))
    PyMuPDFEngine().materialize(vdoc, out)
    return vdoc


def test_a_merge_keeps_the_lock_of_the_file_that_has_every_limit(tmp_path):
    """The owner: "the limits on merged file should be a superset of the limits on the files being
    merged." When one file's limits are all of them, its lock is kept, owner password included,
    wherever the file is in the list."""
    limited = write_locked_pdf(str(tmp_path / "limited.pdf"), method=AES256, opening=None,
                               owner="ownerpw")
    out = str(tmp_path / "out.pdf")
    _merge(_plain(tmp_path), [limited], out)
    assert lock_entries(out) == lock_entries(limited)
    with fitz.open(out) as doc:
        assert not doc.needs_pass
        assert doc.authenticate("ownerpw") & 4


def test_a_merge_has_every_limit_of_its_files(tmp_path):
    """One file forbids copying and the other forbids printing: the merged file forbids both. No
    file's lock has both limits, so the save writes a new one, AES-256 revision 6, that opens
    without a password. Its owner password is new and random: a lock with new limits needs one."""
    no_copy = write_locked_pdf(str(tmp_path / "no_copy.pdf"), method=AES256, opening=None,
                               owner="ownerpw", limits=NO_COPY)
    no_print = write_locked_pdf(str(tmp_path / "no_print.pdf"), method=RC4, opening=None,
                                owner="ownerpw", limits=NO_PRINT)
    out = str(tmp_path / "out.pdf")
    vdoc = _merge(no_copy, [no_print], out)
    assert vdoc.permissions == int(_p(fitz.PDF_PERM_ACCESSIBILITY))
    entries = lock_entries(out)
    assert entries["P"] == _p(fitz.PDF_PERM_ACCESSIBILITY)
    assert (entries["V"], entries["R"]) == ("5", "6")
    with fitz.open(out) as doc:
        assert not doc.needs_pass
        assert not doc.permissions & (fitz.PDF_PERM_COPY | fitz.PDF_PERM_PRINT)
        assert doc.page_count == 6


def test_a_merge_of_files_with_no_limits_has_no_lock(tmp_path):
    out = str(tmp_path / "out.pdf")
    _merge(_plain(tmp_path), [_plain(tmp_path, "second.pdf")], out)
    assert lock_entries(out) == {}


def test_pages_with_limits_into_a_file_with_a_password(tmp_path):
    """The file's opening password stays the one the saved file needs, and the added pages' limits
    are added to it. The owner password is new: a new lock cannot keep the old one (M202.2 can,
    for an AES-256 file)."""
    locked = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening="openpw",
                              owner="ownerpw", limits=NO_PRINT)
    limited = write_locked_pdf(str(tmp_path / "limited.pdf"), method=AES256, opening=None,
                               owner="other", limits=NO_COPY)
    out = str(tmp_path / "out.pdf")
    _merge(locked, [limited], out, provider=_provider("openpw"))
    assert lock_entries(out)["P"] == _p(fitz.PDF_PERM_ACCESSIBILITY)
    with fitz.open(out) as doc:
        assert doc.needs_pass
        assert doc.authenticate("openpw") & 2
        assert not doc.permissions & (fitz.PDF_PERM_COPY | fitz.PDF_PERM_PRINT)


def test_pages_from_another_window_bring_their_lock(tmp_path):
    """A page copied from another window is registered with its file's lock (`SourceLock`), so a
    save keeps its limits and its owner password, as for a file inserted from disk."""
    limited = write_locked_pdf(str(tmp_path / "limited.pdf"), method=AES256, opening=None,
                               owner="ownerpw")
    other = VirtualDocument.from_path(limited)
    ref = other.ordered[0]
    vdoc = VirtualDocument.from_path(_plain(tmp_path))
    vdoc.register_source(ref.source_id, other.sources[ref.source_id],
                         other.source_lock(ref.source_id))
    vdoc.insert_pages(1, [ref])
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert lock_entries(out) == lock_entries(limited)


def test_a_staged_change_of_lock_wins_over_the_added_limits(tmp_path):
    """The reader's choice in the Password Protection window is what the save writes."""
    limited = write_locked_pdf(str(tmp_path / "limited.pdf"), method=AES256, opening=None,
                               owner="ownerpw")
    vdoc = VirtualDocument.from_path(_plain(tmp_path))
    vdoc.append_pages(vdoc.source_pages(vdoc.open_source(limited)))
    assert vdoc.permissions == int(_p(LOCK_LIMITS))
    vdoc.set_encryption("newpw", -1)
    assert vdoc.permissions == -1
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    with fitz.open(out) as doc:
        assert doc.authenticate("newpw")
        assert doc.permissions & fitz.PDF_PERM_COPY


def test_pages_from_a_file_with_a_password_need_a_file_with_one(tmp_path):
    """The owner, 2026-12-07: "Merging a password protected file into a passwordless file should
    not be allowed. User need to open the password protected file and merge the passwordless file
    into it." A password staged in the Password Protection window counts."""
    from klarpdf.model.virtual_document import SourceLock

    protected = SourceLock(needs_password=True)
    plain = VirtualDocument.from_path(_plain(tmp_path))
    refusal = plain.refusal_for_pages_from(protected, "secret.pdf", whole_file=True)
    assert refusal is not None
    assert "open “secret.pdf” and add this file's pages to it" in refusal
    assert plain.refusal_for_pages_from(SourceLock(limits=NO_COPY), "limited.pdf",
                                        whole_file=True) is None
    plain.set_encryption("newpw")
    assert plain.refusal_for_pages_from(protected, "secret.pdf", whole_file=True) is None

    locked = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening="openpw",
                              owner="ownerpw")
    with_password = VirtualDocument.from_path(locked, password_provider=_provider("openpw"))
    assert with_password.refusal_for_pages_from(protected, "secret.pdf", whole_file=True) is None


def test_single_pages_from_a_file_with_a_password_come_in(tmp_path):
    """The owner, 2026-12-07: "dragging individual pages from a password protected file into a
    passwsord free file should still be supported". The saved file opens without a password, as
    the file they went into does, and has the limits of the file they came from."""
    protected = write_locked_pdf(str(tmp_path / "protected.pdf"), method=AES256,
                                 opening="openpw", owner="ownerpw", limits=NO_COPY)
    source = VirtualDocument.from_path(protected, password_provider=_provider("openpw"))
    ref = source.ordered[1]
    lock = source.source_lock(ref.source_id)
    plain = VirtualDocument.from_path(_plain(tmp_path))
    assert plain.refusal_for_pages_from(lock, "protected.pdf", whole_file=False) is None
    plain.register_source(ref.source_id, source.sources[ref.source_id], lock)
    plain.insert_pages(1, [ref])
    out = str(tmp_path / "out.pdf")
    PyMuPDFEngine().materialize(plain, out)
    with fitz.open(out) as doc:
        assert not doc.needs_pass, "the saved file needs the other file's password"
        assert "Uniqueword2" in doc[1].get_text()
        assert not doc.permissions & fitz.PDF_PERM_COPY
        assert doc.permissions & fitz.PDF_PERM_PRINT
        assert not doc.authenticate("ownerpw"), "the other file's owner password came too"


def test_new_limits_need_the_opening_password(tmp_path):
    """Opened with its owner password, a file's opening password is not known, and new limits
    need a new lock with it. So pages that add limits are refused there; pages that add none are
    not."""
    from klarpdf.model.virtual_document import SourceLock

    locked = write_locked_pdf(str(tmp_path / "locked.pdf"), method=RC4, opening="openpw",
                              owner="ownerpw", limits=NO_PRINT)
    as_owner = VirtualDocument.from_path(locked, password_provider=_provider("ownerpw"))
    for whole_file in (True, False):
        refusal = as_owner.refusal_for_pages_from(SourceLock(limits=NO_COPY), "limited.pdf",
                                                  whole_file=whole_file)
        assert refusal is not None and "opened with its owner password" in refusal
    assert as_owner.refusal_for_pages_from(SourceLock(), "plain.pdf", whole_file=True) is None
    as_opener = VirtualDocument.from_path(locked, password_provider=_provider("openpw"))
    assert as_opener.refusal_for_pages_from(SourceLock(limits=NO_COPY), "limited.pdf",
                                            whole_file=True) is None
