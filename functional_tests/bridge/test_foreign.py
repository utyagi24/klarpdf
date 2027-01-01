"""The bridge's cases in functional_tests/cases/FOREIGN.md: marks from other programs."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from functional_tests.bridge.redaction import apply
from functional_tests.saved_file import page_reads, parts_with

if TYPE_CHECKING:
    from pathlib import Path

    from functional_tests.bridge.conftest import Agent
    from functional_tests.conftest import CopyPdf


@pytest.mark.case("FOREIGN-02")
def test_merge_a_file_in_which_two_pages_share_one_mark(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    shared, joined, twice = str(copy_pdf("shared-mark.pdf")), str(tmp_path / "joined.pdf"), str(tmp_path / "twice.pdf")

    def ids(path: str) -> list[tuple[int, str]]:
        return [(mark["page"], mark["id"]) for mark in agent.call("get_annotations", path=path)["annotations"]]

    agent.call("merge", paths=[str(copy_pdf("six-pages.pdf")), shared], out=joined)
    assert ids(joined) == [(7, "shared-by-both"), (8, "shared-by-both")]

    agent.call("merge", paths=[shared, shared], out=twice)
    first, second, third, fourth = ids(twice)
    assert (first, second) == ((1, "shared-by-both"), (2, "shared-by-both"))
    assert (third[0], fourth[0]) == (3, 4)
    assert third[1] == fourth[1] != "shared-by-both"


@pytest.mark.case("FOREIGN-04")
def test_marks_that_are_written_inside_the_page(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, redacted, bare = copy_pdf("marks-in-page.pdf"), tmp_path / "redacted.pdf", tmp_path / "bare.pdf"
    hits = agent.call("search", path=str(path), query="cutter")["hits"]
    assert [hit.get("labels", []) for hit in hits] == [[], ["Comment"]]
    note, mark = agent.call("get_annotations", path=str(path))["annotations"]
    assert [(one["type"], one["author"], one["note"]) for one in (note, mark)] == [
        ("text", "Priya", "Ask which cutter is meant."), ("redact", "Priya", "")]

    assert apply(agent, path, out=redacted).count == 1
    left = page_reads(redacted, 1)
    assert "cutter" in left and "12" not in left

    edits = [{"id": note["id"], "delete": True}]
    assert agent.call("edit_annotations", path=str(path), edits=edits, out=str(bare))["deleted"] == [note["id"]]
    assert not parts_with(bare, "Ask which")
