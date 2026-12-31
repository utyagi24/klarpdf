"""edge-marks.pdf: marks by another program at the edges of the page (M238, #399).

``make_pdfs.py`` makes it, and `README.md` says what it holds.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH

_RED, _BLUE = (0.8, 0.1, 0.1), (0.1, 0.3, 0.8)


def edge_marks() -> fitz.Document:
    """One page, with a rectangle at its left edge and a pen stroke at its foot. Neither is by KlarPDF."""
    doc = fitz.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text((150, 90), "Marks at the edges of the page", fontsize=20)
    page.insert_text((150, 235), "The rectangle at the left edge is by N. Lindqvist.", fontsize=12)
    page.insert_text((150, 770), "The pen stroke at the foot of the page is by N. Lindqvist too.", fontsize=12)

    # The box around each ends half a point from the edge of the paper. A file can write that number as ".5".
    box = page.add_rect_annot((1.5, 200, 61.5, 260))
    stroke = page.add_ink_annot([[(60, 745), (80, 780), (100, 750), (120, HEIGHT - 8.5)]])
    for mark, colour in ((box, _RED), (stroke, _BLUE)):
        mark.set_info(title="N. Lindqvist")
        mark.set_colors(stroke=colour)
        mark.set_border(width=2)
        mark.update()
    return doc
