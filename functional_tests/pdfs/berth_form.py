"""berth-form.pdf: a form as a harbour office sends it out, partly filled in (M227, #636, #637).

``make_pdfs.py`` makes it, and `README.md` says what each field stores.
"""

from __future__ import annotations

from typing import Any

import pymupdf as fitz
from documents import HEIGHT, WIDTH

_LEFT, _FIELDS, _WIDE = 72.0, 260.0, 240.0
_GREY = (0.35, 0.35, 0.35)
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December"]
_FLAGS = [("BE", "Belgium"), ("DK", "Denmark"), ("EE", "Estonia"), ("FI", "Finland"), ("FR", "France"),
          ("DE", "Germany"), ("IS", "Iceland"), ("IE", "Ireland"), ("LV", "Latvia"), ("NL", "Netherlands"),
          ("NO", "Norway"), ("PL", "Poland"), ("ES", "Spain"), ("SE", "Sweden")]


def berth_form() -> fitz.Document:
    """Two pages. The applicant's name is one field, shown on both."""
    doc = fitz.open()
    for _ in range(2):
        doc.new_page(width=WIDTH, height=HEIGHT)
    page, second = doc[0], doc[1]
    page.insert_text((_LEFT, 72), "Application for a berth", fontsize=16)
    page.insert_text((_LEFT, 90), "Meridian Harbour Office", fontsize=10, color=_GREY)

    text, combo, a_list = fitz.PDF_WIDGET_TYPE_TEXT, fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX
    _field(page, 120, "Applicant", "applicant", "Eleanor Whitcombe", text)
    _field(page, 150, "Boat", "boat", "Meridian Star", text)
    _field(page, 180, "Type of boat", "type", "Motor boat", combo,
           choice_values=[("SB", "Sailing boat"), ("MB", "Motor boat"), ("FV", "Fishing boat")])
    quay = _field(page, 210, "Quay", "quay", "Fish quay", combo,
                  choice_values=[("Q1", "North quay"), ("Q2", "Fish quay"), ("Q3", "Long quay")])
    doc.xref_set_key(quay, "V", "(Q2)")
    _field(page, 240, "Length of stay", "stay", "", combo, choice_values=["One week", "One month", "One year"])
    port = _field(page, 270, "Home port", "port", "Newport", combo,
                  choice_values=[("NO-BGO", "Bergen"), ("GB-NWP", "Newport"), ("US-NPT", "Newport")])
    doc.xref_set_key(port, "V", "(US-NPT)")
    _field(page, 300, "Fuel", "fuel", "Rapeseed oil", combo, choice_values=["Diesel", "Petrol"],
           field_flags=fitz.PDF_CH_FIELD_IS_EDIT)
    services = [("W", "Water"), ("P", "Power"), ("R", "Refuse")]
    service = _field(page, 330, "Service wanted", "service", "Power", a_list, height=48, choice_values=services)
    doc.xref_set_key(service, "V", "(P)")
    doc.xref_set_key(service, "I", "[1]")
    _draw_list(doc, service, [words for _, words in services], chosen=[1], height=48)
    _field(page, 390, "Insured", "insured", False, fitz.PDF_WIDGET_TYPE_CHECKBOX, wide=16, height=16)
    _field(page, 420, "Remarks", "remarks", "Two masts.\nArrives after dark.", text, height=48,
           field_flags=fitz.PDF_TX_FIELD_IS_MULTILINE)
    _field(page, 480, "Postcode, 8 characters at most", "postcode", "NW1 4RY", text, text_maxlen=8)
    fee = _field(page, 510, "Fee", "fee", "$1,200.00", text)
    doc.xref_set_key(fee, "V", "(1200)")
    _field(page, 540, "Reference, set by the office", "reference", "HB-2217", text,
           field_flags=fitz.PDF_FIELD_IS_READ_ONLY)

    second.insert_text((_LEFT, 72), "Signed for the boat", fontsize=16)
    _field(second, 120, "Applicant", "applicant", "Eleanor Whitcombe", text)
    months = _field(second, 150, "Months the berth is needed", "months", "March", a_list, height=174,
                    choice_values=[(f"{n:02}", month) for n, month in enumerate(_MONTHS, 1)],
                    field_flags=fitz.PDF_CH_FIELD_IS_MULTI_SELECT)
    doc.xref_set_key(months, "V", "[(03)(04)(10)]")
    doc.xref_set_key(months, "I", "[2 3 9]")
    _draw_list(doc, months, _MONTHS, chosen=[2, 3, 9], height=174)
    flag = _field(second, 340, "Flag of the boat", "flag", "Norway", a_list, height=62, choice_values=_FLAGS)
    for key, what in (("V", "(NO)"), ("I", "[10]"), ("TI", "8")):  # /TI is the first row the box shows
        doc.xref_set_key(flag, key, what)
    _draw_list(doc, flag, [words for _, words in _FLAGS[8:12]], chosen=[2], height=62)
    _buttons(second, 430, "How to pay", "payment", ["Cash", "Card", "Cheque"], picked="Cash", is_radio=True)
    _buttons(second, 460, "Been here before", "before", ["Yes", "No"], picked="Off", is_radio=False)
    return doc


