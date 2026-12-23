"""The bridge's cases in functional_tests/cases/PAGES.md: organizing pages."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.bridge.conftest import Agent, Refused
from functional_tests.conftest import fingerprint
from functional_tests.saved_file import bookmarks, bookmarks_astray, labels, shapes, turns

ALL = ["Page 1", "Page 2", "Page 3", "Page 4", "Page 5", "Page 6"]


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
def test_moving_and_deleting_keep_bookmarks_and_turns(agent: Agent, copy_pdf: Callable[..., Path],
                                                      tmp_path: Path) -> None:
    given = copy_pdf("six-pages.pdf")
    before = fingerprint(given)

    reversed_pdf = tmp_path / "reversed.pdf"
    agent.call("reorder", path=str(given), order=[6, 5, 4, 3, 2, 1], out=str(reversed_pdf))
    assert labels(reversed_pdf) == ALL[::-1], "1. the pages are in the new order"
    assert turns(reversed_pdf)[0] == 90, "1. page 6 keeps its turn of 90"
    assert shapes(reversed_pdf)[2] == "wide", "1. page 4 is still wider than it is tall"
    assert bookmarks_astray(reversed_pdf) == [], "1. each bookmark goes to the page with its name"

    fewer = tmp_path / "fewer.pdf"
    reply = agent.call("delete_pages", path=str(given), pages=[2, 6], out=str(fewer))
    assert reply["pages"] == 4, "2. the reply says the new file has 4 pages"
    assert labels(fewer) == ["Page 1", "Page 3", "Page 4", "Page 5"], "2. the pages left, in order"
    assert [title for title, _page in bookmarks(fewer)] == ["Page 1", "Page 3", "Page 4", "Page 5"], (
        "2. the bookmarks of the deleted pages are gone"
    )
    assert bookmarks_astray(fewer) == [], "2. each bookmark goes to the page with its name"
    assert fingerprint(given) == before, "the file given is unchanged"


@pytest.mark.case("PAGES-07")
@pytest.mark.parametrize(("tool", "arguments", "says"), [
    pytest.param("reorder", {"order": [1, 2, 3, 4, 5]}, r"\b6\b", id="1-page-6-missing"),
    pytest.param("reorder", {"order": [1, 2, 2, 3, 4, 5, 6]}, r"\b2\b.*(twice|more than once|duplicate)",
                 id="2-page-2-twice"),
    pytest.param("reorder", {"order": [1, 2, 3, 4, 5, 6, 7]}, r"\b7\b", id="3-no-page-7"),
    pytest.param("delete_pages", {"pages": [1, 2, 3, 4, 5, 6]}, r"every page", id="4-every-page"),
    pytest.param("delete_pages", {"pages": [0]}, r"\b0\b", id="5-no-page-0"),
])
def test_page_lists_the_bridge_refuses(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path,
                                       tool: str, arguments: dict[str, object], says: str) -> None:
    given = copy_pdf("six-pages.pdf")
    before = fingerprint(given)
    out = tmp_path / "out.pdf"
    with pytest.raises(Refused) as refused:
        agent.call(tool, path=str(given), out=str(out), **arguments)
    assert re.search(says, str(refused.value), re.IGNORECASE), f"the error says what is wrong: {refused.value}"
    assert not out.exists(), "no file is written"
    assert fingerprint(given) == before, "the file given is unchanged"
