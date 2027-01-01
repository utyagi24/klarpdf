"""The bridge's cases in functional_tests/cases/FORM.md: ``get_form_fields`` and ``fill_form``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pymupdf as fitz
import pytest

from functional_tests.bridge.conftest import Agent, Refused
from functional_tests.form_page import ColourAt, Saved, chosen, marked, saved, shown_on, stands, stars
from functional_tests.saved_file import answers, button_jumps_to

CopyPdf = Callable[..., Path]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December"]


def fields_of(agent: Agent, path: Path) -> dict[str, dict[str, Any]]:
    """The fields an agent gets, by name."""
    return {field["name"]: field for field in agent.call("get_form_fields", path=str(path))["fields"]}


def fill(agent: Agent, path: Path, values: dict[str, Any]) -> Path:
    """Fill in a form into a new file beside it."""
    out = path.with_name(f"filled-{len(list(path.parent.glob('filled-*')))}.pdf")
    agent.call("fill_form", path=str(path), values=values, out=str(out))
    return out


def drawn(agent: Agent, path: Path, page: int, name: str) -> list[str]:
    """The rows of the list ``name`` that are white on blue in the page's picture from ``render_page``."""
    with fitz.open(path) as doc:
        sheet = doc[page - 1]
        shown = shown_on(sheet, name)
        assert shown is not None
        return marked(shown, colours(agent, path, page))


def colours(agent: Agent, path: Path, page: int) -> ColourAt:
    """The colours of a page's picture from ``render_page``."""
    picture = fitz.Pixmap(agent.picture("render_page", path=str(path), page=page, dpi=216))
    zoom = 216 / 72

    def colour_at(x: float, y: float) -> tuple[int, int, int]:
        red, green, blue = picture.pixel(int(x * zoom), int(y * zoom))[:3]
        return red, green, blue

    return colour_at


@pytest.mark.case("FORM-02")
def test_choose_from_a_list(agent: Agent, copy_pdf: CopyPdf) -> None:
    out = fill(agent, copy_pdf("berth-form.pdf"), {"service": "Refuse"})
    assert drawn(agent, out, 1, "service") == ["Refuse"]


@pytest.mark.case("FORM-09")
def test_a_password_field_never_shows_its_answer(agent: Agent, copy_pdf: CopyPdf) -> None:
    assert stars(saved(fill(agent, copy_pdf("form-fields.pdf"), {"code": "harbour7"}))["code"].shows, 8)


