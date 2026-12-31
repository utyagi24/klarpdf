"""The app's cases for notes and the Annotations list: ``functional_tests/cases/NOTE.md``."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from functional_tests.app.redact_panel import STAYS
from functional_tests.letters import line_at

if TYPE_CHECKING:
    from functional_tests.app.window import User
    from functional_tests.conftest import CopyPdf

#: Where the page of ``annotations.pdf`` shows the icon of its sticky note, and an empty place.
_ICON = (338, 106)
_EMPTY = (200, 700)
#: How far to the right a page shows the icon of a highlight's note.
_RIGHT_EDGE = 604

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


@pytest.mark.case("NOTE-02")
def test_words_that_look_like_the_code_of_a_web_page(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("odd-link.pdf"))
    title, note = line_at(window.path, 1, "A link with an odd address"), "Use <b> here, not <i>."
    middle = (title.y0 + title.y1) / 2
    window.choose("Tools ▸ Highlight")
    window.drag_on_page(1, (title.x0 + 1, middle), (title.x1 - 1, middle))
    window.right_click_on_page(1, title.x0 + 10, middle, "Add Note…")
    window.type(note)
    window.click_on_page(1, *_EMPTY)

    assert window.tip_on_page(1, _RIGHT_EDGE, middle) == note
    window.add_tab("Annotations")
    window.click_tab("Annotations")
    assert window.tip_in_annotations(1) == note
    window.panel.search_for("here")
    assert note in window.panel.tip(STAYS, "here,")

    said = user.watch.read("Document Properties", "Cancel")
    window.choose("File ▸ Properties…")
    assert "Offer <b>maker</b> 2" in said.text
