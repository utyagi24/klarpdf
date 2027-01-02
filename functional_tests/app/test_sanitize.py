"""The app's cases in functional_tests/cases/SANITIZE.md: File ▸ Export ▸ Sanitized PDF…."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from pathlib import Path

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt

from functional_tests import sanitize_expected as expected
from functional_tests.app.form import Form
from functional_tests.app.highlights import PURPLE, highlights
from functional_tests.app.sanitizing import (
    AGAIN,
    GO_ON,
    IN_THE_PANEL,
    ITEM,
    Kinds,
    look,
    sanitize,
)
from functional_tests.app.test_redact import differences, select
from functional_tests.app.window import User, Window, settle
from functional_tests.conftest import fingerprint
from functional_tests.letters import PASSWORD, line_at
from functional_tests.redact_expected import SANITIZE, Search
from functional_tests.sanitize_expected import (
    BOOKMARKS,
    COMMENTS,
    COVERS,
    CUT_OFF,
    FORM_DATA,
    PROPERTIES,
    WEB_LINKS,
    Found,
    Sanitizing,
    Says,
    wrong_list,
    wrong_pages,
    wrong_second_look,
    wrong_words,
)
from functional_tests.sanitized_file import check_the_rest, wrong_in

CopyPdf = Callable[..., Path]


def searched(window: Window, searches: Iterable[Search]) -> list[str]:
    """Search for the words of each in the panel, and say how what it shows differs from the case."""
    wrong = []
    for search in searches:
        window.panel.open()
        wrong += differences(window.panel, search)
    if window.panel.is_open():
        window.panel.close()
    return wrong


def sanitized(window: Window, one: Sanitizing, to: Path | None = None) -> tuple[Path, Kinds, Says, list[str]]:
    """Sanitize a file as the case says. Gives the new file, what the panel showed, what it said in the end, and
    all that is wrong with those two."""
    before = fingerprint(window.path)
    out, kinds, says = sanitize(window, to, tick=one.tick, untick=one.untick)
    goes = one.goes(kinds.found)
    assert fingerprint(window.path) == before, "the file from before changed"
    assert "Flattened PDF first" in kinds.says or not kinds.found, "the panel does not say to use Flattened PDF first"
    return out, kinds, says, [*wrong_list(kinds.found, one), *wrong_pages(kinds.not_checked, one),
                              *wrong_words(says, kinds.found, goes, one)]


def wrong_file(user: User, one: Sanitizing, before: Path, after: Path, kinds: Kinds) -> tuple[Window, list[str]]:
    """Open the new file, look at it once more, and search in it. Gives its window, and all that is wrong."""
    new, goes = user.open(after), one.goes(kinds.found)
    return new, [*wrong_second_look(look(new).found, kinds.found, goes), *wrong_in(one, before, after, goes),
                 *searched(new, one.after)]


@pytest.mark.parametrize(("name", "one"), [
    pytest.param(name, one, marks=pytest.mark.case(name), id=f"{name} {one}")
    for name, several in expected.CASES.items() for one in several])
def test_what_sanitize_removes(user: User, copy_pdf: CopyPdf, name: str, one: Sanitizing) -> None:
    path = copy_pdf(one.pdf)
    window = user.open(path)
    wrong = searched(window, one.before)
    out, kinds, says, more = sanitized(window, one)
    new, again = wrong_file(user, one, path, out, kinds)
    assert not (wrong := wrong + more + again), "\n" + "\n".join(wrong)
    check_the_rest(name, one, path, out, says.removed)
    also = ALSO.get(name, {}).get(one.pdf)
    if also is not None and not (WEB_LINKS in one.tick and name == "SANITIZE-08"):
        also(new)


# ---- what a person does in the new file --------------------------------------------------------------


def _fill_in_a_name(new: Window) -> None:
    new.choose("Tools ▸ Remove Crop")
    new.go_to_page(3)
    form = Form(new)
    form.replace("claimant", "Imogen H. Finch")
    new.press("Tab")
    new.press("Esc")
    assert form.shows("claimant") == "Imogen H. Finch"


def _copy_a_word(new: Window) -> None:
    select(new, 1, "SPACEWORD")
    assert new.copied() == "SPACEWORD"


def _click_the_links(new: Window) -> None:
    for words in ("The price list", "The drawings of the quay", "The report on the wall"):
        place = line_at(new.path, 1, words)
        new.click_on_page(1, place.x0 + 10, (place.y0 + place.y1) / 2)   # a window that opens fails the case
        assert new.page_shown() == 1
    for y, page in ((278, 2), (298, 3), (318, 4)):
        new.click_on_page(1, 100, y - 4)
        assert new.page_shown() == page, f"the line at {y} goes to page {new.page_shown()}"
        new.go_to_page(1)


def _choose_another_illness(new: Window) -> None:
    form = Form(new)
    assert form.shows("illness") == "CHOSENWORD" and form.shows("code").strip("*\u2022") == ""
    form.click("illness")
    form.click_arrow()
    form.choose(form.rows().index("OTHERWORD") + 1)
    new.press("Tab")
    new.press("Esc")
    assert form.shows("illness") == "OTHERWORD"


def _click_the_empty_field(new: Window) -> None:
    new.go_to_page(4)
    form = Form(new)
    form.click("remarks")
    assert form.line_open() == ""
    new.press("Esc")


def _change_a_text_box(new: Window) -> None:
    new.choose("View ▸ Fit Page")
    new.go_to_page(1)
    new.double_click_on_page(1, 360, 340)   # another program made it: now KlarPDF can change it
    before = new.picture_of(1, fitz.Rect(325, 325, 560, 355))
    new.double_click_on_page(1, 360, 340)
    new.press("Ctrl+A")
    new.type("Seen by nobody")
    new.click_on_page(1, 300, 700)
    assert new.picture_of(1, fitz.Rect(325, 325, 560, 355)) != before and new.can_choose("Edit ▸ Undo")


def _move_a_text_box(new: Window) -> None:
    new.drag_on_page(1, (380, 196), (200, 500))
    there = new.picture_of(1, fitz.Rect(330, 190, 447, 202))
    assert new.can_choose("Edit ▸ Undo") and len({there[n:n + 4] for n in range(0, len(there), 4)}) == 1, (
        "something shows where the text box was")


ALSO: dict[str, dict[str, Callable[[Window], None]]] = {
    "SANITIZE-01": {"settlement.pdf": _fill_in_a_name}, "SANITIZE-05": {"page-content.pdf": _copy_a_word},
    "SANITIZE-08": {"offer.pdf": _click_the_links}, "SANITIZE-10": {"form-fields.pdf": _choose_another_illness},
    "SANITIZE-12": {"inspection.pdf": _change_a_text_box}, "SANITIZE-13": {"two-labels.pdf": _move_a_text_box},
    "SANITIZE-23": {"offer.pdf": _click_the_empty_field}}


@pytest.mark.case("SANITIZE-24")
def test_a_click_on_a_finding_shows_its_place(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("settlement.pdf")
    window = user.open(path)
    number = "I. Harkness, 5520-1187-0346"
    shown = look(window, clicks=(
        (COVERS, number), (COMMENTS, "J. Abara: Ask Harkness to sign both copies."), (FORM_DATA, "reference"),
        (BOOKMARKS, "Exhibit A"), Qt.Key.Key_Up, (COVERS, number), (PROPERTIES, "J. Abara"), (COVERS, number))).places
    assert [place.page for place in shown] == [2, 1, 3, 4, 3, 2, 2, 2]
    assert [len(place.outlines) for place in shown] == [1, 1, 1, 0, 0, 1, 0, 1]
    assert [place.chosen for place in shown[3:7]] == ["Exhibit A", "Claim form", number, ""]
    with fitz.open(path) as doc:
        icon = next(note.rect for note in doc[0].annots() if note.type[1] == "Text")
        page = doc[2]
        field = next(box.rect for box in page.widgets() if box.field_name == "reference")
    for place, page_number, area in ((shown[1], 1, icon), (shown[2], 3, field)):
        [outline] = place.outlines
        assert outline.page == page_number and outline.on_screen and outline.around(area)
        assert outline.width() < area.width + 4 and outline.height() < area.height + 4
    assert shown[0].outlines == shown[7].outlines and shown[0].outlines[0].covers == number.replace(" ", "")
    assert window.page_shown() == 2 and not highlights(window, (PURPLE,), lines=True)
    assert not window.can_choose("Edit ▸ Undo")

    form = user.open(copy_pdf("berth-form.pdf"))
    form.crop(1, (60, 262, 560, 500))
    [place] = look(form, clicks=((FORM_DATA, "service"),)).places
    [outline] = place.outlines
    with fitz.open(form.path) as doc:
        page = doc[0]
        area = next(box.rect for box in page.widgets() if box.field_name == "service")
    assert outline.around(area) and outline.width() < area.width + 4 and outline.height() < area.height + 4


@pytest.mark.case("SANITIZE-25")
def test_the_list_follows_the_document(user: User, copy_pdf: CopyPdf) -> None:
    one, path = expected.SETTLEMENT, copy_pdf("settlement.pdf")
    window = user.open(path)
    panel = window.sanitize
    first = panel.open().found
    panel.change_ticks(untick=(BOOKMARKS,))
    unticked = panel.found()
    panel.close()
    assert panel.open().found == unticked != first

    line = "Payments to Ms Harkness are made by bank transfer"

    def has_line(found: list[Found]) -> bool:
        cut_off = next(kind.things for kind in found if kind.kind == CUT_OFF)
        return any(page == 2 and text.startswith(line) for page, text in cut_off)

    window.crop(2, (50, 20, 560, 240))
    assert "The document has changed" in panel.says() and panel.can_click(AGAIN)
    assert panel.is_list_greyed_out() and not panel.can_click(GO_ON)
    window.choose("Edit ▸ Undo")
    assert panel.found() == unticked and not panel.is_list_greyed_out() and not panel.can_click(AGAIN)
    assert panel.can_click(GO_ON) and "has changed" not in panel.says()
    window.choose("Edit ▸ Redo")
    panel.click(AGAIN)
    assert has_line(panel.found()) and not has_line(first)
    assert not next(kind.ticked for kind in panel.found() if kind.kind == BOOKMARKS)
    window.choose("Edit ▸ Undo")
    panel.click(AGAIN)
    panel.change_ticks(tick=(BOOKMARKS,))

    window.choose("Tools ▸ Redact")
    window.drag_on_page(2, (100, 100), (200, 120))
    assert "Apply the redaction marks first" in panel.says() and not panel.can_click(GO_ON)
    window.choose("Edit ▸ Undo")
    assert panel.found() == first
    out, _over, says = panel.write()
    goes = one.goes(first)
    wrong = wrong_words(says, first, goes, one) + wrong_in(one, path, out, goes)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("SANITIZE-26")
def test_the_documents_stay_usable(user: User, copy_pdf: CopyPdf) -> None:
    one = expected.SETTLEMENT
    window, other = user.open(copy_pdf(one.pdf)), user.open(copy_pdf("six-pages.pdf"))
    kinds = window.sanitize.open()
    window.go_to_page(3)
    window.choose("View ▸ Fit Page")
    sheet = fitz.Rect(5, 5, 600, 780)
    assert window.shows(3, sheet)
    window.choose("View ▸ Zoom In")
    assert not window.shows(3, sheet)
    form = Form(window)
    form.replace("claimant", "Imogen Finch")
    window.press("Tab")
    window.press("Esc")
    assert form.shows("claimant") == "Imogen Finch" and window.sanitize.is_open()

    beside = fitz.Rect(300, 690, 500, 720)
    other.to_front()
    other.choose("Tools ▸ Add Text Box")   # a toolbar opens, and the page gets smaller
    empty = other.picture_of(1, beside)
    other.click_on_page(1, 310, 700)
    other.type("Seen by Ms Abara")
    other.go_to_page(1)
    assert other.can_choose("Edit ▸ Undo") and other.picture_of(1, beside) != empty
    other.choose("Edit ▸ Undo")
    others = other.sanitize.open().found
    assert others != kinds.found and window.sanitize.found() == kinds.found

    window.to_front()
    while window.can_choose("Edit ▸ Undo"):
        window.choose("Edit ▸ Undo")
    out, over, says = window.sanitize.write()
    assert over == window.qt.windowTitle()
    goes = one.goes(kinds.found)
    wrong = wrong_words(says, kinds.found, goes, one) + wrong_in(one, window.path, out, goes)
    assert not wrong, "\n" + "\n".join(wrong)
    assert other.sanitize.found() == others and other.sanitize.can_click(GO_ON)


@pytest.mark.case("SANITIZE-29")
def test_the_panel_closes_while_a_page_takes_long(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("sea-map.pdf")
    window = user.open(path)
    sheet = fitz.Rect(5, 5, 600, 780)
    for key in ("", "Esc"):
        closed = window.sanitize.close_while_it_reads(3, key)
        assert "KlarPDF is reading the pages…" in closed.said and 40 <= closed.bar <= 60, closed
        assert closed.took_s < 2, f"the panel closed after {closed.took_s:.1f} s, with {key or 'its X'}"
        window.go_to_page(1)
        window.choose("View ▸ Fit Page")
        assert window.shows(1, sheet)
        window.choose("View ▸ Zoom In")
        assert window.page_shown() == 1 and not window.shows(1, sheet)
    assert [*path.parent.glob("*.pdf")] == [path], "a file was written"


# ---- the panel with the kinds ------------------------------------------------------------------------


@pytest.mark.case("SANITIZE-04")
def test_other_ticks(user: User, copy_pdf: CopyPdf) -> None:
    one, path = expected.OTHER_TICKS, copy_pdf("settlement.pdf")
    out, kinds, _says, wrong = sanitized(user.open(path), one)
    new, more = wrong_file(user, one, path, out, kinds)
    assert not (wrong := wrong + more), "\n" + "\n".join(wrong)
    new.go_to_page(3)
    form = Form(new)
    assert form.shows("payee") == "The claimant"
    form.click("payee")
    form.click_arrow()
    form.choose(form.rows().index("The solicitor") + 1)
    new.press("Tab")
    new.press("Esc")
    assert form.shows("payee") == "The solicitor"


@pytest.mark.case("SANITIZE-15")
def test_a_signed_file(user: User, copy_pdf: CopyPdf) -> None:
    one = expected.SIGNED
    path = copy_pdf(one.pdf)
    window = user.open(path)
    files = sorted(path.parent.iterdir())
    first = look(window)
    assert sorted(path.parent.iterdir()) == files, "a file was written"
    [line] = [said for said in first.says.split("\n") if "Edda Varn" in said]
    assert "signed" in line and "signature" in line
    out, kinds, says, wrong = sanitized(window, one)
    _new, more = wrong_file(user, one, path, out, kinds)
    assert not (wrong := wrong + more), "\n" + "\n".join(wrong)
    assert says.signed == ("Edda Varn",)
    check_the_rest("SANITIZE-15", one, path, out, says.removed)


@pytest.mark.case("SANITIZE-17")
def test_a_file_with_a_password(user: User, copy_pdf: CopyPdf) -> None:
    one = expected.SETTLEMENT
    path = copy_pdf(one.pdf)
    window = user.open(path)
    user.watch.fill_in("Password Protection", "OK", tick=("Add a password",), untick=("Allow copying text and images",),
                       **{"New password:": (PASSWORD,), "Confirm:": (PASSWORD,)})
    window.choose("File ▸ Password Protection…")
    window.save()
    window.choose("File ▸ Close")

    user.watch.type_in("Password", PASSWORD, "OK")
    out, kinds, _says, wrong = sanitized(user.open(path), one)
    wrong += wrong_in(one, path, out, one.goes(kinds.found))
    assert not wrong, "\n" + "\n".join(wrong)
    user.watch.type_in("Password", PASSWORD, "OK")
    user.open(out)
    with fitz.open(out) as doc:
        assert doc.needs_pass and doc.authenticate(PASSWORD)
        assert not doc.permissions & fitz.PDF_PERM_COPY and doc.permissions & fitz.PDF_PERM_PRINT


@pytest.mark.case("SANITIZE-18")
def test_nothing_to_remove(user: User, copy_pdf: CopyPdf) -> None:
    one, path = expected.NOTHING_LEFT, copy_pdf("six-pages.pdf")
    first, _kinds, _says, wrong = sanitized(user.open(path), one)
    nothing = Sanitizing(first.name)
    second, kinds, says, more = sanitized(user.open(first), nothing)
    assert not kinds.found and "nothing to remove" in kinds.says.lower()
    wrong += more + wrong_in(nothing, first, second, ())
    assert not wrong, "\n" + "\n".join(wrong)
    check_the_rest("SANITIZE-18", one, path, second, says.removed)


# ---- the document that is open -----------------------------------------------------------------------


@pytest.mark.case("SANITIZE-19")
def test_changes_that_are_not_saved_yet(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one = expected.CHANGED
    path = copy_pdf(one.pdf)
    before = fingerprint(path)
    window = user.open(path)
    window.choose("View ▸ Fit Page")
    window.choose("Tools ▸ Note")
    select(window, 1, "Application for a berth")
    window.type("Ask for the papers")
    window.click_on_page(1, 300, 720)
    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.drag_selected_pages(onto=window, above=1)
    window.crop(2, (4, 4, 608, 322))
    form = Form(window)
    form.replace("boat", "Northern Light")

    out, kinds, _says, wrong = sanitized(window, one, tmp_path / "clean")
    assert fingerprint(path) == before and window.can_choose("File ▸ Revert to Saved"), "the changes are not saved"
    wrong += searched(window, (Search("", "Ask for the papers", reports=1),))
    window.click_page(2)
    window.choose("Tools ▸ Remove Crop")
    form.click("postcode")
    assert form.line_open() == "NW1 4RY"
    window.press("Esc")
    window.choose("Edit ▸ Undo")

    # The new file looks as the window did: as the same document does when it is saved.
    saved = tmp_path / "saved.pdf"
    user.watch.save_to(saved)
    window.choose("File ▸ Save As…")
    new, more = wrong_file(user, one, saved, out, kinds)
    assert not (wrong := wrong + more), "\n" + "\n".join(wrong)
    new.go_to_page(2)
    Form(new).click("boat")
    assert Form(new).line_open() == "Northern Light"
    new.press("Esc")
    new.choose("Tools ▸ Remove Crop")
    lower = new.picture_of(2, fitz.Rect(60, 330, 550, 600))
    assert len({lower[n:n + 4] for n in range(0, len(lower), 4)}) == 1, "the lower part is not empty"


@pytest.mark.case("SANITIZE-20")
def test_the_file_that_is_open_is_replaced(user: User, copy_pdf: CopyPdf) -> None:
    one = expected.SETTLEMENT
    path, as_it_was = copy_pdf(one.pdf), copy_pdf(one.pdf, as_name="as-it-was.pdf")
    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.add_tab("Outline")
    window.click_tab("Outline")
    assert window.outline()
    icon = fitz.Rect(554, 110, 570, 126)
    assert window.has_ink(1, icon)
    kinds = window.sanitize.open()
    _out, _over, says = window.sanitize.write(path, replaces=True)
    settle(1500)   # a change of the file on the disk is noticed a moment later
    user.watch.check()
    goes = one.goes(kinds.found)
    wrong = wrong_words(says, kinds.found, goes, one) + wrong_in(one, as_it_was, path, goes)
    assert not wrong, "\n" + "\n".join(wrong)
    assert not window.has_ink(1, icon) and not window.has_tab("Outline")
    assert not window.can_choose("Edit ▸ Undo")
    assert path.name in window.sanitize.says()


@pytest.mark.case("SANITIZE-21")
def test_from_find_and_redact_to_sanitize(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("settlement.pdf")
    before, window = fingerprint(path), user.open(path)
    panel, files = window.panel, sorted(path.parent.iterdir())
    panel.open()
    wrong = differences(panel, expected.TOBIAS_BEFORE)
    assert [row.says[-1] for row in panel.reports("Tobias Harkness")].count(SANITIZE) == 3

    sanitizing = window.sanitize
    first = sanitizing.open(from_the_panel=True).found
    assert not panel.is_open()
    wrong += wrong_list(first, expected.SETTLEMENT)
    sanitizing.change_ticks(untick=(BOOKMARKS,))
    user.watch.save_to(None, "Cancel")
    sanitizing.click(GO_ON)
    ticked, ticked_then = ({one.kind for one in found if one.ticked} for found in (first, sanitizing.found()))
    assert ticked - ticked_then == {BOOKMARKS}
    sanitizing.close()
    assert panel.is_open() and len(panel.reports("Tobias Harkness")) == 5
    assert sorted(path.parent.iterdir()) == files and fingerprint(path) == before
    assert not window.can_choose("Edit ▸ Undo")

    panel.search_for("Harkness")
    panel.click("Mark for Redaction")
    for click in (lambda: panel.click(IN_THE_PANEL), lambda: window.choose(ITEM)):
        said = user.watch.read("Apply the redaction marks first", "Cancel")
        click()
        assert re.search(r"\b12 redaction marks\b", said.text), said.text
    window.choose("Edit ▸ Undo")
    out, _kinds, _says = sanitize(window, from_the_panel=True)
    new = user.open(out)
    new.panel.open()
    wrong += differences(new.panel, expected.TOBIAS_AFTER)
    assert not wrong, "\n" + "\n".join(wrong)
    assert not new.panel.can_click(IN_THE_PANEL)
