"""The app's cases in functional_tests/cases/FIND.md: finding text."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests import find_expected as expected
from functional_tests.app.find_bar import FindBar
from functional_tests.app.highlights import tilted
from functional_tests.app.window import User, Window
from functional_tests.conftest import only
from functional_tests.find_expected import (
    COMMENT,
    FORM_FIELD,
    HIDDEN,
    MATCH_CASE,
    NO_LETTERS,
    TEXT_BOX,
    WHOLE_WORDS,
    Matches,
    Row,
)
from functional_tests.letters import box, drawings, in_column, line_at, pictures, plain, same_place, tilted_word

CopyPdf = Callable[..., Path]
BOTH = (MATCH_CASE, WHOLE_WORDS)


def differences(bar: FindBar, rows: Sequence[Row]) -> list[str]:
    """Search for each row, and say how what the window shows differs from it."""
    wrong = []
    bar.open()
    for row in rows:
        bar.tick_only(row.ticked)
        bar.search_for(row.search)

        def check(what: str, got: object, right: object, row: Row = row) -> None:
            if got != right:
                wrong.append(f"{row}: {what} is {got!r}, not {right!r}")

        if row.matches == 0:
            check("the count", bar.count(), "No results")
            continue
        total = bar.count().rpartition(" of ")[2]
        check("the number of matches", total, str(row.matches))
        if total == "No results":
            continue
        if not bar.list_is_open():
            bar.click("List All")
        listed = bar.rows()
        check("the label beside the count", bar.label(), row.label)
        check("the labels in List All", {r.label for r in listed}, {row.label})
        if row.text is not None:
            check("the text in List All", {r.text for r in listed}, {row.text})
        if row.covers != NO_LETTERS:
            covers = "".join(h.covers for h in bar.current())
            check("the text highlighted in orange", covers, plain(row.covers_in_app or row.covers or row.search))
        elif row.search not in dict(expected.FIND_15_NO_SIZE):
            check("whether a match is orange", bool(bar.current()), True)
    return wrong


def no_differences(bar: FindBar, rows: Sequence[Row]) -> None:
    wrong = differences(bar, rows)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-01")
def test_one_phrase_with_each_option(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("phrases.pdf"))
    bar = window.find_bar
    for search, ticked, found in expected.FIND_01:
        bar.search_for(search)
        bar.tick_only(ticked)
        if not bar.list_is_open():
            bar.click("List All")
        texts = [row.text for row in bar.rows()]
        right = [expected.FAST_CARS[n - 1] for n in found]
        assert bar.count() == f"1 of {len(found)}", f"{search}, {ticked}"
        assert all(piece in text for piece, text in zip(right, texts, strict=True)), f"{search}, {ticked}: {texts}"
        assert bar.label() is None and {row.label for row in bar.rows()} == {None}
    bar.tick_only(())
    bar.search_for("car fast")
    assert bar.count() == "1 of 1"

    bar.search_for("fast car")
    for _ in range(3):
        bar.click("Next")
    assert bar.count() == "4 of 5"
    assert [h.covers for h in bar.current()] == ["fast", "car"], "the fourth is highlighted on both lines"


@pytest.mark.case("FIND-02")
def test_extra_spaces_make_no_difference(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("phrases.pdf"))
    no_differences(window.find_bar, expected.FIND_02)


@pytest.mark.case("FIND-03")
def test_split_words_and_joined_letters(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("words.pdf")).find_bar
    wrong = []
    bar.open()
    for row in expected.FIND_03_WORDS:
        bar.tick_only(row.ticked)
        bar.search_for(row.search)
        total = bar.count().rpartition(" of ")[2]
        if total != (str(row.matches) if row.matches else "No results"):
            wrong.append(f"{row}: the count is {bar.count()!r}, not {row.matches}")
            continue
        shapes = bar.current()
        if row.matches:
            covers = "".join(h.covers for h in shapes).replace("-", "")
            if covers != (row.covers or row.search).replace("-", ""):
                wrong.append(f"{row}: {covers!r} is highlighted")
        if row.search in expected.ON_TWO_LINES and len(shapes) != 2:
            wrong.append(f"{row}: it is highlighted in {len(shapes)} places, not on two lines")
    wrong += differences(user.open(copy_pdf("phrases.pdf")).find_bar, expected.FIND_03_PHRASES)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-04")
def test_a_match_in_two_sizes_shows_its_line_once(user: User, copy_pdf: CopyPdf) -> None:
    no_differences(user.open(copy_pdf("phrases.pdf")).find_bar, expected.FIND_04)


@pytest.mark.case("FIND-05")
def test_letters_that_do_not_show_do_not_make_a_word_longer(user: User, copy_pdf: CopyPdf) -> None:
    wrong = differences(user.open(copy_pdf("phrases.pdf")).find_bar, expected.FIND_05_PHRASES)
    wrong += differences(user.open(copy_pdf("page-content.pdf")).find_bar, expected.FIND_05_PAGE_CONTENT)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-06")
def test_a_word_at_an_angle_on_a_turned_page(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("phrases.pdf")
    window = user.open(path)
    bar = window.find_bar
    bar.search_for("John Smith")
    bar.tick(MATCH_CASE, WHOLE_WORDS)
    assert bar.count() == "1 of 3"
    highlights = bar.highlights()
    assert [(h.page, h.covers) for h in highlights] == [(3, "JohnSmith")] * 3
    lines = {round(min(x for x, _y in h.corners)) for h in highlights}  # the text runs up the unturned page
    assert len(lines) == 3, "one on each line"

    bar.search_for("SAMPLE")
    bar.click("List All")
    assert bar.count() == "1 of 1"
    assert [row.text for row in bar.rows()] == ["SAMPLE"]
    word = tilted_word(path, 3, "SAMPLE")

    def check_highlight(when: str) -> None:
        highlight = only(bar.current(), f"{when}: an orange highlight")
        assert tilted(highlight.corners), f"{when}: the highlight tilts with the word"
        assert same_place(highlight.corners, word), f"{when}: it covers only the word"

    check_highlight("page 3")
    window.choose("Edit ▸ Rotate Left")
    assert bar.count() == "1 of 1", "after Rotate Left"
    check_highlight("after Rotate Left")
    window.choose("Edit ▸ Undo")
    assert not window.can_choose("File ▸ Revert to Saved"), "searching changed nothing in the document"


@pytest.mark.case("FIND-07")
def test_the_search_starts_where_you_are_reading(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    bar = window.find_bar
    window.go_to_page(12)
    bar.search_for("heron")
    assert (bar.count(), bar.current_page(), window.page_shown()) == ("4 of 6", 17, 17)
    seen = []
    for name in ("Previous", "Previous", "Previous", "Previous", "Next"):
        bar.click(name)
        seen.append((bar.count(), bar.current_page()))
    assert seen == [("3 of 6", 9), ("2 of 6", 9), ("1 of 6", 4), ("6 of 6", 28), ("1 of 6", 4)]

    bar.press_in_box("Esc")
    window.go_to_page(20)
    bar.search_for("lantern")
    assert (bar.count(), bar.current_page()) == ("3 of 3", 8), "the closest match, before page 20"
    bar.click("Next")
    assert (bar.count(), bar.current_page()) == ("1 of 3", 2)


@pytest.mark.case("FIND-08")
def test_a_match_on_screen_does_not_move_the_page(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    bar = window.find_bar
    window.choose("View ▸ Fit Width")
    window.go_to_page(15)
    window.click_on_page(15, 30, 200)  # in the left margin
    window.press("PgDown")
    before = window.scrolled_to()
    bar.search_for("kestrel")
    assert (bar.count(), bar.current_page()) == ("2 of 3", 15)
    assert window.scrolled_to() == before, "the page does not move"
    first, second = bar.highlights(page=15)
    assert (first.current, first.on_screen) == (False, False), "the match near the top is above the window"
    assert (second.current, second.on_screen) == (True, True), "the match near the foot is orange"
    bar.click("Next")
    assert (bar.count(), bar.current_page()) == ("3 of 3", 16)
    bar.click("Next")
    assert (bar.count(), bar.current_page()) == ("1 of 3", 15)
    assert bar.current()[0].corners == first.corners, "the match near the top of page 15"


@pytest.mark.case("FIND-09")
def test_next_and_previous_while_the_search_runs(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    bar = window.find_bar
    window.go_to_page(15)
    bar.start_search("e")
    before = bar.count()
    bar.click_quickly("Next", "Next", "Next", "Previous")
    at_once = bar.count()
    assert bar.is_searching(), "the search ended before the clicks, so this shows nothing"
    first, now = (int(count.partition(" of ")[0]) for count in (before, at_once))
    assert now - first == 2, f"each click acts at once: {before}, then {at_once}"
    bar.wait_until_searched()
    assert bar.count() == "6545 of 14095"
    assert int(at_once.rpartition(" of ")[2]) < 14095, "the count grew while the search ran"
    assert bar.current_page() == 15
    from_the_top = sorted(bar.highlights(page=15), key=lambda h: (round(h.corners[0][1]), h.corners[0][0]))
    assert [h.current for h in from_the_top].index(True) == 2, "the third from the top of page 15"


@pytest.mark.case("FIND-10")
def test_changing_an_option_keeps_the_match_you_are_on(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    bar = window.find_bar
    window.go_to_page(11)
    bar.search_for("otter")
    assert (bar.count(), bar.current_page()) == ("1 of 4", 11)
    bar.click("Next")
    assert (bar.count(), bar.current_page()) == ("2 of 4", 13)
    before = window.scrolled_to()
    bar.tick(WHOLE_WORDS)
    assert (bar.count(), bar.current_page()) == ("1 of 3", 13)
    assert window.scrolled_to() == before, "the page does not move"
    bar.tick(MATCH_CASE)
    assert (bar.count(), bar.current_page()) == ("1 of 2", 13)
    bar.click("Next")
    assert (bar.count(), bar.current_page()) == ("2 of 2", 19)
    bar.untick(WHOLE_WORDS, MATCH_CASE)
    assert (bar.count(), bar.current_page()) == ("4 of 4", 19)
    bar.click("Next")
    assert (bar.count(), bar.current_page()) == ("1 of 4", 11)
    bar.tick(WHOLE_WORDS)
    assert (bar.count(), bar.current_page()) == ("1 of 3", 13), "otters is no longer a match"

    window.go_to_page(9)
    bar.search_for("heron")
    assert (bar.count(), bar.current_page()) == ("2 of 6", 9)
    bar.click("Next")
    lower = bar.current()
    assert (bar.count(), bar.current_page()) == ("3 of 6", 9)
    bar.tick(MATCH_CASE)
    assert (bar.count(), bar.current()) == ("3 of 6", lower), "you stay on the lower one"
    assert [h.on_screen for h in bar.highlights(page=9)] == [True, True], "the other is on screen too"


def label_of_current(window: Window) -> str:
    """The label of the page that the current match is on, such as "Page 17"."""
    return window.page_labels()[window.find_bar.current_page() - 1]


@pytest.mark.case("FIND-11")
def test_editing_pages_while_the_find_bar_is_open(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    bar = window.find_bar
    window.choose("View ▸ Sidebar")
    window.go_to_page(12)
    bar.search_for("heron")
    assert (bar.count(), label_of_current(window)) == ("4 of 6", "Page 17")

    def current() -> str:
        """The page label of the orange match, wherever the window is scrolled."""
        shape = only(bar.current(), "an orange highlight")
        assert shape.covers == "heron", f"the orange highlight covers {shape.covers!r}"
        return window.page_labels()[shape.page - 1]

    window.click_page(9)
    window.choose("Edit ▸ Delete Pages")
    assert (bar.count(), current()) == ("2 of 4", "Page 17"), "1. page 9 deleted"
    window.choose("Edit ▸ Undo")
    assert (bar.count(), current()) == ("4 of 6", "Page 17"), "2. undone"
    window.click_page(17)
    window.choose("Edit ▸ Rotate Right")
    assert (bar.count(), current()) == ("4 of 6", "Page 17"), "3. page 17 turned"
    window.click_page(28)
    window.drag_selected_pages(onto=window, above=1)
    assert (bar.count(), current()) == ("5 of 6", "Page 17"), "4. page 28 moved to the top"
    bar.click("Next")
    assert (bar.count(), label_of_current(window)) == ("6 of 6", "Page 21")
    bar.click("Next")
    assert (bar.count(), label_of_current(window)) == ("1 of 6", "Page 28")
    assert bar.current_page() == 1
    window.click_page(1)
    window.choose("Edit ▸ Delete Pages")
    assert (bar.count(), bar.current()) == ("5 matches", []), "5. the current match is gone"
    bar.click("Next")
    assert (bar.count(), label_of_current(window)) == ("1 of 5", "Page 4")


@pytest.mark.case("FIND-12")
def test_close_the_find_bar_edit_and_open_it_again(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    bar = window.find_bar
    window.choose("View ▸ Sidebar")
    window.go_to_page(12)
    bar.search_for("heron")
    assert bar.count() == "4 of 6"
    kept = bar.current()[0].corners

    bar.press_in_box("Esc")
    assert not bar.is_open()
    assert bar.highlights() == [], "no match is highlighted"
    window.go_to_page(2)
    window.press("Ctrl+F")
    assert (bar.text_in_box(), bar.count()) == ("heron", "4 of 6")
    assert len(bar.highlights()) == 6, "the matches are highlighted again"
    assert window.page_shown() == 2, "the window stays on page 2"

    bar.press_in_box("Esc")
    window.click_page(4)
    window.press("Delete")
    window.press("Ctrl+F")
    current = only(bar.current(), "an orange highlight")
    assert bar.count() == "3 of 5"
    assert (window.page_labels()[current.page - 1], current.corners) == ("Page 17", kept), "the same match"


@pytest.mark.case("FIND-13")
def test_list_all_and_a_search_that_finds_nothing(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    bar = window.find_bar
    window.go_to_page(12)
    bar.search_for("heron")
    bar.click("List All")
    rows = bar.rows()
    assert [row.page for row in rows] == [4, 9, 9, 17, 21, 28]
    assert rows[0].text == "A heron stood on the slipway. …"
    assert bar.chosen_row() == 4

    bar.click_row(2)
    assert (bar.count(), bar.current_page()) == ("2 of 6", 9)
    before = window.scrolled_to()
    for _ in range(3):
        window.press("Down")
    assert (bar.chosen_row(), bar.count(), window.scrolled_to()) == (5, "2 of 6", before), "Down moves only the row"
    window.press("Return")
    assert (bar.count(), bar.current_page()) == ("5 of 6", 21)
    bar.click("Next")
    assert (bar.count(), bar.current_page(), bar.chosen_row()) == ("6 of 6", 28, 6)

    bar.add("n")
    assert (bar.text_in_box(), bar.count(), bar.list_is_open()) == ("heronn", "No results", False)
    assert [name for name in ("Previous", "Next", "List All") if bar.can_click(name)] == []
    bar.press_in_box("Backspace")
    assert bar.list_is_open() and len(bar.rows()) == 6, "the list and the six matches are back"
    bar.empty()
    assert (bar.count(), bar.highlights()) == ("", [])
    bar.add("   ")
    assert bar.count() == "No results"


@pytest.mark.case("FIND-14")
def test_a_header_every_page_shares(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("long-report.pdf")).find_bar
    bar.search_for("Meridian")
    assert bar.count() == "1 of 30"
    assert [(h.page, h.covers) for h in bar.highlights()] == [(n, "Meridian") for n in range(1, 31)]


@pytest.mark.case("FIND-15")
def test_text_hidden_by_how_it_is_drawn(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("page-content.pdf")
    window = user.open(path)
    bar = window.find_bar
    wrong = differences(bar, expected.FIND_15)
    if (options := bar.options()) != [MATCH_CASE, WHOLE_WORDS]:
        wrong.append(f"the tick boxes are {options}")
    window.choose("View ▸ Fit Width")
    for word, beside in expected.FIND_15_NO_SIZE:
        window.go_to_page(4)
        bar.search_for(word)
        line = line_at(path, 1, beside)
        if window.page_shown() != 1 or not window.shows(1, line):
            wrong.append(f"{word}: its place on page 1 is not on screen")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-16")
def test_invisible_characters_inside_a_word(user: User, copy_pdf: CopyPdf) -> None:
    no_differences(user.open(copy_pdf("page-content.pdf")).find_bar, expected.FIND_16)


@pytest.mark.case("FIND-17")
def test_covered_text(user: User, copy_pdf: CopyPdf) -> None:
    no_differences(user.open(copy_pdf("page-content.pdf")).find_bar, expected.FIND_17)


@pytest.mark.case("FIND-18")
def test_text_cut_off_and_text_that_runs_off_the_page(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("page-content.pdf")).find_bar
    wrong = differences(bar, expected.FIND_18)
    bar.search_for("EDGEWORD")
    if [round(h.right()) for h in bar.current()] != [612]:
        wrong.append("EDGEWORD: its highlight does not end at the edge of the page")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-19")
def test_cropping_a_page_while_the_find_bar_is_open(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    bar = window.find_bar
    window.go_to_page(4)
    bar.search_for("heron")
    assert (bar.count(), bar.current_page()) == ("1 of 6", 4)
    window.crop(4, (20, 420, 590, 770))
    assert bar.count().startswith("5 matches"), bar.count()
    assert bar.current() == []
    bar.click("Next")
    assert (bar.count(), bar.current_page()) == ("1 of 5", 9)
    window.choose("Edit ▸ Undo")
    assert (bar.count(), bar.current_page()) == ("2 of 6", 9)

    window = user.open(copy_pdf("settlement.pdf"))
    window.go_to_page(4)
    bar = window.find_bar
    bar.search_for("Imogen Harkness")
    assert (bar.count(), bar.current_page()) == ("6 of 6", 4)
    window.crop(4, (20, 60, 590, 420))
    assert bar.count().startswith("5 matches"), bar.count()


@pytest.mark.case("FIND-20")
def test_scans_pictures_and_drawn_shapes(user: User, copy_pdf: CopyPdf) -> None:
    no_differences(user.open(copy_pdf("page-content.pdf")).find_bar, expected.FIND_20)


@pytest.mark.case("FIND-21")
def test_layers_that_are_on_and_off(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("layers.pdf")).find_bar
    bar.search_for("WORD")
    bar.click("List All")
    assert {row.text: row.label for row in bar.rows()} == expected.FIND_21
    assert bar.count() == "1 of 5"
    assert [h.covers for h in bar.highlights()] == ["WORD"] * 5


@pytest.mark.case("FIND-22")
def test_text_given_to_screen_readers(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("screen-reader.pdf")
    bar = user.open(path).find_bar
    wrong = differences(bar, expected.FIND_22)
    bar.search_for("Smith")
    signature = drawings(path)[0]
    covered = [h for h in bar.current() if h.around(signature)]
    if len(covered) != 1:
        wrong.append("Smith: the whole signature is not highlighted")
    bar.search_for("WORD")
    if (labels := [row.label for row in bar.rows()]) != [label for _covers, label in expected.FIND_22_WORD]:
        wrong.append(f"WORD: the labels are {labels}")

    path = copy_pdf("settlement.pdf")
    bar = user.open(path).find_bar
    bar.search_for("Imogen Harkness")
    bar.click("List All")
    signature = box(*pictures(path, page=4)[-1])
    *_others, last = bar.highlights()
    if (bar.rows()[-1].label, last.page) != ("Screen-reader text", 4) or not same_place(last.corners, signature):
        wrong.append(f"Imogen Harkness: the last match is {last}, and the signature is {signature}")
    bar.search_for("Harkness")
    bar.window.make_narrow()
    if (tags := bar.tags()) != [int(row.label is not None) for row in bar.rows()] or len(set(tags)) == 1:
        wrong.append(f"Harkness: the rows with a tag are {tags}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-23")
def test_comments_and_the_notes_of_highlights(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("annotations.pdf"))
    bar = window.find_bar
    wrong = differences(bar, expected.FIND_23)
    bar.search_for("ECHOWORD")
    if (labels := [row.label for row in bar.rows()] if bar.list_is_open() else []) != expected.FIND_23_ECHO:
        wrong.append(f"ECHOWORD: the labels are {labels}")
    assert not wrong, "\n" + "\n".join(wrong)

    # Going to a comment opens its note, and going to another match closes it.
    assert (bar.count(), window.open_note()) == ("1 of 2", None), "the word on the page has no note open"
    window.press("Return")  # the find bar keeps the keyboard
    note = window.open_note()
    assert (bar.count(), bar.label()) == ("2 of 2", COMMENT)
    assert note is not None and (note.text, note.marked) == ("ECHOWORD", ["ECHOWORD"])
    assert bar.has_keyboard()
    window.press("Return")
    assert (bar.count(), window.open_note()) == ("1 of 2", None), "the note is closed"

    bar.search_for("NOTEWORD")
    note = window.open_note()
    assert note is not None and (note.text, note.marked) == ("Ask Priya about the NOTEWORD figure.", ["NOTEWORD"])
    icon = fitz.Rect(330, 98, 346, 114)  # where the page shows the sticky note
    assert [h.on_screen and h.around(icon) for h in bar.current()] == [True], "the icon is highlighted"
    window.click_in_note()
    window.click_on_page(1, 200, 700)  # empty
    assert window.open_note() is None, "clicking away closes it"
    assert not window.can_choose("Edit ▸ Undo"), "opening a note changes nothing"
    no_differences(user.open(copy_pdf("inspection.pdf")).find_bar, expected.FIND_23_RING)


@pytest.mark.case("FIND-24")
def test_text_boxes_stamps_and_marks_that_cover_text(user: User, copy_pdf: CopyPdf) -> None:
    no_differences(user.open(copy_pdf("annotations.pdf")).find_bar, expected.FIND_24)


@pytest.mark.case("FIND-25")
def test_form_fields(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("form-fields.pdf")).find_bar
    bar.search_for("WORD")
    bar.click("List All")
    rows = bar.rows()
    assert sorted((row.page, row.text) for row in rows) == expected.FIND_25_WORD
    assert {row.label for row in rows} == {FORM_FIELD}
    no_differences(bar, expected.FIND_25)


@pytest.mark.case("FIND-26")
def test_what_you_add_is_found_before_you_save(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("form-fields.pdf")
    window = user.open(path)
    bar = window.find_bar
    blank = line_at(path, 1, "A blank field with a default, a tip and a name")
    window.click_on_page(1, 400, (blank.y0 + blank.y1) / 2)
    window.type("pelican")
    window.press("Return")
    window.go_to_page(2)
    window.choose("Tools ▸ Add Text Box")
    window.click_on_page(2, 100, 300)
    window.type("pelican")
    window.click_on_page(2, 300, 600)  # away from the box, which ends typing in it
    heading = line_at(path, 2, "The same field again")
    middle = (heading.y0 + heading.y1) / 2
    window.choose("Tools ▸ Note")
    window.drag_on_page(2, (heading.x0 + 1, middle), (heading.x1 - 1, middle))
    window.type("pelican")
    window.click_on_page(2, 300, 600)

    three = sorted([(1, FORM_FIELD), (2, TEXT_BOX), (2, COMMENT)])

    def check(when: str) -> None:
        assert bar.count().endswith(" of 3"), f"{when}: {bar.count()}"
        if not bar.list_is_open():
            bar.click("List All")
        assert sorted((row.page, row.label or "none") for row in bar.rows()) == three, when

    bar.search_for("pelican")
    check("before saving")
    window.double_click_on_page(2, 110, 305)
    window.press("Ctrl+A")
    window.type("puffin")
    window.click_on_page(2, 300, 600)
    assert bar.count().rpartition(" ")[2] == "2" or bar.count() == "2 matches", bar.count()
    window.choose("Edit ▸ Undo")
    assert len(bar.rows()) == 3, "after Undo"
    window.save()
    assert sorted((row.page, row.label or "none") for row in bar.rows()) == three, "after saving"


@pytest.mark.case("FIND-27")
def test_the_options_work_on_every_kind_of_match(user: User, copy_pdf: CopyPdf) -> None:
    wrong = []
    for name, rows in expected.FIND_27.items():
        wrong += differences(user.open(copy_pdf(name)).find_bar, rows)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-29")
def test_words_in_the_file_that_find_leaves_alone(user: User, copy_pdf: CopyPdf) -> None:
    wrong = differences(user.open(copy_pdf("whole-file.pdf")).find_bar, expected.FIND_29_WHOLE_FILE)
    wrong += differences(user.open(copy_pdf("screen-reader.pdf")).find_bar, expected.FIND_29_SCREEN_READER)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-31")
def test_where_a_word_ends(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("words.pdf")).find_bar
    bar.search_for("ZX4471")
    bar.click("List All")
    assert [row.text for row in bar.rows()] == list(expected.FIND_31), "without Whole words"
    bar.tick(WHOLE_WORDS)
    assert [row.text for row in bar.rows()] == [form for form, whole in expected.FIND_31.items() if whole]
    assert bar.count().endswith(" of 8")
    assert [h.covers for h in bar.highlights()] == ["ZX4471"] * 8, "each highlights ZX4471 only"
    bar.search_for("Smith")
    assert bar.count().endswith(" of 2")
    assert [(row.page, "Smith-" in row.text) for row in bar.rows()] == [(1, True)] * 2
    assert HIDDEN not in {row.label for row in bar.rows()}


@pytest.mark.case("FIND-32")
def test_straight_quotes_and_curly_ones(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("words.pdf")).find_bar
    bar.search_for("bakers")
    bar.click("List All")
    wrong = []
    for ticked, searches in expected.FIND_32_STEPS:
        bar.tick_only(ticked)
        for search, lines in searches.items():
            bar.search_for(search)
            found = [] if bar.count() == "No results" else [row.text for row in bar.rows()]
            if found != list(lines):
                wrong.append(f"{search!r} with {ticked}: it finds {found}, not {list(lines)}")
            covers = {h.covers.translate(expected.STRAIGHT) for h in bar.highlights()}
            if covers != ({search.translate(expected.STRAIGHT)} if lines else set()):
                wrong.append(f"{search!r} with {ticked}: the highlights cover {covers}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-33")
def test_paragraphs_columns_and_backgrounds(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("annual-report.pdf")).find_bar
    no_differences(bar, expected.FIND_33)
    bar.search_for("tidal barrier commission")
    bar.click_row(2)
    left, *right = bar.current()
    assert left.covers == "tidal" and "".join(h.covers for h in right) == "barriercommission"
    assert left.right() < min(h.left() for h in right), "it is highlighted in both columns"


@pytest.mark.case("FIND-34")
def test_pictures_over_part_of_the_words(user: User, copy_pdf: CopyPdf) -> None:
    no_differences(user.open(copy_pdf("annual-report.pdf")).find_bar, expected.FIND_34)


@pytest.mark.case("FIND-35")
def test_tables(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("tables.pdf"))
    bar = window.find_bar
    no_differences(bar, expected.FIND_35)
    for search, lines in expected.FIND_35_LINES.items():
        bar.search_for(search)
        assert len(bar.current()) == lines, f"{search} is highlighted on each of its lines"
    bar.search_for("Waiting list")
    [heading] = bar.current()
    assert heading.height() > heading.width(), "its heading is turned on its side"

    for row, first_word, last_word in ((expected.FIND_35_ROW, (60, 278), (433, 300)),
                                       (expected.FIND_35_HEADINGS, (60, 464), (286, 464))):
        window.drag_on_page(1, first_word, last_word)
        window.press("Ctrl+C")
        bar.paste()
        assert bar.text_in_box().splitlines() == list(row), "the row is pasted with its line ends"
        assert bar.count() == "1 of 1"
        assert [h.covers for h in bar.current()] == [plain(line) for line in row]
    assert [h.height() > h.width() for h in bar.current()] == expected.FIND_35_TURNED


@pytest.mark.case("FIND-36")
def test_a_scanned_letter(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("scanned-letter.pdf")).find_bar
    for search, found in expected.FIND_36.items():
        bar.search_for(search)
        if not bar.list_is_open():
            bar.click("List All")
        assert {row.page: row.label for row in bar.rows()} == found, search
        assert bar.count() == f"1 of {len(found)}", search
        for page in found:
            covers = "".join(h.covers for h in bar.highlights(page))
            assert covers == plain(search), f"{search}, page {page}"


@pytest.mark.case("FIND-37")
def test_accents_dashes_and_other_alphabets(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("annual-report.pdf")).find_bar
    no_differences(bar, expected.FIND_37 + expected.FIND_37_MATCH_CASE)


@pytest.mark.case("FIND-38")
def test_a_heading_with_its_letters_spaced_out(user: User, copy_pdf: CopyPdf) -> None:
    no_differences(user.open(copy_pdf("annual-report.pdf")).find_bar, expected.FIND_38)


@pytest.mark.case("FIND-39")
def test_text_that_runs_on_from_a_drawing(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("lease.pdf")
    bar = user.open(path).find_bar
    wrong = differences(bar, expected.FIND_39)
    capital, _ring, signature, *_seal = drawings(path)
    for search, drawing in (("Once a year", capital), ("landlord: John Smith", signature)):
        bar.search_for(search)
        if not any(h.around(drawing) for h in bar.current()):
            wrong.append(f"{search}: the whole drawing is not highlighted")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-40")
def test_a_word_that_starts_with_a_large_letter(user: User, copy_pdf: CopyPdf) -> None:
    for name, rows in expected.FIND_40.items():
        no_differences(user.open(copy_pdf(name)).find_bar, rows)


@pytest.mark.case("FIND-41")
def test_a_spaced_out_heading_with_two_letters_close_together(user: User, copy_pdf: CopyPdf) -> None:
    no_differences(user.open(copy_pdf("settlement.pdf")).find_bar, expected.FIND_41)


def not_as_expected(bar: FindBar, right: Matches, *ticked: tuple[str, ...]) -> list[str]:
    """Search for each of ``right``, with each set of options, and say where the count, and the text and the labels in
    List All, differ."""
    wrong = []
    bar.open()
    for options in ticked:
        bar.tick_only(options)
        for search, matches in right.items():
            bar.search_for(search)
            count = f"1 of {len(matches)}" if matches else "No results"
            if bar.count() != count:
                wrong.append(f"{search!r} with {options}: the count is {bar.count()!r}, not {count}")
            if bar.count() == "No results":
                continue
            if not bar.list_is_open():
                bar.click("List All")
            listed = [(row.text, row.label) for row in bar.rows()]
            if listed != matches:
                wrong.append(f"{search!r} with {options}: {listed}, not {matches}")
    return wrong


@pytest.mark.case("FIND-42")
def test_text_over_text_of_the_same_size(user: User, copy_pdf: CopyPdf) -> None:
    wrong = not_as_expected(user.open(copy_pdf("overlaps.pdf")).find_bar, expected.FIND_42, ())
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-43")
def test_large_and_small_text_over_each_other(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("overlaps.pdf")
    bar = user.open(path).find_bar
    wrong = not_as_expected(bar, expected.FIND_43, (MATCH_CASE,), BOTH)
    for search in expected.FIND_43:
        bar.search_for(search)
        corners = [h.corners for h in bar.current()]
        if len(corners) != 1 or not same_place(corners[0], box(*line_at(path, 2, search))):
            wrong.append(f"{search!r}: its highlight is {corners}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-44")
def test_text_over_text_in_another_direction(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("overlaps.pdf")
    window = user.open(path)
    bar = window.find_bar
    wrong = not_as_expected(bar, expected.FIND_44, BOTH)
    for search in ("CHECKED", "UPWARD"):
        bar.search_for(search)
        if not same_place(only(bar.current(), search).corners, box(*line_at(path, 3, search))):
            wrong.append(f"{search}: its highlight is {bar.current()}")
    word = tilted_word(path, 3, "RECEIVED")
    bar.search_for("RECEIVED")
    for when in ("", "after Rotate Right"):
        if when:
            window.choose("Edit ▸ Rotate Right")
        highlight = only(bar.current(), f"RECEIVED {when}")
        if bar.count() != "1 of 1" or not tilted(highlight.corners) or not same_place(highlight.corners, word):
            wrong.append(f"RECEIVED {when}: {bar.count()}, and its highlight is {highlight.corners}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-45")
def test_a_word_printed_twice_to_look_bold(user: User, copy_pdf: CopyPdf) -> None:
    wrong = not_as_expected(user.open(copy_pdf("overlaps.pdf")).find_bar, expected.FIND_45, (MATCH_CASE,), BOTH)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-46")
def test_a_line_drawn_in_pieces(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("pieces.pdf")).find_bar
    wrong = not_as_expected(bar, expected.FIND_46, BOTH)
    for search in (search for search, matches in expected.FIND_46.items() if matches):
        bar.search_for(search)
        covers = [sorted(h.covers) for h in bar.current()]   # in the order the file draws the letters
        if covers != [sorted(plain(search))]:
            wrong.append(f"{search!r}: its highlight covers {covers}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-47")
def test_a_short_word_drawn_backwards(user: User, copy_pdf: CopyPdf) -> None:
    wrong = not_as_expected(user.open(copy_pdf("pieces.pdf")).find_bar, expected.FIND_47, ())
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-48")
def test_text_written_from_top_to_bottom(user: User, copy_pdf: CopyPdf) -> None:
    bar = user.open(copy_pdf("downwards.pdf")).find_bar
    wrong = not_as_expected(bar, expected.FIND_48, (MATCH_CASE,))
    for search, place in expected.FIND_48_PLACES.items():
        bar.search_for(search)
        shapes = [h.corners for h in bar.current()]
        if len(shapes) != 1 or not in_column(shapes[0], place):
            wrong.append(f"{search!r}: its highlight is {shapes}")
    assert not wrong, "\n" + "\n".join(wrong)


def on_letters(bar: FindBar) -> list[tuple[int, str]]:
    """The page of each match, and the letters its shape covers."""
    return [(shape.page, shape.covers) for shape in bar.highlights()]


@pytest.mark.case("FIND-49")
def test_text_that_remove_crop_shows_again(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("long-report.pdf")
    words = line_at(path, 4, "heron stood")
    window = user.open(path)
    window.crop(4, (20, 420, 590, 770))
    window.save()
    window.choose("File ▸ Close")
    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.click_page(4)
    window.choose("Tools ▸ Remove Crop")
    window.go_to_page(4)
    there = words - (20, 420, 20, 420)   # the file measures from the corner of the crop
    assert window.has_ink(4, there), "the words show"

    middle = (there.y0 + there.y1) / 2
    window.drag_on_page(4, (there.x0 + 1, middle), (there.x1 - 1, middle))
    copied = window.copied()
    six = [(page, "heron") for page in (4, 9, 9, 17, 21, 28)]
    window.find_bar.search_for("heron")
    assert (copied, on_letters(window.find_bar)) == ("heron stood", six)

    window.save()
    window.choose("File ▸ Close")
    window = user.open(path)
    window.find_bar.search_for("heron")
    assert (on_letters(window.find_bar), window.shape_on_page(4)) == (six, "tall"), "after saving"


@pytest.mark.case("FIND-50")
def test_text_boxes_stamps_and_fields_that_do_not_show(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("two-labels.pdf"))
    bar = window.find_bar
    wrong = not_as_expected(bar, expected.FIND_50, ())
    assert not wrong, "\n" + "\n".join(wrong)
    assert bar.label() == "1 hidden, 3 covered, 1 partly cut off"
    bar.click_row(2)
    assert (bar.count(), bar.label()) == ("2 of 6", "Text box, Covered text")
    assert "a text box" in bar.tip(2) and "under something else" in bar.tip(2), bar.tip(2)
    assert bar.tags() == [0, 2, 2, 2, 2, 2]
    window.make_narrow()
    assert bar.tags() == [0, 2, 2, 2, 2, 2]
