"""The app's cases in functional_tests/cases/PAGES.md: organizing pages."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests import other_readers
from functional_tests.app.form import Form
from functional_tests.app.redact_panel import QUESTION
from functional_tests.app.window import User, Window
from functional_tests.conftest import fingerprint
from functional_tests.letters import line_at, plain
from functional_tests.saved_file import (
    answers,
    bookmarks,
    bookmarks_astray,
    button_jumps_to,
    labels,
    layers,
    looks_different,
    marks_of,
    marks_on_paper,
    page_reads,
    pages_not_shown,
    parts_with,
    places_on_paper,
    shapes,
    stored,
    text_boxes,
    turns,
)

ALL = ["Page 1", "Page 2", "Page 3", "Page 4", "Page 5", "Page 6"]


@pytest.mark.case("PAGES-01")
def test_turns_add_up(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.click_page(6, ctrl=True)
    window.choose("Edit ▸ Rotate Right")
    window.choose("Edit ▸ Rotate Right")
    window.choose("Edit ▸ Rotate Left")
    window.click_page(3)
    for _ in range(4):
        window.choose("Edit ▸ Rotate Right")
    window.save()

    assert [window.looks(n) for n in range(1, 7)] == [0, 90, 0, 0, 0, 90], "in the Pages tab"
    assert [window.shape_on_page(n) for n in range(1, 7)] == ["tall", "wide", "tall", "wide", "tall", "wide"]
    assert labels(path) == ALL
    assert turns(path) == [0, 90, 0, 0, 0, 180], "the saved file: page 3's turn is 0, not 360"


@pytest.mark.case("PAGES-03")
def test_rotate_a_page_then_drag_it_with_another(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.click_page(3)
    window.choose("Edit ▸ Rotate Right")
    window.click_page(2)
    window.click_page(3, ctrl=True)
    window.drag_selected_pages(onto=window, below=5)

    moved = ["Page 1", "Page 4", "Page 5", "Page 2", "Page 3", "Page 6"]
    assert window.page_labels() == moved
    assert window.looks(5) == 90, "page 3 keeps its turn"
    window.press("Ctrl+Z")
    assert window.page_labels() == ALL, "the first Ctrl+Z puts the pages back"
    assert window.looks(3) == 90, "and page 3 is still turned"
    window.press("Ctrl+Z")
    assert window.looks(3) == 0, "the second Ctrl+Z turns page 3 back upright"
    window.choose("Edit ▸ Redo")
    window.choose("Edit ▸ Redo")
    assert window.page_labels() == moved, "Redo twice"
    assert window.looks(5) == 90, "Redo twice: page 3 is turned"

    window.save()
    assert labels(path) == moved
    assert turns(path) == [0, 0, 0, 0, 90, 90], "page 3's turn is 90, and page 6 keeps its own"
    assert bookmarks_astray(path) == [], "each bookmark goes to the page with its name"


@pytest.mark.case("PAGES-04")
def test_drag_pages_into_another_window(user: User, copy_pdf: Callable[..., Path]) -> None:
    first = copy_pdf("six-pages.pdf")
    other = copy_pdf("six-pages.pdf", as_name="other.pdf")
    before = fingerprint(first)
    window = user.open(first)
    other_window = user.open(other)
    window.choose("View ▸ Sidebar")
    other_window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.choose("Edit ▸ Rotate Left")
    window.click_page(2)
    window.click_page(4, ctrl=True)
    window.drag_selected_pages(onto=other_window, above=1)

    eight = ["Page 2", "Page 4", *ALL]
    assert other_window.page_labels() == eight
    assert other_window.looks(1) == 270, "its first page is turned a quarter turn to the left"
    assert other_window.shape_on_page(2) == "wide", "its second page is page 4, still wide"
    assert window.page_labels() == ALL, "six-pages.pdf still has its six pages"
    assert window.looks(2) == 270, "with page 2 turned to the left"

    other_window.save()
    assert labels(other) == eight
    assert turns(other)[0] == 270, "the first page's turn is 270"
    assert turns(other)[-1] == 90, "the last page keeps its turn of 90"
    assert shapes(other)[1] == "wide"
    assert fingerprint(first) == before, "six-pages.pdf is unchanged on disk"


@pytest.mark.case("PAGES-05")
def test_undo_a_delete_that_came_before_other_edits(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.click_page(4, ctrl=True)
    window.press("Delete")
    assert window.page_labels() == ["Page 1", "Page 3", "Page 5", "Page 6"], "Delete takes pages 2 and 4"
    window.click_page(3)  # the page that shows "Page 5"
    window.choose("Edit ▸ Rotate Right")
    window.press("Ctrl+Z")
    window.press("Ctrl+Z")

    assert window.page_labels() == ALL, "the six pages again"
    assert [window.looks(n) for n in range(1, 7)] == [0] * 6, "as they were when the file opened"
    assert window.page_count_shown() == "of 6"
    assert not window.can_choose("File ▸ Revert to Saved"), "no unsaved changes"

    window.choose("Edit ▸ Redo")
    four = ["Page 1", "Page 3", "Page 5", "Page 6"]
    assert window.page_labels() == four
    assert window.looks(3) == 0, "page 5 is upright"
    window.save()
    assert labels(path) == four
    assert turns(path) == [0, 0, 0, 90], "page 6 keeps its turn of 90"
    assert [title for title, _page in bookmarks(path)] == four, "the bookmarks of pages 2 and 4 are gone"
    assert bookmarks_astray(path) == [], "each bookmark goes to the page with its name"


@pytest.mark.case("PAGES-08")
def test_how_a_drag_looks(user: User, copy_pdf: Callable[..., Path]) -> None:
    window = user.open(copy_pdf("six-pages.pdf"))
    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.click_page(3, ctrl=True)
    held = window.drag_selected_pages(onto=window, below=5)

    assert held.badge_shown(), "the picture under the pointer has a round blue badge in its top corner"
    assert held.line_between(5, 6), "a blue line between pages 5 and 6 shows where the pages will land"
    assert window.page_labels() == ["Page 1", "Page 4", "Page 5", "Page 2", "Page 3", "Page 6"], "after letting go"


@pytest.mark.case("PAGES-09")
def test_other_programs_read_the_file_after_many_page_edits(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)
    other_window = user.open(copy_pdf("six-pages.pdf", as_name="other.pdf"))
    window.choose("View ▸ Sidebar")
    other_window.choose("View ▸ Sidebar")

    window.click_page(3)
    window.choose("Edit ▸ Rotate Right")
    window.click_page(2)
    window.click_page(3, ctrl=True)
    window.drag_selected_pages(onto=window, below=5)
    assert window.page_labels() == ["Page 1", "Page 4", "Page 5", "Page 2", "Page 3", "Page 6"], "step 2"
    window.click_page(2)  # the page that shows "Page 4"
    window.choose("Edit ▸ Delete Pages")
    assert window.page_labels() == ["Page 1", "Page 5", "Page 2", "Page 3", "Page 6"], "step 3"
    other_window.click_page(4)
    other_window.drag_selected_pages(onto=window, below=5)
    assert window.page_labels() == ["Page 1", "Page 5", "Page 2", "Page 3", "Page 6", "Page 4"], "step 4"
    window.save()

    order = ["Page 1", "Page 5", "Page 2", "Page 3", "Page 6", "Page 4"]
    differences = []
    for read in (other_readers.klarpdf, other_readers.pdfium, other_readers.pypdf):
        reading = read(path)
        named = {title for title, _page in reading.bookmarks}
        astray = [(title, page) for title, page in reading.bookmarks if title != page]
        for what, seen, expected in [
            ("the order", reading.labels, order),
            ("the turns", reading.turns, [0, 0, 0, 90, 90, 0]),
            ("the last page's shape", reading.shapes[-1:], ["wide"]),
            ("missing bookmarks", sorted({"Page 1", "Page 2", "Page 3", "Page 5", "Page 6"} - named), []),
            ("bookmarks going to another page", astray, []),
        ]:
            if seen != expected:
                differences.append(f"{reading.program} reads {what} as {seen}, not {expected}")
    assert differences == [], "\n".join(differences)


@pytest.mark.case("PAGES-16")
def test_stay_on_a_page_that_is_short(user: User, copy_pdf: Callable[..., Path]) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    window.choose("View ▸ Sidebar")
    window.crop(4, (20, 420, 590, 770))
    assert (window.page_shown(), window.page_marked()) == (4, 4), "after the crop"
    window.go_to_page(2)
    window.go_to_page(4)   # it checks what the page box shows
    window.choose("Edit ▸ Undo")
    assert (window.page_shown(), window.page_marked()) == (4, 4), "after Undo"


@pytest.mark.case("PAGES-17")
def test_marks_stay_on_their_words_when_a_page_is_cropped(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("long-report.pdf")
    charts, heron = "The harbourmaster compared the older charts", "A heron stood on the slipway."
    lower, upper = line_at(path, 4, charts), line_at(path, 4, heron)
    window = user.open(path)

    window.go_to_page(4)
    window.highlight(4, lower)
    window.choose("Tools ▸ Add Text Box")
    window.click_on_page(4, 28, 700)
    window.type("Check")
    window.click_on_page(4, 560, 740)   # away from the box, which ends typing in it
    window.save()
    marks = marks_on_paper(path, 4)
    assert set(marks) == {plain(charts), "Check"}

    window.crop(4, (20, 420, 590, 770))
    window.save()
    window.choose("File ▸ Close")
    window = user.open(path)
    assert marks_on_paper(path, 4) == marks, "after the crop"

    window.choose("View ▸ Sidebar")
    window.click_page(4)
    window.choose("Tools ▸ Remove Crop")
    window.choose("View ▸ Fit Page")
    there = upper - (20, 420, 20, 420)   # the file measures from the corner of the crop
    assert window.has_ink(4, there), "the upper half shows"
    window.highlight(4, there)
    window.save()
    three = marks_on_paper(path, 4)
    assert three == marks | {plain(heron): three[plain(heron)]}, "after Remove Crop"
    assert plain(heron) in page_reads(path, 4)
    window.click_page(4)
    window.choose("Edit ▸ Rotate Right")
    window.crop(4, (20, 20, 600, 400))
    window.save()
    assert [label for label in ("Page4", plain(heron), plain(charts)) if label in page_reads(path, 4)] == [
        "Page4", plain(heron)]
    assert marks_on_paper(path, 4) == three, "after the second crop"

    window.click_page(4)
    window.choose("Tools ▸ Remove Crop")
    assert window.shape_on_page(4) == "wide", "the page is still on its side"
    window.save()
    assert marks_on_paper(path, 4) == three, "with no crop"
    assert plain(charts) in page_reads(path, 4)


@pytest.mark.case("PAGES-18")
def test_start_to_crop_on_a_word(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("long-report.pdf")
    line = line_at(path, 4, "A heron stood on the slipway.")
    word, end = (line.x0 + 20, (line.y0 + line.y1) / 2), (580, line.y0 + 200)
    window = user.open(path)
    window.go_to_page(4)

    window.choose("Tools ▸ Crop Pages")
    window.user.watch.answer("This Page")
    window.drag_on_page(4, word, end, after_click=True)
    assert window.shape_on_page(4) == "wide", "only the area is left"
    window.choose("Edit ▸ Undo")

    window.choose("Tools ▸ Rectangle")
    window.drag_on_page(4, word, end, after_click=True)
    window.save()
    assert marks_of(path, 4) == ["Square"]

    window.choose("Tools ▸ Redact")
    window.drag_on_page(4, (20, 420), (300, 600), after_click=True)
    [black] = window.marks(4)
    assert black.around(fitz.Rect(20, 420, 300, 600))


@pytest.mark.case("PAGES-19")
def test_start_to_crop_on_what_is_being_typed(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("long-report.pdf")
    window = user.open(path)

    def crop_from(position: int, start: tuple[float, float]) -> None:
        window.choose("Tools ▸ Crop Pages")
        window.user.watch.answer("This Page")
        window.drag_on_page(position, start, (580, start[1] + 120))
        assert window.shape_on_page(position) == "wide", "only the area is left"

    window.go_to_page(4)
    window.choose("Tools ▸ Add Text Box")
    window.click_on_page(4, 28, 300)
    window.type("Check")
    crop_from(4, (35, 305))
    window.save()
    assert set(marks_on_paper(path, 4)) == {"Check"}

    window = user.open(copy_pdf("berth-form.pdf"))
    form = Form(window)
    form.replace("boat", "Meridian Dawn")
    crop_from(1, form.middle_of("boat"))
    window.choose("Edit ▸ Undo")
    assert form.shows("boat") == "Meridian Dawn"
    form.click_row("service", "Water")
    crop_from(1, form.middle_of("service"))
    window.choose("Edit ▸ Undo")
    assert form.marked("service") == ["Water"]


def draw(window: Window, tool: str, start: tuple[float, float], end: tuple[float, float]) -> None:
    """Draw something on page 4."""
    window.choose(f"Tools ▸ {tool}")
    window.drag_on_page(4, start, end)


def near(place: fitz.Rect, wanted: tuple[float, float, float, float], within: float = 2.5) -> bool:
    return all(abs(a - b) <= within for a, b in zip(place, wanted, strict=True))


def middle(place: fitz.Rect) -> tuple[float, float]:
    return (place.x0 + place.x1) / 2, (place.y0 + place.y1) / 2


@pytest.mark.case("PAGES-20")
def test_what_a_crop_cuts_off_does_not_show(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("long-report.pdf")
    first = line_at(path, 4, "The harbourmaster compared the older charts")
    last = line_at(path, 4, "as the plan required. Each crew compared the drainage plan without closing the port.")
    ends = (first.x0 + 1, first.y0 + 5), (last.x1 - 1, last.y1 - 5)
    corners = (50, first.y0 - 6), (560, last.y1 + 6)
    window = user.open(path)
    window.go_to_page(4)

    for keys in ("Ctrl+H", "Ctrl+U"):
        window.drag_on_page(4, *ends)
        window.press(keys)
    draw(window, "Rectangle", *corners)
    draw(window, "Line", *corners)
    window.add_text_box(4, (300, first.y0 + 28), ["Compare", "these", "charts"], then_click=(570, 740))
    window.crop(4, (200, 150, 590, first.y0 + 38))
    assert window.in_colour(4)
    assert window.bare_around(4), "nothing lies on the grey"
    assert not window.in_colour(5), "nothing lies on page 5"

    def copy_all() -> str:
        window.press("Ctrl+A")
        assert window.bare_around(4), "the blue ends at the edges"
        return plain(window.copied())

    copied = copy_all()
    window.save()
    shows = page_reads(path, 4).removesuffix("Compare")   # what a text box says is not copied with the page's words
    assert page_reads(path, 3) + shows + page_reads(path, 5) in copied, "what shows of page 4, and no more"
    window.choose("File ▸ Close")
    window = user.open(path)
    assert copy_all() == copied


@pytest.mark.case("PAGES-21")
def test_work_on_a_page_just_cropped(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("long-report.pdf")
    words = "Check the depth of the water here"
    window = user.open(path)
    window.go_to_page(3)
    window.choose("Tools ▸ Rectangle")
    window.drag_on_page(3, (80, 80), (160, 130))
    window.click_on_page(3, 120, 100)
    window.press("Ctrl+C")

    window.crop(4, (200, 400, 590, 780))
    window.press("Ctrl+V")
    draw(window, "Rectangle", (500, 690), (570, 750))
    window.add_text_box(4, (530, 480), [words], then_click=(210, 770))
    window.add_stamp(4, "Confidential", (395, 590))
    window.add_stamp(4, "Draft")
    user.watch.answer("Save", says="can no longer be moved or removed")
    window.save()

    places = places_on_paper(path, 4)
    pasted, drawn = places["Square"]
    assert near(pasted, (200, 400, 280, 450)), "as near to its old place as the crop allows"
    assert near(drawn, (500, 690, 570, 750))
    [typed] = places["FreeText"]
    assert near(typed, (530, 480, 590, typed.y1)), "it ends at the edge of the page"
    assert text_boxes(path, 4) == [plain(words)]
    [stamp], [watermark] = places["CONFIDENTIAL"], places["DRAFT"]
    assert middle(stamp) == pytest.approx((395, 590), abs=10)
    assert middle(watermark) == pytest.approx((395, 590), abs=15), "it lies over the part that shows"


@pytest.mark.case("PAGES-22")
def test_change_a_mark_that_a_crop_goes_through(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("long-report.pdf")
    window = user.open(path)
    window.go_to_page(4)
    draw(window, "Rectangle", (340, 640), (470, 760))
    window.add_text_box(4, (130, 690), ["one", "two", "three", "four", "five"], then_click=(570, 600))
    window.add_stamp(4, "Confidential", (120, 600))
    window.crop(4, (100, 400, 590, 720))
    assert window.bare_around(4), "the stamp ends at the edge"

    window.click_on_page(4, 400, 680)
    assert not window.in_colour(5), "nothing of the rectangle and its outline is on page 5"
    window.drag_on_page(4, (400, 680), (420, 680))
    window.press("Up")
    window.drag_on_page(4, (490, 639), (510, 609))
    window.double_click_on_page(4, 135, 695)
    window.press("Ctrl+Home")
    window.press("End")
    window.type(" more")
    window.click_on_page(4, 570, 600)

    window.choose("View ▸ Sidebar")
    window.click_page(4)
    window.choose("Tools ▸ Remove Crop")
    user.watch.answer("Save", says="can no longer be moved or removed")
    window.save()
    [rectangle] = places_on_paper(path, 4)["Square"]
    assert near(rectangle, (360, 609, 510, 759)), "its lower part is still there"
    assert text_boxes(path, 4) == ["onemoretwothreefourfive"]


@pytest.mark.case("PAGES-23")
def test_a_field_that_a_crop_goes_through(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("berth-form.pdf")
    window = user.open(path)
    form = Form(window)
    x, y = form.middle_of("boat")
    window.crop(1, (x, 20, 590, 700))
    assert window.bare_around(1), "the fields end at the edge"
    window.click_on_page(1, x - 60, y)
    assert form.nothing_open()
    window.click_on_page(1, x + 60, y)
    window.type("Meridian Dawn")
    window.save()
    assert stored(path, "boat") == "Meridian Dawn"


@pytest.mark.case("PAGES-24")
def test_the_sidebar_stays_as_it_was(user: User, copy_pdf: Callable[..., Path]) -> None:
    window = user.open(copy_pdf("settlement.pdf"))
    window.choose("View ▸ Sidebar")
    window.add_tab("Outline")
    assert window.sidebar_tabs() == (["Pages", "Outline"], "Pages")
    window.click_tab("Outline")
    entries = window.outline()
    assert entries == ["Settlement agreement", "Payments to Imogen Harkness", "Claim form", "Exhibit A"]
    window.click_arrow_in_outline("Settlement agreement")
    closed = [entries[0], *entries[2:]]
    assert window.outline() == closed
    window.highlight(1, line_at(window.path, 1, "This agreement"))
    assert window.outline() == closed
    window.add_tab("Annotations")
    tabs = ["Pages", "Outline", "Annotations"]
    assert window.sidebar_tabs() == (tabs, "Outline") and window.outline() == closed

    window.click_tab("Pages")
    window.draw_region(4, (500, 760, 560, 780))
    user.watch.read(QUESTION, "Apply and Save")
    window.save()
    assert not window.marks() and window.sidebar_tabs() == (tabs, "Pages") and window.page_marked() == 4
    window.click_tab("Outline")
    assert window.outline() == closed
    window.choose("Edit ▸ Rotate Right")
    user.watch.answer("Discard")
    window.choose("File ▸ Revert to Saved")
    assert window.sidebar_tabs() == (tabs, "Outline")


@pytest.mark.case("PAGES-25")
def test_a_deleted_page_is_gone_from_the_file(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    given, six = copy_pdf("mooring-permit.pdf"), copy_pdf("six-pages.pdf")
    shorter, alone = tmp_path / "shorter.pdf", tmp_path / "alone.pdf"
    first = {"permit.number": "MP-1187", "permit.page1.name": "Eleanor Whitcombe", "to-office": ""}
    second = {"permit.number": "MP-1187", "permit.page2.boat": "Meridian Star"}

    window, other = user.open(given), user.open(six)
    window.choose("View ▸ Sidebar")
    other.choose("View ▸ Sidebar")
    window.click_page(1)
    window.drag_selected_pages(onto=other, below=6)
    other.save()
    user.watch.save_to(alone)
    window.choose("File ▸ Export ▸ Selected Pages as PDF…")
    window.click_page(3)
    window.choose("Edit ▸ Delete Pages")
    user.watch.save_to(shorter)
    window.choose("File ▸ Save As…")

    for path in (shorter, alone, six):
        assert parts_with(path, "KESTREL", "Unpaid fines") == [], path.name
        assert pages_not_shown(path) == 0, path.name
    assert [answers(shorter, 1), answers(shorter, 2)] == [first, second]
    assert answers(alone, 1) == answers(six, 7) == first
    assert button_jumps_to(shorter, 1, "to-office") is None, "the button is there"
    window.go_to_page(1)
    window.click_on_page(1, *Form(window).middle_of("to-office"))
    assert window.page_shown() == 1, "and does nothing"


@pytest.mark.case("PAGES-26")
def test_a_layer_that_is_off_stays_off(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    settlement, layered = copy_pdf("settlement.pdf"), copy_pdf("layers.pdf")
    shorter, doubled, joined = (tmp_path / f"{name}.pdf" for name in ("shorter", "doubled", "joined"))

    window = user.open(settlement)
    window.choose("View ▸ Sidebar")
    window.click_page(4)
    window.choose("Edit ▸ Delete Pages")
    user.watch.save_to(shorter)
    window.choose("File ▸ Save As…")

    window = user.open(layered)
    window.click_page(1)
    window.choose("Edit ▸ Duplicate Pages")
    user.watch.save_to(doubled)
    window.choose("File ▸ Save As…")

    window = user.open(settlement)
    window.click_page(4)
    user.watch.save_to(layered, button="Open")
    window.choose("Edit ▸ Insert Pages from File…")
    user.watch.save_to(joined)
    window.choose("File ▸ Save As…")

    assert [looks_different(shorter, n, settlement, n) for n in (1, 2, 3)] == [None] * 3
    assert layers(shorter) == {"Legal review": "off"}, "the list has the layers of the pages that are left"
    assert [looks_different(doubled, n, layered, 1) for n in (1, 2)] == [None] * 2
    assert [looks_different(joined, n, settlement, n) for n in (1, 2, 3, 4)] == [None] * 4
    assert looks_different(joined, 5, layered, 1) is None
    assert layers(joined) == {"Legal review": "off", "Street names": "on", "Internal notes": "off", "Screen only": "on",
                              "Paper only": "off"}


@pytest.mark.case("PAGES-28")
def test_change_the_pages_while_you_type(user: User, copy_pdf: Callable[..., Path]) -> None:
    path, other, words = copy_pdf("six-pages.pdf"), copy_pdf("settlement.pdf"), "For the council"
    window = user.open(path)
    window.choose("View ▸ Sidebar")

    def type_on(page: int, *marked: int, at: tuple[int, int] = (300, 200)) -> None:
        """Type on a page, with the pages ``marked`` in the Pages tab. Nothing is clicked after that."""
        for number, one in enumerate(marked):
            window.click_page(one, ctrl=number > 0)
        window.go_to_page(page)
        window.choose("Tools ▸ Add Text Box")
        window.click_on_page(page, *at)
        window.type(words)

    def pages_with_it() -> list[str]:
        """The pages in the window, each with "*" when the text is on it."""
        return [label + "*" * len(window.text_boxes(place)) for place, label in enumerate(window.page_labels(), 1)]

    def start_again() -> None:
        user.watch.answer("Discard", "Discard all changes")
        window.choose("File ▸ Revert to Saved")
        assert pages_with_it() == ALL

    for number in (2, 6):
        type_on(number, number)
        window.choose("Edit ▸ Delete Pages")
        assert pages_with_it() == [page for page in ALL if page != f"Page {number}"]
        window.choose("Edit ▸ Undo")
        assert pages_with_it() == [page + "*" * (page == f"Page {number}") for page in ALL]
        start_again()

    for steps in (["Duplicate Pages"], ["Copy Pages", "Paste Pages"]):
        type_on(3, 3)
        for step in steps:
            window.choose(f"Edit ▸ {step}")
        assert pages_with_it() == [*ALL[:2], "Page 3*", "Page 3*", *ALL[3:]], steps
        start_again()
    type_on(3, 3)
    window.choose("Edit ▸ Cut Pages")
    window.choose("Edit ▸ Paste Pages")
    assert sorted(pages_with_it()) == [*ALL[:2], "Page 3*", *ALL[3:]]
    start_again()

    window.click_page(1)
    window.choose("Edit ▸ Copy Pages")
    inserted = {"Insert Blank Page": ["?"], "Paste Pages": ["Page 1"], "Insert Pages from File…": ["?"] * 4}
    for step, new in inserted.items():
        type_on(5, 1, 2)
        if "File" in step:
            user.watch.save_to(other, button="Open")
        window.choose(f"Edit ▸ {step}")
        assert pages_with_it() == [*ALL[:2], *new, *ALL[2:4], "Page 5*", "Page 6"], step
        start_again()

    window.click_page(1)
    window.choose("Edit ▸ Insert Blank Page")
    type_on(6)
    window.choose("Edit ▸ Undo")
    assert pages_with_it() == ["Page 1", "?", *ALL[1:]]
    window.choose("Edit ▸ Undo")
    assert pages_with_it() == ALL
    type_on(5)
    window.choose("Edit ▸ Redo")
    assert pages_with_it() == [*ALL[:4], "Page 5*", "Page 6"]
    start_again()

    window.crop(3, (100, 100, 500, 400))
    window.save()
    window.choose("File ▸ Close")
    window = user.open(path)   # its places are now measured from the corner of the crop
    type_on(3, 3, at=(200, 100))
    window.choose("Tools ▸ Remove Crop")
    window.save()
    assert marks_on_paper(path, 3) == {words: (pytest.approx(300, abs=2), pytest.approx(200, abs=2))}


@pytest.mark.case("PAGES-29")
def test_add_pages_again_from_a_file_that_has_changed(
        user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    window = user.open(copy_pdf("six-pages.pdf", as_name="B.pdf"))
    window.choose("View ▸ Sidebar")

    def drop(path: Path) -> list[str]:
        """Put the pages of a file after the last one, and give the labels of the new ones."""
        before = window.page_labels()
        window.drop_file(path, below=len(before))
        now = window.page_labels()
        assert now[:len(before)] == before
        return now[len(before):]

    assert drop(copy_pdf("settlement.pdf", as_name="D.pdf")) == ["?"] * 4
    assert drop(copy_pdf("six-pages.pdf", as_name="D.pdf")) == ALL

    photo = tmp_path / "photo.png"
    for width, height in ((90, 40), (40, 90)):
        fitz.Pixmap(fitz.csGRAY, (0, 0, width, height), False).save(photo)
        assert len(drop(photo)) == 1
    assert [window.shape_on_page(page) for page in (17, 18)] == ["wide", "tall"]

    given = user.open(copy_pdf("settlement.pdf", as_name="A.pdf"))
    given.click_page(1)
    given.drag_selected_pages(onto=window, below=18)
    given.choose("Edit ▸ Copy Pages")
    given.draw_region(1, tuple(line_at(given.path, 1, "Imogen") + (-2, -2, 2, 2)))
    user.watch.read(QUESTION, "Apply and Save")
    given.save()
    given.click_page(1)
    given.drag_selected_pages(onto=window, below=19)
    window.click_page(20)
    window.choose("Edit ▸ Paste Pages")
    window.save()
    name = ["Imogen" in page_reads(window.path, page) for page in (7, 19, 20, 21)]
    assert name == [True, True, False, False], "pages 20 and 21 came after the redaction"


@pytest.mark.case("PAGES-30")
def test_add_pages_from_a_file_that_cannot_be_opened(
        user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    window = user.open(copy_pdf("six-pages.pdf"))
    window.choose("View ▸ Sidebar")
    notes, photo = tmp_path / "notes.pdf", tmp_path / "photo.png"
    for path in (notes, photo):
        path.write_text("Dear Bob,")
    not_a_pdf = "“notes.pdf” can't be opened.\n\nIt is damaged, or it is not a PDF."

    user.watch.save_to(notes, button="Open")
    said = user.watch.read("Can't add pages", "OK")
    window.choose("Edit ▸ Insert Pages from File…")
    assert said.text.strip() == not_a_pdf
    assert window.page_labels() == ALL and not window.is_changed()

    both = [user.watch.read("Can't add pages", "OK") for _ in range(2)]
    window.drop_file(notes, photo, copy_pdf("settlement.pdf"), below=6)
    assert [one.text.strip() for one in both] == [
        not_a_pdf, "“photo.png” can't be opened.\n\nIt is damaged, or it is not a picture."]
    assert window.page_labels() == [*ALL, *["?"] * 4]
