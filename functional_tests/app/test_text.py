"""The app's cases in functional_tests/cases/TEXT.md: selecting and copying text."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.app.window import User, Window
from functional_tests.letters import drawings, line_at, plain
from functional_tests.text_expected import (
    IN_PIECES,
    LEASE,
    PATENT,
    ROW,
    not_the_pages_own_words,
    not_there_once_in_order,
    not_whole_lines,
)

CopyPdf = Callable[..., Path]


def drag_and_copy(window: Window, first: fitz.Rect, last: fitz.Rect) -> str:
    """Drag from the start of ``first`` to the end of ``last``, two boxes on page 1, and copy."""
    window.drag_on_page(1, (first.x0 + 2, (first.y0 + first.y1) / 2), (last.x1 - 2, (last.y0 + last.y1) / 2))
    return window.copied()


@pytest.mark.case("TEXT-01")
def test_lines_that_hold_actual_text(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("lease.pdf")
    window = user.open(path)
    capital, _ring, signature, *_seal = drawings(path)

    def at(text: str) -> fitz.Rect:
        return line_at(path, 1, text)

    drags = (
        (capital, at("cheque,")),
        (at("at the harbour"), at("quay.")),
        (at("Rent for"), at("1,250")),
        (at("The quay is"), at("ten years.")),
        (at("The first payment"), at("3 May.")),
        (at("Seen by"), at("harbour master.")),
        (at("For the landlord:"), signature),
    )
    for (first, last), wanted in zip(drags, LEASE, strict=True):
        assert drag_and_copy(window, first, last) == wanted
        if first is capital:
            selected = window.selected()
            assert any(shape.around(capital) for shape in selected), "the whole O is highlighted"
            assert "".join(shape.covers for shape in selected) == plain(wanted.removeprefix("O")), "and its line alone"

    window.press("Ctrl+A")
    text = window.copied()
    wrong = not_there_once_in_order(text, LEASE)
    assert not wrong and "ALTWORD" not in text, "\n" + "\n".join(wrong) + "\n\n" + text

    path = copy_pdf("screen-reader.pdf")
    line = line_at(path, 1, "Patent No. US 8,301")
    assert drag_and_copy(user.open(path), line, line) == PATENT


@pytest.mark.case("TEXT-02")
def test_what_a_double_click_selects(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("lease.pdf")
    window = user.open(path)
    capital, _ring, signature, seal, _edge = drawings(path)

    def click(place: fitz.Rect) -> str:
        """Double-click a little to the right of where ``place`` starts, and copy."""
        window.double_click_on_page(1, place.x0 + 4, (place.y0 + place.y1) / 2)
        return window.copied()

    party = ["the party named in the first", "schedule and its heirs"]
    for clicked, covers, drawing, copied in (
        ("named", party, None, "Northgate Stone Ltd"),
        ("full", ["full"], None, "full"),
        (signature, [""], signature, "John Smith"),
        (capital, ["", "nce"], capital, "Once"),
        ("nce a year", ["", "nce"], capital, "Once"),
        ("ce on the quay", ["office"], None, "office"),
        ("Dr.", ["Dr."], None, "Dr."),
        (seal, [], None, ""),
    ):
        what = clicked if isinstance(clicked, str) else copied or "the seal"
        assert click(line_at(path, 1, clicked) if isinstance(clicked, str) else clicked) == copied, what
        selected = window.selected()
        assert sorted(shape.covers for shape in selected) == sorted(plain(line) for line in covers), what
        assert drawing is None or any(shape.around(drawing) for shape in selected), what

    window.choose("Edit ▸ Rotate Right")
    assert click(signature) == "John Smith", "on the turned page"
    [shape] = window.selected()
    assert shape.around(signature), "the whole signature is highlighted on the turned page"


def all_of(user: User, path: Path) -> str:
    """What copying gives after Ctrl+A."""
    window = user.open(path)
    window.press("Ctrl+A")
    return window.copied()


@pytest.mark.case("TEXT-04")
def test_text_that_lies_over_other_text(user: User, copy_pdf: CopyPdf) -> None:
    text = all_of(user, copy_pdf("overlaps.pdf"))
    assert not not_whole_lines(text), text


@pytest.mark.case("TEXT-05")
def test_words_in_text_boxes_stamps_and_fields(user: User, copy_pdf: CopyPdf) -> None:
    text = all_of(user, copy_pdf("overlaps.pdf"))
    assert not not_the_pages_own_words(text), text


@pytest.mark.case("TEXT-06")
def test_a_line_drawn_in_pieces(user: User, copy_pdf: CopyPdf) -> None:
    text = all_of(user, copy_pdf("pieces.pdf"))
    assert not not_whole_lines(text, IN_PIECES), text


@pytest.mark.case("TEXT-07")
def test_the_cells_of_a_table_row(user: User, copy_pdf: CopyPdf) -> None:
    text = all_of(user, copy_pdf("pieces.pdf"))
    assert not not_there_once_in_order(text, ROW), text
