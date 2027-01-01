"""The app's cases in functional_tests/cases/FORM.md: filling in a form."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt

from functional_tests.app.form import Form
from functional_tests.app.window import User, Window
from functional_tests.form_page import saved, saved_buttons, stands, stars
from functional_tests.saved_file import answers, as_shown, button_jumps_to

CopyPdf = Callable[..., Path]
CTRL, SHIFT = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier


def open_form(user: User, path: Path, page: int = 1) -> tuple[Window, Form]:
    window = user.open(path)
    window.go_to_page(page)
    return window, Form(window)


def nothing_changed(window: Window) -> bool:
    return not window.can_choose("Edit ▸ Undo") and not window.can_choose("File ▸ Revert to Saved")


@pytest.mark.case("FORM-01")
def test_choose_from_a_dropdown(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    window, form = open_form(user, path)
    fields = (  # the field, its rows, the row selected at first, the row to choose, what the file then stores
        ("type", ["Sailing boat", "Motor boat", "Fishing boat"], 2, 3, "FV"),
        ("quay", ["North quay", "Fish quay", "Long quay"], 2, 3, "Q3"),
        ("stay", ["One week", "One month", "One year"], None, 2, "One month"),
        ("port", ["Bergen", "Newport", "Newport"], 3, 2, "GB-NWP"),
    )
    before = {name: form.shows(name) for name, *_ in fields}
    assert before == {"type": "Motor boat", "quay": "Fish quay", "stay": "", "port": "Newport"}
    for name, rows, selected, choose, _ in fields:
        form.click(name)
        assert (form.rows(), form.row_selected()) == (rows, selected), name
        form.choose(choose)
        assert form.shows(name) == rows[choose - 1], name
    assert [form.shows(name) for name, *_ in fields] == [rows[choose - 1] for _, rows, _, choose, _ in fields]

    for _ in fields:
        window.choose("Edit ▸ Undo")
    assert {name: form.shows(name) for name, *_ in fields} == before
    assert nothing_changed(window)
    for _ in fields:
        window.choose("Edit ▸ Redo")
    window.save()
    after = saved(path)
    for name, rows, _, choose, code in fields:
        assert (after[name].shows, after[name].stores) == (rows[choose - 1], code), name


@pytest.mark.case("FORM-02")
def test_choose_from_a_list(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    window, form = open_form(user, path)
    assert form.marked("service") == ["Power"]
    form.click_row("service", "Water")
    assert form.marked("service") == ["Water"]
    form.click_beside("service")
    assert form.shows("service").split("\n") == ["Water", "Power", "Refuse"]
    assert form.marked("service") == ["Water"]
    window.save()
    assert saved(path)["service"].marked == ["Water"]
    assert saved(path)["service"].stores == "W"


@pytest.mark.case("FORM-03")
def test_open_a_dropdown_and_choose_nothing(user: User, copy_pdf: CopyPdf) -> None:
    window, form = open_form(user, copy_pdf("berth-form.pdf"))
    for name, shows, selected in (("stay", "", None), ("quay", "Fish quay", 2)):
        form.click(name)
        assert form.row_selected() == selected
        form.press_esc()
        assert form.shows(name) == shows, "after Esc"
        form.click(name)
        form.click_beside(name)
        assert form.shows(name) == shows, "after a click beside it"
    assert nothing_changed(window)


@pytest.mark.case("FORM-04")
def test_a_dropdown_that_also_takes_your_own_answer(user: User, copy_pdf: CopyPdf) -> None:
    window, form = open_form(user, copy_pdf("berth-form.pdf"))
    form.click("fuel")
    assert form.text_open() == "Rapeseed oil"
    assert not form.rows_open(), "its list is open, and takes what is typed"
    window.press("Ctrl+A")
    window.type("Coal")
    window.press("Return")
    assert form.shows("fuel") == "Coal"

    form.click("fuel")
    form.click_arrow()
    assert form.rows() == ["Diesel", "Petrol"]
    form.choose(1)
    assert form.shows("fuel") == "Diesel"
    window.choose("Edit ▸ Undo")
    window.choose("Edit ▸ Undo")
    assert form.shows("fuel") == "Rapeseed oil"
    assert nothing_changed(window)


@pytest.mark.case("FORM-05")
def test_type_tick_and_undo(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    window, form = open_form(user, path)

    def applicants() -> list[str]:
        return [form.shows("applicant", page) for page in (1, 2)]

    form.replace("applicant", "Tobias Reed")
    window.press("Return")
    assert applicants() == ["Tobias Reed"] * 2
    assert not form.shows("insured")
    form.click("insured")
    assert form.shows("insured"), "it is not ticked"
    window.choose("Edit ▸ Undo")
    assert (applicants(), form.shows("insured")) == (["Tobias Reed"] * 2, "")
    window.choose("Edit ▸ Undo")
    assert applicants() == ["Eleanor Whitcombe"] * 2
    assert nothing_changed(window)

    form.replace("applicant", "")
    window.press("Return")
    assert applicants() == ["", ""]
    form.replace("boat", "Meridian Dawn")
    window.save()
    after = saved(path)
    assert (after["boat"].shows, after["applicant"].shows) == ("Meridian Dawn", "")


@pytest.mark.case("FORM-23")
def test_a_field_on_two_pages_after_a_page_is_moved(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.drag_selected_pages(onto=window, above=1)
    window.save()
    window.choose("File ▸ Close")
    window, form = open_form(user, path)
    form.replace("applicant", "Tobias Reed")
    window.press("Return")
    assert [form.shows("applicant", page) for page in (1, 2)] == ["Tobias Reed"] * 2


@pytest.mark.case("FORM-06")
def test_click_in_a_field_and_leave_it(user: User, copy_pdf: CopyPdf) -> None:
    for file, fields in (("berth-form.pdf", {"fee": "$1,200.00", "remarks": "Two masts.\nArrives after dark."}),
                         ("form-fields.pdf", {"status": "SHOWNWORD"})):
        window, form = open_form(user, copy_pdf(file))
        for name, shows in fields.items():
            form.click(name)
            assert not form.nothing_open(), f"{name} did not open"
            form.click_beside(name)
            assert form.shows(name) == shows
            assert nothing_changed(window), name


@pytest.mark.case("FORM-07")
def test_esc_puts_the_answer_back(user: User, copy_pdf: CopyPdf) -> None:
    window, form = open_form(user, copy_pdf("berth-form.pdf"))
    form.replace("boat", "Meridian Dawn")
    window.press("Esc")
    assert form.shows("boat") == "Meridian Star"
    form.click_beside("boat")
    assert form.shows("boat") == "Meridian Star"
    assert nothing_changed(window)


@pytest.mark.case("FORM-08")
def test_fields_that_are_not_to_be_filled_in(user: User, copy_pdf: CopyPdf) -> None:
    window, form = open_form(user, copy_pdf("berth-form.pdf"))
    assert form.is_blue("boat")
    assert not form.is_blue("reference")
    form.click("reference")
    assert form.nothing_open()
    assert nothing_changed(window)

    window, form = open_form(user, copy_pdf("form-fields.pdf"))
    assert form.is_blue("client")
    assert form.shows("hidden") == "" and not form.is_blue("hidden")
    form.click("hidden")
    assert form.nothing_open()
    assert nothing_changed(window)


@pytest.mark.case("FORM-09")
def test_a_password_field_never_shows_its_answer(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("form-fields.pdf")
    window, form = open_form(user, path)
    form.click("code")
    assert stars(form.line_open(), len("SECRETWORD"))
    window.press("Ctrl+A")
    window.type("harbour7")
    window.press("Return")
    assert stars(form.shows("code"), len("harbour7"))
    window.save()
    assert stars(saved(path)["code"].shows, len("harbour7"))


@pytest.mark.case("FORM-10")
def test_an_answer_longer_than_its_field_takes(user: User, copy_pdf: CopyPdf) -> None:
    window, form = open_form(user, copy_pdf("berth-form.pdf"))
    form.replace("postcode", "SW1A 1AA99")
    window.press("Return")
    assert form.shows("postcode") == "SW1A 1AA"


@pytest.mark.case("FORM-11")
def test_an_answer_of_several_lines(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    window, form = open_form(user, path)
    form.click("remarks")
    assert form.lines_open() == ["Two masts.", "Arrives after dark."]
    window.press("Ctrl+End")
    window.press("Return")
    window.type("Needs water.")
    form.click_beside("remarks")
    lines = "Two masts.\nArrives after dark.\nNeeds water."
    assert form.shows("remarks") == lines
    window.save()
    assert saved(path)["remarks"].shows == lines


@pytest.mark.case("FORM-18")
def test_letters_such_as_l_with_a_stroke(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    names = {"applicant": "Zoë Dvořák", "boat": "Łódź"}
    before = {field: stands(path, field) for field in names}
    window, form = open_form(user, path)
    for field, name in names.items():
        form.replace(field, name)
        window.press("Return")
        assert form.shows(field) == name
    window.save()
    after = saved(path)
    for field, name in names.items():
        assert after[field].shows == name
        assert abs(stands(path, field) - before[field]) < 0.5, f"{name} is not as high as the first answer was"


@pytest.mark.case("FORM-15")
def test_choose_several_rows_of_a_list(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    window, form = open_form(user, path, page=2)
    at_first = ["March", "April", "October"]
    assert form.marked("months") == at_first
    for month, keys, chosen in (("June", CTRL, ["March", "April", "June", "October"]),
                                ("April", CTRL, ["March", "June", "October"]),
                                ("August", Qt.KeyboardModifier.NoModifier, ["August"]),
                                ("October", SHIFT, ["August", "September", "October"])):
        form.click_row("months", month, keys)
        assert form.marked("months") == chosen, f"after {month}"
    form.click_beside("months")
    assert form.marked("months") == ["August", "September", "October"]

    for chosen in (["August"], ["March", "June", "October"], ["March", "April", "June", "October"], at_first):
        window.choose("Edit ▸ Undo")
        assert form.marked("months") == chosen
    assert nothing_changed(window)
    for _ in range(4):
        window.choose("Edit ▸ Redo")
    window.save()
    assert saved(path)["months"].marked == ["August", "September", "October"]
    assert saved(path)["months"].stores == ["08", "09", "10"]


@pytest.mark.case("FORM-17")
def test_a_list_with_more_rows_than_its_box_shows(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    window, form = open_form(user, path, page=2)
    window.choose("View ▸ Zoom In")  # so that there is more of the page below, for the wheel to move it to
    assert form.shows("flag").split("\n") == ["Latvia", "Netherlands", "Norway", "Poland"]
    assert form.marked("flag") == ["Norway"]
    form.click_row("flag", "Netherlands")
    assert form.marked("flag") == ["Netherlands"]
    assert form.rows_in_sight("flag")[0] == "Latvia"

    place = window.scrolled_to()
    assert place < window.qt.view.verticalScrollBar().maximum()
    form.turn_wheel("flag", 8)
    assert form.rows_in_sight("flag")[-1] == "Sweden"
    assert window.scrolled_to() == place, "the page moved"
    form.click_row("flag", "Sweden")
    form.click_beside("flag")
    shown = form.shows("flag")
    assert "Sweden" in shown and form.marked("flag") == ["Sweden"]
    window.save()
    assert (saved(path)["flag"].shows, saved(path)["flag"].marked) == (shown, ["Sweden"])
    assert saved(path)["flag"].stores == "SE"


@pytest.mark.case("FORM-19")
def test_choose_a_radio_button(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    before = saved_buttons(path, 2, "payment")
    window, form = open_form(user, path, page=2)
    assert form.chosen("payment") == ["Cash"]
    for click, then in (("Card", ["Card"]), ("Card", ["Card"]), ("Cheque", ["Cheque"])):
        form.click_button("payment", click)
        assert form.chosen("payment") == then
    for then in (["Card"], ["Cash"]):
        window.choose("Edit ▸ Undo")
        assert form.chosen("payment") == then
    assert nothing_changed(window)
    form.click_button("payment", "Card")
    window.save()
    after = saved_buttons(path, 2, "payment")
    assert [answer for answer, button in after.items() if button.chosen] == ["Card"]
    assert saved(path)["payment"].stores == "Card"
    looks = [before["Card"].picture, before["Cash"].picture, before["Cheque"].picture]
    assert [button.picture for button in after.values()] == looks, "the ring or the dot is another one"


@pytest.mark.case("FORM-20")
def test_tick_boxes_that_are_one_question(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    window, form = open_form(user, path, page=2)
    assert form.chosen("before") == []
    for click, then in (("Yes", ["Yes"]), ("No", ["No"]), ("No", []), ("Yes", ["Yes"])):
        form.click_button("before", click)
        assert form.chosen("before") == then
    window.save()
    after = saved_buttons(path, 2, "before")
    assert [(button.chosen, button.has_cross) for button in after.values()] == [(True, True), (False, False)]
    assert saved(path)["before"].stores == "Yes"


@pytest.mark.case("FORM-24")
def test_add_fields_to_a_turned_page(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("six-pages.pdf")

    def answers() -> dict[str, str]:
        """How each answer on page 6 of the saved file reads."""
        return {words: reads for words, reads, _ in as_shown(path, 6)
                if words in ("Priya Nair", "North quay", "Tom Whitcombe")}

    window, _ = open_form(user, path, 6)
    # Page 6 shows 612 points wide. What shows at (x, y) is at (y, 612 - x) in the file.
    window.add_field(6, "Text Field…", (300, 412), (324, 232), Name=("name",), Default=("Priya Nair",))
    window.add_field(6, "Dropdown…", (350, 412), (374, 232), Name=("quay",), Choices=("North quay\nFish quay",))
    window.save()
    assert answers() == {"Priya Nair": "upright", "North quay": "upright"}
    window.choose("File ▸ Close")

    window, form = open_form(user, path, 6)
    assert (form.shows("name"), form.shows("quay")) == ("Priya Nair", "North quay")
    form.replace("name", "Tom Whitcombe")
    assert window.typing() == ("Tom Whitcombe", True)
    form.click_beside("name")
    assert form.shows("name") == "Tom Whitcombe"
    window.save()
    assert answers() == {"Tom Whitcombe": "upright", "North quay": "upright"}


@pytest.mark.case("FORM-25")
def test_move_and_copy_the_pages_of_a_form_in_groups(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("mooring-permit.pdf")
    before = [answers(path, page) for page in (1, 2, 3)]
    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.click_page(3)
    window.drag_selected_pages(onto=window, above=1)
    window.save()
    window.choose("File ▸ Close")
    assert [answers(path, page) for page in (2, 3, 1)] == before, "1. the names and the answers"
    assert button_jumps_to(path, 2, "to-office") == 1, "1. the button"

    window, form = open_form(user, path)
    form.replace("permit.number", "MP-2290")
    window.press("Return")
    assert [form.shows("permit.number", page) for page in (1, 2, 3)] == ["MP-2290"] * 3, "2. all three pages show it"

    path = copy_pdf("mooring-permit.pdf", "copied.pdf")
    window = user.open(path)   # with the sidebar open, as the window before it had
    window.click_page(1)
    window.choose("Edit ▸ Duplicate Pages")
    window.save()
    window.choose("File ▸ Close")
    assert [answers(path, page) for page in (1, 3, 4)] == before, "5. the fields of the first page 1 have their names"
    names = list(answers(path, 2))
    assert all(new != old and new.startswith(old) for old, new in zip(before[0], names, strict=True)), f"5. {names}"
    window, form = open_form(user, path, page=2)
    form.replace(names[1], "Tobias Reed")
    window.press("Return")
    assert (form.shows("permit.page1.name"), form.shows(names[1])) == ("Eleanor Whitcombe", "Tobias Reed"), "4."


@pytest.mark.case("FORM-26")
def test_a_new_field_shows_its_answer(user: User, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("six-pages.pdf")
    window, form = open_form(user, path)
    boxes = {"name": fitz.Rect(300, 300, 480, 324), "quay": fitz.Rect(300, 350, 480, 374),
             "power": fitz.Rect(300, 400, 320, 420)}
    given = {"name": ("Text Field…", "Priya Nair", ""), "quay": ("Dropdown…", "", "North quay\nFish quay"),
             "power": ("Checkbox…", "yes", "")}

    def ink() -> dict[str, tuple[int, int, int, int] | None]:
        """Where the dark part of each field on page 1 is."""
        return {name: window.ink_in(1, box) for name, box in boxes.items()}

    for name, (kind, default, choices) in given.items():
        rows = {"Choices": (choices,)} if choices else {"Default": (default,)}
        window.add_field(1, kind, tuple(boxes[name].tl), tuple(boxes[name].br), Name=(name,), **rows)
    window.click_on_page(1, 200, 500)   # the last field is marked no more
    shown = ink()
    assert None not in shown.values()

    window.double_click_on_page(1, 350, 312)
    window.press("Ctrl+A")
    window.type("Tom Whitcombe")
    window.click_on_page(1, 200, 500)
    longer = ink()
    assert longer["name"] is not None and longer["name"][2] > shown["name"][2] + 10
    assert (longer["quay"], longer["power"]) == (shown["quay"], shown["power"])

    there = boxes["power"] + (100, 50, 100, 50)
    window.drag_on_page(1, (310, 410), (410, 460))
    window.click_on_page(1, 200, 500)
    assert window.ink_in(1, there) is not None and window.ink_in(1, boxes["power"]) is None
    window.choose("Edit ▸ Undo")
    assert ink() == longer and window.ink_in(1, there) is None

    window.go_to_page(6)
    turned = fitz.Rect(300, 232, 324, 412)   # it shows 180 points wide and 24 high
    window.add_field(6, "Text Field…", (300, 412), (324, 232), Name=("turned",), Default=("Upright",))
    window.click_on_page(6, 400, 200)
    upright = window.ink_in(6, turned)
    assert upright is not None and upright[2] - upright[0] > 2 * (upright[3] - upright[1])
    window.go_to_page(1)
    window.choose("Edit ▸ Rotate Right")
    window.choose("Edit ▸ Undo")
    window.go_to_page(6)
    assert window.ink_in(6, turned) == upright

    window.save()
    window.choose("File ▸ Close")
    window, form = open_form(user, path)
    assert [form.shows(name) for name in ("name", "quay")] == ["Tom Whitcombe", "North quay"]
    for name, place in ink().items():
        assert place == pytest.approx(longer[name], abs=2), name
    window.go_to_page(6)
    assert window.ink_in(6, turned) == pytest.approx(upright, abs=2)
