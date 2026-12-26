"""Radio buttons and tick boxes of forms unlike those of the functional tests (M227.4).

The cases FORM-19 to FORM-21 cover choosing one, and what the bridge refuses.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from app import PdfApp
from klarpdf.mcp_bridge.transforms import fill_form
from klarpdf.model.page_edits import apply_form_values, read_form_fields
from klarpdf.model.virtual_document import VirtualDocument
from store.settings import Settings


def group(*states: str, drawn: bool = True, stored: str = "/Off") -> bytes:
    """A form with one field "pay": a radio button for each of ``states``, written as the file writes a name."""
    doc = fitz.open()
    page, field, buttons = doc.new_page(), doc.get_new_xref(), []
    for n, state in enumerate(states):
        look, button = doc.get_new_xref(), doc.get_new_xref()
        doc.update_object(look, "<< /Type /XObject /Subtype /Form /BBox [0 0 18 18] >>")
        doc.update_stream(look, b"0 0 9 9 re f")
        looks = f"/AP << /N << /{state} {look} 0 R >> >>" if drawn else ""
        doc.update_object(button, f"<< /Type /Annot /Subtype /Widget /Parent {field} 0 R /F 4 /AS /Off "
                                  f"/Rect [{40 + 40 * n} 700 {58 + 40 * n} 718] {looks} >>")
        buttons.append(f"{button} 0 R")
    kids = " ".join(buttons)
    doc.update_object(field, f"<< /FT /Btn /T (pay) /Ff {1 << 15} /V {stored} /Kids [{kids}] >>")
    doc.xref_set_key(page.xref, "Annots", f"[{kids}]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<< /Fields [{field} 0 R] >>")
    return doc.tobytes()


def fields_of(data: bytes, tmp_path) -> list:
    path = tmp_path / "form.pdf"
    path.write_bytes(data)
    vdoc = VirtualDocument.from_path(str(path))
    try:
        return read_form_fields(vdoc)
    finally:
        vdoc.close()


def test_an_answer_with_a_space_or_an_accent(tmp_path) -> None:
    """The file writes "Not known" as Not#20known. The answer is the words, in the listing and after a fill."""
    data = group("Not#20known", "Ch#E8que", "Ch#C3#A8ques")
    states = [field.on_state for field in fields_of(data, tmp_path)]
    assert states == ["Not known", "Chèque", "Chèques"]
    for state in states:
        with fitz.open("pdf", data) as doc:
            apply_form_values(doc, {"pay": state})
            assert [field.current_value for field in fields_of(doc.tobytes(), tmp_path)] == [
                state if own == state else "Off" for own in states]


def test_a_button_with_no_drawing_can_be_read(tmp_path) -> None:
    """PyMuPDF raised a TypeError here, so the form could not be opened in the app or read by the bridge."""
    (field,) = fields_of(group("Cash", drawn=False), tmp_path)
    assert (field.on_state, field.states, field.current_value) == (None, (), "Off")


def test_buttons_with_no_drawing_are_not_guessed_at(tmp_path) -> None:
    """The form does not say what each stands for. `true` chose all of them."""
    path = tmp_path / "form.pdf"
    path.write_bytes(group("Cash", "Card", drawn=False))
    with pytest.raises(ValueError, match="does not say what the buttons of 'pay' stand for"):
        fill_form(str(path), {"pay": True}, str(tmp_path / "out.pdf"))
    app = PdfApp.instance() or PdfApp([])
    app.settings = Settings(tmp_path / "settings.json")
    window = app.open_document(str(path))
    form = window.view.form
    form.handle_press(window.view.scene_rect_for_box(0, form._fields[1].rect).center())
    assert window.undo_stack.count() == 0
    window.close()


def test_an_answer_klarpdf_stored_before_is_replaced(tmp_path) -> None:
    """KlarPDF stored it as a text, and once more in each tick box. The other programs read a name."""
    with fitz.open("pdf", group("Cash", "Card", stored="(Card)")) as doc:
        page = doc[0]
        cash, card = page.widgets()
        doc.xref_set_key(card.xref, "AS", "/Card")
        doc.xref_set_key(card.xref, "V", "(Card)")
        field = int(doc.xref_get_key(cash.xref, "Parent")[1].split()[0])
        apply_form_values(doc, {"pay": "Cash"})
        assert doc.xref_get_key(field, "V") == ("name", "/Cash")
        assert doc.xref_get_key(card.xref, "V")[0] == "null"
        apply_form_values(doc, {"pay": ""})
        assert doc.xref_get_key(field, "V") == ("name", "/Off")
