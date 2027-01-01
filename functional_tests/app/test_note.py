"""The app's cases for notes and the Annotations list: ``functional_tests/cases/NOTE.md``."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from functional_tests.app.redact_panel import STAYS
from functional_tests.letters import line_at
from functional_tests.other_readers import replies, reply_to_highlight
from functional_tests.saved_file import marks_of, places_on_paper

if TYPE_CHECKING:
    from functional_tests.app.window import User, Window
    from functional_tests.conftest import CopyPdf

#: Where the page of ``annotations.pdf`` shows the icon of its sticky note, and an empty place.
_ICON = (338, 106)
_EMPTY = (200, 700)
#: How far to the right a page shows the icon of a highlight's note.
_RIGHT_EDGE = 604

#: Where the reply to the highlight on page 1 of ``six-pages.pdf`` is put, to the right of it.
_BESIDE = (400, 100)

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


@pytest.mark.case("NOTE-03")
def test_replies_stay_with_their_note(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("annotations.pdf")
    stored = ("The REPLYWORD figure is right.", "Ask Priya about the NOTEWORD figure.")
    window, six = user.open(path), user.open(copy_pdf("six-pages.pdf"))
    window.choose("View ▸ Sidebar")
    six.choose("View ▸ Sidebar")

    def save_and_open_again(page: int) -> Window:
        window.save()
        window.choose("File ▸ Close")
        again = user.open(path)
        again.go_to_page(page)
        again.click_on_page(page, *_ICON)
        note = again.open_note()
        assert note is not None and note.text == _BOTH, f"page {page}"
        return again

    six.click_page(1)
    six.drag_selected_pages(onto=window, above=1)
    window = save_and_open_again(2)
    assert replies(path, 2) == [stored]

    window.click_page(2)
    window.choose("Edit ▸ Duplicate Pages")
    window = save_and_open_again(3)
    assert [replies(path, page) for page in (2, 3)] == [[stored]] * 2

    window.click_page(2)
    window.choose("Edit ▸ Delete Pages")
    save_and_open_again(2)
    assert replies(path, 2) == [stored]


@pytest.mark.case("NOTE-04")
def test_a_reply_to_our_highlight_stays(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("six-pages.pdf")
    words = line_at(path, 1, "Page 1")
    window = user.open(path)
    window.highlight(1, words)
    window.save()
    window.choose("File ▸ Close")
    reply_to_highlight(path, page=1, by="Sam", says="Agreed.", at=_BESIDE)

    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.click_page(3)
    window.choose("Edit ▸ Rotate Right")
    window.save()
    assert replies(path, 1) == [("Agreed.", "")], "it answers the highlight, which has no note"

    window.click_page(1)
    window.drag_selected_pages(onto=window, below=6)
    window.save()
    assert replies(path, 6) == [("Agreed.", "")]

    window.go_to_page(6)
    window.right_click_on_page(6, words.x0 + 5, (words.y0 + words.y1) / 2, "Remove highlight")
    window.click_on_page(6, *_BESIDE)
    assert window.open_note() is None, "the reply went with the highlight"
    window.choose("Edit ▸ Undo")
    window.click_on_page(6, *_BESIDE)
    note = window.open_note()
    assert note is not None and note.text == "Agreed."
    window.choose("Edit ▸ Redo")
    window.save()
    assert marks_of(path, 6) == []


@pytest.mark.case("NOTE-05")
def test_move_and_delete_a_note_together_with_its_replies(user: User, copy_pdf: CopyPdf) -> None:
    path, there = copy_pdf("annotations.pdf"), (_ICON[0] + 144, _ICON[1])
    before = places_on_paper(path, 1)["Text"]
    window = user.open(path)

    def opens(place: tuple[int, int]) -> str | None:
        """What the note says that a click there opens. A second click closes it."""
        window.click_on_page(1, *place)
        note = window.open_note()
        window.press("Escape")
        return note.text if note is not None else None

    window.drag_on_page(1, _ICON, there)
    assert (opens(there), opens(_ICON)) == (_BOTH, None), "the whole icon moved"
    window.choose("Edit ▸ Undo")
    assert (opens(there), opens(_ICON)) == (None, _BOTH), "one step takes it all back"
    window.choose("Edit ▸ Redo")
    window.save()
    window.choose("File ▸ Close")

    window = user.open(path)
    assert opens(there) == _BOTH
    after = places_on_paper(path, 1)["Text"]
    steps = [(now.x0 - was.x0, now.y0 - was.y0) for was, now in zip(before, after, strict=True)]
    assert len(steps) == 2 and steps == [pytest.approx((144, 0), abs=2)] * 2
    assert replies(path, 1) == [("The REPLYWORD figure is right.", "Ask Priya about the NOTEWORD figure.")]

    window.right_click_on_page(1, *there, "Copy Comment Text")
    assert window.clipboard() == _BOTH

    window.right_click_on_page(1, *there, "Delete Text by Priya")
    assert opens(there) is None
    window.choose("Edit ▸ Undo")
    assert opens(there) == _BOTH
    window.choose("Edit ▸ Redo")
    window.save()
    assert "Text" not in marks_of(path, 1)
