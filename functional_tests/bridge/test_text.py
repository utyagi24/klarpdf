"""The bridge's cases in functional_tests/cases/TEXT.md: reading a page's text with ``extract_text``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.bridge.conftest import Agent
from functional_tests.text_expected import LEASE, PATENT, not_there_once_in_order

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