@pytest.mark.case("FORM-10")
def test_an_answer_longer_than_its_field_takes(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    out = path.with_name("refused.pdf")
    with pytest.raises(Refused, match="'postcode' takes 8 characters and got 10"):
        agent.call("fill_form", path=str(path), values={"postcode": "SW1A 1AA99"}, out=str(out))
    assert not out.exists()


@pytest.mark.case("FORM-12")
def test_read_what_a_dropdown_holds(agent: Agent, copy_pdf: CopyPdf) -> None:
    fields = fields_of(agent, copy_pdf("berth-form.pdf"))
    expected = {
        "type": ("Motor boat", ["Sailing boat", "Motor boat", "Fishing boat"], "MB", ["SB", "MB", "FV"], False),
        "quay": ("Fish quay", ["North quay", "Fish quay", "Long quay"], "Q2", ["Q1", "Q2", "Q3"], False),
        "stay": ("", ["One week", "One month", "One year"], None, None, False),
        "port": ("Newport", ["Bergen", "Newport", "Newport"], "US-NPT", ["NO-BGO", "GB-NWP", "US-NPT"], False),
        "fuel": ("Rapeseed oil", ["Diesel", "Petrol"], None, None, True),
        "service": ("Power", ["Water", "Power", "Refuse"], "P", ["W", "P", "R"], False),
    }
    keys = ("value", "choices", "code", "codes", "other_allowed")
    assert {name: tuple(fields[name][key] for key in keys) for name in expected} == expected
    others = set(fields) - set(expected) - {"months", "flag"}
    assert {fields[name][key] for name in others for key in keys[1:]} == {None}


@pytest.mark.case("FORM-13")
def test_fill_in_dropdowns(agent: Agent, copy_pdf: CopyPdf) -> None:
    sent = {"type": "Fishing boat", "quay": "Q1", "stay": "One year", "port": "GB-NWP", "fuel": "Coal"}
    out = fill(agent, copy_pdf("berth-form.pdf"), sent)
    expected = {"type": ("Fishing boat", "FV"), "quay": ("North quay", "Q1"), "stay": ("One year", None),
                "port": ("Newport", "GB-NWP"), "fuel": ("Coal", None)}
    fields, shown = fields_of(agent, out), saved(out)
    assert {name: (fields[name]["value"], fields[name]["code"]) for name in sent} == expected
    assert {name: shown[name].shows for name in sent} == {name: words for name, (words, _) in expected.items()}

    emptied = saved(fill(agent, out, {"quay": None}))
    assert emptied == {**shown, "quay": Saved("", [], None)}


@pytest.mark.case("FORM-14")
def test_answers_the_bridge_refuses(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    out = path.with_name("refused.pdf")
    boats = ("not a choice", "'type'", "'Sailing boat'", "'Motor boat'", "'Fishing boat'")
    for values, says in (
        ({"type": "Submarine"}, boats),
        ({"stay": "A week"}, ("not a choice", "'stay'", "'One week'", "'One month'", "'One year'")),
        ({"port": "Newport"}, ("2 choices", "'Newport'", "'GB-NWP'", "'US-NPT'")),
        ({"service": ["Water", "Power"]}, ("'service'", "takes one answer")),
        ({"months": ["June", "Juno"]}, ("'Juno' is not a choice", *(repr(month) for month in MONTHS))),
        ({"boat": 42}, ("'boat'", "has to be text", '"42"', "in quotes")),
        ({"boat": "Meridian Dawn", "type": "Submarine"}, boats),
    ):
        with pytest.raises(Refused) as refused:
            agent.call("fill_form", path=str(path), values=values, out=str(out))
        missing = [part for part in says if part not in str(refused.value)]
        assert not missing, f"{values}: {missing} is not in {refused.value}"
        assert not out.exists(), values


@pytest.mark.case("FORM-16")
def test_a_list_that_takes_several_answers(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    months = fields_of(agent, path)["months"]
    assert (months["value"], months["code"]) == (["March", "April", "October"], ["03", "04", "10"])
    assert (months["choices"], months["codes"]) == (MONTHS, [f"{n:02}" for n in range(1, 13)])
    for sent, value, code in ((["June", "July"], ["June", "July"], ["06", "07"]),
                              (["11", "June"], ["June", "November"], ["06", "11"]),
                              ("August", ["August"], ["08"]), ([], [], []), (None, [], [])):
        out = fill(agent, path, {"months": sent})
        months = fields_of(agent, out)["months"]
        assert (months["value"], months["code"]) == (value, code), sent
        assert drawn(agent, out, 2, "months") == value, sent


@pytest.mark.case("FORM-17")
def test_a_list_with_more_rows_than_its_box_shows(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    assert "Belgium" not in saved(path)["flag"].shows
    assert drawn(agent, fill(agent, path, {"flag": "Belgium"}), 2, "flag") == ["Belgium"]


@pytest.mark.case("FORM-18")
def test_letters_such_as_l_with_a_stroke(agent: Agent, copy_pdf: CopyPdf) -> None:
    path, names = copy_pdf("berth-form.pdf"), {"applicant": "Zoë Dvořák", "boat": "Łódź"}
    out = fill(agent, path, names)
    for field, name in names.items():
        assert saved(out)[field].shows == name
        assert abs(stands(out, field) - stands(path, field)) < 0.5, f"{name} is not as high as the first answer was"


@pytest.mark.case("FORM-21")
def test_fill_in_radio_buttons_and_tick_boxes(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    fields = agent.call("get_form_fields", path=str(path))["fields"]
    listed = [(field["name"], field["on_state"], field["value"]) for field in fields
              if field["name"] in ("payment", "before")]
    assert listed == [("payment", "Cash", "Cash"), ("payment", "Card", "Off"), ("payment", "Cheque", "Off"),
                      ("before", "Yes", "Off"), ("before", "No", "Off")]
    for values, payment, before in (({"payment": "Card"}, ["Card"], []),
                                    ({"payment": "Cheque", "before": "Yes"}, ["Cheque"], ["Yes"]),
                                    ({"before": "No"}, ["Cash"], ["No"]),
                                    ({"payment": None}, [], [])):
        out = fill(agent, path, values)
        colour_at = colours(agent, out, 2)
        with fitz.open(out) as doc:
            page = doc[1]
            assert (chosen(page, "payment", colour_at), chosen(page, "before", colour_at)) == (payment, before), values
    refused = path.with_name("refused.pdf")
    for values, says in (({"payment": True}, ["does not say which", "'Cash', 'Card', 'Cheque'"]),
                         ({"before": True}, ["does not say which", "'Yes', 'No'"]),
                         ({"before": False}, ["does not say which", "'Yes', 'No'", "null"]),
                         ({"payment": "Bank"}, ["is not a state", "'Cash'", "'Card'", "'Cheque'"])):
        with pytest.raises(Refused) as error:
            agent.call("fill_form", path=str(path), values=values, out=str(refused))
        assert all(part in str(error.value) for part in says), f"{values}: {says} is not in {error.value}"
        assert not refused.exists()
    assert saved(fill(agent, path, {"insured": True}))["insured"].stores == "Yes"


@pytest.mark.case("FORM-22")
def test_a_hidden_field_says_that_it_is_hidden(agent: Agent, copy_pdf: CopyPdf) -> None:
    fields = fields_of(agent, copy_pdf("form-fields.pdf"))
    assert [name for name, field in fields.items() if field["hidden"] is not False] == ["hidden"]
    assert fields["hidden"]["hidden"] is True and fields["hidden"]["value"] == "HIDDENWORD"


@pytest.mark.case("FORM-23")
def test_a_field_on_two_pages_after_a_page_is_moved(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("berth-form.pdf")
    moved = path.with_name("moved.pdf")
    agent.call("organize_pages", path=str(path), pages=[2, 1], out=str(moved))
    with fitz.open(fill(agent, moved, {"applicant": "Tobias Reed"})) as doc:
        shown = [shown_on(page, "applicant") for page in doc.pages()]
        assert [one.words if one else None for one in shown] == ["Tobias Reed"] * 2


@pytest.mark.case("FORM-25")
def test_move_and_copy_the_pages_of_a_form_in_groups(agent: Agent, copy_pdf: CopyPdf) -> None:
    given = copy_pdf("mooring-permit.pdf")
    before = [answers(given, page) for page in (1, 2, 3)]
    moved, copied = given.with_name("moved.pdf"), given.with_name("copied.pdf")
    agent.call("organize_pages", path=str(given), pages=[3, 1, 2], out=str(moved))
    assert [answers(moved, page) for page in (2, 3, 1)] == before, "1. the names and the answers"
    assert button_jumps_to(moved, 2, "to-office") == 1, "1. the button"

    with fitz.open(fill(agent, moved, {"permit.number": "MP-2290"})) as doc:
        shown = [shown_on(page, "permit.number") for page in doc.pages()]
        assert [one.words if one else None for one in shown] == ["MP-2290"] * 3, "2. all three pages show it"

    agent.call("organize_pages", path=str(given), pages=[1, 1, 2, 3], out=str(copied))
    assert [answers(copied, page) for page in (1, 3, 4)] == before, "5. the fields of the first page 1 have their names"
    names = list(answers(copied, 2))
    assert all(new != old and new.startswith(old) for old, new in zip(before[0], names, strict=True)), f"5. {names}"
    filled = fill(agent, copied, {names[1]: "Tobias Reed"})
    with fitz.open(filled) as doc:
        shown = [shown_on(doc[0], "permit.page1.name"), shown_on(doc[1], names[1])]
        assert [one.words if one else None for one in shown] == ["Eleanor Whitcombe", "Tobias Reed"], "4. what shows"
    assert answers(filled, 1) == before[0], "4. what the file stores"
