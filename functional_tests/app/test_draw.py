"""The app's cases in functional_tests/cases/DRAW.md: drawing and text boxes."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.app.window import User
from functional_tests.saved_file import as_shown

WORDS = "Check the depth here"


def box_on(path: Path, page: int) -> tuple[str, str, tuple[float, ...]]:
    """The line of the text box on a page of a saved file, as a viewer shows it."""
    [(words, reads, place)] = [line for line in as_shown(path, page) if line[0].startswith("Check")]
    return words, reads, tuple(place)


@pytest.mark.case("DRAW-01")
def test_type_in_a_text_box_on_a_turned_page(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)
    window.go_to_page(2)
    window.choose("Edit ▸ Rotate Right")
    for page in (2, 6):
        window.go_to_page(page)
        window.choose("Tools ▸ Add Text Box")
        window.click_on_page(page, 300, 400)
        window.type(WORDS)
        assert window.typing() == (WORDS, True), f"page {page}: all the words show on one line"
        window.click_on_page(page, 100, 100)
        assert window.text_boxes(page) == [(WORDS, "upright")], f"page {page}"

    window.choose("Edit ▸ Rotate Right")
    assert window.text_boxes(6) == [(WORDS, "down")], "the box turned with page 6"
    window.double_click_on_page(6, 307, 370)
    assert window.typing() == (WORDS, True), "the box opened again"
    window.press("End")
    window.type(" twice")
    assert window.typing() == (f"{WORDS} twice", True)
    window.click_on_page(6, 100, 100)
    assert window.text_boxes(6) == [(f"{WORDS} twice", "down")]
    window.save()
    window.choose("File ▸ Close")

    window = user.open(path)
    for page, words, reads, corner in ((2, WORDS, "upright", (392, 300)), (6, f"{WORDS} twice", "down", (492, 212))):
        window.go_to_page(page)
        assert window.text_boxes(page) == [(words, reads)], f"page {page}, opened again"
        text, way, place = box_on(path, page)
        assert (text, way) == (words, reads), f"page {page} of the saved file"
        first = (place[0], place[1]) if reads == "upright" else (place[2], place[1])
        assert first == pytest.approx(corner, abs=6), f"page {page} of the saved file: the first word is at the click"


@pytest.mark.case("DRAW-02")
def test_copy_a_text_box_to_a_page_turned_another_way(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)
    window.go_to_page(2)
    window.add_text_box(2, (200, 400), [WORDS], (100, 200))
    window.click_on_page(2, 230, 408)
    window.press("Ctrl+C")
    window.go_to_page(6)
    window.press("Ctrl+V")
    assert window.text_boxes(6) == [(WORDS, "upright")]
    window.save()
    (_, _, first), (words, reads, copy) = box_on(path, 2), box_on(path, 6)
    assert (words, reads) == (WORDS, "upright")
    x0, y0, x1, y1 = first
    assert copy == pytest.approx((x0 + 12, y0 + 12, x1 + 12, y1 + 12), abs=0.5), "as large, and a little beside it"
