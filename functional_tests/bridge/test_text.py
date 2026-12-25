"""The bridge's cases in functional_tests/cases/TEXT.md: reading a page's text with ``extract_text``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.bridge.conftest import Agent
from functional_tests.text_expected import (
    IN_FIELDS,
    IN_MARKS,
    IN_PIECES,
    LEASE,
    PATENT,
    not_the_pages_own_words,
    not_there_once_in_order,
    not_whole_lines,
)

CopyPdf = Callable[..., Path]


def text_of(agent: Agent, path: Path) -> str:
    """The text of a file's one page."""
    [page] = agent.call("extract_text", path=str(path))["pages"]
    return str(page["text"])


@pytest.mark.case("TEXT-03")
def test_a_page_that_holds_actual_text(agent: Agent, copy_pdf: CopyPdf) -> None:
    text = text_of(agent, copy_pdf("lease.pdf"))
    wrong = not_there_once_in_order(text, (*LEASE, "24 March 2026"))
    wrong += [f"{word!r} is there" for word in ("party", "heirs", "Doctor", "ALTWORD") if word in text]
    assert not wrong, "\n" + "\n".join(wrong) + "\n\n" + text

    text = text_of(agent, copy_pdf("screen-reader.pdf"))
    wrong = not_there_once_in_order(text, (PATENT, "Signed: John Smith"))
    assert not wrong and "LOSTWORD" not in text, "\n" + "\n".join(wrong) + "\n\n" + text


@pytest.mark.case("TEXT-04")
def test_text_that_lies_over_other_text(agent: Agent, copy_pdf: CopyPdf) -> None:
    reply = agent.call("extract_text", path=str(copy_pdf("overlaps.pdf")))
    text = "\n".join(page["text"] for page in reply["pages"])
    assert not not_whole_lines(text), text


@pytest.mark.case("TEXT-05")
def test_words_in_text_boxes_stamps_and_fields(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = str(copy_pdf("overlaps.pdf"))
    reply = agent.call("extract_text", path=path)
    text = "\n".join(page["text"] for page in reply["pages"])
    assert not not_the_pages_own_words(text), text
    assert reply["other_text"] == {"get_form_fields": [1, 2], "get_annotations": [1, 2, 3]}

    values = [field["value"] for field in agent.call("get_form_fields", path=path)["fields"]]
    assert [words for words in IN_FIELDS if words not in values] == []
    marks = agent.call("get_annotations", path=path)["annotations"]
    shown = [mark.get("shows", mark["note"]) for mark in marks]
    assert [words for words in IN_MARKS if words not in shown] == []
    assert [mark["shows"] for mark in marks if "shows" in mark] == ["RECEIVED"]

    assert "other_text" not in agent.call("extract_text", path=path, pages=[4])
    assert "other_text" not in agent.call("extract_text", path=str(copy_pdf("lease.pdf")))


@pytest.mark.case("TEXT-06")
def test_a_line_drawn_in_pieces(agent: Agent, copy_pdf: CopyPdf) -> None:
    text = text_of(agent, copy_pdf("pieces.pdf"))
    assert not not_whole_lines(text, IN_PIECES), text
