"""M202 through the bridge: every write tool keeps the file's passwords and limits.

The model's side is ``tests/test_lock_kept.py``, which says why the lock was lost and how it is
kept. Here every write tool runs as a client calls it, through the server, on a file with two
passwords opened with each of them and on a file that opens freely but has an owner password.

#538 is here too: ``redact_text`` and ``redact_regions`` passed every password to Poppler as the
opening password, so the owner password, or any password for a file that opens freely, stopped
them with Poppler's own error.
"""

from __future__ import annotations

import os
import shutil

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge import redaction
from tests.conftest import lock_entries, write_locked_pdf
from tests.test_mcp_server import call, payload

AES256, RC4 = fitz.PDF_ENCRYPT_AES_256, fitz.PDF_ENCRYPT_RC4_128

needs_poppler = pytest.mark.skipif(
    shutil.which("pdftotext") is None, reason="Poppler pdftotext not installed"
)

#: (method, opening password, owner password, the password the tool is given)
KINDS = {
    "aes256-opening-password": (AES256, "openpw", "ownerpw", "openpw"),
    "aes256-owner-password": (AES256, "openpw", "ownerpw", "ownerpw"),
    "aes256-opens-freely": (AES256, None, "ownerpw", None),
    "rc4-owner-password": (RC4, "openpw", "ownerpw", "ownerpw"),
}

#: Each write tool, called on ``path`` with ``password``, writing ``out``.
TOOLS = {
    "rotate": lambda path, out, pw: payload("rotate", path=path, degrees=90, out=out, password=pw),
    "reorder": lambda path, out, pw: payload("reorder", path=path, order=[3, 1, 2], out=out,
                                             password=pw),
    "delete_pages": lambda path, out, pw: payload("delete_pages", path=path, pages=[2], out=out,
                                                  password=pw),
    "extract_pages": lambda path, out, pw: payload("extract_pages", path=path, pages=[1, 3],
                                                   out=out, password=pw),
    "flatten": lambda path, out, pw: payload("flatten", path=path, out=out, password=pw),
    "fill_form": lambda path, out, pw: payload("fill_form", path=path, values={"field1": "Ann"},
                                               out=out, password=pw),
    "set_outline": lambda path, out, pw: payload(
        "set_outline", path=path, entries=[{"level": 1, "title": "Start", "page": 1}], replace_outline=True, out=out,
        password=pw),
    "annotate": lambda path, out, pw: payload(
        "annotate", path=path, marks=[{"type": "highlight", "page": 1,
                                       "boxes": [[72, 88, 200, 104]]}], out=out, password=pw),
    "redact_text": lambda path, out, pw: payload("redact_text", path=path, query="Uniqueword2",
                                                 out=out, password=pw),
    "redact_regions": lambda path, out, pw: payload(
        "redact_regions", path=path, regions=[{"page": 1, "boxes": [[72, 85, 250, 105]]}],
        out=out, password=pw),
}


def _assert_lock_kept(original, copy, opening, owner):
    assert lock_entries(copy) == lock_entries(original), "the copy's lock is not the original's"
    with fitz.open(copy) as doc:
        assert bool(doc.needs_pass) == (opening is not None)
        if opening is not None:
            assert doc.authenticate(opening) & 2, "the opening password no longer opens the copy"
    with fitz.open(copy) as doc:
        assert doc.authenticate(owner) & 4, "the owner password is no longer the owner password"


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("tool", TOOLS)
def test_every_write_tool_keeps_the_lock(tmp_path, kind, tool):
    """#534, #538, #539, #541 and #542, and the tools that already kept it, so none falls back."""
    if tool.startswith("redact") and shutil.which("pdftotext") is None:
        pytest.skip("Poppler pdftotext not installed")
    method, opening, owner, given = KINDS[kind]
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=method, opening=opening,
                            owner=owner)
    out = str(tmp_path / "out.pdf")
    TOOLS[tool](path, out, given)
    _assert_lock_kept(path, out, opening, owner)


@pytest.mark.parametrize("kind", KINDS)
def test_split_keeps_the_lock_in_every_part(tmp_path, kind):
    """#542. Each part opened for anyone, with every permission."""
    method, opening, owner, given = KINDS[kind]
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=method, opening=opening,
                            owner=owner)
    parts_dir = tmp_path / "parts"
    parts_dir.mkdir()
    reply = payload("split", path=path, out_dir=str(parts_dir), ranges=["1", "2-3"], password=given)
    assert reply["count"] == 2
    for part in reply["parts"]:
        _assert_lock_kept(path, part["out"], opening, owner)


def test_merge_ignores_the_other_files_locks(tmp_path, a_pdf):
    """The first file's lock is the output's, and the other files' limits are not kept (the owner,
    2026-12-07): here the first file has no lock, so the output has none."""
    limited = write_locked_pdf(str(tmp_path / "limited.pdf"), method=AES256, opening=None,
                               owner="ownerpw")
    out = str(tmp_path / "merged.pdf")
    payload("merge", paths=[a_pdf, limited], out=out)
    assert lock_entries(out) == {}


def test_merge_warns_when_a_later_files_limits_are_not_kept(tmp_path, a_pdf):
    """The owner, 2026-12-07: merge, and warn. A later file that opens freely but limits copying
    and changes loses those limits in the merged file, and the reply names it and them."""
    limited = write_locked_pdf(str(tmp_path / "limited.pdf"), method=AES256, opening=None,
                               owner="ownerpw")
    out = str(tmp_path / "merged.pdf")
    reply = payload("merge", paths=[a_pdf, limited, limited], out=out)
    assert len(reply["warnings"]) == 1, "a file named twice is warned about once"
    warning = reply["warnings"][0]
    assert warning.startswith(f"{limited} does not allow modify, copy, annotate, fill_forms, ")
    assert "print," not in warning and "accessibility" not in warning

    # The first file has the same limits, or a later file has none: nothing is dropped.
    same = write_locked_pdf(str(tmp_path / "same.pdf"), method=RC4, opening=None, owner="other")
    out2 = str(tmp_path / "merged2.pdf")
    assert "warnings" not in payload("merge", paths=[limited, a_pdf, same], out=out2)


