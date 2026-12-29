"""The app's cases in functional_tests/cases/REDACT.md: Find and Redact, the marks, and saving."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path

import pymupdf as fitz
import pytest
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QWidget

from functional_tests import redact_expected as expected
from functional_tests.app.form import Form
from functional_tests.app.highlights import Highlight
from functional_tests.app.redact_panel import (
    LEFT_OUT,
    MARKS,
    MATCHES,
    NO_MARK,
    NOT_POSSIBLE,
    NOTHING,
    QUESTION,
    STAYS,
    Left,
    Listed,
    RedactPanel,
)
from functional_tests.app.window import Shown, User, Window
from functional_tests.conftest import fingerprint, only
from functional_tests.find_expected import COVERED, WHOLE_WORDS
from functional_tests.letters import PASSWORD, Shape, line_at, plain
from functional_tests.redact_expected import (
    ANSWERS,
    COVERS,
    FLATTENED,
    GONE,
    INSIDE,
    WITH_ITS_NOTE,
    Removal,
    Search,
    Warned,
)
from functional_tests.redacted_file import check_the_rest, wrong_in
from functional_tests.saved_file import page_reads

CopyPdf = Callable[..., Path]
FLAGS = (INSIDE, COVERS)


def by_case(cases: dict[str, tuple[Search, ...]] | dict[str, tuple[Removal, ...]]) -> list[object]:
    """Each search or removal as a test of its own, tied to its case."""
    return [pytest.param(name, one, marks=pytest.mark.case(name), id=f"{name} {one}")
            for name, several in cases.items() for one in several]


# ---- what a search finds ----------------------------------------------------------------------------


def label_of(row: Listed) -> str | None:
    """The labels of a match, such as "Text box, Covered text"."""
    return next((said for said in row.says if not said.startswith(FLAGS)), None)


def differences(panel: RedactPanel, search: Search) -> list[str]:
    """Search, and say how what the panel and the pages show differs from what the search should give."""
    wrong = []

    def check(what: str, got: object, right: object) -> None:
        if got != right:
            wrong.append(f"{search}: {what}: {got!r}, not {right!r}")

    panel.tick_only(search.ticked)
    panel.search_for(search.words)
    matches, reports = panel.matches(), panel.reports(search.words)
    if len(search.marks) == 1:
        check("the matches", len(matches), search.marks[0])
    else:
        check("the matches on each page", [row.page for row in matches],
              [page for page, count in enumerate(search.marks, start=1) for _match in range(count)])
    if search.labels is not None:
        check("the labels", tuple(filter(None, map(label_of, matches))), search.labels)
    if isinstance(search.reports, int):
        check("how many reports", len(reports), search.reports)
    elif search.reports is not None:
        check("the reports", [(row.page, *row.says) for row in reports],
              [(right.page, right.kind, expected.ADVICE[right.kind]) for right in search.reports])
        for row, right in zip(reports, search.reports, strict=False):
            if right.text not in row.text:
                check("the text of a report", row.text, right.text)
        outlined, right_pages = ({shape.page for shape in panel.outlines()},
                                 {right.page for right in search.reports if right.placed})
        others = {row.page for words in panel.stays() if words != search.words for row in panel.reports(words)}
        check("the pages with an outline", (outlined - right_pages <= others, right_pages - outlined), (True, set()))
    check("what is not included", panel.not_included(), (search.left_out, search.names))
    return wrong


@pytest.mark.parametrize(("name", "search"), by_case(expected.CASES))
def test_what_a_search_finds(user: User, copy_pdf: CopyPdf, name: str, search: Search) -> None:
    path = copy_pdf(search.pdf)
    window = user.open(path)
    panel = window.panel
    panel.open()
    wrong = differences(panel, search)
    assert not wrong, "\n" + "\n".join(wrong)
    if not search.marks:
        assert not panel.can_click("Mark for Redaction"), "there is nothing to mark"
    if not search.marks and not search.reports:
        assert "does not hold" in panel.says(), "KlarPDF says that the file does not hold the words"
    if name == "REDACT-10":
        assert "and 34 others" in panel.says()
        panel.click("Show All")
        assert len(panel.not_included()[1]) == 44


# ---- what is said before, and what is left after ----------------------------------------------------


def warnings_in(said: Shown) -> list[Warned]:
    """The rows of the question's list. A heading names a kind, and each row under it has its pages and its words. A
    heading can also stand alone."""
    found: list[Warned] = []
    kind, alone = "", False
    for text in [*said.rows, ""]:
        row = re.match(r"(?:pp?\. ([\d, \u2013]+)|File)  (.*)$", text)
        if row is None:
            found += [Warned(kind, ("",))] if alone else []
            kind, alone = text.partition(". ")[0], True
            continue
        alone = False
        marks = re.search(r" \((\d+) marks\)$", row[2])
        pages: list[int] = []
        for first, last in re.findall(r"(\d+)(?:\u2013(\d+))?", row[1] or ""):
            pages += range(int(first), int(last or first) + 1)
        found.append(Warned(kind, (row[2],), tuple(pages), int(marks[1]) if marks else 1))
    return found


def wrong_warnings(said: Shown, removal: Removal) -> list[str]:
    """How the question differs from what KlarPDF should say."""
    return expected.wrong_warnings(warnings_in(said), removal)


def shapes_of(window: Window) -> dict[int, list[Shape]]:
    """The marks on the pages, by page."""
    marks: dict[int, list[Shape]] = {}
    for mark in window.marks():
        marks.setdefault(mark.page, []).append(mark.corners)
    return marks


def mark_all(window: Window, *words: str) -> None:
    """Search for each of the words, and mark all the matches."""
    for one in words:
        window.panel.search_for(one)
        window.panel.click("Mark for Redaction")


def waiting(window: Window) -> int:
    """How many marks a person counts on the pages. A mark on a word with a large first letter has two shapes, which
    touch."""
    groups: list[list[Highlight]] = []
    for shape in window.marks():
        touching = [group for group in groups if any(shape.touches(other) for other in group)]
        groups = [group for group in groups if group not in touching] + [[shape, *sum(touching, [])]]
    return len(groups)


def marks_in(said: Shown) -> int:
    """How many marks the question speaks of."""
    count = re.search(r"\b(\d+) marks?\b", said.text)
    assert count is not None, f"the question does not say how many marks there are: {said.text!r}"
    return int(count[1])


def redact(user: User, path: Path, removal: Removal) -> tuple[Window, Path, list[str]]:
    """Mark, save under a new name, and say how what KlarPDF says and does differs from the case."""
    window = user.open(path)
    mark_all(window, *removal.finds)
    for page, box in removal.regions:
        window.draw_region(page, box)
    marks, out = shapes_of(window), path.with_name("redacted.pdf")
    before = fingerprint(path)
    said = window.save_as(out)
    assert fingerprint(path) == before, "the file from before changed"
    wrong = wrong_warnings(said, removal)
    panel = window.panel
    if panel.marks_applied() != marks_in(said):
        wrong.append(f"the message says {panel.marks_applied()} marks, and the question {marks_in(said)}")
    if removal.left_whole is not None and len(panel.shapes_left_whole()) != removal.left_whole:
        wrong.append(f"{len(panel.shapes_left_whole())} shapes were left whole, not {removal.left_whole}")
    wrong += wrong_in(removal, path, out, marks)
    for search in removal.again:
        wrong += differences(panel, search)
    return window, out, wrong


@pytest.mark.parametrize(("name", "removal"), by_case(expected.REMOVALS))
def test_what_the_marks_remove(user: User, copy_pdf: CopyPdf, name: str, removal: Removal) -> None:
    path = copy_pdf(removal.pdf)
    _window, out, wrong = redact(user, path, removal)
    check_the_rest(name, removal, path, out)
    assert not wrong, "\n" + "\n".join(wrong)


# ---- what the reader changed and did not save -------------------------------------------------------


def middle(box: Iterable[float]) -> tuple[float, float]:
    x0, y0, x1, y1 = box
    return (x0 + x1) / 2, (y0 + y1) / 2


def select(window: Window, page: int, words: str) -> None:
    """Drag over words that stand on one line of a page, which has them once."""
    at = line_at(window.path, page, words)
    window.drag_on_page(page, (at.x0 + 1, middle(at)[1]), (at.x1 - 1, middle(at)[1]))


@pytest.mark.case("REDACT-12")
def test_what_is_changed_and_not_saved(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    panel = window.panel
    window.crop(4, (20, 420, 590, 770))
    outside = expected.Report("Outside the page", "heron", 4, placed=False)
    five = tuple(int(page in (17, 21, 28)) + 2 * int(page == 9) for page in range(1, 31))
    panel.open()
    wrong = differences(panel, Search("cropped", "heron", five, None, (outside,)))

    def pages() -> tuple[list[int | None], list[int | None], int]:
        """The pages of the matches, those of the matches with no tick, and how many places stay."""
        rows = panel.matches()
        return [row.page for row in rows], [row.page for row in rows if not row.ticked], panel.sections()[STAYS]

    panel.tick("The last heron left")
    assert pages() == ([9, 9, 17, 21, 28], [28], 1)
    window.go_to_page(4)
    window.choose("Tools ▸ Remove Crop")
    assert pages() == ([4, 9, 9, 17, 21, 28], [28], 0)
    panel.tick("A heron stood on the slipway")
    window.choose("Edit ▸ Undo")
    assert pages() == ([9, 9, 17, 21, 28], [28], 1)
    panel.tick("The last heron left")
    window.choose("Edit ▸ Redo")
    assert pages() == ([4, 9, 9, 17, 21, 28], [4], 0)
    window.choose("View ▸ Sidebar")
    window.click_page(1)
    window.choose("Edit ▸ Delete Pages")
    assert pages() == ([3, 8, 8, 16, 20, 27], [3], 0)
    window.choose("Edit ▸ Undo")
    window.choose("Edit ▸ Undo")

    panel.close()
    user.watch.fill_in("Document Properties", "OK", **{"Title:": ("The heron survey",)})
    window.choose("File ▸ Properties…")
    window.go_to_page(2)
    window.choose("Tools ▸ Note")
    select(window, 2, "Page 2")
    window.type("Count the heron again")
    window.click_on_page(2, 300, 700)
    wrong += differences(panel, Search("changed", "heron", five, None, (
        expected.Report("Comment", "Count the heron again", 2), outside,
        expected.Report("Document properties", "The heron survey", placed=False))))

    panel.close()
    while window.can_choose("Edit ▸ Undo"):
        window.choose("Edit ▸ Undo")
    six = tuple(count + int(page == 4) for page, count in enumerate(five, start=1))
    wrong += differences(panel, Search("undone", "heron", six, None))

    window = user.open(copy_pdf("form-fields.pdf"))
    with fitz.open(window.path) as doc:
        [field] = [f for f in doc[0].widgets() if "OVERFLOWWORD" in (f.field_value or "") and f.rect.height < 40]
        place = middle(field.rect)
    window.click_on_page(1, *place)
    window.press("Ctrl+A")
    window.type("Ask the harbour office in Lower Meridian about the pelican")
    window.press("Return")
    wrong += differences(window.panel, Search("a field", "pelican", reports=(
        expected.Report("Form data", "pelican", 1),)))
    assert not wrong, "\n" + "\n".join(wrong)


# ---- the panel --------------------------------------------------------------------------------------


class NewWindows(QObject):
    """Notes each window that opens, also one that is there for a moment only."""

    def __init__(self) -> None:
        super().__init__()
        self.opened: list[str] = []
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, thing: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Show and isinstance(thing, QWidget) and thing.isWindow():
            self.opened.append(type(thing).__name__)
        return False

    def stop(self) -> list[str]:
        QApplication.instance().removeEventFilter(self)
        return self.opened


HARKNESS, ACCOUNT = "\u201cHarkness\u201d", "5520-1187-0346"


def says(rows: Sequence[Listed], word: str) -> list[Listed]:
    return [row for row in rows if any(said.startswith(word) for said in row.says)]


@pytest.mark.case("REDACT-31")
def test_the_panel_the_marks_and_undo(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("settlement.pdf"))
    panel = window.panel
    opened = NewWindows()
    try:
        panel.open()
        assert panel.sections() == {MARKS: 0, STAYS: 0} and panel.space_above() < 10
        panel.search_for("Harkness")
    finally:
        assert not opened.stop(), "no other window opens"
    matches = panel.matches()
    assert [row.ticked for row in matches] == [True] * 12
    assert only(says(matches, INSIDE), "matches inside a longer word").says == ("Inside a longer word: Harknesses",)
    assert panel.sections() == {MARKS: 0, STAYS: 24} and panel.stays()["Harkness"].counts() == {NOT_POSSIBLE: 24}
    assert panel.tags(MATCHES) == [1 if label_of(row) else 0 for row in matches]
    assert panel.tags(STAYS) == [1] * 24

    panel.click_row(STAYS, "Finch Solicitors, for Imogen Harkness")
    assert window.page_shown() == 2
    assert [shape for shape in panel.outlines(2) if shape.on_screen], "the outline on page 2 is on screen"

    panel.tick("Harknesses")
    panel.click("Mark for Redaction")
    assert waiting(window) == 11 == panel.sections()[MARKS]
    assert {name: len(rows) for name, rows in panel.marks().items()} == {HARKNESS: 11}
    assert "12 matches, 11 of them under a mark" in panel.says()
    assert [("Harknesses" in row.text, row.ticked) for row in panel.matches()] == [(True, False)]
    assert len(panel.highlights()) == 1

    window.go_to_page(1)
    heading = line_at(window.path, 1, "HARKNESS v MERIDIAN HARBOUR TRUST")
    window.right_click_on_page(1, heading.x0 + 10, middle(heading)[1], "Remove redaction")
    assert waiting(window) == 10 == panel.sections()[MARKS]
    assert panel.matches()[0].text.startswith("HARKNESS v MERIDIAN") and len(panel.matches()) == 2
    for step, count in (("Undo", 11), ("Undo", 0), ("Redo", 11)):
        window.choose(f"Edit \u25b8 {step}")
        assert (waiting(window), panel.sections()[MARKS], len(panel.matches())) == (count, count, 12 - count), step
    assert [(row.page, *row.says) for row in panel.marks()[HARKNESS] if COVERED in row.says] == [(2, COVERED)]
    panel.close()
    assert not panel_shapes(window) and waiting(window) == 11

    window.save_as(tmp_path / "redacted.pdf")
    assert panel.marks_applied() == 11 and panel.sections()[MARKS] == 0 and not panel.shows(MARKS)
    assert panel.stays()["Harkness"].counts() == {NO_MARK: 1, NOT_POSSIBLE: 24}
    panel.click_row(STAYS, "Harknesses will speak")
    assert window.page_shown() == 1


def panel_shapes(window: Window) -> list[object]:
    """The highlights and the outlines of Find and Redact on the pages."""
    return [*window.panel.highlights(), *window.panel.outlines()]


def delete_highlight(window: Window) -> None:
    """Delete the highlight on page 1 of ``settlement.pdf``. Its note holds the name."""
    window.go_to_page(1)
    noted = line_at(window.path, 1, "the dates given there")
    window.right_click_on_page(1, noted.x0 + 10, middle(noted)[1], "Delete Highlight by J. Abara")


@pytest.mark.case("REDACT-32")
def test_a_region_over_a_report_and_a_change(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("settlement.pdf"))
    panel = window.panel
    panel.search_for("44179902")
    assert not panel.matches() and not panel.can_click("Mark for Redaction")
    assert only(panel.reports("44179902"), "reports").says[0] == "Second check"
    panel.click_row(STAYS, "44179902")
    outline = only(panel.outlines(3), "outlines on page 3")
    assert window.page_shown() == 3 and outline.on_screen

    ys = [y for _x, y in outline.corners]
    window.draw_region(3, (outline.left() - 2, min(ys) - 2, outline.right() + 2, max(ys) + 2))
    assert panel.sections() == {MARKS: 1, STAYS: 0} and [*panel.marks()] == ["Areas"]
    panel.search_for("Harkness")
    assert (len(panel.matches()), len(panel.reports("Harkness"))) == (12, 24)

    panel.scroll_past(STAYS, page=1)
    scrolled = panel.scrolled_to(STAYS)
    delete_highlight(window)
    assert (len(panel.matches()), len(panel.reports("Harkness")), panel.sections()[MARKS]) == (12, 23, 1)
    assert panel.scrolled_to(STAYS) == scrolled > 0

    window.save_as(tmp_path / "redacted.pdf")
    assert panel.marks_applied() == 1
    assert panel.stays() == {"44179902": Left("44179902", "", {NOTHING: []})}


@pytest.mark.case("REDACT-33")
def test_several_words_and_one_save(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("settlement.pdf"))
    panel = window.panel
    panel.tick_only((WHOLE_WORDS,))
    panel.search_for("Harkness")
    assert (len(panel.matches()), len(panel.reports("Harkness"))) == (11, 24)
    assert panel.not_included() == (1, ("Harknesses",))
    panel.click("Mark for Redaction")
    mark_all(window, ACCOUNT)
    assert {name: len(rows) for name, rows in panel.marks().items()} == {
        f"{HARKNESS}, whole words": 11, f"\u201c{ACCOUNT}\u201d, whole words": 1}
    of_harkness = {LEFT_OUT: 1, NOT_POSSIBLE: 24}
    assert {words: left.counts() for words, left in panel.stays().items()} == {"Harkness": of_harkness}
    assert {said: {row.button for row in rows} for said, rows in panel.stays()["Harkness"].groups.items()} == {
        LEFT_OUT: {"Mark"}, NOT_POSSIBLE: {""}}
    panel.search_for("Tobias Harkness")
    assert not panel.matches()
    both = {"Harkness": of_harkness, "Tobias Harkness": {NOT_POSSIBLE: 5}}
    assert {words: left.counts() for words, left in panel.stays().items()} == both
    panel.search_for("Trust")
    assert len(panel.matches()) == 10
    panel.search_for(ACCOUNT)
    assert "1 match, under a mark already" in panel.says()
    assert {words: left.counts() for words, left in panel.stays().items()} == both

    assert marks_in(window.save_as(tmp_path / "redacted.pdf")) == 12
    left = panel.stays()
    assert {words: one.counts() for words, one in left.items()} == {**both, ACCOUNT: {NOTHING: 0}}
    assert left["Harkness"].options == "whole words" and "Harknesses" in left["Harkness"].groups[LEFT_OUT][0].text


@pytest.mark.case("REDACT-44")
def test_marks_taken_away_in_the_panel(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path = copy_pdf("settlement.pdf")
    before = fingerprint(path)
    window = user.open(path)
    panel = window.panel
    panel.tick_only((WHOLE_WORDS,))
    mark_all(window, "Harkness", ACCOUNT)
    assert panel.sections()[MARKS] == 12
    crate, whole = "Harkness was carrying a crate", ", whole words"

    panel.click_row(MARKS, crate)
    assert window.page_shown() == 4
    window.go_to_page(1)
    panel.press_in(MARKS, Qt.Key.Key_Down)
    assert window.page_shown() == 1, "the arrow keys only move along the rows"
    panel.press_in(MARKS, Qt.Key.Key_Return)
    assert window.page_shown() == 4

    panel.click_button(MARKS, crate)
    assert len(window.marks(4)) == 1 and panel.sections()[MARKS] == 11
    assert [row.text for row in panel.stays()["Harkness"].groups[NO_MARK]] == [f"{crate} \u2026"]
    panel.click_button(STAYS, crate)
    panel.click_button(STAYS, "Harknesses will speak")
    assert waiting(window) == 13
    assert {name: len(rows) for name, rows in panel.marks().items()} == {
        f"{HARKNESS}{whole}": 12, f"\u201c{ACCOUNT}\u201d{whole}": 1}
    assert [row.text for row in panel.marks()[f"{HARKNESS}{whole}"] if row.page == 4] == [
        f"{crate} \u2026", "Imogen Harkness"]
    assert panel.stays()["Harkness"].counts() == {NOT_POSSIBLE: 24}

    panel.click_button(MARKS, f"\u201c{ACCOUNT}\u201d")
    assert [*panel.marks()] == [f"{HARKNESS}{whole}"] and len(panel.matches()) == 1
    window.choose("Edit \u25b8 Undo")
    assert panel.sections()[MARKS] == 13 and not panel.matches()
    panel.click_row(MARKS, "\u2026 the claimant: I. Harkness")
    panel.press_in(MARKS, Qt.Key.Key_Delete)
    assert panel.sections()[MARKS] == 12 and len(panel.matches()) == 1
    window.choose("Edit \u25b8 Undo")

    as_it_was = panel.marks(), panel.stays(), panel.says()
    panel.press_in(MARKS, Qt.Key.Key_Escape)
    assert not panel.is_open() and not panel_shapes(window)
    panel.open()
    assert (panel.marks(), panel.stays(), panel.says()) == as_it_was and panel.words_in_the_box() == ACCOUNT

    panel.close()
    delete_highlight(window)
    panel.open()
    window.step_done()
    assert panel.stays()["Harkness"].counts() == {NOT_POSSIBLE: 23} and panel.sections()[MARKS] == 13

    out = path.with_name("settlement-redacted.pdf")
    assert marks_in(panel.apply_and_save_as(out)) == 13
    assert fingerprint(path) == before and "Harkness" not in page_reads(out, 1)


# ---- marks from selected text ------------------------------------------------------------------------


def redact_selection(window: Window, page: int, place: tuple[float, float]) -> None:
    window.right_click_on_page(page, *place, "Redact Selection")


@pytest.mark.case("REDACT-34")
def test_marks_made_by_selecting_text(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    [first, *_others] = expected.REMOVALS["REDACT-14"]
    window = user.open(copy_pdf("annual-report.pdf"))
    window.go_to_page(3)
    name = line_at(window.path, 3, "J\u00fcrgen Strau\u00df")
    select(window, 3, "J\u00fcrgen Strau\u00df")
    redact_selection(window, 3, middle(name))
    marks, before = shapes_of(window), window.path
    assert not wrong_warnings(window.save_as(tmp_path / "a.pdf"), first)
    assert not wrong_in(first, before, window.path, marks)

    [sample, *_others] = expected.REMOVALS["REDACT-15"]
    window = user.open(copy_pdf("phrases.pdf"))
    window.go_to_page(3)
    place = letter_of(window.path, 3, "SAMPLE", 2)
    window.double_click_on_page(3, *place)
    redact_selection(window, 3, place)
    marks, before = shapes_of(window), window.path
    assert not wrong_warnings(window.save_as(tmp_path / "b.pdf"), sample)
    assert not wrong_in(sample, before, window.path, marks)

    window = user.open(copy_pdf("phrases.pdf", as_name="again.pdf"))
    window.go_to_page(3)
    place = letter_of(window.path, 3, "4417-9902-5531", 2, which=1)
    window.double_click_on_page(3, *place)
    redact_selection(window, 3, place)
    said = window.save_as(tmp_path / "c.pdf")
    assert [(one.kind, one.names) for one in warnings_in(said)] == [(COVERS, ("SAMPLE",))]
    text = page_reads(window.path, 3)
    assert text.count("JohnSmith,account4417-9902-5531") == 2 and text.count("JohnSmith,account") == 3
    assert "SAMPLE" not in text

    window = user.open(copy_pdf("settlement.pdf"))
    start, end = line_at(window.path, 1, "This agreement"), line_at(window.path, 1, "on 2 May 2025.")
    window.choose("Tools ▸ Redact")
    window.drag_on_page(1, (start.x0 + 1, middle(start)[1]), (end.x1 - 1, middle(end)[1]))
    assert len(window.marks(1)) == 3, "a bar on each line, with no gap in it"
    window.panel.open()
    assert only(window.panel.marks()["Selected text"], "marks").text.startswith("This agreement is made")
    assert marks_in(window.save_as(tmp_path / "d.pdf")) == 1
    text = page_reads(window.path, 1)
    assert "agreementismade" not in text and "HARKNESSvMERIDIANHARBOURTRUST" in text and "TheTrustwillpay" in text

    window = user.open(copy_pdf("lease.pdf"))
    start = line_at(window.path, 1, "For the landlord:")
    window.choose("Tools ▸ Redact")
    window.drag_on_page(1, (start.x0 + 1, middle(start)[1]), signature_end(window.path))
    window.save_as(tmp_path / "e.pdf")
    text = page_reads(window.path, 1)
    assert "landlord" not in text and "24March2026" in text
    assert not differences(window.panel, Search("lease.pdf", "John Smith"))

    window = user.open(copy_pdf("settlement.pdf", as_name="form.pdf"))
    window.go_to_page(3)
    label = line_at(window.path, 3, "Full name")
    window.choose("Tools ▸ Redact")
    window.drag_on_page(3, (label.x0 + 1, middle(label)[1]), (300, middle(label)[1]))
    assert only(window.marks(3), "marks on page 3").covers == "Fullname"
    assert not warnings_in(window.save_as(tmp_path / "f.pdf"))
    with fitz.open(window.path) as doc:
        assert {f.field_name: f.field_value for f in doc[2].widgets()}["claimant"] == "Imogen Harkness"


def letter_of(path: Path, page: int, word: str, number: int, which: int = 0) -> tuple[float, float]:
    """The middle of a letter of a word, counting from 0. ``which`` is the place of the word among those like it."""
    with fitz.open(path) as doc:
        chars = [c for block in doc[page - 1].get_text("rawdict")["blocks"] for line in block.get("lines", [])
                 for span in line["spans"] for c in span["chars"]]
    text = "".join(c["c"] for c in chars)
    at = [m.start() for m in re.finditer(re.escape(word), text)][which]
    return middle(chars[at + number]["bbox"])


def signature_end(path: Path) -> tuple[float, float]:
    """A place at the right end of the signature in the lease. It is the first drawing after the label."""
    with fitz.open(path) as doc:
        page = doc[0]
        label = page.search_for("For the landlord:")[0]
        boxes = [fitz.Rect(shape["rect"]) for shape in page.get_drawings()]
    near = [box for box in boxes if box.y0 < label.y1 and box.y1 > label.y0 and box.x0 >= label.x1]
    return min(near, key=lambda box: box.x0).x1 - 2, middle(label)[1]


# ---- marks and pages ---------------------------------------------------------------------------------


@pytest.mark.case("REDACT-35")
def test_marks_go_with_their_pages(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    mark_all(window, "heron")
    window.panel.close()
    assert [mark.page for mark in window.marks()] == [4, 9, 9, 17, 21, 28]
    window.crop(4, (20, 420, 590, 770))
    assert not window.marks(4)
    window.choose("View ▸ Sidebar")
    window.click_page(17)
    window.choose("Edit ▸ Rotate Right")
    window.click_page(28)
    window.choose("Edit ▸ Delete Pages")
    window.click_page(9)
    window.choose("Edit ▸ Duplicate Pages")
    window.click_page(22)
    window.drag_selected_pages(window, above=1)
    window.panel.open()
    assert [row.page for row in window.panel.marks()["\u201cheron\u201d"]] == [1, 5, 10, 10, 11, 11, 19]

    assert marks_in(window.save_as(tmp_path / "redacted.pdf")) == 7
    assert window.panel.stays()["heron"].counts() == {NOTHING: 0}
    with fitz.open(window.path) as doc:
        assert len(doc) == 30 and doc[18].rotation == 90
        text = [plain(page.get_text()) for page in doc.pages()]
        assert not [n for n, on_page in enumerate(text, start=1) if "heron" in on_page]
        shapes = {page.number + 1: black_shapes(page) for page in doc.pages()}
    assert {page: count for page, count in shapes.items() if count} == {1: 1, 10: 2, 11: 2, 19: 1}
    window.click_page(5)
    window.choose("Tools ▸ Remove Crop")
    window.panel.close()   # Ctrl+A is then about the page, and not about the box in the panel
    window.press("Ctrl+A")
    assert "Astoodontheslipway." in plain(window.copied())


def black_shapes(page: fitz.Page) -> int:
    """How many black shapes show on a page."""
    return sum(shape["fill"] == (0, 0, 0) and shape["rect"].intersects(page.cropbox) and shape["rect"].width > 5
               for shape in page.get_drawings())


@pytest.mark.case("REDACT-36")
def test_a_marked_page_in_another_window(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path = copy_pdf("settlement.pdf")
    before = fingerprint(path)
    source = user.open(path)
    mark_all(source, "Harkness")
    source.panel.close()
    target = user.open(copy_pdf("six-pages.pdf"))
    for window in (source, target):
        window.choose("View ▸ Sidebar")
    source.click_page(2)
    source.drag_selected_pages(target, below=2)
    assert target.page_count_shown() == "of 7"
    target.panel.open()
    assert {name: len(rows) for name, rows in target.panel.marks().items()} == {HARKNESS: 4}

    assert marks_in(target.save_as(tmp_path / "joined.pdf")) == 4
    text = page_reads(target.path, 3)
    assert "Harkness" not in text and text.count("Imogen") == 2 and "PaymentstoMsaremadebybanktransfer" in text
    assert not target.can_choose("Edit ▸ Undo")
    assert waiting(source) == 12
    source.choose("Edit ▸ Undo")
    assert not source.marks() and fingerprint(path) == before


# ---- saving, closing and exporting -------------------------------------------------------------------


@pytest.mark.case("REDACT-37")
def test_cancel_close_and_replace_the_file(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("settlement.pdf")
    before = fingerprint(path)
    window = user.open(path)
    mark_all(window, "Harkness")
    said = user.watch.read(QUESTION, "Cancel")
    window.save()
    assert "settlement.pdf" in said.text and "replace" in said.text.lower()
    assert fingerprint(path) == before and waiting(window) == 12

    user.watch.answer("Save")
    user.watch.read(QUESTION, "Cancel")
    window.choose("File ▸ Close")
    assert window.qt.isVisible() and fingerprint(path) == before and waiting(window) == 12

    user.watch.read(QUESTION, "Apply and Save")
    window.save()
    assert fingerprint(path) != before and not window.marks()
    window.go_to_page(1)
    window.press("Ctrl+A")
    copied = plain(window.copied())
    assert "vMERIDIANHARBOURTRUST" in copied and "harkness" not in copied.lower()
    assert not window.can_choose("Edit ▸ Undo") and not window.can_choose("File ▸ Revert to Saved")
    window.choose("File ▸ Close")
    assert not window.qt.isVisible()

    window = user.open(path)
    assert not differences(window.panel, Search("settlement.pdf", "Harkness", reports=24))


@pytest.mark.case("REDACT-38")
def test_marks_over_what_you_added_yourself(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    window.go_to_page(4)
    seen = line_at(window.path, 4, "heron stood")
    window.choose("Tools ▸ Highlight")
    select(window, 4, "heron stood")
    window.right_click_on_page(4, seen.x1 - 5, middle(seen)[1], "Add Note…")
    window.type("Ask Ms Holt about this")
    window.click_on_page(4, 300, 700)
    window.choose("Tools ▸ Add Text Box")
    window.click_on_page(4, 330, 38)
    window.type("Seen by Ms Holt on Friday")
    window.click_on_page(4, 300, 700)
    user.watch.fill_in("Add Stamp or Watermark", "OK", Preset=("Draft",),
                       Place=("Watermark (whole page)",), Apply_to=("Pages…", "2"))
    window.choose("Tools ▸ Stamp / Watermark…")

    mark_all(window, "heron")
    window.draw_region(4, end_of_the_text_box(330, 38, "Seen by Ms Holt ", "on Friday"))
    said = window.save_as(tmp_path / "redacted.pdf")
    assert marks_in(said) == 7
    rows = [(one.kind, one.pages) for one in warnings_in(said) if one.kind != INSIDE]
    assert (FLATTENED, (4,)) in rows and (WITH_ITS_NOTE, (4,)) in rows
    assert "stamps" in said.text

    text = page_reads(window.path, 4)
    assert "Astoodontheslipway." in text and "SeenbyMsHolt" in text and "Friday" not in text
    with fitz.open(window.path) as doc:
        assert not list(doc[3].annots()) and "DRAFT" in doc[1].get_text()
    assert not differences(window.panel, Search("long-report.pdf", "Holt", (0, 0, 0, 1)))


def end_of_the_text_box(left: float, top: float, before: str, words: str) -> tuple[float, float, float, float]:
    """A box round the last words of a text box of one line, in the app's own size of letters. No taller than they."""
    size = 11.0
    start = left + fitz.get_text_length(before, "helv", size)
    return start, top - 1, start + fitz.get_text_length(words, "helv", size) + 8, top + 19


