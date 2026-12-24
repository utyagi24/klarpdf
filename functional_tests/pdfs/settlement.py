"""settlement.pdf: a settlement agreement whose claimant is named on the page, and in every place a page does not show
(M214).

A search for the name shows what Find and Redact marks, and what it can only report. The other PDFs for the scope
table hold one kind of place to a line, each with a word of its own. This one looks like a file somebody has to
redact. ``make_pdfs.py`` makes it, and `README.md` says where each name is. Every person in it is made up.
"""

from __future__ import annotations

import struct
from typing import Any

import pymupdf as fitz
from documents import HEIGHT, WIDTH, add_content, add_tags, photograph, wrap

Color = tuple[float, float, float]
_BLACK: Color = (0.0, 0.0, 0.0)
_GREY: Color = (0.55, 0.55, 0.55)
_NAVY: Color = (0.09, 0.2, 0.36)
_RED: Color = (0.75, 0.1, 0.1)
_SERIF, _BOLD, _SANS, _SANS_BOLD = "tiro", "tibo", "helv", "hebo"
_LEFT, _RIGHT = 72.0, 540.0

_PARTIES = (
    "This agreement is made on 14 March 2026 between Meridian Harbour Trust and Imogen Harkness, of 14 Quay Street, "
    "Lower Meridian. It settles every claim that Ms Harkness has made against the Trust about the accident on the fish "
    "quay on 2 May 2025.")
_CLAUSES = (
    "The Trust will pay Ms Harkness the sums in the schedule on page 2, on the dates given there.",
    "Neither the Trust nor the Harknesses will speak to a newspaper about the accident.",
    "The Trust admits no fault. It will mend the rail on the fish quay before the summer.",
    "If a payment is late by more than ten days, the whole sum is due at once.")
_PAYMENTS = (
    ("1 April 2026", "Imogen Harkness", "First payment", "6,000"),
    ("1 July 2026", "Imogen Harkness", "Second payment", "6,000"),
    ("1 July 2026", "Abara & Finch Solicitors, for Imogen Harkness", "Legal costs", "2,450"),
    ("1 October 2026", "Quay Street Clinic", "Treatment", "880"))
_STATEMENT = (
    "arkness was carrying a crate along the fish quay when the rail gave way. She fell about two metres onto the "
    "steps, and broke her wrist. A member of the harbour staff saw the fall and called for help. The rail had been "
    "reported as loose in March, and again in April.")


def settlement() -> fitz.Document:
    """Four pages: the agreement, its schedule of payments, a claim form, and an exhibit with a photograph."""
    doc = fitz.open()
    _agreement(doc)
    _schedule(doc)
    _claim_form(doc)
    _exhibit(doc)
    _comments(doc[0])
    _file(doc)
    return doc


def _page(doc: fitz.Document, *, paper: tuple[float, float] = (WIDTH, HEIGHT)) -> fitz.Page:
    page = doc.new_page(width=paper[0], height=paper[1])
    page.insert_text((_LEFT, 40), "Meridian Harbour Trust  |  In confidence", fontname=_SANS, fontsize=8, color=_GREY)
    page.insert_text((_RIGHT - 30, 765), f"{page.number + 1} of 4", fontname=_SANS, fontsize=8, color=_GREY)
    return page


def _write(page: fitz.Page, y: float, text: str, *, x: float = _LEFT, font: str = _SERIF, size: float = 11,
           pitch: float = 15, width: float = _RIGHT - _LEFT) -> float:
    """Write ``text`` as a paragraph. Gives where the next one goes."""
    for line in wrap(text, width, font, size):
        page.insert_text((x, y), line, fontname=font, fontsize=size)
        y += pitch
    return y + 7


def _long(text: str, font: str, size: float) -> float:
    return float(fitz.get_text_length(text, fontname=font, fontsize=size))


