"""The app's cases in functional_tests/cases/EXPORT.md: export and print."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.app.test_redact import differences, select
from functional_tests.app.window import User
from functional_tests.conftest import fingerprint
from functional_tests.redact_expected import Search
from functional_tests.saved_file import labels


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


@pytest.mark.case("EXPORT-03")
def test_an_export_replaces_the_open_file(user: User, copy_pdf: Callable[..., Path]) -> None:
    path, note = copy_pdf("settlement.pdf"), "Ask about the rail"
    window, watch = user.open(path), user.watch
    window.choose("Tools ▸ Note")
    select(window, 1, "mend the rail")
    window.type(note)
    window.click_on_page(1, 300, 760)

    def replace(item: str, then: str) -> None:
        """Export over the open file. ``then`` answers whether to load it again."""
        before, reduces = fingerprint(path), item == "Reduced Size PDF…"
        if reduces:
            watch.read("Reduce File Size", "OK")
        watch.save_to(path)
        watch.answer("Yes", "already exists")
        if reduces:
            watch.answer("Save", "permanently lost")
            sizes = watch.read("Reduced Size PDF", "OK")
        asked = watch.read("File changed on disk", then)
        window.choose(f"File ▸ Export ▸ {item}")
        assert not reduces or re.search(r"\d (MB|KB|bytes).*\d (MB|KB|bytes)", sizes.text)
        assert "KlarPDF has replaced settlement.pdf with the file that you exported." in asked.text
        assert "another program" not in asked.text and fingerprint(path) != before

    replace("Reduced Size PDF…", "Keep My Version")
    assert window.can_choose("File ▸ Revert to Saved") and window.page_count_shown() == "of 4"
    assert not differences(window.panel, Search(path.name, note, reports=1))

    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.click_page(3, ctrl=True)
    replace("Selected Pages as PDF…", "Reload")
    assert not window.can_choose("File ▸ Revert to Saved") and window.page_count_shown() == "of 2"
    assert not differences(window.panel, Search(path.name, note))


@pytest.mark.case("EXPORT-05")
def test_two_exports_at_the_same_time(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    paths = [copy_pdf("settlement.pdf"), copy_pdf("six-pages.pdf")]
    small, two, before = tmp_path / "small.pdf", tmp_path / "two.pdf", [fingerprint(path) for path in paths]
    windows = settlement, six = [user.open(path) for path in paths]
    watch = user.watch

    watch.read("Reduce File Size", "OK")
    names_small = watch.leave_open("Export Reduced Size PDF")
    settlement.choose("File ▸ Export ▸ Reduced Size PDF…")

    six.choose("View ▸ Sidebar")
    six.click_page(2)
    six.click_page(3, ctrl=True)
    names_two = watch.leave_open("Export Selected Pages")
    six.choose("File ▸ Export ▸ Selected Pages as PDF…")

    watch.save_to(small)
    message = watch.leave_open("Reduced Size PDF")
    user.answer_left_open(names_small)
    assert message.is_open() and small.exists() and names_two.is_open()

    watch.save_to(two)
    user.answer_left_open(names_two)
    assert labels(two) == ["Page 2", "Page 3"], "it is not there at once"

    sizes = watch.read("Reduced Size PDF", "OK")
    user.answer_left_open(message)
    assert re.search(r"\d (MB|KB|bytes).*\d (MB|KB|bytes)", sizes.text)
    assert [fingerprint(path) for path in paths] == before
    for window in windows:
        shape = window.shape_on_page(window.page_shown())
        window.click_in_toolbar("Rotate Left")
        assert window.shape_on_page(window.page_shown()) != shape, f"{window.title()} cannot be used"
