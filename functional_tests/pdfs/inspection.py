"""inspection.pdf: an inspection report on a crane, with what people add to a report before they send it on (M218).

It has form fields, comments, files attached to a page, and things in layers. Flatten has to turn each into a part of
its page, move it, leave it or remove it. ``make_pdfs.py`` makes the file, and ``README.md`` says what is where. Every
person, crane and number in it is made up.
"""

from __future__ import annotations

from typing import Any

import pymupdf as fitz
from documents import HEIGHT, WIDTH, add_content

_LEFT, _FIELDS = 72.0, 230.0
_SERIF, _BOLD, _SANS = "tiro", "tibo", "helv"
_GREY, _NAVY, _RED = (0.45, 0.45, 0.45), (0.09, 0.2, 0.36), (0.75, 0.1, 0.1)
_REPORT = (
    (112, "Nora Lindqvist inspected the crane on 9 June 2026, with the harbour master."),
    (134, "The hoist lifts its full load. The left brake is worn, and has to be replaced."),
    (156, "The load test of 2 June is attached here:"),
)
_PARTS = ((120, "Brake lining, left", "2", "380"), (144, "Hoist rope, 40 metres", "1", "1,150"),
          (168, "Lamp for the cab", "3", "45"))


def inspection() -> fitz.Document:
    """Three pages: the report with its form, a list of parts on a page stored sideways, and a plan with layers."""
    doc = fitz.open()
    _report(doc)
    _parts(doc)
    _plan(doc)
    doc.embfile_add("certificate.txt", b"Crane 2 may be used until June 2027.", filename="certificate.txt",
                    desc="The certificate")
    return doc


def _heading(page: fitz.Page, title: str, turn: int = 0) -> None:
    back = page.derotation_matrix
    page.insert_text(fitz.Point(_LEFT, 72) * back, title, fontname=_BOLD, fontsize=17, color=_NAVY, rotate=turn)
    page.insert_text(fitz.Point(_LEFT, 90) * back, "Meridian Harbour, crane 2", fontname=_SANS, fontsize=9,
                     color=_GREY, rotate=turn)


def _field(page: fitz.Page, box: fitz.Rect, name: str, value: Any, kind: int = fitz.PDF_WIDGET_TYPE_TEXT) -> int:
    """Put a field on ``page``, where the reader sees ``box``. Gives its number in the file."""
    widget = fitz.Widget()
    widget.field_name, widget.field_type, widget.field_value = name, kind, value
    widget.rect = box * page.derotation_matrix
    widget.text_fontsize, widget.border_width, widget.border_color = 11, 1, _GREY
    page.add_widget(widget)
    xref = next(int(one.xref) for one in page.widgets() if one.field_name == name)
    if page.rotation and kind == fitz.PDF_WIDGET_TYPE_TEXT:   # PyMuPDF draws it as if the page were not turned
        wide, high = box.width, box.height
        look = int(page.parent.xref_get_key(xref, "AP/N")[1].split()[0])
        page.parent.xref_set_key(look, "BBox", f"[0 0 {wide} {high}]")
        page.parent.xref_set_key(look, "Matrix", "[0 1 -1 0 0 0]")
        page.parent.update_stream(look, (f"0.45 G 1 w 0.5 0.5 {wide - 1} {high - 1} re S "
                                         f"/Tx BMC q BT /Helv 11 Tf 2 6 Td ({value}) Tj ET Q EMC").encode())
        page.parent.xref_set_key(xref, "MK/R", "90")
    return xref


