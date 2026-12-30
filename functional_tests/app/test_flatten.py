"""The app's cases in functional_tests/cases/FLATTEN.md: File ▸ Export ▸ Flattened PDF…."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests import flatten_expected as expected
from functional_tests.app.flattening import SIGNED, cancel, do_not_replace, flatten, wrong_message
from functional_tests.app.form import Form
from functional_tests.app.redact_panel import QUESTION
from functional_tests.app.test_redact import differences, mark_all, marks_in, select, waiting, warnings_in
from functional_tests.app.window import User, Window, settle
from functional_tests.conftest import fingerprint
from functional_tests.flatten_expected import Flattening
from functional_tests.flattened_file import check_the_rest, wrong_in
from functional_tests.letters import PASSWORD
from functional_tests.redact_expected import BEFORE, FLATTENED, SIGNATURE, Removal, Search, Warned, wrong_warnings
from functional_tests.saved_file import turns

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


def click_the_fields(window: Window, path: Path) -> None:
    """Click where the first page of ``path`` had its fields. Nothing may open."""
    with fitz.open(path) as doc:
        places = [(field.rect.tl + field.rect.br) / 2 for field in doc[0].widgets()]
    for place in places:
        if place.y < 300:   # on screen
            window.click_on_page(1, place.x, place.y)
            assert Form(window).nothing_open(), f"a field opened at {place}"


@pytest.mark.parametrize(("name", "one"), [
    pytest.param(name, one, marks=pytest.mark.case(name), id=f"{name} {one}")
    for name, several in expected.CASES.items() for one in several])
def test_what_flatten_keeps(user: User, copy_pdf: CopyPdf, name: str, one: Flattening) -> None:
    path = copy_pdf(one.pdf)
    before = fingerprint(path)
    window = user.open(path)
    wrong = searched(window, one.before)
    out, message, _asked = flatten(window)
    assert fingerprint(path) == before, "the file from before changed"
    wrong += wrong_message(message, one.says) + wrong_in(one, path, out)
    new = user.open(out)
    if name == "FLATTEN-01":
        select(new, 1, "Eleanor Whitcombe")
        assert new.copied() == "Eleanor Whitcombe"
        click_the_fields(new, path)
    elif name == "FLATTEN-05":
        new.click_on_page(1, 270, 151)   # the paperclip: a window that opens fails the case
    wrong += searched(new, one.after)
    assert not wrong, "\n" + "\n".join(wrong)
    check_the_rest(name, one, path, out)


@pytest.mark.parametrize(("name", "one", "asks", "warns"), [
    pytest.param("FLATTEN-08", expected.ANOTHER_PROGRAMS_MARKS, QUESTION, Warned(BEFORE, ("2",)),
                 marks=pytest.mark.case("FLATTEN-08"), id="marks"),
    pytest.param("FLATTEN-10", expected.SIGNED, SIGNED, Warned(SIGNATURE, ("Edda Varn",)),
                 marks=pytest.mark.case("FLATTEN-10"), id="signature")])
def test_a_warning_comes_first(user: User, copy_pdf: CopyPdf, tmp_path: Path, name: str, one: Flattening, asks: str,
                               warns: Warned) -> None:
    path, new = copy_pdf(one.pdf), tmp_path / "flat.pdf"
    before = fingerprint(path)
    window = user.open(path)
    right = Removal(one.pdf, warns=(warns,), inside=None)
    wrong = wrong_warnings(warnings_in(cancel(window, new, asks)), right)
    out, message, asked = flatten(window, new, asks)
    assert asked is not None and asked.buttons == sorted(["Cancel", asked.button])
    assert "Looking for the words again" not in message.text
    wrong += wrong_warnings(warnings_in(asked), right) + wrong_message(message, one.says) + wrong_in(one, path, out)
    wrong += searched(user.open(out), one.after)
    assert not wrong, "\n" + "\n".join(wrong)
    check_the_rest(name, one, path, out)
    assert fingerprint(path) == before, "the file from before changed"


@pytest.mark.case("FLATTEN-09")
def test_your_own_marks_are_waiting(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one = expected.OWN_MARKS
    window = user.open(copy_pdf(one.pdf))
    mark_all(window, "Harkness")
    window.panel.close()
    out, message, asked = flatten(window, tmp_path / "flat.pdf", QUESTION)
    assert asked is not None and marks_in(asked) == 12 and "The document in this window keeps its marks." in asked.text
    wrong = wrong_warnings(warnings_in(asked), Removal(
        one.pdf, warns=(Warned(FLATTENED, ("claimant",), (3,)),), inside=("Harknesses",)))
    wrong += wrong_message(message, one.says) + searched(user.open(out), one.after)
    assert not wrong, "\n" + "\n".join(wrong)
    assert waiting(window) == 12
    window.go_to_page(3)
    form = Form(window)
    form.click("address")
    assert not form.nothing_open(), "the fields in the window can be filled in"


@pytest.mark.case("FLATTEN-12")
def test_changes_that_are_not_saved_yet(user: User, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    one = expected.CHANGED
    path = copy_pdf(one.pdf)
    before = fingerprint(path)
    window = user.open(path)
    form = Form(window)
    form.click("stay")
    form.click_arrow()
    form.choose(form.rows().index("One month") + 1)
    window.go_to_page(2)
    window.add_text_box(2, (330, 600), ["Paid at the counter"], then_click=(330, 700))
    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.choose("Edit ▸ Rotate Right")
    window.drag_selected_pages(onto=window, above=1)
    window.crop(2, (4, 4, 608, 322))
    form.replace("boat", "Northern Light")

    out, message, _asked = flatten(window, tmp_path / "flat")
    wrong = wrong_message(message, one.says) + searched(user.open(out), one.after)
    assert fingerprint(path) == before and window.can_choose("File ▸ Revert to Saved"), "the changes are not saved"
    window.go_to_page(2)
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
    wrong += wrong_in(one, saved, out)
    assert not wrong, "\n" + "\n".join(wrong)
    assert turns(out) == [90, 0]


@pytest.mark.case("FLATTEN-13")
def test_a_file_with_a_password(user: User, copy_pdf: CopyPdf) -> None:
    one = expected.LOCKED
    path = copy_pdf(one.pdf)
    window = user.open(path)
    user.watch.fill_in("Password Protection", "OK", tick=("Add a password",), untick=("Allow copying text and images",),
                       **{"New password:": (PASSWORD,), "Confirm:": (PASSWORD,)})
    window.choose("File ▸ Password Protection…")
    window.save()
    window.choose("File ▸ Close")

    user.watch.type_in("Password", PASSWORD, "OK")
    out, message, _asked = flatten(user.open(path))
    wrong = wrong_message(message, one.says) + wrong_in(one, path, out)
    assert not wrong, "\n" + "\n".join(wrong)
    user.watch.type_in("Password", PASSWORD, "OK")
    user.open(out)
    with fitz.open(out) as doc:
        assert doc.needs_pass and doc.authenticate(PASSWORD)
        assert not doc.permissions & fitz.PDF_PERM_COPY and doc.permissions & fitz.PDF_PERM_PRINT


@pytest.mark.case("FLATTEN-14")
def test_a_flattened_file_is_flattened_again(user: User, copy_pdf: CopyPdf) -> None:
    first, _message, _asked = flatten(user.open(copy_pdf("berth-form.pdf")))
    second, message, _asked = flatten(user.open(first))
    again = Flattening(first.name, expected.Summary())
    wrong = wrong_message(message, again.says) + wrong_in(again, first, second)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FLATTEN-15")
def test_the_file_that_is_open_is_replaced(user: User, copy_pdf: CopyPdf) -> None:
    [one] = expected.CASES["FLATTEN-01"]
    path, as_it_was = copy_pdf(one.pdf), copy_pdf(one.pdf, as_name="as-it-was.pdf")
    window = user.open(path)
    do_not_replace(window, path)
    form = Form(window)
    form.click("boat")
    assert fingerprint(path) == fingerprint(as_it_was) and not form.nothing_open()
    window.press("Esc")

    _out, message, _asked = flatten(window, path, replaces=True)
    settle(1500)   # a change of the file on the disk is noticed a moment later
    user.watch.check()
    wrong = wrong_message(message, one.says) + wrong_in(one, as_it_was, path)
    assert not wrong, "\n" + "\n".join(wrong)
    click_the_fields(window, as_it_was)
    assert not window.can_choose("Edit ▸ Undo")


@pytest.mark.case("FLATTEN-16")
def test_a_tick_reads_as_a_tick(user: User, copy_pdf: CopyPdf) -> None:
    out, _message, _asked = flatten(user.open(copy_pdf("inspection.pdf")))
    window = user.open(out)
    window.click_on_page(1, 500, 600)
    window.press("Ctrl+A")
    text = window.copied()
    page = text[:text.find("Parts to order")] if "Parts to order" in text else text
    assert "\N{CHECK MARK}" in page and "3" not in page, page
