"""mooring-permit.pdf: a form whose fields are in groups, one for each page (M239).

Many public offices send out forms like this. ``make_pdfs.py`` makes it, and `README.md` says what it holds.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH

_LEFT, _FIELDS, _WIDE = 72.0, 260.0, 240.0
_GREY = (0.35, 0.35, 0.35)
_TITLES = ("Mooring permit", "The boat", "For the office")
#: The field that each page has for itself: its label, its name and its answer.
_OWN = (("Name", "name", "Eleanor Whitcombe"), ("Boat", "boat", "Meridian Star"), ("Reason", "reason", "Unpaid fines"))


def mooring_permit() -> fitz.Document:
    """Three pages. "permit.number" is one field, with a box on each page."""
    doc = fitz.open()
    for title in _TITLES:
        page = doc.new_page(width=WIDTH, height=HEIGHT)
        page.insert_text((_LEFT, 72), title, fontsize=16)
    doc[2].insert_text((_LEFT, 250), "Refused. The office's file on this is named KESTREL.", fontsize=11)

    permit = doc.get_new_xref()
    doc.update_object(permit, "<<>>")
    numbers, groups = [], []
    for index, (label, name, answer) in enumerate(_OWN):
        page = doc[index]
        numbers.append(_box(page, 120, "Permit number", "number", "MP-1187"))
        own = _box(page, 150, label, name, answer)
        group = doc.get_new_xref()
        doc.update_object(group, f"<< /T (page{index + 1}) /Parent {permit} 0 R /Kids [{own} 0 R] >>")
        doc.xref_set_key(own, "Parent", f"{group} 0 R")
        groups.append(group)

    number = doc.get_new_xref()
    boxes = " ".join(f"{box} 0 R" for box in numbers)
    doc.update_object(number, f"<< /FT /Tx /T (number) /V (MP-1187) /Parent {permit} 0 R /Kids [{boxes}] >>")
    pdf = fitz.mupdf.pdf_document_from_fz_document(doc.this)
    for box in numbers:   # a box of a field has no name and no answer of its own
        for key in ("FT", "T", "V"):
            fitz.mupdf.pdf_dict_dels(fitz.mupdf.pdf_load_object(pdf, box), key)
        doc.xref_set_key(box, "Parent", f"{number} 0 R")

    jump = _button(doc[0], 210, "To the office's page", to=doc[2])
    kids = " ".join(f"{xref} 0 R" for xref in (number, *groups))
    doc.update_object(permit, f"<< /T (permit) /Kids [{kids}] >>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", f"[{permit} 0 R {jump} 0 R]")
    return doc


def _box(page: fitz.Page, y: float, label: str, name: str, answer: str) -> int:
    """Write the label of a field, and put the field beside it."""
    page.insert_text((_LEFT, y + 14), label, fontsize=11)
    widget = fitz.Widget()
    widget.field_name, widget.field_type, widget.field_value = name, fitz.PDF_WIDGET_TYPE_TEXT, answer
    widget.rect = fitz.Rect(_FIELDS, y, _FIELDS + _WIDE, y + 20)
    widget.text_fontsize, widget.border_width, widget.border_color = 11, 1, _GREY
    page.add_widget(widget)
    xref = next(int(w.xref) for w in page.widgets() if w.field_name == name)
    page.parent.xref_set_key(xref, "P", f"{page.xref} 0 R")
    return xref


def _button(page: fitz.Page, y: float, words: str, to: fitz.Page) -> int:
    """A grey button with ``words``, which jumps to the page ``to``."""
    doc = page.parent
    font, look, button = (doc.get_new_xref() for _ in range(3))
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    doc.update_object(look, f"<< /Type /XObject /Subtype /Form /BBox [0 0 {_WIDE} 24] "
                            f"/Resources << /Font << /F1 {font} 0 R >> >> >>")
    doc.update_stream(look, (f"0.85 g 0.35 G 1 w 0.5 0.5 {_WIDE - 1} 23 re B "
                             f"0 g BT /F1 11 Tf 60 8 Td ({words}) Tj ET").encode())
    doc.update_object(button, (
        f"<< /Type /Annot /Subtype /Widget /FT /Btn /Ff {fitz.PDF_BTN_FIELD_IS_PUSHBUTTON} /T (to-office) /F 4 "
        f"/P {page.xref} 0 R /Rect [{_FIELDS} {HEIGHT - y - 24} {_FIELDS + _WIDE} {HEIGHT - y}] "
        f"/MK << /CA ({words}) >> /A << /S /GoTo /D [{to.xref} 0 R /Fit] >> /AP << /N {look} 0 R >> >>"))
    listed = doc.xref_get_key(page.xref, "Annots")[1].rstrip("]")
    doc.xref_set_key(page.xref, "Annots", f"{listed} {button} 0 R]")
    return button
