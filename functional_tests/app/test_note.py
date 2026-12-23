"""The app's cases for notes and the Annotations list: ``functional_tests/cases/NOTE.md``."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from functional_tests.app.window import User
    from functional_tests.conftest import CopyPdf

#: Where the page of ``annotations.pdf`` shows the icon of its sticky note, and an empty place.
_ICON = (338, 106)
_EMPTY = (200, 700)

_BOTH = "Priya: Ask Priya about the NOTEWORD figure.\n\nSam: The REPLYWORD figure is right."


@pytest.mark.case("NOTE-01")
def test_open_and_close_a_sticky_note(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("annotations.pdf"))

    def text() -> str | None:
        note = window.open_note()
        return note.text if note is not None else None

    window.click_on_page(1, *_ICON)
    assert text() == _BOTH
    window.type("x")
    assert text() == _BOTH, "the note can only be read"

    window.click_on_page(1, *_ICON)
    assert text() is None, "a second click on the icon closes the note"
    window.click_on_page(1, *_ICON)
    assert text() == _BOTH
    window.click_on_page(1, *_EMPTY)
    assert text() is None, "a click elsewhere closes the note"
    window.click_on_page(1, *_ICON)
    assert text() == _BOTH
    window.press("Escape")
    assert text() is None, "Esc closes the note"

    window.double_click_on_page(1, *_ICON)  # a message would fail the case here
    assert text() == _BOTH, "a double-click opens the note"

    for tool in ("Grab", "Objects"):
        window.choose(f"Tools ▸ {tool}")
        window.click_on_page(1, *_ICON)
        assert text() is None, f"{tool}: a click on the icon closes the note"
        window.click_on_page(1, *_ICON)
        assert text() == _BOTH, f"{tool}: and opens it"

    assert not window.can_choose("Edit ▸ Undo"), "opening a note changes nothing"
