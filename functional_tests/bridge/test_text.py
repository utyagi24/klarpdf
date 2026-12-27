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
    ROW,
    not_the_pages_own_words,
    not_there_once_in_order,
    not_whole_lines,
)

CopyPdf = Callable[..., Path]


def text_of(agent: Agent, path: Path) -> str:
    """The text of all pages of a file."""
    return "\n".join(page["text"] for page in agent.call("extract_text", path=str(path))["pages"])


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


@pytest.mark.case("TEXT-07")
def test_the_cells_of_a_table_row(agent: Agent, copy_pdf: CopyPdf) -> None:
    text = text_of(agent, copy_pdf("pieces.pdf"))
    assert not not_there_once_in_order(text, ROW), text


@pytest.mark.case("TEXT-08")
def test_a_table_cell_drawn_in_pieces(agent: Agent, copy_pdf: CopyPdf) -> None:
    tables = agent.call("get_tables", path=str(copy_pdf("pieces.pdf")), pages=[2])["tables"]
    assert [table["rows"] for table in tables] == [
        [["Item", "Amount"], ["Flood cover", "120.00"], ["Fire cover", "450.00"]],
    ]


@pytest.mark.case("TEXT-09")
def test_a_heading_drawn_in_pieces(agent: Agent, copy_pdf: CopyPdf) -> None:
    found = agent.call("get_heading_candidates", path=str(copy_pdf("pieces.pdf")))["candidates"]
    assert "What your policy covers" in [heading["text"] for heading in found if heading["page"] == 2]


@pytest.mark.case("TEXT-10")
def test_highlighted_text_drawn_in_pieces(agent: Agent, copy_pdf: CopyPdf) -> None:
    marks = agent.call("get_annotations", path=str(copy_pdf("pieces.pdf")))["annotations"]
    assert [mark["snippet"] for mark in marks] == ["Pay the premium by Friday."]


@pytest.mark.case("TEXT-11")
def test_text_that_is_cut_off_or_outside_the_page(agent: Agent, copy_pdf: CopyPdf) -> None:
    first, third = agent.call("extract_text", path=str(copy_pdf("page-content.pdf")), pages=[1, 3])["pages"]
    assert [(one["text"], one["reason"], one["line"]) for one in third["hidden_text"]] == [
        ("CUTWORD", "clipped", "CUTWORD"), ("SNIP", "clipped", "SNIPWORD"), ("super", "clipped", "supernatural"),
        ("OUTSIDEWORD", "outside_visible_area", "OUTSIDEWORD"), ("WORD", "outside_visible_area", "EDGEWORD"),
        ("63303", "outside_visible_area", "Account 220885-1063303")]
    lines = third["text"].split("\n")
    assert [words for words in ("WORD", "natural", "EDGE", "Account 220885-10") if words not in lines] == []
    wrong = [words for words in ("CUT", "SNIP", "super", "OUTSIDEWORD", "63303") if words in third["text"]]
    assert not wrong, third["text"]
    assert "hidden_text" not in first and "WHITEWORD" in first["text"]
