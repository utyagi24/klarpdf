"""The app's cases in functional_tests/cases/FOREIGN.md: marks from other programs."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pymupdf as fitz
import pytest

from functional_tests.app.redact_panel import MARKS
from functional_tests.redact_expected import BEFORE
from functional_tests.saved_file import page_reads, parts_with, places_on_paper

if TYPE_CHECKING:
    from pathlib import Path

    from functional_tests.app.window import User
    from functional_tests.conftest import CopyPdf


@pytest.mark.case("FOREIGN-01")
def test_move_a_mark_away_from_the_edge(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("edge-marks.pdf")
    before = places_on_paper(path, 1)
    window = user.open(path)
    window.drag_on_page(1, (30, 230), (174, 230))
    window.drag_on_page(1, (90, 765), (90, 621))
    placed = window.picture_of(1)
    window.save()
    window.choose("File ▸ Close")

    after = places_on_paper(path, 1)
    for kind, moved in (("Square", (144, 0)), ("Ink", (0, -144))):
        [was], [now] = before[kind], after[kind]
        assert (now.width, now.height) == pytest.approx((was.width, was.height), abs=0.1), f"{kind}: it is stretched"
        assert (now.x0 - was.x0, now.y0 - was.y0) == pytest.approx(moved, abs=2), f"{kind}: where it was let go"

    assert user.open(path).picture_of(1) == placed, "the page looks as it did before it was saved"


@pytest.mark.case("FOREIGN-03")
def test_delete_a_mark_on_a_page_with_hidden_text(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("settlement.pdf"))
    above_the_box = fitz.Rect(0, 0, 612, 690)
    page, rest = window.picture_of(1), window.picture_of(1, above_the_box)
    window.right_click_on_page(1, 470, 711, "Delete FreeText")
    assert window.picture_of(1) != page, "the text box is gone"
    assert window.picture_of(1, above_the_box) == rest, "the remark does not show, and the notes are there"
    window.choose("Edit ▸ Undo")
    assert window.picture_of(1) == page


@pytest.mark.case("FOREIGN-04")
def test_marks_that_are_written_inside_the_page(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("marks-in-page.pdf"))
    window.find_bar.search_for("cutter")
    window.find_bar.click("List All")
    assert [(row.text[:29], row.label) for row in window.find_bar.rows()] == [
        ("The cutter Ashdown Rose leave", None), ("Ask which cutter is meant.", "Comment")]

    window.panel.open()
    assert {name: [row.text for row in rows] for name, rows in window.panel.marks().items()} == {BEFORE: ["berth 12"]}
    window.panel.click_button(MARKS, "berth 12")
    picture = tmp_path / "page.png"
    user.watch.save_to(picture)
    user.watch.type_in("Export Image", "", "OK")
    window.choose("File ▸ Export ▸ Image…")   # a message about marks would fail the case here
    assert picture.exists()

    window.right_click_on_page(1, 410, 124, "Delete Text by Priya")
    window.save()
    assert places_on_paper(window.path, 1) == {} and not parts_with(window.path, "Ask which")
    assert "berth12" in page_reads(window.path, 1)