def _agreement(doc: fitz.Document) -> None:
    """Page 1. The paper is larger than the page. Below the page, where a printer cuts it off, the page-layout program
    left the name of its file. A layer that is off holds the lawyer's remarks."""
    page = _page(doc, paper=(WIDTH + 40, HEIGHT + 48))
    page.insert_text((_LEFT, 90), "Settlement agreement", fontname=_BOLD, fontsize=24, color=_NAVY)
    page.insert_text((_LEFT, 116), "HARKNESS v MERIDIAN HARBOUR TRUST", fontname=_SANS_BOLD, fontsize=11)
    y = _write(page, 146, _PARTIES)
    for number, clause in enumerate(_CLAUSES, 1):
        page.insert_text((_LEFT, y), f"{number}.", fontname=_SERIF, fontsize=11)
        y = _write(page, y, clause, x=_LEFT + 20, width=_RIGHT - _LEFT - 20)

    review = doc.add_ocg("Legal review", on=False)
    for line in ("Harkness will take 18,000 if we", "offer it in writing. Try that first."):
        page.insert_text((_LEFT + 220, y + 20), line, fontname=_SANS, fontsize=9, color=_RED, oc=review)
        y += 12

    page.insert_text((_LEFT, HEIGHT + 26), "harkness-settlement-v3.indd   1", fontname=_SANS, fontsize=7)
    page.insert_text((_RIGHT - 60, HEIGHT + 26), "14/03/2026   09:12", fontname=_SANS, fontsize=7)
    for x in (18.0, WIDTH - 18):  # the marks that show where to cut
        page.draw_line((x, HEIGHT + 14), (x, HEIGHT + 40), width=0.4)
    page.set_cropbox(fitz.Rect(0, 0, WIDTH, HEIGHT))


def _schedule(doc: fitz.Document) -> None:
    """Page 2. The letters of its heading are spaced out. One entry is too long for its cell, so its end is cut off. A
    black box covers the bank details."""
    page = _page(doc)
    page.insert_font(fontname=_SANS_BOLD)
    # A page-layout program spaces out all the letters, and still draws "P" and "A", and "A" and "Y", closer together.
    add_content(page, f"q BT 0.09 0.2 0.36 rg /{_SANS_BOLD} 14 Tf 3 Tc {_LEFT} {HEIGHT - 90} Td "
                      "[(SCHEDULE OF P) 60 (A) 130 (YMENTS)] TJ ET Q")
    columns, y, tall = (_LEFT, 172.0, 330.0, 440.0, _RIGHT), 112.0, 24.0
    pieces = []
    for number, row in enumerate((("Date", "Paid to", "For", "Amount in pounds"), *_PAYMENTS)):
        for text, x0, x1 in zip(row, columns, columns[1:], strict=False):
            page.draw_rect(fitz.Rect(x0, y, x1, y + tall), color=_GREY, width=0.5)
            words = text.replace("(", r"\(").replace(")", r"\)")
            font = _SANS_BOLD if not number else _SANS
            page.insert_font(fontname=font)
            pieces.append(f"q {x0} {HEIGHT - y - tall} {x1 - x0 - 2} {tall} re W n "
                          f"BT /{font} 10 Tf {x0 + 5} {HEIGHT - y - 16} Td ({words}) Tj ET Q")
        y += tall
    add_content(page, "\n".join(pieces))

    y = _write(page, y + 34, "Payments to Ms Harkness are made by bank transfer, and those to the clinic by cheque.")
    before = "Bank details of the claimant: "
    page.insert_text((_LEFT, y + 6), before + "I. Harkness, 5520-1187-0346", fontname=_SERIF, fontsize=11)
    x = _LEFT + _long(before, _SERIF, 11)
    page.draw_rect(fitz.Rect(x - 1, y - 6, x + 150, y + 11), color=_BLACK, fill=_BLACK)


