"""The bridge's cases in functional_tests/cases/LINK.md: bookmarks and links."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

    from functional_tests.bridge.conftest import Agent
    from functional_tests.conftest import CopyPdf


@pytest.mark.case("LINK-03")
def test_links_that_go_to_a_place_by_its_name(agent: Agent, copy_pdf: CopyPdf) -> None:
    reply = agent.call("get_links", path=str(copy_pdf("references.pdf")))
    listed = [(link["text"], link["kind"], link["target_page"], link["target_top"]) for link in reply["links"]]
    assert listed == [("[1]", "named", 2, 318), ("[2]", "named", 2, 458), ("[3]", "named", None, None)]
    assert reply["links_with_unresolved_target"] == 1


@pytest.mark.case("LINK-04")
def test_a_link_by_name_goes_to_the_right_height(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    given, moved = copy_pdf("named-place.pdf"), tmp_path / "moved.pdf"

    def goes_to(path: Path) -> tuple[int, float]:
        [link] = agent.call("get_links", path=str(path))["links"]
        return link["target_page"], link["target_top"]

    assert goes_to(given) == (3, 535)
    agent.call("organize_pages", path=str(given), pages=[1, 3, 2, 4], out=str(moved))
    assert goes_to(moved) == (2, 535)
