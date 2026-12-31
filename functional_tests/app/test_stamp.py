"""The app's cases in functional_tests/cases/STAMP.md: stamps and signatures."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.app.window import User
from functional_tests.saved_file import as_shown, places_on_paper


@pytest.mark.case("STAMP-01")
def test_a_page_range_it_cannot_read_adds_nothing(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)

    def watermark(pages: str, says: str | None) -> None:
        user.watch.fill_in("Add Stamp or Watermark", "OK", Preset=("Confidential",),
                           Place=("Watermark (whole page)",), Apply_to=("Pages…", pages))
        if says is not None:
            user.watch.answer("OK", says=says)
        window.choose("Tools ▸ Stamp / Watermark…")

    for pages, says in (("-", "'-' is not a page number or a range"),
                        ("1_2", "'1_2' is not a page number or a range"),
                        ("2–4", "'2-4'")):
        watermark(pages, says)
        assert not window.can_choose("File ▸ Revert to Saved"), f"{pages}: nothing changed"

    watermark("2-4", None)
    user.watch.answer("Save", says="can no longer be moved or removed")
    window.save()
    with fitz.open(path) as doc:
        marked = ["CONFIDENTIAL" in page.get_text() for page in doc.pages()]
    assert marked == [False, True, True, True, False, False], "pages 2, 3 and 4 have the watermark"


@pytest.mark.case("STAMP-02")
def test_a_stamp_on_a_page_that_is_stored_cropped_and_turned(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    kept, at = (100, 80, 700, 520), (440, 270)   # points on the unturned page: the part to keep, and in it the stamp
    window = user.open(path)
    window.crop(6, kept)
    window.save()
    window.choose("File ▸ Close")

    window = user.open(path)
    window.go_to_page(6)
    window.add_stamp(6, "Confidential", at)
    user.watch.answer("Save", says="can no longer be moved or removed")
    window.save()
    window.choose("File ▸ Close")
    stamps = places_on_paper(path, 6).get("CONFIDENTIAL", [])
    assert len(stamps) == 1, "the saved page does not show the stamp"
    [stamp] = stamps
    middle = ((stamp.x0 + stamp.x1) / 2 - kept[0], (stamp.y0 + stamp.y1) / 2 - kept[1])
    assert middle == pytest.approx(at, abs=10), "the saved stamp is where the click was"


@pytest.mark.case("STAMP-03")
def test_a_stamp_on_a_turned_page_looks_as_the_window_showed_it(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")

    def looks(page: int) -> tuple[float, float]:
        window.go_to_page(page)
        return window.size_in_colour(page)

    window = user.open(path)
    shown = []
    for page in (2, 6):
        window.go_to_page(page)
        window.add_stamp(page, "Confidential", (300, 400))
        window.click_on_page(page, 120, 200)   # so that the stamp is no longer chosen, and has no blue outline
        shown.append(looks(page))
    user.watch.answer("Save", says="can no longer be moved or removed")
    window.save()
    window.choose("File ▸ Close")
    window = user.open(path)
    saved = [looks(page) for page in (2, 6)]

    upright = pytest.approx(shown[0], abs=4)
    assert saved[0] == upright, "page 2, which is not turned"
    assert shown[1] == upright, "page 6 in the window: as on page 2"
    assert saved[1] == upright, "page 6 in the saved file: as on page 2"
    assert [stamp(path, page)[0] for page in (2, 6)] == ["upright", "upright"]


def stamp(path: Path, page: int, words: str = "CONFIDENTIAL") -> tuple[str, tuple[float, float], tuple[float, float]]:
    """How the stamp with these words on a page of a saved file reads, where its middle is, and how wide and high its
    words are, as a viewer shows it."""
    [(reads, place)] = [(reads, place) for text, reads, place in as_shown(path, page) if text == words]
    return reads, ((place.x0 + place.x1) / 2, (place.y0 + place.y1) / 2), (place.width, place.height)


@pytest.mark.case("STAMP-04")
def test_stamp_pages_that_are_turned_in_different_ways(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)
    window.go_to_page(2)
    window.add_stamp(2, "Confidential", (430, 700), pages="2, 6")
    window.click_on_page(2, 120, 200)
    shown = []
    for page in (2, 6):
        window.go_to_page(page)
        shown.append(window.size_in_colour(page))
    assert shown[1] == pytest.approx(shown[0], abs=4), "the stamp on page 6 is as large as the one on page 2"
    window.add_stamp(6, "Draft", pages="2, 6")
    user.watch.answer("Save", says="can no longer be moved or removed")
    window.save()

    sizes = []
    for page in (2, 6):
        reads, middle, _ = stamp(path, page)
        assert reads == "upright", f"the stamp on page {page}"
        assert middle == pytest.approx((430, 700), abs=6), f"the stamp on page {page} is where the click was"
        reads, middle, size = stamp(path, page, "DRAFT")
        assert reads == "45", f"the watermark on page {page}"
        assert middle == pytest.approx((306, 396), abs=15), f"the watermark is in the middle of page {page}"
        sizes.append(size)
    assert sizes[1] == pytest.approx(sizes[0], abs=2), "the watermark is as large on both pages"