def test_merge_keeps_the_first_files_lock_over_the_others(tmp_path):
    first = write_locked_pdf(str(tmp_path / "first.pdf"), method=AES256, opening=None,
                             owner="ownerpw")
    second = write_locked_pdf(str(tmp_path / "second.pdf"), method=RC4, opening=None,
                              owner="other",
                              limits=int(fitz.PDF_PERM_COPY | fitz.PDF_PERM_ACCESSIBILITY))
    out = str(tmp_path / "merged.pdf")
    payload("merge", paths=[first, second], out=out)
    _assert_lock_kept(first, out, None, "ownerpw")


def test_merge_keeps_the_first_files_lock(tmp_path, a_pdf):
    """A first file that opens freely but has an owner password and limits gives the output the
    same, as every other write does (M202)."""
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening=None,
                            owner="ownerpw")
    out = str(tmp_path / "merged.pdf")
    payload("merge", paths=[path, a_pdf], out=out)
    _assert_lock_kept(path, out, None, "ownerpw")
    with fitz.open(out) as doc:
        assert doc.page_count == 6


@needs_poppler
@pytest.mark.parametrize(
    "opening, given",
    [("openpw", "ownerpw"), (None, "ownerpw"), (None, "not-a-password-of-this-file")],
    ids=["owner-password", "owner-password-of-a-file-that-opens-freely",
         "any-password-for-a-file-that-opens-freely"],
)
def test_redaction_checks_with_poppler_whichever_password_it_was_given(tmp_path, opening, given):
    """#538. Poppler takes the opening password as ``-upw`` and the owner password as ``-opw``,
    and refuses any password for a file that opens without one. The tools passed every password as
    ``-upw``, so these calls stopped with Poppler's error and wrote nothing. Every other tool
    accepts either password, and ignores one a file does not need."""
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening=opening,
                            owner="ownerpw")
    out = str(tmp_path / "out.pdf")
    reply = payload("redact_text", path=path, query="Uniqueword2", out=out, password=given)
    assert reply["matches"] == 1
    assert reply["cross_engine_verified"] is True
    out2 = str(tmp_path / "out2.pdf")
    reply = payload("redact_regions", path=path, regions=[{"page": 1, "boxes": [[72, 85, 250, 105]]}],
                    out=out2, password=given)
    assert reply["cross_engine_verified"] is True


@pytest.mark.parametrize(
    "opening, given, expected",
    [
        ("openpw", "openpw", ["-upw", "openpw"]),
        ("openpw", "ownerpw", ["-opw", "ownerpw"]),
        ("samepw", "samepw", ["-opw", "samepw"]),
        (None, "ownerpw", []),
        (None, None, []),
    ],
)
def test_poppler_is_given_each_password_under_its_own_name(tmp_path, opening, given, expected):
    """#538, without Poppler: the arguments ``pdftotext`` is called with."""
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening=opening,
                            owner="samepw" if opening == "samepw" else "ownerpw")
    assert redaction._poppler_password(path, given) == expected


def test_merge_names_the_app_for_a_file_that_needs_a_password(tmp_path, a_pdf):
    """Until M202 the refusal said to make an unlocked copy with ``extract_pages``. That copy now
    keeps the lock (#542), so the advice names the app's Password Protection window."""
    from mcp.server.mcpserver.exceptions import ToolError

    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening="openpw",
                            owner="ownerpw")
    out = str(tmp_path / "merged.pdf")
    with pytest.raises(ToolError) as caught:
        call("merge", paths=[a_pdf, path], out=out)
    message = str(caught.value)
    assert "File ▸ Password Protection…" in message
    assert "extract_pages" not in message
    assert not os.path.exists(out)


# ---- the limits are read from the file (#550, M202.2) --------------------------------------------

#: The kinds above, and a file with one password for both, which PyMuPDF reads as the owner's.
LIMIT_KINDS = {**KINDS, "aes256-one-password-for-both": (AES256, "samepw", "samepw", "samepw")}


@pytest.mark.parametrize("kind", LIMIT_KINDS)
def test_get_info_reports_the_limits_written_in_the_file(tmp_path, kind):
    """#550: given the owner password, ``get_info`` reported every permission as ``true``, because
    it read what the password allows. ``permissions`` describes the file, as ``encrypted`` does.
    The files allow printing and screen readers only (``LOCK_LIMITS``)."""
    method, opening, owner, given = LIMIT_KINDS[kind]
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=method, opening=opening,
                            owner=owner)
    permissions = payload("get_info", path=path, password=given)["permissions"]
    assert permissions == {
        "print": True, "modify": False, "copy": False, "annotate": False, "fill_forms": False,
        "accessibility": True, "assemble": False, "print_high_quality": False,
    }


def test_annotate_names_the_files_limit_whichever_password_it_was_given(tmp_path):
    """The same read, through the other tool that reports the limits: ``annotate`` warns when the
    file asks readers not to annotate it (M113.3). Given the owner password, it said nothing."""
    path = write_locked_pdf(str(tmp_path / "locked.pdf"), method=AES256, opening="openpw",
                            owner="ownerpw")
    reply = TOOLS["annotate"](path, str(tmp_path / "out.pdf"), "ownerpw")
    assert any("not to annotate" in warning for warning in reply.get("warnings", []))
