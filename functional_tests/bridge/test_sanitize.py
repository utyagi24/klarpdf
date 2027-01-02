"""The bridge's cases in functional_tests/cases/SANITIZE.md: ``sanitize``."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import pymupdf as fitz
import pytest

from functional_tests import sanitize_expected as expected
from functional_tests.bridge.conftest import Agent
from functional_tests.bridge.redaction import apply, call, mark_text, refused
from functional_tests.bridge.sanitizing import Reply, sanitize
from functional_tests.bridge.test_redact import differences
from functional_tests.conftest import fingerprint
from functional_tests.letters import PASSWORD
from functional_tests.redact_expected import SIGNATURE, Removal, Search, Warned, wrong_warnings
from functional_tests.sanitize_expected import (
    BOOKMARKS,
    KINDS,
    PROPERTIES,
    WORDS_OF,
    Sanitizing,
    wrong_list,
    wrong_pages,
    wrong_second_look,
    wrong_words,
)
from functional_tests.sanitized_file import check_the_rest, wrong_in

CopyPdf = Callable[..., Path]


def searched(agent: Agent, path: Path, searches: Iterable[Search], **settings: Any) -> list[str]:
    """Search for the words of each, and say how the replies differ from the case."""
    return [wrong for search in searches for wrong in differences(agent, path, search, **settings)]


def sanitized(agent: Agent, path: Path, out: Path, one: Sanitizing, **settings: Any) -> tuple[Reply, list[str]]:
    """Look at a file, sanitize it as the case says, and look at the new one. Gives the reply of the second call, and
    all that is wrong. ``settings`` are for every call."""
    before = fingerprint(path)
    look = sanitize(agent, path, **settings)
    assert not look.written, "a call that only looks says that it wrote a file"
    goes = one.goes(look.found)
    reply = sanitize(agent, path, out, goes, **settings, **({"confirm": True} if look.warnings else {}))
    assert reply.written, f"no file was written: {reply.after.text}"
    assert fingerprint(path) == before, "the file given changed"
    again = sanitize(agent, out, **settings)
    return reply, [*wrong_list(look.found, one), *wrong_pages(look.after.not_checked, one),
                   *wrong_words(reply.after, look.found, goes, one),
                   *wrong_second_look(again.found, look.found, goes), *wrong_in(one, path, out, goes)]


@pytest.mark.parametrize(("name", "one"), [
    pytest.param(name, one, marks=pytest.mark.case(name), id=f"{name} {one}")
    for name, several in expected.CASES.items() for one in several])
def test_what_sanitize_removes(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path, name: str, one: Sanitizing) -> None:
    path, out = copy_pdf(one.pdf), tmp_path / "clean.pdf"
    reply, wrong = sanitized(agent, path, out, one)
    wrong += searched(agent, path, one.before) + searched(agent, out, one.after)
    assert not wrong, "\n" + "\n".join(wrong)
    check_the_rest(name, one, path, out, reply.after.removed)
    if one.pdf == "settlement.pdf":
        filled = tmp_path / "filled.pdf"
        call(agent, "fill_form", path=out, out=filled, values={"claimant": "Imogen H. Finch"})
        assert "Imogen H. Finch" in _text(filled, 3)
    elif one.pdf == "inspection.pdf":
        marks = call(agent, "get_annotations", path=out)["annotations"]
        assert sorted(mark["type"] for mark in marks) == [
            "freetext", "freetext", "freetext", "freetext", "highlight", "highlight", "ink", "line"]


def _text(path: Path, page: int) -> str:
    with fitz.open(path) as doc:
        return str(doc[page - 1].get_text())


@pytest.mark.case("SANITIZE-03")
@pytest.mark.parametrize("kind", WORDS_OF)
def test_one_kind_at_a_time(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path, kind: str) -> None:
    one = expected.one_kind(kind)
    path, out = copy_pdf(one.pdf), tmp_path / "clean.pdf"
    look = sanitize(agent, path)
    reply = sanitize(agent, path, out, {kind})
    wrong = wrong_words(reply.after, look.found, {kind}, one) + wrong_in(one, path, out, {kind})
    assert not wrong, "\n" + "\n".join(wrong)
    assert {*reply.after.still} == WORDS_OF.keys() - {kind}


@pytest.mark.case("SANITIZE-15")
def test_a_signed_file(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one = expected.SIGNED
    path, out = copy_pdf(one.pdf), tmp_path / "clean.pdf"
    signed = Removal(one.pdf, warns=(Warned(SIGNATURE, ("Edda Varn",)),), inside=None)
    look = sanitize(agent, path)
    first = sanitize(agent, path, out, one.goes(look.found))
    assert not first.written and "confirm" in first.after.text
    wrong = wrong_warnings(look.warnings, signed) + wrong_warnings(first.warnings, signed)
    reply, more = sanitized(agent, path, out, one)
    assert not (wrong := wrong + more), "\n" + "\n".join(wrong)
    assert reply.after.signed == ("Edda Varn",)
    check_the_rest("SANITIZE-15", one, path, out, reply.after.removed)


@pytest.mark.case("SANITIZE-16")
def test_a_file_with_redaction_marks(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one = expected.WITH_MARKS
    path, marked, out = copy_pdf(one.pdf), tmp_path / "marked.pdf", tmp_path / "clean.pdf"
    mark_text(agent, copy_pdf("settlement.pdf"), "Harkness", out=marked)
    for file, count, settings in ((path, 2, {}), (path, 2, {"out": out, "remove": {PROPERTIES}, "confirm": True}),
                                  (marked, 12, {})):
        refused(tmp_path, f"{count} redaction marks.*apply_redactions", sanitize, agent, file, **settings)
    applied = tmp_path / "applied.pdf"
    apply(agent, path, applied)
    _reply, wrong = sanitized(agent, applied, out, one)
    wrong += searched(agent, out, one.after)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("SANITIZE-17")
def test_a_file_with_a_password(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one, path, out = expected.SETTLEMENT, tmp_path / "locked.pdf", tmp_path / "clean.pdf"
    with fitz.open(copy_pdf(one.pdf)) as doc:
        doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="the owner's", user_pw=PASSWORD,
                 permissions=doc.permissions & ~fitz.PDF_PERM_COPY)
    refused(tmp_path, r"password", sanitize, agent, path)
    _reply, wrong = sanitized(agent, path, out, one, password=PASSWORD)
    assert not wrong, "\n" + "\n".join(wrong)
    with fitz.open(out) as doc:
        assert doc.needs_pass and doc.authenticate(PASSWORD)
        assert not doc.permissions & fitz.PDF_PERM_COPY and doc.permissions & fitz.PDF_PERM_PRINT


@pytest.mark.case("SANITIZE-18")
def test_nothing_to_remove(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one, path = expected.NOTHING_LEFT, copy_pdf("six-pages.pdf")
    first, second = tmp_path / "clean.pdf", tmp_path / "again.pdf"
    _reply, wrong = sanitized(agent, path, first, one)
    look = sanitize(agent, first)
    assert not look.found and "nothing to remove" in look.after.text.lower()
    reply = sanitize(agent, first, second, {PROPERTIES, BOOKMARKS})
    nothing = Sanitizing(first.name)
    wrong += wrong_words(reply.after, [], (), nothing) + wrong_in(nothing, first, second, ())
    assert not wrong, "\n" + "\n".join(wrong)
    check_the_rest("SANITIZE-18", one, path, second, ())


@pytest.mark.case("SANITIZE-22")
def test_calls_that_cannot_be_right(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, there, new = copy_pdf("settlement.pdf"), copy_pdf("six-pages.pdf"), tmp_path / "clean.pdf"
    look = sanitize(agent, path, new)
    assert look.found and "no file was written" in look.after.text.lower()
    all_kinds = "".join(f"(?=.*{kind})" for kind in KINDS)

    def no(says: str, **settings: Any) -> None:
        refused(tmp_path, says, call, agent, "sanitize", path=path, **settings)

    no(f"(?=.*'bookmark'){all_kinds}", remove=["bookmark"], out=new)
    no(r"\bout\b", remove=[BOOKMARKS])
    for overwrite in (False, True):
        no(r"input document.*\bout\b.*another name", remove=[BOOKMARKS], out=path, overwrite=overwrite)
    no("exists.*overwrite", remove=[BOOKMARKS], out=there)
