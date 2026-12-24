"""The app's cases in functional_tests/cases/STAMP.md: stamps and signatures."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.app.window import User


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
