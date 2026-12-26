"""released.pdf: a letter that another program has marked for redaction, and not redacted yet (M215.7).

Each mark asks for something in its place, as a public office does when it gives out a copy: a number of the law, such
as "Exemption 6", or a drawing. ``make_pdfs.py`` makes it, and `README.md` says what each mark asks for. Every person
and place in it is made up.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH

_LEFT, _SIZE, _SERIF, _BOLD = 72.0, 11.0, "tiro", "tibo"
_GREY = (0.35, 0.35, 0.35)
#: The letter: how far down each line is, and what it says.
_LINES = (
    (150, "Dear Mr Holm,"),
    (180, "Thank you for your letter. The complaint was made by Edda Varn, who lives at"),
    (196, "14 Quay Street, Lower Meridian. Her telephone number is 555 0142."),
    (226, "Our lawyer says that the claim is weak, and that we should settle it early."),
    (242, "The skipper has licence 417. It was renewed last year."),
    (272, "The crane was not in order that day. Its driver had told the office so twice, and"),
    (288, "nobody had looked at it. The driver has been off sick since then, with a bad"),
    (304, "back, and will not come back before May."),
    (334, "The trust paid the yard 48,200 crowns for the wall."),
)
_WHITE_ON_BLACK = "/IC[0 0 0]/DA(1 1 1 rg /Helv 9 Tf)"
#: The marks on the letter: the words that each is on, one for each line, and what it asks for.
_MARKS = (
    (("Edda Varn",), f"{_WHITE_ON_BLACK}/Q 1/OverlayText((b)(6))"),
    (("lives at", "14 Quay Street, Lower Meridian"), f"{_WHITE_ON_BLACK}/Q 1/OverlayText(Exemption 6)"),
    (("555 0142",), "/IC[0 0 0]/DA(1 1 0 rg /Helv 0 Tf)/OverlayText(Ask Mr Holm)"),
    ((_LINES[3][1],), "/DA(0.8 0 0 rg /TiRo 10 Tf)/Q 1/OverlayText(Exemption 5, the advice of a lawyer)"),
    (("417",), f"{_WHITE_ON_BLACK}/Q 1/OverlayText(Exemption 4)"),
)


def released() -> fitz.Document:
    """Two pages: the letter, and a page that the file stores turned a quarter turn."""
    doc = fitz.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text((_LEFT, 72), "Meridian Harbour Trust", fontname=_BOLD, fontsize=16)
    page.insert_text((_LEFT, 92), "Copy to be given out under the Access to Records Act", fontname=_SERIF, fontsize=9,
                     color=_GREY)
    for y, line in _LINES:
        page.insert_text((_LEFT, y), line, fontname=_SERIF, fontsize=_SIZE)
    for words, asks in _MARKS:
        _mark(page, [_box(page, one) for one in words], asks)
    _mark(page, [fitz.Rect(_LEFT - 2, 260, 480, 310)],
          "/IC[0.85 0.85 0.85]/DA(0 g /Cour 9 Tf)/Repeat true/OverlayText(WITHHELD)")
    _mark(page, [_box(page, "the yard 48,200 crowns for the wall")], f"/IC[1 0 0]/RO {_drawing(doc)} 0 R")

    page = doc.new_page(width=HEIGHT, height=WIDTH)
    page.set_rotation(90)
    for y, line in ((72, "Who paid for what"), (110, "The wall: the Corvina's insurer, Brandt and Sons"),
                    (134, "The crane: the trust, from the fund for the lighthouse")):
        page.insert_text(fitz.Point(_LEFT, y) * page.derotation_matrix, line, fontname=_SERIF, fontsize=_SIZE,
                         rotate=90)
    _mark(page, [_box(page, "Brandt and Sons")], f"{_WHITE_ON_BLACK}/Q 1/OverlayText(Exemption 4)", go_round=True)
    _mark(page, [_box(page, "the fund for the lighthouse")],
          f"/IC[0 0 0]/DA(1 g /Helv 9 Tf)/Q 2/OverlayText {fitz.get_pdf_str('非公開')}", go_round=True)
    return doc


def _box(page: fitz.Page, words: str) -> fitz.Rect:
    """Where ``words`` are on ``page``, which has them once."""
    (box,) = page.search_for(words)
    return fitz.Rect(box)


def _mark(page: fitz.Page, boxes: list[fitz.Rect], asks: str, *, go_round: bool = False) -> None:
    """A redaction mark over ``boxes``, shown as an outline. Most programs write the corners of a box as Acrobat does:
    the top side, and then the bottom one. ``go_round`` writes them as the PDF standard says: round the box, from the
    bottom left. The first two corners are the way the text runs."""
    to_file = page.transformation_matrix
    corners = []
    outline = []
    for box in boxes:
        ul, ur, ll, lr = (box.tl, box.tr, box.bl, box.br) if not page.rotation else (box.bl, box.tl, box.br, box.tr)
        corners += [corner * to_file for corner in ((ll, lr, ur, ul) if go_round else (ul, ur, ll, lr))]
        x0, y0, x1, y1 = (box * to_file).normalize()
        outline.append(f"{x0 + .5:.2f} {y0 + .5:.2f} {x1 - x0 - 1:.2f} {y1 - y0 - 1:.2f} re S")
    around = fitz.Rect(boxes[0])
    for box in boxes[1:]:
        around |= box
    rect = " ".join(f"{one:.2f}" for one in (around * to_file).normalize())
    doc = page.parent
    look, mark = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(look, f"<</Type/XObject/Subtype/Form/BBox[{rect}]>>")
    doc.update_stream(look, f"1 0 0 RG {' '.join(outline)}".encode())
    doc.update_object(mark, f"<</Type/Annot/Subtype/Redact/F 4/C[1 0 0]/Rect[{rect}]/AP<</N {look} 0 R>>"
                            f"/QuadPoints[{' '.join(f'{at.x:.2f} {at.y:.2f}' for at in corners)}]{asks}>>")
    kind, before = doc.xref_get_key(page.xref, "Annots")
    doc.xref_set_key(page.xref, "Annots", f"{before[:-1] if kind == 'array' else '['} {mark} 0 R]")


def _drawing(doc: fitz.Document) -> int:
    """A drawing that a mark asks for: a blue bar with words on it, longer than the mark."""
    xref = doc.get_new_xref()
    doc.update_object(xref, "<</Type/XObject/Subtype/Form/BBox[0 0 400 20]"
                            "/Resources<</Font<</F<</Type/Font/Subtype/Type1/BaseFont/Times-Bold>>>>>>>>")
    doc.update_stream(xref, b"0.1 0.25 0.55 rg 0 0 400 20 re f "
                            b"1 g BT /F 9 Tf 4 4 Td (Removed by the Records Office) Tj ET")
    return int(xref)