@pytest.mark.case("REDACT-39")
def test_exports_while_marks_wait(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path = copy_pdf("settlement.pdf")
    before = fingerprint(path)
    window = user.open(path)
    mark_all(window, "Harkness")
    window.panel.close()
    window.choose("View ▸ Sidebar")

    def export(item: str, *, first: Callable[[], None] = lambda: None, then: Callable[[], None] = lambda: None
               ) -> tuple[Path, Shown]:
        out = tmp_path / f"{item.partition(' ')[0].lower()}.pdf"
        first()
        user.watch.save_to(out)
        said = user.watch.read(QUESTION, "Apply and Save")
        user.watch.read("File flattened" if item == "Flattened PDF…" else "Redactions applied", "Close")
        then()
        window.choose(f"File ▸ Export ▸ {item}")
        assert waiting(window) == 12 and fingerprint(path) == before
        return out, said

    window.click_page(2)
    window.click_page(3, ctrl=True)
    out, said = export("Selected Pages as PDF…")
    assert marks_in(said) == 5 and {one.kind for one in warnings_in(said)} == {FLATTENED, ANSWERS}
    copy = user.open(out)
    assert copy.page_count_shown() == "of 2"
    assert not differences(copy.panel, Search(out.name, "Harkness", reports=13))

    out, said = export("Reduced Size PDF…", first=lambda: user.watch.read("Reduce File Size", "OK"),
                       then=lambda: user.watch.answer("OK"))
    assert marks_in(said) == 12 and {one.kind for one in warnings_in(said)} == {INSIDE, FLATTENED, ANSWERS}
    assert not differences(user.open(out).panel, Search(out.name, "Harkness", reports=24))

    out, said = export("Flattened PDF…")
    assert marks_in(said) == 12
    assert not differences(user.open(out).panel, Search(out.name, "Harkness", reports=None))

    window.click_page(1)
    picture = tmp_path / "page.png"
    user.watch.read("Export Image", "OK")
    user.watch.save_to(picture)
    window.choose("File ▸ Export ▸ Image…")
    shapes = [mark.corners for mark in window.marks(1)]
    assert len(shapes) == 5
    drawn = fitz.Pixmap(str(picture))
    with fitz.open(path) as doc:
        scale = drawn.width / doc[0].rect.width
    for shape in shapes:
        x, y = middle((*shape[0], *shape[2]))
        assert set(drawn.pixel(int(x * scale), int(y * scale))[:3]) == {0}, "a black shape for each mark"
    window.choose("Edit ▸ Undo")
    assert not window.marks()


@pytest.mark.case("REDACT-40")
def test_a_file_with_a_password(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("settlement.pdf")
    window = user.open(path)
    user.watch.fill_in("Password Protection", "OK", tick=("Add a password",), untick=("Allow copying text and images",),
                       **{"New password:": (PASSWORD,), "Confirm:": (PASSWORD,)})
    window.choose("File ▸ Password Protection…")
    window.save()
    window.choose("File ▸ Close")

    user.watch.type_in("Password", PASSWORD, "OK")
    window = user.open(path)
    assert not differences(window.panel, expected.CASES["REDACT-11"][0])
    mark_all(window, "Harkness")
    user.watch.read(QUESTION, "Apply and Save")
    window.save()
    window.choose("File ▸ Close")
    with fitz.open(path) as doc:
        assert doc.needs_pass and doc.authenticate(PASSWORD)
        assert not doc.permissions & fitz.PDF_PERM_COPY and doc.permissions & fitz.PDF_PERM_PRINT

    user.watch.type_in("Password", PASSWORD, "OK")
    window = user.open(path)
    assert not differences(window.panel, Search("settlement.pdf", "Harkness", reports=24))


# ---- other files -------------------------------------------------------------------------------------


@pytest.mark.case("REDACT-41")
def test_a_page_with_no_text(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("scanned-letter.pdf"))
    panel = window.panel
    panel.open()
    assert re.search(r"[Pp]age 3 is a picture", panel.says()) and "Tools ▸ Redact" in panel.says()
    panel.search_for("Penhaligon")
    assert [row.page for row in panel.matches()] == [1, 2, 4]
    panel.click("Mark for Redaction")
    window.save_as(tmp_path / "redacted.pdf")
    assert panel.stays()["Penhaligon"].counts() == {NOTHING: 0}
    assert re.search(r"[Pp]age 3 is a picture", panel.says())


def marks_in_file(path: Path) -> int:
    with fitz.open(path) as doc:
        return sum(mark.type[1] == "Redact" for page in doc.pages() for mark in page.annots())


@pytest.mark.case("REDACT-42")
def test_marks_that_another_program_made(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path = copy_pdf("released.pdf")
    window = user.open(path)
    window.choose("Tools ▸ Note")
    select(window, 1, "Dear Mr Holm")
    window.type("Read this")
    window.click_on_page(1, 300, 760)
    window.save()   # a question would fail the case here
    assert marks_in_file(path) == 9 and "417" in page_reads(path, 1)

    window = user.open(copy_pdf("released.pdf", as_name="fresh.pdf"))
    panel = window.panel
    panel.open()
    assert {name: len(rows) for name, rows in panel.marks().items()} == {expected.BEFORE: 9}
    panel.click_button(MARKS, "417")
    assert panel.sections()[MARKS] == 8 and window.can_choose("Edit ▸ Undo")
    mark_all(window, "Holm")
    assert [*panel.marks()] == ["\u201cHolm\u201d", expected.BEFORE]
    said = window.save_as(tmp_path / "redacted.pdf")
    before = only([one for one in warnings_in(said) if one.kind == expected.BEFORE], "the marks from before")
    assert "8" in before.names[0]
    text = page_reads(window.path, 1)
    assert "417" in text and "Varn" not in text and "DearMrHolm" not in text
    assert marks_in_file(window.path) == 0

    path = copy_pdf("released.pdf", as_name="third.pdf")
    window = user.open(path)
    window.panel.open()
    out = path.with_name("third-redacted.pdf")
    said = window.panel.apply_and_save_as(out)
    before = only([one for one in warnings_in(said) if one.kind == expected.BEFORE], "the marks from before")
    assert "9 marks that were there before were applied." in window.panel.says()
    assert "9" in before.names[0] and "417" not in page_reads(out, 1) and marks_in_file(out) == 0


@pytest.mark.case("REDACT-43")
def test_thousands_of_marks(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("long-report.pdf"))
    panel = window.panel
    panel.start_search("the")
    assert panel.is_searching()
    assert not any(panel.can_click(name) for name in ("Mark for Redaction", "Select All", "Select None"))
    panel.wait_until_searched()
    window.step_done()
    assert len(panel._rows(MATCHES)) == 4164
    panel.click("Mark for Redaction")
    window.choose("Edit ▸ Undo")
    assert not window.marks(1)
    window.choose("Edit ▸ Redo")
    panel.click_button(MARKS, "\u201cthe\u201d (4164)")
    assert not window.marks(1) and panel.sections()[MARKS] == 0
    window.choose("Edit ▸ Undo")
    said = window.save_as(tmp_path / "redacted.pdf")
    assert marks_in(said) == 4164
    inside = only([one for one in warnings_in(said) if one.kind == INSIDE], "longer words")
    assert inside.names[0].startswith("weather") and inside.marks == 147
    with fitz.open(window.path) as doc:
        text = "".join(page.get_text() for page in doc.pages())
    assert "the" not in text.lower() and "wear" in plain(text)


@pytest.mark.case("REDACT-45")
def test_what_is_under_a_mark_cannot_be_moved(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    window = user.open(copy_pdf("settlement.pdf"))
    panel = window.panel
    text_box, stamp, corner, theirs, empty = (405, 58), (130, 735), (64, 706), (410, 705), (40, 400)
    window.choose("View ▸ Fit Page")
    window.add_text_box(1, (400, 50), ["Seen by Ms Harkness"], then_click=empty)
    window.add_stamp(1, "Draft", (130, 740))
    panel.search_for("Harkness")
    assert len(panel.matches()) == 13
    panel.click("Mark for Redaction")
    window.draw_region(1, (148, 706, 193, 765))
    window.draw_region(1, (461.5, 696, 480, 714))
    before = window.picture_of(1)

    def refused(what: str) -> None:
        """KlarPDF says why, until the next click, and the page looks as it did."""
        assert window.short_message() == (f"This {what} has a redaction mark on it. "
                                          "Remove the mark to move or change it.")
        window.click_on_page(1, *empty)
        assert window.short_message() == "" and window.picture_of(1) == before

    window.drag_on_page(1, text_box, (300, 400))
    refused("text box")
    window.click_on_page(1, *text_box)
    window.press("Right")
    refused("text box")
    window.double_click_on_page(1, *text_box)
    window.type("X")
    refused("text box")
    window.drag_on_page(1, stamp, (250, 500))
    refused("stamp")
    window.click_on_page(1, *stamp)
    window.drag_on_page(1, corner, (120, 730))
    refused("stamp")
    window.drag_on_page(1, theirs, (300, 500))
    refused("text box")
    window.go_to_page(3)
    form = Form(window)
    form.click("claimant")
    assert form.nothing_open()
    assert window.short_message() == "This form field has a redaction mark on it. Remove the mark to change it."
    window.type("X")
    assert form.shows("claimant") == "Imogen Harkness"

    window.go_to_page(1)
    around = fitz.Rect(50, 690, 210, 785)
    before = window.picture_of(1, around)
    window.right_click_on_page(1, 170, 735, "Remove redaction")
    window.drag_on_page(1, stamp, (200, 600))
    assert not window.short_message() and window.picture_of(1, around) != before
    window.choose("Edit ▸ Undo")
    window.choose("Edit ▸ Undo")
    assert window.picture_of(1, around) == before

    window.click_on_page(1, *text_box)
    window.press("Delete")
    assert waiting(window) == 15
    assert [row.text for row in panel.marks()[HARKNESS] if GONE in row.says] == ["Seen by Ms Harkness"]
    said = window.save_as(tmp_path / "redacted.pdf")
    assert [(one.names, one.pages) for one in warnings_in(said) if one.kind == GONE] == [(("Harkness",), (1,))]
    panel.search_for("Harkness")
    assert not panel.matches()
    text = page_reads(window.path, 1)
    assert "Copyforthe" in text and "Copyforthefile" not in text and "DRA" in text and "DRAF" not in text

    window = user.open(copy_pdf("form-fields.pdf"))
    window.draw_region(2, (320, 92, 532, 124))
    window.go_to_page(1)
    form = Form(window)
    form.click("client")
    assert form.nothing_open() and "on page 2, has a redaction mark" in window.short_message()


@pytest.mark.case("REDACT-58")
def test_exports_without_redacting(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, released, without = copy_pdf("settlement.pdf"), copy_pdf("released.pdf"), "Save Without Redacting"
    before = fingerprint(path)
    window = user.open(path)
    mark_all(window, "Harkness")
    window.panel.close()

    said, _after = export(window, "Cancel")
    assert said.buttons == ["Apply and Save", "Cancel", without] and marks_in(said) == 12 and said.enter == "Cancel"
    assert "all the words can still be read in the new file. Your 12 marks are not in it." in said.text
    reduced = path.with_name("settlement (reduced).pdf")
    assert not reduced.exists()
    _said, after = export(window, without)
    assert re.search(r"\d (MB|KB|bytes).*\d (MB|KB|bytes)", after) and "applied" not in after
    assert waiting(window) == 12 and fingerprint(path) == before and marks_in_file(reduced) == 0
    new = user.open(reduced)
    assert waiting(new) == 0
    assert not differences(new.panel, replace(expected.CASES["REDACT-07"][0], pdf=reduced.name))

    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.click_page(3, ctrl=True)
    out = tmp_path / "selected.pdf"
    export(window, without, "Selected Pages as PDF…", out)
    copy = user.open(out)
    assert copy.page_count_shown() == "of 2" and marks_in_file(out) == 0
    assert not differences(copy.panel, Search(out.name, "Harkness", (4, 1), None, 13))

    other = user.open(released)
    said, _after = export(other, "Apply and Save")
    before_it = only([one for one in warnings_in(said) if one.kind == expected.BEFORE], "the marks from before")
    out = released.with_name("released (reduced).pdf")
    assert "9" in before_it.names[0] and marks_in_file(out) == 0 and "417" not in page_reads(out, 1)
    mark_all(other, "Holm")
    out = tmp_path / "kept.pdf"
    said, _after = export(other, without, to=out)
    assert "Your 1 mark is not in it. The marks that were there before stay in it." in said.text
    text = page_reads(out, 1)
    assert marks_in_file(out) == 9 and "417" in text and "DearMrHolm" in text and marks_in_file(released) == 9

    said, after = export(window, without, to=path)
    assert "The document in this window keeps its marks until you load the new file." in said.text
    assert "KlarPDF has replaced settlement.pdf with the file that you exported." in after
    assert "another program" not in after and waiting(window) == 12 and fingerprint(path) != before

    window.click_page(2)
    window.click_page(3, ctrl=True)
    _said, after = export(window, without, "Selected Pages as PDF…", path, then="Reload")
    assert "the file that you exported" in after and waiting(window) == 0 and window.page_count_shown() == "of 2"


def export(window: Window, button: str, item: str = "Reduced Size PDF…", to: Path | None = None,
           then: str = "Keep My Version") -> tuple[Shown, str]:
    """Export while redaction marks wait, and click ``button`` in the question. ``to`` is another name than the one that
    KlarPDF suggests. When it is the file that is open, ``then`` answers whether to load it again. Gives what the
    question said, and what KlarPDF says after the file is written."""
    watch, reduces, replaces = window.user.watch, item == "Reduced Size PDF…", to == window.path
    if reduces:
        watch.read("Reduce File Size", "OK")
    watch.save_to(to)
    if replaces:
        watch.answer("Yes", "already exists")
        if reduces:
            watch.answer("Save", "permanently lost")
    said = watch.read(QUESTION, button)
    if button == "Apply and Save":
        watch.read("Redactions applied", "Close")
    after = [watch.read("Reduced Size PDF", "OK")] if reduces and button != "Cancel" else []
    if replaces:
        after.append(watch.read("File changed on disk", then))
    window.choose(f"File ▸ Export ▸ {item}")
    return said, " ".join(one.text for one in after)


@pytest.mark.case("REDACT-46")
def test_a_warning_before_the_file_is_replaced(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, elsewhere, warning = copy_pdf("settlement.pdf"), "Apply and Save As\u2026", "keeps no copy"
    before, redacted = fingerprint(path), path.with_name("settlement-redacted.pdf")
    window = user.open(path)
    panel, watch = window.panel, user.watch
    mark_all(window, "Harkness")
    panel.close()

    watch.save_to(tmp_path / "other.pdf")
    said = watch.read(QUESTION, "Cancel")
    window.choose("File ▸ Save As…")
    assert warning not in said.text and said.buttons == ["Apply and Save", "Cancel"] and said.enter == "Cancel"

    said = watch.read(QUESTION, elsewhere)
    watch.fill_in("Save PDF As", "Cancel")
    window.save()
    assert "replace settlement.pdf" in said.text and warning in said.text
    assert said.buttons == ["Apply and Save", elsewhere, "Cancel"] and said.enter == elsewhere
    assert not redacted.exists() and waiting(window) == 12

    watch.read(QUESTION, elsewhere)
    watch.save_to(path)
    watch.answer("Yes", "already exists")
    said = watch.read(QUESTION, elsewhere)
    watch.save_to(None)
    window.save()
    assert warning in said.text
    window.path = redacted
    panel.wait_until_searched()
    assert panel.marks_applied() == 12 and window.qt.windowTitle().startswith("settlement-redacted.pdf")
    assert fingerprint(path) == before and "Harkness" not in page_reads(redacted, 1)

    mark_all(window, "5520-1187-0346")
    first = fingerprint(redacted)
    watch.answer("Save")
    watch.read(QUESTION, elsewhere)
    watch.save_to(tmp_path / "second.pdf")
    said = watch.read("Redactions applied", "Close")
    window.choose("File ▸ Close")
    assert "1 mark was applied" in said.text
    assert not window.qt.isVisible() and (tmp_path / "second.pdf").exists() and fingerprint(redacted) == first


@pytest.mark.case("REDACT-59")
def test_the_marks_of_matches_with_two_labels(user: User, copy_pdf: CopyPdf) -> None:
    panel = user.open(copy_pdf("two-labels.pdf")).panel
    panel.open()
    panel.search_for("quay")
    labels = [label_of(row) for row in panel.matches()]
    assert panel.tags(MATCHES) == [len(label.split(", ")) if label else 0 for label in labels] == [0, 2, 2, 2, 2, 2]
    panel.click("Mark for Redaction")
    assert [label_of(row) for row in only(list(panel.marks().values()), "a group of marks")] == labels
    assert panel.tags(MARKS) == [0, 2, 2, 2, 2, 2]
