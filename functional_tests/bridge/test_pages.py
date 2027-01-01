"""The bridge's cases in functional_tests/cases/PAGES.md: organizing pages."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.bridge.conftest import Agent, Refused
from functional_tests.conftest import fingerprint
from functional_tests.other_readers import change_highlight_note
from functional_tests.saved_file import (
    answers,
    bookmark_pages,
    bookmarks,
    bookmarks_astray,
    button_jumps_to,
    highlight_notes,
    labels,
    layers,
    looks_different,
    pages_not_shown,
    parts_with,
    shapes,
    turns,
)


@pytest.mark.case("PAGES-02")
def test_large_and_odd_angles(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    given = copy_pdf("six-pages.pdf")
    before = fingerprint(given)

    def rotate(out: str, degrees: int, pages: list[int] | None) -> Path:
        arguments: dict[str, object] = {"path": str(given), "degrees": degrees, "out": str(tmp_path / out)}
        if pages is not None:
            arguments["pages"] = pages
        agent.call("rotate", **arguments)
        return tmp_path / out

    assert turns(rotate("450.pdf", 450, [2])) == [0, 90, 0, 0, 0, 90], "1. page 2 by 450 stores 90"
    assert turns(rotate("minus-90.pdf", -90, [6])) == [0, 0, 0, 0, 0, 0], "2. page 6 by -90 stores 0"
    assert turns(rotate("720.pdf", 720, [2, 6])) == [0, 0, 0, 0, 0, 90], "3. 720 turns nothing"
    assert turns(rotate("270.pdf", 270, None)) == [270, 270, 270, 270, 270, 0], "4. every page by 270"

    out = tmp_path / "749.pdf"
    with pytest.raises(Refused) as refused:
        agent.call("rotate", path=str(given), degrees=749, pages=[2], out=str(out))
    assert "multiple of 90" in str(refused.value), "5. the error says the angle must be a multiple of 90"
    assert not out.exists(), "5. no file is written"
    assert fingerprint(given) == before, "the file given is unchanged"


@pytest.mark.case("PAGES-06")
def test_deleting_keeps_the_other_bookmarks(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    given = copy_pdf("six-pages.pdf")
    before = fingerprint(given)
    fewer = tmp_path / "fewer.pdf"
    reply = agent.call("delete_pages", path=str(given), pages=[2, 6], out=str(fewer))
    assert reply["pages"] == 4, "the reply says the new file has 4 pages"
    assert labels(fewer) == ["Page 1", "Page 3", "Page 4", "Page 5"], "the pages left, in order"
    assert [title for title, _page in bookmarks(fewer)] == ["Page 1", "Page 3", "Page 4", "Page 5"], (
        "the bookmarks of the deleted pages are gone"
    )
    assert bookmarks_astray(fewer) == [], "each bookmark goes to the page with its name"
    assert fingerprint(given) == before, "the file given is unchanged"


def refuses(agent: Agent, given: Path, out: Path, tool: str, pages: object, says: str) -> None:
    """``tool`` refuses ``pages`` with an error that says ``says``, and writes nothing."""
    before = fingerprint(given)
    with pytest.raises(Refused) as refused:
        agent.call(tool, path=str(given), out=str(out), pages=pages)
    assert re.search(says, str(refused.value), re.IGNORECASE), f"the error says what is wrong: {refused.value}"
    assert not out.exists(), "no file is written"
    assert fingerprint(given) == before, "the file given is unchanged"


@pytest.mark.case("PAGES-07")
@pytest.mark.parametrize(("pages", "says"), [
    pytest.param([1, 2, 3, 4, 5, 6], r"every page", id="1-every-page"),
    pytest.param([0], r"\b0\b", id="2-no-page-0"),
])
def test_page_lists_delete_pages_refuses(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path,
                                         pages: list[int], says: str) -> None:
    refuses(agent, copy_pdf("six-pages.pdf"), tmp_path / "out.pdf", "delete_pages", pages, says)


@pytest.mark.case("PAGES-10")
def test_move_copy_and_delete_in_one_call(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    given = copy_pdf("six-pages.pdf")
    before = fingerprint(given)
    out = tmp_path / "out.pdf"
    reply = agent.call("organize_pages", path=str(given), pages=[6, 1, 2, 2, 4, 5], out=str(out))
    assert labels(out) == ["Page 6", "Page 1", "Page 2", "Page 2", "Page 4", "Page 5"]
    assert turns(out) == [90, 0, 0, 0, 0, 0], "page 6 keeps its turn"
    assert shapes(out)[4] == "wide", "page 4 is still wider than it is tall"
    assert bookmark_pages(out) == {"Page 1": 2, "Page 2": 3, "Page 4": 5, "Page 5": 6, "Page 6": 1}, (
        "page 3's bookmark is gone, and page 2's goes to the first copy"
    )
    assert (reply["pages"], reply["copied"], reply["left_out"]) == (6, ["2"], ["3"])
    assert fingerprint(given) == before, "the file given is unchanged"


@pytest.mark.case("PAGES-11")
def test_extract_pages_with_ranges(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    given = copy_pdf("long-report.pdf")
    before = fingerprint(given)

    def organize(name: str, pages: list[int | str]) -> tuple[Path, dict[str, object]]:
        out = tmp_path / name
        return out, agent.call("organize_pages", path=str(given), pages=pages, out=str(out))

    out, reply = organize("1.pdf", ["10-12", 3, "28-"])
    assert labels(out) == [f"Page {n}" for n in (10, 11, 12, 3, 28, 29, 30)], "1. the pages, in the order asked"
    assert len(bookmarks(out)) == 7, "1. seven bookmarks"
    assert bookmarks_astray(out) == [], "1. each bookmark goes to the page with its name"
    assert (reply["copied"], reply["left_out"]) == ([], ["1-2", "4-9", "13-27"])

    out, _ = organize("2.pdf", ["3-1"])
    assert labels(out) == ["Page 3", "Page 2", "Page 1"], "2. a range written backwards"

    out, reply = organize("3.pdf", ["1-3, 2"])
    assert labels(out) == ["Page 1", "Page 2", "Page 3", "Page 2"], "3. two parts in one text"
    assert reply["copied"] == ["2"]
    assert fingerprint(given) == before, "the file given is unchanged"


@pytest.mark.case("PAGES-12")
def test_each_copy_has_marks_of_its_own(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    out = tmp_path / "copied.pdf"
    agent.call("organize_pages", path=str(copy_pdf("annotations.pdf")), pages=[1, 1], out=str(out))
    marks = agent.call("get_annotations", path=str(out))["annotations"]
    kinds = [[mark["type"] for mark in marks if mark["page"] == page] for page in (1, 2)]
    assert "highlight" in kinds[0] and kinds[0] == kinds[1], "1. the same marks on both pages"
    assert len({mark["id"] for mark in marks}) == len(marks), "1. no two marks have the same id"

    other = tmp_path / "other-program.pdf"
    change_highlight_note(out, other, page=2, note="changed on page 2")
    assert highlight_notes(other) == ["Check the REMARKWORD here.", "changed on page 2"], "2. page 1 keeps its note"


@pytest.mark.case("PAGES-12")
def test_each_copy_has_answers_of_its_own(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    out, filled = tmp_path / "copied.pdf", tmp_path / "filled.pdf"
    agent.call("organize_pages", path=str(copy_pdf("form-fields.pdf")), pages=[1, 1, 2], out=str(out))
    fields = agent.call("get_form_fields", path=str(out))["fields"]
    names = [[field["name"] for field in fields if field["page"] == page] for page in (1, 2)]
    assert len(names[0]) == len(names[1]) > 0, "3. page 2 has a field for each on page 1"
    assert not set(names[0]) & set(names[1]), "3. each with a name of its own"

    copy = next(name for name in names[1] if name.startswith("status"))
    agent.call("fill_form", path=str(out), values={copy: "Second answer"}, out=str(filled))
    values = {field["name"]: field["value"] for field in agent.call("get_form_fields", path=str(filled))["fields"]}
    assert (values["status"], values[copy]) == ("STOREDWORD", "Second answer"), "3. page 1 keeps its answer"


@pytest.mark.case("PAGES-13")
@pytest.mark.parametrize(("pages", "says"), [
    pytest.param([1, 2, 31], r"no page 31\b", id="1-no-page-31"),
    pytest.param(["28-33"], r"no page 33\b", id="2-no-page-33"),
    pytest.param([0], r"no page 0\b", id="3-no-page-0"),
    pytest.param([-1], r"no page -1\b", id="4-minus-1"),
    pytest.param([], r"empty list", id="5-empty"),
    pytest.param([1, "two"], r"'two' is not a page number", id="6-two"),
    pytest.param(["4 9"], r"'4 9' is not a page number or a range", id="7-a-space"),
    pytest.param(["4..9"], r"'4\.\.9' is not a page number or a range", id="7-two-dots"),
    pytest.param(["1_2"], r"'1_2' is not a page number or a range", id="7-an-underscore"),
    pytest.param(["4–9"], r"write '4-9'", id="8-en-dash"),
    pytest.param(["4—9"], r"write '4-9'", id="8-em-dash"),
    pytest.param(["-3"], r"write '1-3'", id="9-minus-3-as-text"),
    pytest.param(["-"], r"'-' is not a page number or a range", id="10-only-a-hyphen"),
    pytest.param("4-9", r"pages\s+.*valid list", id="11-text-for-the-list"),
    pytest.param("[4-9]", r"pages\s+.*valid list", id="11-text-in-brackets"),
])
def test_page_lists_organize_pages_refuses(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path,
                                           pages: object, says: str) -> None:
    refuses(agent, copy_pdf("long-report.pdf"), tmp_path / "out.pdf", "organize_pages", pages, says)


@pytest.mark.case("PAGES-15")
def test_split_refuses_ranges_it_cannot_read(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    given = copy_pdf("long-report.pdf")
    parts = tmp_path / "parts"
    parts.mkdir()
    for ranges, says in ((["1-2", "-"], "'-' is not a page number or a range"),
                         (["1_2"], "'1_2' is not a page number or a range"),
                         (["4–9"], "Write '4-9'")):
        with pytest.raises(Refused) as refused:
            agent.call("split", path=str(given), out_dir=str(parts), ranges=ranges)
        assert says in str(refused.value), f"{ranges}: {refused.value}"
        assert list(parts.iterdir()) == [], f"{ranges}: no file is written"

    agent.call("split", path=str(given), out_dir=str(parts), ranges=["-3"])
    (part,) = parts.iterdir()
    assert labels(part) == ["Page 1", "Page 2", "Page 3"], '"-3" is still page 1 to page 3'


@pytest.mark.case("PAGES-25")
def test_a_deleted_page_is_gone_from_the_file(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    given = copy_pdf("mooring-permit.pdf")
    first = {"permit.number": "MP-1187", "permit.page1.name": "Eleanor Whitcombe", "to-office": ""}
    second = {"permit.number": "MP-1187", "permit.page2.boat": "Meridian Star"}

    shorter, joined = tmp_path / "shorter.pdf", tmp_path / "joined.pdf"
    agent.call("delete_pages", path=str(given), pages=[3], out=str(shorter))
    alone = Path(agent.call("split", path=str(given), ranges=["1"], out_dir=str(tmp_path))["parts"][0]["out"])
    agent.call("merge", paths=[str(copy_pdf("six-pages.pdf")), str(alone)], out=str(joined))

    for path in (shorter, alone, joined):
        assert parts_with(path, "KESTREL", "Unpaid fines") == [], path.name
        assert pages_not_shown(path) == 0, path.name
    assert [answers(shorter, 1), answers(shorter, 2)] == [first, second]
    assert answers(alone, 1) == answers(joined, 7) == first
    assert button_jumps_to(shorter, 1, "to-office") is None, "the button is there, and does nothing"


@pytest.mark.case("PAGES-26")
def test_a_layer_that_is_off_stays_off(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    settlement, layered = copy_pdf("settlement.pdf"), copy_pdf("layers.pdf")
    shorter, doubled, joined = (tmp_path / f"{name}.pdf" for name in ("shorter", "doubled", "joined"))

    agent.call("delete_pages", path=str(settlement), pages=[4], out=str(shorter))
    agent.call("organize_pages", path=str(layered), pages=[1, 1], out=str(doubled))
    agent.call("merge", paths=[str(settlement), str(layered)], out=str(joined))

    assert [looks_different(shorter, n, settlement, n) for n in (1, 2, 3)] == [None] * 3
    assert [looks_different(doubled, n, layered, 1) for n in (1, 2)] == [None] * 2
    assert [looks_different(joined, n, settlement, n) for n in (1, 2, 3, 4)] == [None] * 4
    assert looks_different(joined, 5, layered, 1) is None
    assert layers(joined) == {"Legal review": "off", "Street names": "on", "Internal notes": "off", "Screen only": "on",
                              "Paper only": "off"}
