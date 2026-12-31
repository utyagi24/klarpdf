"""The bridge's cases in functional_tests/cases/LINK.md: bookmarks and links."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from functional_tests.bridge.conftest import Agent
    from functional_tests.conftest import CopyPdf


@pytest.mark.case("LINK-03")
def test_links_that_go_to_a_place_by_its_name(agent: Agent, copy_pdf: CopyPdf) -> None:
    reply = agent.call("get_links", path=str(copy_pdf("references.pdf")))
    listed = [(link["text"], link["kind"], link["target_page"], link["target_top"]) for link in reply["links"]]
    assert listed == [("[1]", "named", 2, 318), ("[2]", "named", 2, 458), ("[3]", "named", None, None)]
    assert reply["links_with_unresolved_target"] == 1