def _report(doc: fitz.Document) -> None:
    """Page 1, with tags for screen readers. Two fields do not show: one has no size, and one is off the page."""
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    lines = []
    for y, words in _REPORT:
        lines.append(f"/P <</MCID {len(lines)}>> BDC BT /{_SERIF} 11 Tf {_LEFT} {HEIGHT - y} Td ({words}) Tj ET EMC")
    page.insert_font(fontname=_SERIF)
    add_content(page, " ".join(lines))
    _heading(page, "Inspection report")
    tick = fitz.PDF_WIDGET_TYPE_CHECKBOX
    fields = []
    for y, label, name, value, kind, wide in (
            (200, "Inspector", "inspector", "Nora Lindqvist", fitz.PDF_WIDGET_TYPE_TEXT, 220),
            (232, "Next inspection", "next", "", fitz.PDF_WIDGET_TYPE_TEXT, 220),
            (264, "The crane may be used", "usable", True, tick, 16),
            (296, "Harbour master, signature", "signature", "", fitz.PDF_WIDGET_TYPE_TEXT, 220)):
        page.insert_text((_LEFT, y + 14), label, fontname=_SANS, fontsize=10)
        fields.append(_field(page, fitz.Rect(_FIELDS, y, _FIELDS + wide, y + (16 if kind == tick else 22)), name, value,
                             kind))
    doc.xref_set_key(fields[3], "FT", "/Sig")   # nobody has signed yet
    doc.xref_set_key(fields[3], "V", "null")
    nothing = _field(page, fitz.Rect(300, 400, 380, 420), "case_id", "CASE-0609-B")
    doc.xref_set_key(nothing, "Rect", "[0 0 0 0]")
    doc.xref_set_key(nothing, "AP", "null")
    beside = _field(page, fitz.Rect(300, 430, 380, 450), "discount", "Ask for ten percent off")
    doc.xref_set_key(beside, "Rect", "[700 300 820 320]")

    clip = _attach(page, fitz.Point(262, 142), "load-test.csv", b"load,result\n5 t,held\n", "The load test of 2 June")
    marked = page.add_highlight_annot(page.search_for("The left brake is worn"))
    marked.set_info(title="N. Lindqvist", content="Worse than last year.")
    note = page.add_text_annot((_LEFT - 30, 120), "Does the insurer need a copy?")
    note.set_info(title="Harbour master")
    reply = page.add_text_annot((_LEFT - 30, 120), "Yes, by Friday.")
    reply.set_info(title="N. Lindqvist")
    reply.set_irt_xref(note.xref)
    ring = page.add_ink_annot([[(68, 270), (76, 262), (180, 260), (188, 272), (180, 284), (76, 284), (68, 270)]])
    ring.set_colors(stroke=_RED)
    ring.set_border(width=1.5)
    ring.update()
    ring.set_info(content="Only with half the load.")
    box = page.add_freetext_annot(fitz.Rect(330, 330, 520, 350), "Seen by the insurer, 12 June", fontsize=11,
                                  text_color=_RED)
    _tag(page, len(lines), [("Form", fields[0], "Inspector"), ("Form", fields[2], "The crane may be used"),
                            ("Annot", note.xref, ""), ("Annot", clip, ""), ("Annot", box.xref, "")])


def _attach(page: fitz.Page, at: fitz.Point, name: str, held: bytes, what: str) -> int:
    clip = page.add_file_annot(at, held, name, desc=what, icon="Paperclip")
    clip.set_info(title="N. Lindqvist")
    return int(clip.xref)


def _tag(page: fitz.Page, lines: int, items: list[tuple[str, int, str]]) -> None:
    """The tree of tags for ``page``: a paragraph for each of its ``lines``, and one tag for each item: its kind, its
    number, and what it says to a screen reader."""
    doc = page.parent
    root, whole, tree = (doc.get_new_xref() for _ in range(3))
    paragraphs, others, numbers = [], [], []
    for piece in range(lines):
        paragraphs.append(doc.get_new_xref())
        doc.update_object(paragraphs[-1], f"<< /Type /StructElem /S /P /P {whole} 0 R /Pg {page.xref} 0 R "
                                          f"/K {piece} >>")
    for key, (kind, item, says) in enumerate(items, start=1):
        others.append(doc.get_new_xref())
        alt = f"/Alt {fitz.get_pdf_str(says)}" if says else ""
        doc.update_object(others[-1], f"<< /Type /StructElem /S /{kind} /P {whole} 0 R /Pg {page.xref} 0 R {alt} "
                                      f"/K << /Type /OBJR /Obj {item} 0 R /Pg {page.xref} 0 R >> >>")
        doc.xref_set_key(item, "StructParent", str(key))
        numbers.append(f"{key} {others[-1]} 0 R")
    kids = " ".join(f"{one} 0 R" for one in [*paragraphs, *others])
    doc.update_object(whole, f"<< /Type /StructElem /S /Document /P {root} 0 R /K [{kids}] >>")
    doc.update_object(tree, f"<< /Nums [0 [{' '.join(f'{one} 0 R' for one in paragraphs)}] {' '.join(numbers)}] >>")
    doc.update_object(root, f"<< /Type /StructTreeRoot /K {whole} 0 R /ParentTree {tree} 0 R "
                            f"/ParentTreeNextKey {len(items) + 1} >>")
    doc.xref_set_key(page.xref, "StructParents", "0")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    doc.xref_set_key(doc.pdf_catalog(), "MarkInfo", "<< /Marked true >>")


