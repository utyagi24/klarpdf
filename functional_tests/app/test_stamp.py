"""The app's cases in functional_tests/cases/STAMP.md: stamps and signatures."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.app.window import User
from functional_tests.saved_file import places_on_paper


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
    kept, at = (100, 80, 700, 520), (440, 380)   # points on the unturned page: the part to keep, and in it the stamp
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
