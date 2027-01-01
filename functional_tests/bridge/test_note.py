"""The bridge's cases in functional_tests/cases/NOTE.md: notes, and the replies to them."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from functional_tests.other_readers import replies, reply_to_highlight

if TYPE_CHECKING:
    from pathlib import Path

    from functional_tests.bridge.conftest import Agent
    from functional_tests.conftest import CopyPdf

_NOTE, _REPLY = "Ask Priya about the NOTEWORD figure.", "The REPLYWORD figure is right."


@pytest.mark.case("NOTE-03")
def test_replies_stay_with_their_note(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    joined, doubled, shorter = (tmp_path / f"{name}.pdf" for name in ("joined", "doubled", "shorter"))

    def listed(path: Path) -> list[tuple[str, str]]:
        marks = agent.call("get_annotations", path=str(path))["annotations"]
        return [(mark["author"], mark["note"]) for mark in marks if mark["type"] == "text"]

    agent.call("merge", paths=[str(copy_pdf("six-pages.pdf")), str(copy_pdf("annotations.pdf"))], out=str(joined))
    assert listed(joined) == [("Priya", _NOTE), ("Sam", _REPLY)]
    assert replies(joined, 7) == [(_REPLY, _NOTE)]

    agent.call("organize_pages", path=str(joined), pages=[7, 7], out=str(doubled))
    assert [replies(doubled, page) for page in (1, 2)] == [[(_REPLY, _NOTE)]] * 2

    agent.call("delete_pages", path=str(doubled), pages=[1], out=str(shorter))
    assert listed(shorter) == [("Priya", _NOTE), ("Sam", _REPLY)]
    assert replies(shorter, 1) == [(_REPLY, _NOTE)]


@pytest.mark.case("NOTE-04")
def test_a_reply_to_our_highlight_stays(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    marked, turned, moved, bare = (tmp_path / f"{name}.pdf" for name in ("marked", "turned", "moved", "bare"))
    given = str(copy_pdf("six-pages.pdf"))
    [words] = [hit for hit in agent.call("search", path=given, query="Page 1")["hits"] if hit["page"] == 1][:1]
    mark = {"page": 1, "boxes": words["boxes"], "note": "Check this"}
    agent.call("annotate", path=given, marks=[mark], out=str(marked))
    reply_to_highlight(marked, page=1, by="Sam", says="Agreed.", at=(400, 100))

    agent.call("rotate", path=str(marked), pages=[3], degrees=90, out=str(turned))
    assert replies(turned, 1) == [("Agreed.", "Check this")]

    agent.call("organize_pages", path=str(turned), pages=[2, 3, 4, 5, 6, 1], out=str(moved))
    assert replies(moved, 6) == [("Agreed.", "Check this")]

    [highlight] = [one["id"] for one in agent.call("get_annotations", path=str(moved))["annotations"]
                   if one["type"] == "highlight"]
    agent.call("edit_annotations", path=str(moved), edits=[{"id": highlight, "delete": True}], out=str(bare))
    [reply] = agent.call("get_annotations", path=str(bare))["annotations"]
    assert (reply["author"], reply["note"]) == ("Sam", "Agreed.")
    assert replies(bare, 6) == [], "it is a note of its own"