def _claim_form(doc: fitz.Document) -> None:
    """Page 3: a form. Only the field "Full name" shows the claimant's name. The others hold it and do not show it."""
    page = _page(doc)
    page.insert_text((_LEFT, 90), "Claim form", fontname=_BOLD, fontsize=18, color=_NAVY)
    page.insert_text((_LEFT, 110), "To be filled in by the claimant, or by somebody who helps the claimant.",
                     fontname=_SERIF, fontsize=11)
    # The digits stand apart, as on a printed form. The search never joins digits, and other PDF programs do.
    page.insert_text((_RIGHT - 150, 90), "Claim number", fontname=_SANS, fontsize=8)
    add_content(page, f"q BT /{_SANS} 11 Tf 3 Tc {_RIGHT - 92} {HEIGHT - 90} Td (44179902) Tj ET Q")
    at = {"y": 140.0}

    def field(label: str, name: str, value: str, *, kind: int = fitz.PDF_WIDGET_TYPE_TEXT, wide: float = 220,
              **how: Any) -> int:
        y = at["y"]
        if label:
            page.insert_text((_LEFT, y + 14), label, fontname=_SANS, fontsize=10)
        widget = fitz.Widget()
        widget.field_name, widget.field_type, widget.field_value = name, kind, value
        widget.rect = fitz.Rect(230, y, 230 + wide, y + 20)
        widget.text_fontsize, widget.border_width, widget.border_color = 11, 1, _GREY
        for key, what in how.items():
            setattr(widget, key, what)
        page.add_widget(widget)
        at["y"] = y + 36
        return next(int(w.xref) for w in page.widgets() if w.field_name == name)

    field("Full name", "claimant", "Imogen Harkness")
    field("Address", "address", "14 Quay Street, Lower Meridian, care of Tobias Harkness", wide=170)
    field("Witness", "witness", "", kind=fitz.PDF_WIDGET_TYPE_COMBOBOX,
          choice_values=["Priya Nair", "Tobias Harkness", "Samuel Finch"])
    field("Pay the money to", "payee", "The claimant", kind=fitz.PDF_WIDGET_TYPE_COMBOBOX,
          choice_values=[("harkness-i", "The claimant"), ("finch-s", "The solicitor")])
    reference = field("Reference", "reference", "MHT-2026-014")
    doc.xref_set_key(reference, "DV", "(HARKNESS-014)")
    received = field("Received by", "received", "Nobody yet")
    doc.xref_set_key(received, "V", "(T. Harkness, on 16 March)")  # the picture of the old answer stays
    field("Signature", "harkness_signature", "", field_label="Signature of Imogen Harkness")
    hidden = field("", "file_note", "Harkness file: hold until paid")
    doc.xref_set_key(hidden, "F", "2")

    answers = doc.get_new_xref()
    doc.update_object(answers, "<<>>")
    doc.update_stream(answers, (
        b'<xfa:datasets xmlns:xfa="http://www.xfa.org/schema/xfa-data/1.0/"><xfa:data><ClaimForm>'
        b"<FullName>Imogen Harkness</FullName>"
        b"<Address>14 Quay Street, Lower Meridian, care of Tobias Harkness</Address>"
        b"<Reference>MHT-2026-014</Reference></ClaimForm></xfa:data></xfa:datasets>"))
    kind, form = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    holder, key = (int(form.split()[0]), "XFA") if kind == "xref" else (doc.pdf_catalog(), "AcroForm/XFA")
    doc.xref_set_key(holder, key, f"[(datasets) {answers} 0 R]")


def _exhibit(doc: fitz.Document) -> None:
    """Page 4: a photograph, a statement that starts with a large letter, and two signatures, the first a scanned
    picture. Somebody deleted the second one, and its tag is still there."""
    page = _page(doc)
    page.insert_text((_LEFT, 90), "Exhibit A", fontname=_BOLD, fontsize=18, color=_NAVY)
    page.insert_image(fitz.Rect(_LEFT, 110, _LEFT + 260, 280), stream=_taken_by("Tobias Harkness", photograph(seed=7)))
    page.insert_text((_LEFT, 296), "The broken rail on the fish quay, 2 May 2025.", fontname=_SERIF, fontsize=10)
    page.insert_text((_LEFT, 340), "What happened", fontname=_BOLD, fontsize=14, color=_NAVY)
    page.insert_text((_LEFT, 385), "H", fontname=_BOLD, fontsize=42, color=_NAVY)
    beside = _LEFT + _long("H", _BOLD, 42)   # right beside it, as page-layout programs put it
    lines = wrap(_STATEMENT, _RIGHT - beside, _SERIF, 11)
    y = 357.0
    for line in lines[:2]:
        page.insert_text((beside, y), line, fontname=_SERIF, fontsize=11)
        y += 15
    y = _write(page, y, " ".join(lines[2:]), x=beside, width=_RIGHT - beside)

    y = max(y, 430) + 40
    page.insert_text((_LEFT, y), "Signed by the claimant:", fontname=_SERIF, fontsize=11)
    page.insert_text((_LEFT, y + 50), "In the presence of:", fontname=_SERIF, fontsize=11)
    page.insert_image(fitz.Rect(_LEFT + 125, y - 26, _LEFT + 270, y + 4), pixmap=_scanned_signature())
    for piece, (kind, image) in enumerate(zip(("Figure", "Span"), page.get_images(), strict=True)):
        _tag_the_picture(page, image[7], kind, piece)
    add_tags(page, ["/S /Figure /K 0 /Alt (Imogen Harkness on the fish quay, beside the broken rail)",
                    "/S /Span /K 1 /ActualText (Imogen Harkness)"],
             lost=f"/S /Span /Pg {page.xref} 0 R /K 2 /ActualText (Witness: Tobias Harkness)")   # piece 2 is gone


