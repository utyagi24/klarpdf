"""offer.pdf: a firm's offer to mend a quay, made from an older offer to somebody else (M219).

Parts of the older offer are still in the file, under or beside what the pages show. It has what the other PDFs do not:
pictures that show only in part, text and drawings under a newer picture, links of every kind, and a form whose fields
have scripts. ``make_pdfs.py`` makes it, and ``README.md`` says what is where. Every person and firm in it is made up.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH, add_content, photograph, wrap

_LEFT, _RIGHT, _FIELDS = 72.0, 540.0, 230.0
_SERIF, _BOLD, _SANS, _SANS_BOLD = "tiro", "tibo", "helv", "hebo"
_BLACK, _WHITE, _GREY = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), (0.45, 0.45, 0.45)
_NAVY, _BLUE = (0.09, 0.2, 0.36), (0.1, 0.3, 0.7)
_INTRO = (
    "Ashdown Marine offers to mend the wall of the fish quay, where a trawler struck it in April. The work takes "
    "twelve days. The quay stays open, but for the crane track.")
_WORK = (
    "The cracked stretch is nine metres long. We take out the loose stones, fill the wall behind them, and set new "
    "stones in front.")
#: The links on page 1: what the page shows, and where each goes.
_LINKS = (
    ("Our website", {"kind": fitz.LINK_URI, "uri": "https://ashdown.example/offers?customer=meridian&key=7f3a-9920"}),
    ("Write to us", {"kind": fitz.LINK_URI, "uri": "mailto:offers@ashdown.example"}),
    ("The price list", {"kind": fitz.LINK_GOTOR, "file": "C:/Users/nora.lindqvist/Offers/Price list 2026.pdf",
                        "page": 0, "to": fitz.Point(0, 0), "zoom": 0}),
    ("The drawings of the quay", {"kind": fitz.LINK_LAUNCH, "file": "C:/Users/nora.lindqvist/Drawings/quay wall.dwg"}),
    ("The report on the wall", {"kind": fitz.LINK_URI,
                                "uri": "file:///C:/Users/nora.lindqvist/Offers/Pelican/report.docx"}),
)
#: Where the picture of the yard lies, as if all of it showed, on pages 2 and 3. A frame shows a part of it.
_YARD = {1: (fitz.Rect(72, 330, 512, 480), fitz.Rect(72, 330, 292, 480)),
         2: (fitz.Rect(-38, 110, 402, 260), fitz.Rect(72, 110, 292, 260))}


def offer() -> fitz.Document:
    """Four pages: the offer, the work with its photographs, the papers behind it, and a form to order with."""
    doc, letterhead = fitz.open(), fitz.open()
    head = letterhead.new_page(width=WIDTH, height=30)
    head.insert_text((_LEFT, 20), "Ashdown Marine  |  Offer 26-118", fontname=_SANS, fontsize=8, color=_GREY)
    for _ in range(4):
        page = doc.new_page(width=WIDTH, height=HEIGHT)
        page.show_pdf_page(fitz.Rect(0, 22, WIDTH, 52), letterhead, 0)   # the file keeps it once
    _first(doc[0])
    yard = _work(doc[1])
    _papers(doc[2], yard)
    _order(doc[3])
    _file(doc)
    return doc


def _write(page: fitz.Page, y: float, text: str, width: float = _RIGHT - _LEFT) -> float:
    for line in wrap(text, width, _SERIF, 11):
        page.insert_text((_LEFT, y), line, fontname=_SERIF, fontsize=11)
        y += 15
    return y


def _heading(page: fitz.Page, y: float, title: str, size: float = 14) -> None:
    page.insert_text((_LEFT, y), title, fontname=_BOLD, fontsize=size, color=_NAVY)


def _first(page: fitz.Page) -> None:
    """Page 1. A white box lies over the price of the older offer, with the new price on it. The icon of a sticky note
    lies over a word."""
    _heading(page, 90, "Repair of the fish quay", 24)
    page.insert_text((_LEFT, 112), "To Meridian Harbour Trust, 3 September 2026", fontname=_SANS, fontsize=10)
    _write(page, 146, _INTRO)
    page.insert_text((_LEFT, 214), "Price for all the work:", fontname=_SERIF, fontsize=11)
    page.insert_text((_FIELDS, 214), "39,500 crowns, as for Pelican Dredging", fontname=_SERIF, fontsize=11)
    page.draw_rect(fitz.Rect(_FIELDS - 4, 200, _RIGHT, 220), color=None, fill=_WHITE)
    page.insert_text((_FIELDS, 214), "48,200 crowns", fontname=_SERIF, fontsize=11)

    _heading(page, 256, "Contents")
    for y, (title, number) in zip((278, 298, 318), (("The work", 2), ("The papers", 3), ("How to order", 4)),
                                  strict=True):
        page.insert_text((_LEFT, y), title, fontname=_SERIF, fontsize=11)
        page.insert_text((_LEFT + 200, y), str(number), fontname=_SERIF, fontsize=11)
    _heading(page, 360, "More")
    for number, (words, goes_to) in enumerate(_LINKS):
        y = 382 + 20 * number
        page.insert_text((_LEFT, y), words, fontname=_SERIF, fontsize=11, color=_BLUE)
        page.insert_link({"from": fitz.Rect(_LEFT, y - 11, _LEFT + 150, y + 4), **goes_to})

    word = page.search_for("twelve")[0]
    note = page.add_text_annot(word.tl, "Eleven, if the weather holds.")   # its icon lies over the word
    note.set_info(title="N. Lindqvist")
    stamp = page.add_stamp_annot(fitz.Rect(400, 660, 540, 710), stamp=0)
    stamp.set_info(title="N. Lindqvist", creationDate="D:20260903101500+02'00'", modDate="D:20260903101500+02'00'")
    page.parent.xref_set_key(stamp.xref, "Contents", "null")   # it has an author and dates, and no note


def _clipped(page: fitz.Page, box: fitz.Rect, frame: fitz.Rect, **picture: object) -> int:
    """Put a picture on ``page`` that fills ``box``, and show only what is inside ``frame``. Gives its number."""
    before = set(page.get_contents())
    xref = int(page.insert_image(box, keep_proportion=False, **picture))
    doc = page.parent
    drawn = next(one for one in page.get_contents() if one not in before)
    cut = f"{frame.x0} {HEIGHT - frame.y1} {frame.width} {frame.height} re W n"
    doc.update_stream(drawn, f"q {cut}\n".encode() + doc.xref_stream(drawn) + b"\nQ")
    return xref


def _work(page: fitz.Page) -> int:
    """Page 2. The first photograph lies over the letterhead. Two others show in part. Gives the yard's number."""
    page.insert_image(fitz.Rect(0, 0, WIDTH, 190), stream=photograph(612, 190, seed=3), keep_proportion=False)
    _heading(page, 226, "The work", 18)
    _write(page, 250, _WORK)
    yard = _clipped(page, *_YARD[1], stream=_yard())
    page.insert_text((_LEFT, 496), "Our yard at Lower Meridian.", fontname=_SERIF, fontsize=10)
    for y, line in zip((400, 415), ("The stones are cut here,", "and come to the quay by boat."), strict=True):
        page.insert_text((310, y), line, fontname=_SERIF, fontsize=11)   # where the rest of the picture would be
    page.insert_image(fitz.Rect(452, 540, 772, 700), stream=photograph(640, 320, seed=5), keep_proportion=False)
    page.insert_text((_LEFT, 560), "The north side of the quay, seen from the water:", fontname=_SERIF, fontsize=11)
    return yard


