"""pump-manual.pdf: a line drawing, and signatures under a white box and under a thick line (M248, #749).

``make_pdfs.py`` makes it, and `README.md` says what it holds.
"""

from __future__ import annotations

import itertools
import math

import pymupdf as fitz
from documents import HEIGHT, WIDTH, add_content

#: Where the middle of the pump is, as the file counts: up from the foot of the page.
_PUMP = (260.0, 480.0)
_THIN = "0.35 w\n"


def _line(x0: float, y0: float, x1: float, y1: float) -> str:
    return f"{x0:.3f} {y0:.3f} m {x1:.3f} {y1:.3f} l S\n"


def _ring(x: float, y: float, radius: float, sides: int) -> str:
    """A ring of short lines, each a shape of its own, as a program for technical drawings writes it."""
    at = [(x + radius * math.cos(2 * math.pi * n / sides), y + radius * math.sin(2 * math.pi * n / sides))
          for n in range(sides + 1)]
    return "".join(_line(*one, *other) for one, other in itertools.pairwise(at))


def _bolt(x: float, y: float) -> str:
    """Six rings and seven small lines, and then the slot over them: one line, 4 points thick."""
    rings = "".join(_ring(x, y, radius, 20) for radius in range(1, 7))
    small = "".join(_line(x - 3 + n, y - 0.4, x - 2.6 + n, y + 0.4) for n in range(7))
    return f"{rings}0.3 w\n{small}4 w\n{_line(x - 6, y, x + 6, y)}{_THIN}"


def _pump() -> str:
    x, y = _PUMP
    rings = "".join(_ring(x, y, radius, 72) for radius in (30, 34, 60, 64, 100, 104))
    bolts = "".join(_bolt(x + 82 * math.cos(n * math.pi / 6), y + 82 * math.sin(n * math.pi / 6)) for n in range(12))
    pipe = "".join(_line(x + 104, y - 40 + 2 * n, x + 170, y - 40 + 2 * n) for n in range(40))
    return f"0 G {_THIN}{rings}{bolts}{pipe}"


def _signature(x: float, y: float) -> str:
    """A blue pen stroke of 49 short lines."""
    at = [(x + 2.2 * n, y + 9 * math.sin(n * 0.9) * math.cos(n * 0.23)) for n in range(50)]
    return "0 0 .5 RG 1 w\n" + "".join(_line(*one, *other) for one, other in itertools.pairwise(at))


def pump_manual() -> fitz.Document:
    """Three pages. Nothing on them is an annotation."""
    doc = fitz.open()
    for title in ("Harbour pump: assembly", "Parts", "Approval"):
        page = doc.new_page(width=WIDTH, height=HEIGHT)
        page.insert_text((72, 72), title, fontsize=20)

    add_content(doc[0], _pump())
    page = doc[1]
    page.insert_text((72, 542), "Approved", fontsize=12)
    add_content(page, _pump() + _signature(140, 250) + "1 g 130 232 130 36 re f\n")
    page.insert_text((140, 542), "see the last page", fontsize=12)

    page = doc[2]
    page.insert_text((72, 296), "Name", fontsize=12)
    page.insert_text((72, 396), "Signature", fontsize=12)
    page.insert_text((165, 296), "Ines Moreau", fontsize=12)
    add_content(page, _signature(155, 400) + "0 G 30 w\n" + _line(145, 500, 285, 500) + _line(145, 400, 285, 400))
    return doc
