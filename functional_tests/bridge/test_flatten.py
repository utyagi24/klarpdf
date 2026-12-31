"""The bridge's cases in functional_tests/cases/FLATTEN.md: ``flatten``."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests import flatten_expected as expected
from functional_tests.bridge.conftest import Agent
from functional_tests.bridge.flattening import flatten, wrong_reply
from functional_tests.bridge.redaction import apply, call, mark_text, refused
from functional_tests.bridge.test_redact import differences
from functional_tests.conftest import fingerprint
from functional_tests.flatten_expected import Flattening
from functional_tests.flattened_file import check_the_rest, wrong_in
from functional_tests.letters import PASSWORD
from functional_tests.redact_expected import SIGNATURE, Removal, Search, Warned, wrong_warnings

CopyPdf = Callable[..., Path]


def searched(agent: Agent, path: Path, searches: Iterable[Search]) -> list[str]:
    """Search for the words of each, and say how the replies differ from the case."""
    return [wrong for search in searches for wrong in differences(agent, path, search)]


def what_is_left(agent: Agent, path: Path) -> tuple[list[str], list[str]]:
    """The names of the fields, and the text of the annotations, that the bridge still lists."""
    fields, notes = (call(agent, tool, path=path)[part] for tool, part in (
        ("get_form_fields", "fields"), ("get_annotations", "annotations")))
    return [field["name"] for field in fields], sorted(note["note"] for note in notes)


@pytest.mark.parametrize(("name", "one"), [
    pytest.param(name, one, marks=pytest.mark.case(name), id=f"{name} {one}")
    for name, several in expected.CASES.items() for one in several])
def test_what_flatten_keeps(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path, name: str, one: Flattening) -> None:
    path, out = copy_pdf(one.pdf), tmp_path / "flat.pdf"
    before = fingerprint(path)
    wrong = searched(agent, path, one.before)
    reply = flatten(agent, path, out)
    assert fingerprint(path) == before, "the file given changed"
    wrong += wrong_reply(reply, one.says) + wrong_in(one, path, out) + searched(agent, out, one.after)
    assert not wrong, "\n" + "\n".join(wrong)
    check_the_rest(name, one, path, out)
    if name == "FLATTEN-03":
        assert reply.notes == [(note, [1]) for note in expected.SETTLEMENT_NOTES]
        assert reply.unseen == [("file_note", [3])]
    in_layers = (["price"], ["Tell them after the repair.", "The insurer has not been told"])
    assert what_is_left(agent, out) == {"inspection.pdf": in_layers, "layers.pdf": ([], ["BOXEDWORD", "MUTEDWORD"])
                                        }.get(one.pdf, ([], []))


@pytest.mark.parametrize(("name", "one", "warns"), [
    pytest.param("FLATTEN-10", expected.SIGNED, Warned(SIGNATURE, ("Edda Varn",)),
                 marks=pytest.mark.case("FLATTEN-10"), id="signature")])
def test_a_warning_comes_first(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path, name: str, one: Flattening,
                               warns: Warned) -> None:
    path, out = copy_pdf(one.pdf), tmp_path / "flat.pdf"
    before = fingerprint(path)
    reply = flatten(agent, path, out)
    assert not reply.written and "confirm" in reply.says
    wrong = wrong_warnings(reply.warnings, Removal(one.pdf, warns=(warns,), inside=None))
    wrong += wrong_reply(flatten(agent, path, out, confirm=True), one.says)
    wrong += wrong_in(one, path, out) + searched(agent, out, one.after)
    assert not wrong, "\n" + "\n".join(wrong)
    check_the_rest(name, one, path, out)
    assert fingerprint(path) == before, "the file given changed"


@pytest.mark.case("FLATTEN-08")
def test_a_file_with_marks(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one = expected.WITH_MARKS
    path, marked, out = copy_pdf(one.pdf), tmp_path / "marked.pdf", tmp_path / "flat.pdf"
    mark_text(agent, copy_pdf("settlement.pdf"), "Harkness", out=marked)
    for file, count, settings in ((path, 2, {}), (path, 2, {"confirm": True}), (marked, 12, {})):
        refused(tmp_path, f"{count} redaction marks.*apply_redactions", call, agent, "flatten", path=file, out=out,
                **settings)
    applied = tmp_path / "applied.pdf"
    apply(agent, path, applied)
    wrong = wrong_reply(flatten(agent, applied, out), one.says) + wrong_in(one, path, out)
    wrong += searched(agent, out, one.after)
    assert not wrong, "\n" + "\n".join(wrong)
    check_the_rest("FLATTEN-08", one, path, out)


@pytest.mark.case("FLATTEN-13")
def test_a_file_with_a_password(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one, path, out = expected.LOCKED, tmp_path / "locked.pdf", tmp_path / "flat.pdf"
    with fitz.open(copy_pdf(one.pdf)) as doc:
        doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="the owner's", user_pw=PASSWORD,
                 permissions=doc.permissions & ~fitz.PDF_PERM_COPY)
    refused(tmp_path, r"password", flatten, agent, path, out)
    wrong = wrong_reply(flatten(agent, path, out, password=PASSWORD), one.says) + wrong_in(one, path, out)
    assert not wrong, "\n" + "\n".join(wrong)
    with fitz.open(out) as doc:
        assert doc.needs_pass and doc.authenticate(PASSWORD)
        assert not doc.permissions & fitz.PDF_PERM_COPY and doc.permissions & fitz.PDF_PERM_PRINT


@pytest.mark.case("FLATTEN-14")
def test_a_flattened_file_is_flattened_again(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    first, second = tmp_path / "flat.pdf", tmp_path / "again.pdf"
    flatten(agent, copy_pdf("berth-form.pdf"), first)
    again = Flattening("flat.pdf", expected.Summary())
    wrong = wrong_reply(flatten(agent, first, second), again.says) + wrong_in(again, first, second)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FLATTEN-16")
def test_a_tick_reads_as_a_tick(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    out = tmp_path / "flat.pdf"
    flatten(agent, copy_pdf("inspection.pdf"), out)
    [page] = call(agent, "extract_text", path=out, pages=[1])["pages"]
    assert "\N{CHECK MARK}" in page["text"] and "3" not in page["text"], page["text"]