def _yard() -> bytes:
    """A photograph of a yard, with a board on the right that nobody outside the firm should read."""
    paper = fitz.open().new_page(width=440, height=150)
    paper.insert_image(paper.rect, stream=photograph(440, 150, seed=9), keep_proportion=False)
    paper.draw_rect(fitz.Rect(60, 70, 150, 130), color=None, fill=(0.6, 0.58, 0.52))
    paper.draw_rect(fitz.Rect(175, 85, 265, 130), color=None, fill=(0.35, 0.2, 0.15))
    paper.draw_rect(fitz.Rect(340, 40, 436, 100), color=None, fill=_WHITE)
    for y, words in ((66, "GATE CODE"), (88, "4417")):
        paper.insert_text((348, y), words, fontname=_SANS_BOLD, fontsize=14, color=_BLACK)
    return bytes(paper.get_pixmap(dpi=144).tobytes("jpeg", jpg_quality=75))


def _papers(page: fitz.Page, yard: int) -> None:
    """Page 3. A chart under a newer picture, a scan with a black box on it, and a signature under a white box."""
    _heading(page, 90, "The papers", 18)
    _clipped(page, *_YARD[2], xref=yard)
    page.insert_text((_LEFT, 276), "The yard again, with the shed for the stones.", fontname=_SERIF, fontsize=10)

    for number, tall in enumerate((40, 65, 90, 120)):
        x = 330 + 48 * number
        page.draw_rect(fitz.Rect(x, 250 - tall, x + 30, 250), color=None, fill=_BLUE)
    page.insert_text((334, 128), "Profit: 31 percent", fontname=_SANS_BOLD, fontsize=11)
    page.insert_image(fitz.Rect(320, 110, 540, 260), stream=photograph(440, 300, seed=6), keep_proportion=False)
    page.insert_text((320, 276), "The quay on the day of our visit.", fontname=_SERIF, fontsize=10)

    page.insert_text((_LEFT, 316), "The note for the first load of stones:", fontname=_SERIF, fontsize=11)
    page.insert_image(fitz.Rect(_LEFT, 330, 372, 450), pixmap=_delivery_note(), keep_proportion=False)
    page.draw_rect(fitz.Rect(_LEFT + 81, 408, _LEFT + 190, 428), color=None, fill=_BLACK)

    page.insert_text((_LEFT, 520), "For Ashdown Marine:", fontname=_SERIF, fontsize=11)
    page.insert_image(fitz.Rect(200, 495, 345, 525), pixmap=_signature("8 26 14 26 12 2 c 60 20 90 18 132 7 c"))
    page.draw_rect(fitz.Rect(196, 490, 350, 530), color=None, fill=_WHITE)
    add_content(page, "q 1 0 0 1 205 270 cm 1.4 w 0 0 0.4 RG 0 0 m 20 30 30 4 44 12 c 58 22 80 2 120 10 c S Q")


