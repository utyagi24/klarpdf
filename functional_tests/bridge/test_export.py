"""The bridge's cases in functional_tests/cases/EXPORT.md: export and print."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.bridge.conftest import Agent, Refused


@pytest.mark.case("EXPORT-01")
def test_a_picture_that_would_be_too_large(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    given = str(copy_pdf("harbour-chart.pdf"))
    folder = tmp_path / "pictures"
    folder.mkdir()

    for tool, settings in (("export_images", {"out_dir": str(folder), "pages": [1, 2]}), ("render_page", {"page": 2})):
        with pytest.raises(Refused, match=r"page 2 would be 30,000 × 30,000 pixels.*Ask for 59 dpi or less"):
            agent.call(tool, path=given, dpi=150, **settings)
    with pytest.raises(Refused, match=r"11,800 × 11,800 pixels.*100 million.*for a JPEG.*Ask for 50 dpi or less"):
        agent.call("export_images", path=given, out_dir=str(folder), pages=[2], dpi=59, fmt="jpg")
    assert list(folder.iterdir()) == [], "page 1 was not written either"

    files = agent.call("export_images", path=given, out_dir=str(folder), pages=[1, 2], dpi=20)["files"]
    pictures = [fitz.Pixmap(file) for file in files]
    assert [(p.width, p.height) for p in pictures] == [(170, 220), (4000, 4000)]

    inch = fitz.Pixmap(agent.picture("render_page", path=given, page=2, dpi=600, clip=[7200, 7200, 7272, 7272]))
    assert {inch.width, inch.height} <= {600, 601}, "a part of a pixel counts as a whole one"