def _scanned_signature() -> fitz.Pixmap:
    """A signature on white paper, 145 by 30 points."""
    paper = fitz.open().new_page(width=145, height=30)
    add_content(paper, "q 1 0 0 1 5 2 cm 1.4 w 0 0 0.4 RG "
                       "0 0 m 8 26 14 26 12 2 c 18 16 24 18 28 2 c 32 14 38 14 42 2 c 60 20 90 18 132 7 c S Q")
    return paper.get_pixmap(dpi=200)


def _tag_the_picture(page: fitz.Page, image: str, kind: str, piece: int) -> None:
    """Put the drawing of ``image`` in a marked piece, for its tag to point at."""
    doc = page.parent
    for xref in page.get_contents():
        content = doc.xref_stream(xref)
        name = f"/{image} Do".encode()
        if name in content:
            marked = f"/{kind} << /MCID {piece} >> BDC ".encode() + name + b" EMC"
            doc.update_stream(xref, content.replace(name, marked))
            return
    raise AssertionError(f"no drawing of {image}")


def _taken_by(name: str, jpeg: bytes) -> bytes:
    """``jpeg`` with the name of its photographer in it, as a camera writes it (Exif, the field Artist)."""
    text = name.encode() + b"\0"
    entry = struct.pack("<HHII", 0x013B, 2, len(text), 26)
    exif = b"Exif\0\0" + b"II*\0" + struct.pack("<I", 8) + struct.pack("<H", 1) + entry + struct.pack("<I", 0) + text
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + jpeg[2:]


def _comments(page: fitz.Page) -> None:
    """The comments on page 1. One is hidden, and one names the claimant's brother only as its author."""
    note = page.add_text_annot((_RIGHT + 14, 110), "Ask Harkness to sign both copies.")
    note.set_info(title="J. Abara")
    reply = page.add_text_annot((_RIGHT + 14, 110), "Signed and returned on Monday.")
    reply.set_info(title="T. Harkness")
    reply.set_irt_xref(note.xref)
    mark = page.add_highlight_annot(page.search_for("the dates given there"))
    mark.set_info(title="J. Abara", content="Harkness has asked for earlier dates.")
    hidden = page.add_text_annot((_RIGHT + 14, 150), "Do not tell Harkness that the limit is 22,000.")
    hidden.set_info(title="J. Abara")
    hidden.set_flags(fitz.PDF_ANNOT_IS_HIDDEN)
    box = page.add_freetext_annot(fitz.Rect(400, 700, 540, 722), "Copy for the file", fontsize=11, text_color=_RED)
    page.parent.xref_set_key(box.xref, "Contents", "(Copy for Ms Harkness)")  # an older text, which does not show


def _file(doc: fitz.Document) -> None:
    """What belongs to the whole file: bookmarks, names of places and pages, and its details."""
    doc.set_toc([[1, "Settlement agreement", 1], [2, "Payments to Imogen Harkness", 2], [1, "Claim form", 3],
                 [1, "Exhibit A", 4]])
    catalog = doc.pdf_catalog()
    doc.xref_set_key(catalog, "Names/Dests", f"<< /Names [(harkness-photo) [{doc[3].xref} 0 R /Fit]] >>")
    doc.xref_set_key(catalog, "PageLabels", "<< /Nums [0 << /S /D >> 3 << /P (Harkness-) /S /A >>] >>")
    title = "Settlement agreement: Harkness"
    doc.set_metadata({"title": title, "author": "J. Abara", "keywords": "settlement, harkness, confidential",
                      "creator": "make_pdfs.py"})
    doc.set_xml_metadata(
        '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/">'
        f"<dc:title><rdf:Alt><rdf:li xml:lang=\"x-default\">{title}</rdf:li></rdf:Alt></dc:title>"
        "<photoshop:Instructions>Send to Harkness on Friday</photoshop:Instructions>"
        '</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>')
