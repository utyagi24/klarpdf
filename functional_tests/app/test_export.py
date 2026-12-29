"""The app's cases in functional_tests/cases/EXPORT.md: export and print."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.app.window import User


@pytest.mark.case("EXPORT-02")
def test_a_very_large_page_as_a_picture(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    window = user.open(copy_pdf("harbour-chart.pdf"))

    def export(name: str, dpi: str = "") -> tuple[str, tuple[int, int]]:
        """What the window said, and the size of the picture."""
        asked = user.watch.type_in("Export Image", dpi, "OK")
        user.watch.save_to(tmp_path / name)
        window.choose("File ▸ Export ▸ Image…")
        picture = fitz.Pixmap(str(tmp_path / name))
        return asked.says, (picture.width, picture.height)

    window.go_to_page(2)
    says, size = export("chart.png", "36")
    assert "at most 59 for a page this large" in says
    assert size == (7200, 7200)

    window.go_to_page(1)
    says, size = export("cover.png")
    assert "at most" not in says, "page 1 is an ordinary page"
    assert size == (1275, 1650)

    window.go_to_page(2)
    window.choose("View ▸ Fit Page")
    window.crop(2, (1440, 1440, 2160, 2160))
    says, size = export("part.png")
    assert "at most" not in says, "the part that is left is small"
    assert size == (pytest.approx(1500, rel=0.05), pytest.approx(1500, rel=0.05))
