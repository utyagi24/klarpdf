"""sightings.pdf and sea-map.pdf: charts of thousands of dots that lie on each other (M249, #753).

``make_pdfs.py`` makes them, and `README.md` says what they hold.
"""

from __future__ import annotations

import random

import pymupdf as fitz
from documents import HEIGHT, WIDTH, add_content
from pump_manual import signature


def _dots(places: list[tuple[float, float]], size: float) -> str:
    """Small filled squares, each a shape of its own, in two shades of blue."""
    return "".join(f"{'.2 .4 .7' if n % 2 else '.3 .5 .8'} rg {x:.1f} {y:.1f} {size} {size} re f\n"
                   for n, (x, y) in enumerate(places))


def sightings() -> fitz.Document:
    """Two pages. On page 1, 1,200 of the dots lie on one place."""
    doc, chance = fitz.open(), random.Random(3)
    for title in ("Porpoises seen from the quay, 2024", "Approval"):
        doc.new_page(width=WIDTH, height=HEIGHT).insert_text((72, 72), title, fontsize=20)
    page = doc[0]
    one_place = [(300 + chance.random(), 480 + chance.random()) for _ in range(1200)]
    around = [(chance.gauss(300, 60), chance.gauss(480, 50)) for _ in range(800)]
    add_content(page, _dots(one_place + around, 4) + "0 G 1 w 100 320 m 100 640 l S 100 320 m 510 320 l S\n")
    page.insert_text((72, 542), "Counted by", fontsize=12)
    page.insert_text((150, 542), "Petra Vondrak", fontsize=12)
    page.insert_text((72, 612), "Approved", fontsize=12)
    add_content(page, "0 g 140 236 100 30 re f\n" + signature(150, 180) + "1 g 140 162 130 36 re f\n")
    page = doc[1]
    page.insert_text((72, 612), "Approved", fontsize=12)
    add_content(page, signature(150, 180) + "1 g 140 162 130 36 re f\n")
    return doc


def sea_map() -> fitz.Document:
    """Two pages. Page 2 has 20,000 dots, and no place with more than a few dozen of them on it."""
    doc, chance = fitz.open(), random.Random(5)
    doc.new_page(width=WIDTH, height=HEIGHT).insert_text((72, 72), "Soundings off the harbour", fontsize=20)
    add_content(doc.new_page(width=WIDTH, height=HEIGHT),
                _dots([(chance.uniform(60, 540), chance.gauss(420, 20)) for _ in range(20_000)], 4))
    return doc