def _field(page: fitz.Page, y: float, label: str, name: str, value: Any, kind: int, *, wide: float = _WIDE,
           height: float = 20.0, **how: Any) -> int:
    """Write the label of a field, and put the field beside it."""
    page.insert_text((_LEFT, y + 14), label, fontsize=11)
    widget = fitz.Widget()
    widget.field_name, widget.field_type, widget.field_value = name, kind, value
    widget.rect = fitz.Rect(_FIELDS, y, _FIELDS + wide, y + height)
    widget.text_fontsize, widget.border_width, widget.border_color = 11, 1, _GREY
    for key, what in how.items():
        setattr(widget, key, what)
    page.add_widget(widget)
    return next(int(w.xref) for w in page.widgets() if w.field_name == name)


def _buttons(page: fitz.Page, y: float, label: str, name: str, answers: list[str], *, picked: str,
             is_radio: bool) -> None:
    """Round buttons, or tick boxes, that are one field together. Each has its answer beside it. PyMuPDF makes none."""
    doc = page.parent
    page.insert_text((_LEFT, y + 14), label, fontsize=11)
    if is_radio:
        ring = "17 9 m 17 13.4 13.4 17 9 17 c 4.6 17 1 13.4 1 9 c 1 4.6 4.6 1 9 1 c 13.4 1 17 4.6 17 9 c S"
        mark = "13 9 m 13 11.2 11.2 13 9 13 c 6.8 13 5 11.2 5 9 c 5 6.8 6.8 5 9 5 c 11.2 5 13 6.8 13 9 c f"
    else:
        ring, mark = "1 1 16 16 re S", "4 4 m 14 14 l 4 14 m 14 4 l S"
    group, buttons = doc.get_new_xref(), []
    for n, answer in enumerate(answers):
        x = _FIELDS + 80 * n
        page.insert_text((x + 24, y + 14), answer, fontsize=11)
        looks = []
        for drawing in (f"0.35 G 1 w {ring} 0 G 0 g 1.5 w {mark}", f"0.35 G 1 w {ring}"):
            looks.append(doc.get_new_xref())
            doc.update_object(looks[-1], "<< /Type /XObject /Subtype /Form /BBox [0 0 18 18] >>")
            doc.update_stream(looks[-1], drawing.encode())
        buttons.append(doc.get_new_xref())
        doc.update_object(buttons[-1], (
            f"<< /Type /Annot /Subtype /Widget /Parent {group} 0 R /P {page.xref} 0 R /F 4 "
            f"/Rect [{x} {HEIGHT - y - 19} {x + 18} {HEIGHT - y - 1}] "
            f"/MK << /BC [0.35] /CA ({'l' if is_radio else '8'}) >> "
            f"/AS /{answer if answer == picked else 'Off'} "
            f"/AP << /N << /{answer} {looks[0]} 0 R /Off {looks[1]} 0 R >> >> >>"))
    flags = fitz.PDF_BTN_FIELD_IS_RADIO | fitz.PDF_BTN_FIELD_IS_NO_TOGGLE_TO_OFF if is_radio else 0
    kids = " ".join(f"{button} 0 R" for button in buttons)
    doc.update_object(group, f"<< /FT /Btn /T ({name}) /Ff {flags} /V /{picked} /Kids [{kids}] >>")
    for owner, key, new in ((page.xref, "Annots", kids), (doc.pdf_catalog(), "AcroForm/Fields", f"{group} 0 R")):
        doc.xref_set_key(owner, key, doc.xref_get_key(owner, key)[1].rstrip("]") + f" {new}]")


def _draw_list(doc: fitz.Document, xref: int, rows: list[str], chosen: list[int], height: int) -> None:
    """Draw a list as Chrome does, with the chosen rows in white on blue. PyMuPDF does not mark them."""
    lines = [f"0.35 G 1 w 0.5 0.5 239 {height - 1} re S"]
    for n, words in enumerate(rows):
        base = height - 13 - n * 14
        if n in chosen:
            lines.append(f"0 0.2 0.44 rg 1 {base - 4} 238 14 re f")
        lines.append(f"{'1' if n in chosen else '0'} g BT /F1 11 Tf 2 {base} Td ({words}) Tj ET")
    font, look = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    doc.update_object(look, f"<< /Type /XObject /Subtype /Form /BBox [0 0 {_WIDE} {height}] "
                            f"/Resources << /Font << /F1 {font} 0 R >> >> >>")
    doc.update_stream(look, "\n".join(lines).encode("latin-1"))
    doc.xref_set_key(xref, "AP", f"<< /N {look} 0 R >>")
