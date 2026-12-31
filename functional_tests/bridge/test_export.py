"""The bridge's cases in functional_tests/cases/EXPORT.md: export and print."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.bridge.conftest import Agent, Refused
from functional_tests.bridge.redaction import apply, call, mark_text, refused
from functional_tests.redacted_file import black_all_over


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


@pytest.mark.case("EXPORT-04")
def test_pictures_of_a_file_with_marks(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    marked, folder = tmp_path / "marked.pdf", tmp_path / "pictures"
    folder.mkdir()
    made = mark_text(agent, copy_pdf("settlement.pdf"), "Harkness", out=marked)
    places = [fitz.Quad(*shape).rect for shape in made.shapes()[1]]
    assert len(places) == 5
    refused(folder, "12 redaction marks.*apply_redactions", call, agent, "export_images", path=marked, out_dir=folder)

    def colours(picture: fitz.Pixmap) -> list[set[tuple[int, int, int]]]:
        """The colours at the place of each mark, and around it."""
        scale = picture.width / 612
        return [{(*colour,) for colour in picture.color_count(colors=1, clip=((place + (-1, -1, 1, 1)) * scale).irect)}
                for place in places]

    def is_red(red: int, green: int, blue: int) -> bool:
        return red > 200 and green < 120 and blue < 120

    shown = colours(fitz.Pixmap(agent.picture("render_page", path=marked, page=1, dpi=150)))
    assert all(any(is_red(*one) for one in here) and {(0, 0, 0), (255, 255, 255)} <= here for here in shown)

    apply(agent, marked)
    files = call(agent, "export_images", path=marked, out_dir=folder)["files"]
    assert len(files) == 4
    assert not any(is_red(*one) for here in colours(fitz.Pixmap(files[0])) for one in here)
    with fitz.open(files[0]) as picture:
        scale = picture[0].rect.width / 612
    assert all(black_all_over(Path(files[0]), 1, place * scale) for place in places)
