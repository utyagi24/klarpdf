"""The app's cases in functional_tests/cases/FORM.md: filling in a form."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from functional_tests.app.form import Form
from functional_tests.app.window import User, Window
from functional_tests.form_page import saved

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