def _delivery_note() -> fitz.Pixmap:
    """A scanned note of 300 by 120 points, with a name on it."""
    paper = fitz.open().new_page(width=300, height=120)
    paper.draw_rect(paper.rect, color=_GREY, fill=(0.97, 0.96, 0.92))
    for y, words in ((30, "Meridian Quarry, 14 May 2026"), (58, "Forty dressed stones, grey"),
                     (92, "Received by Rosalind Penn")):
        paper.insert_text((20, y), words, fontname=_SANS, fontsize=11)
    return paper.get_pixmap(dpi=150)


def _signature(curves: str) -> fitz.Pixmap:
    paper = fitz.open().new_page(width=145, height=30)
    add_content(paper, f"q 1 0 0 1 5 2 cm 1.4 w 0 0 0.4 RG 0 0 m {curves} S Q")
    return paper.get_pixmap(dpi=200)


def _order(page: fitz.Page) -> None:
    """Page 4: a form. Other PDF programs, such as Acrobat, add up its total and check its date. The answer of its last
    field is in white letters."""
    _heading(page, 90, "How to order", 18)
    _write(page, 114, "Fill in the days and the start, and press the button.")
    doc = page.parent
    numbers = {}
    for y, label, name, value in (
            (150, "Days of work", "days", "12"), (186, "Price of a day, in crowns", "price", "4000"),
            (222, "Total, in crowns", "total", "48000"), (258, "Start", "start", "05/10/2026")):
        page.insert_text((_LEFT, y + 14), label, fontname=_SANS, fontsize=10)
        numbers[name] = _field(page, fitz.Rect(_FIELDS, y, _FIELDS + 160, y + 20), name, value)
    for x, words, does in (
            (_FIELDS, "Send the order", "/S /SubmitForm /F << /FS /URL /F (https://ashdown.example/orders) >>"),
            (_FIELDS + 130, "Print", r"/S /JavaScript /JS (this.print\(true\);)")):
        button = _field(page, fitz.Rect(x, 300, x + 110, 322), words.lower(), words)
        for key, held in (("FT", "/Btn"), ("Ff", str(1 << 16)), ("V", "null"), ("MK/CA", f"({words})"),
                          ("A", f"<< {does} >>")):
            doc.xref_set_key(button, key, held)
    page.insert_text((_LEFT, 354), "Remarks", fontname=_SANS, fontsize=10)
    _field(page, fitz.Rect(_FIELDS, 340, _FIELDS + 250, 360), "remarks", "We can go down to 44,000 crowns.", _WHITE)

    def script(code: str) -> str:
        return f"<< /S /JavaScript /JS {fitz.get_pdf_str(code)} >>"

    total = 'event.value = orderTotal(this.getField("days").value, this.getField("price").value);'
    doc.xref_set_key(numbers["total"], "AA", f"<< /C {script(total)} >>")
    typed, shown = script('AFDate_KeystrokeEx("dd/mm/yyyy");'), script('AFDate_FormatEx("dd/mm/yyyy");')
    doc.xref_set_key(numbers["start"], "AA", f"<< /K {typed} /F {shown} >>")
    kind, form = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    holder, key = (int(form.split()[0]), "CO") if kind == "xref" else (doc.pdf_catalog(), "AcroForm/CO")
    doc.xref_set_key(holder, key, f"[{numbers['total']} 0 R]")   # what to add up, and in which order


