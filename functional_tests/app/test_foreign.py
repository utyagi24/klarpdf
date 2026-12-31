"""The app's cases in functional_tests/cases/FOREIGN.md: marks from other programs."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from functional_tests.saved_file import places_on_paper

if TYPE_CHECKING:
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