def _parts(doc: fitz.Document) -> None:
    """Page 2. The file stores it turned a quarter turn, as a scanner often does, and it looks upright."""
    page = doc.new_page(width=HEIGHT, height=WIDTH)
    page.set_rotation(90)
    back = page.derotation_matrix
    _heading(page, "Parts to order", turn=90)
    for y, *cells in _PARTS:
        for x, words in zip((_LEFT, 300, 400), cells, strict=True):
            page.insert_text(fitz.Point(x, y) * back, words, fontname=_SERIF, fontsize=11, rotate=90)
    page.insert_text(fitz.Point(_LEFT, 214) * back, "Ordered from", fontname=_SANS, fontsize=10, rotate=90)
    _field(page, fitz.Rect(_FIELDS, 200, _FIELDS + 220, 222), "supplier", "Ashdown Marine")
    button = _field(page, fitz.Rect(_FIELDS, 300, _FIELDS + 100, 322), "clear", "Clear the form")
    doc.xref_set_key(button, "FT", "/Btn")
    doc.xref_set_key(button, "Ff", str(1 << 16))   # a button to press
    doc.xref_set_key(button, "V", "null")
    doc.xref_set_key(button, "MK/CA", "(Clear the form)")
    doc.xref_set_key(button, "F", "0")   # it shows on the screen, and is not printed
    doc.xref_set_key(button, "A", "<< /S /JavaScript /JS (this.resetForm\\(\\);) >>")
    page.add_freetext_annot(fitz.Rect(330, 240, 520, 260) * back, "Delivery in week 27", fontsize=11, text_color=_RED,
                            rotate=90)
    page.add_highlight_annot(page.search_for("Hoist rope, 40 metres", quads=True))
    page.add_line_annot(fitz.Point(380, 240) * back, fitz.Point(415, 150) * back)
    page.insert_text(fitz.Point(_LEFT, 280) * back, "The load test of 2024, to compare:", fontname=_SERIF, fontsize=11,
                     rotate=90)
    _attach(page, fitz.Point(240, 266) * back, "load-test.csv", b"load,result\n5 t,held\n6 t,slipped\n",
            "The load test of 2024")


def _plan(doc: fitz.Document) -> None:
    """Page 3. The paper is larger than the page. One layer is on, and one is off."""
    page = doc.new_page(width=WIDTH + 60, height=HEIGHT)
    _heading(page, "Where the crane stands")
    page.draw_rect(fitz.Rect(_LEFT, 130, 500, 300), color=_NAVY, width=1.5)
    page.draw_line((_LEFT, 250), (500, 250), color=_GREY, width=3)
    page.insert_text((_LEFT + 8, 266), "Rail", fontname=_SANS, fontsize=10)
    page.insert_text((_LEFT + 8, 148), "Fish quay", fontname=_SANS, fontsize=10)
    engineer, office = doc.add_ocg("Remarks of the engineer", on=True), doc.add_ocg("For the office only", on=False)
    for box, words, layer in (
            (fitz.Rect(200, 170, 400, 190), "Keep ten metres clear here", engineer),
            (fitz.Rect(200, 200, 400, 220), "The insurer has not been told", office),
            (fitz.Rect(500, 320, 690, 340), "Turning circle, 14 metres", 0),
            (fitz.Rect(616, 360, 670, 380), "Old plan", 0)):
        placed = page.add_freetext_annot(box, words, fontsize=11, text_color=_RED)
        if layer:
            placed.set_oc(layer)
    note = page.add_text_annot((410, 200), "Tell them after the repair.")
    note.set_info(title="Harbour master")
    note.set_oc(office)
    price = _field(page, fitz.Rect(200, 225, 400, 245), "price", "Repair: 9,400")
    doc.xref_set_key(price, "OC", f"{office} 0 R")
    page.set_cropbox(fitz.Rect(0, 0, WIDTH, HEIGHT))