def _field(page: fitz.Page, box: fitz.Rect, name: str, value: str, color: tuple[float, ...] = _BLACK) -> int:
    widget = fitz.Widget()
    widget.text_color = color
    widget.field_name, widget.field_type, widget.field_value = name, fitz.PDF_WIDGET_TYPE_TEXT, value
    widget.rect, widget.text_fontsize, widget.border_width, widget.border_color = box, 11, 1, _GREY
    page.add_widget(widget)
    return next(int(one.xref) for one in page.widgets() if one.field_name == name)


def _file(doc: fitz.Document) -> None:
    """Links to pages, a bookmark each, the name of a place, scripts for the whole file, and its details."""
    doc.set_toc([[1, "The work", 2], [1, "The papers", 3], [1, "How to order", 4]])
    page = doc[0]
    places = ("(work-for-pelican)", f"[{doc[2].xref} 0 R /Fit]", f"[{doc[3].xref} 0 R /Fit]")
    for y, place in zip((278, 298, 318), places, strict=True):
        link = doc.get_new_xref()
        doc.update_object(link, f"<< /Type /Annot /Subtype /Link /Border [0 0 0] /Dest {place} "
                                f"/Rect [{_LEFT} {HEIGHT - y - 4} {_LEFT + 220} {HEIGHT - y + 11}] >>")
        held = doc.xref_get_key(page.xref, "Annots")[1].strip("[]")
        doc.xref_set_key(page.xref, "Annots", f"[{held} {link} 0 R]")
    scripts = []
    for name, code in (("sums", "function orderTotal(days, price) { return days * price; }"),
                       ("welcome", 'app.alert("For Pelican Dredging only.");')):
        scripts.append(doc.get_new_xref())
        doc.update_object(scripts[-1], f"<< /S /JavaScript /JS {fitz.get_pdf_str(code)} >>")
        scripts[-1] = f"({name}) {scripts[-1]} 0 R"
    catalog = doc.pdf_catalog()
    doc.xref_set_key(catalog, "Names/Dests", f"<< /Names [(work-for-pelican) [{doc[1].xref} 0 R /Fit]] >>")
    doc.xref_set_key(catalog, "Names/JavaScript", f"<< /Names [{' '.join(scripts)}] >>")
    doc.xref_set_key(catalog, "OpenAction", "<< /S /JavaScript /JS (this.zoom = 100;) >>")
    doc.set_metadata({"title": "Offer 25-031 to Pelican Dredging", "author": "N. Lindqvist", "creator": "make_pdfs.py",
                      "producer": "Harbour Office 4.1"})
