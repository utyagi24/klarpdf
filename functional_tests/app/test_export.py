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

    def export(name: str, dpi: str = "") -> tuple[str, str, tuple[int, int]]:
        """What the window said, the resolution that it suggested, and the size of the picture."""
        user.watch.save_to(tmp_path / name)
        asked = user.watch.type_in("Export Image", dpi, "OK")
        window.choose("File ▸ Export ▸ Image…")
        picture = fitz.Pixmap(str(tmp_path / name))
        return asked.says, asked.suggested, (picture.width, picture.height)

    window.go_to_page(2)
    says, suggested, size = export("chart.png", "36")
    assert ("at most 59 for a page this large" in says, suggested) == (True, "59")
    assert size == (7200, 7200)

    says, suggested, size = export("chart.jpg", "36")
    assert ("at most 50 for a page this large" in says, suggested) == (True, "50"), "a JPEG takes more memory"
    assert size == (7200, 7200)

    window.go_to_page(1)
    says, suggested, size = export("cover.jpg")
    assert ("at most" in says, suggested) == (False, "150"), "page 1 is an ordinary page"
    assert size == (1275, 1650)

    window.go_to_page(2)
    window.choose("View ▸ Fit Page")
    window.crop(2, (1440, 1440, 2160, 2160))
    says, suggested, size = export("part.png")
    assert ("at most" in says, suggested) == (False, "150"), "the part that is left is small"
    assert size == (pytest.approx(1500, rel=0.05), pytest.approx(1500, rel=0.05))

    user.watch.save_to(tmp_path / "none.png")
    user.watch.type_in("Export Image", "", "Cancel")
    window.choose("File ▸ Export ▸ Image…")
    assert not (tmp_path / "none.png").exists()
