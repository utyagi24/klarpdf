"""references.pdf: a paper whose links go to its list of references by name (M238, #517).

``make_pdfs.py`` makes it, and `README.md` says what it holds. InDesign, the program that many publishers use, names
each place after the text that stands there. So a name can hold a tab, a line break and marks that do not show.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH

_LEFT, _SIZE = 72, 12

#: What page 1 says before each link, and the link.
_CITED = (
    ("The quay wall moved 4 mm in the spring of 2024", "[1]"),
    ("Two harbours further south measured the same", "[2]"),
    ("A fourth harbour has not measured yet", "[3]"),
)

#: The list on page 2: how far down each line is, and what it says. There is no third, so "[3]" goes nowhere.
_LISTED = (
    (330, "1. Osei, T. & Lindqvist, N. How quay walls move. Harbour Notes 12, 40-47 (2024)."),
    (470, "2. Whitcombe, E. Two walls, one tide. Harbour Notes 13, 8-15 (2025)."),
)


def _name(number: int, line: str) -> str:
    """The name of a place, as InDesign writes it: the text there, and marks that do not show (U+FEFF)."""
    text = f"harbour_notes.indd:\ufeff{number}.\ufeff\t\ufeff{line[3:]}\ufeff\r:{65 + number}"
    return "<FEFF" + text.encode("utf-16-be").hex().upper() + ">"


def references() -> fitz.Document:
    """A page of text with three links, and a page of references."""
    doc = fitz.open()
    for _ in range(2):
        doc.new_page(width=WIDTH, height=HEIGHT)
    text, listed = doc[0], doc[1]
    text.insert_text((_LEFT, 90), "Tides and quay walls", fontsize=20)
    listed.insert_text((_LEFT, 90), "References", fontsize=20)

    lines = dict(enumerate((line for _y, line in _LISTED), 1))
    links = []
    for number, (words, link) in enumerate(_CITED, 1):
        y = 120 + 30 * number
        start = _LEFT + fitz.get_text_length(words + " ", fontsize=_SIZE)
        text.insert_text((_LEFT, y), words, fontsize=_SIZE)
        text.insert_text((start, y), link, fontsize=_SIZE, color=(0.1, 0.3, 0.6))
        end = start + fitz.get_text_length(link, fontsize=_SIZE)
        place = _name(number, lines.get(number, "3. A line that was deleted."))
        links.append(_add(doc, f"<</Type/Annot/Subtype/Link/Border[0 0 0]/Rect[{start:.2f} {HEIGHT - y - 3} {end:.2f} "
                               f"{HEIGHT - y + 10}]/A<</S/GoTo/D{place}>>>>"))
    doc.xref_set_key(text.xref, "Annots", f"[{' '.join(links)}]")

    names = []
    for number, (y, line) in enumerate(_LISTED, 1):
        listed.insert_text((_LEFT, y), line, fontsize=_SIZE)
        names.append(f"{_name(number, line)} [{listed.xref} 0 R /XYZ {_LEFT} {HEIGHT - y + 12} null]")
    leaf = _add(doc, f"<</Names[{' '.join(names)}]>>")
    doc.xref_set_key(doc.pdf_catalog(), "Names", _add(doc, f"<</Dests {leaf}>>"))
    return doc


def _add(doc: fitz.Document, about: str) -> str:
    """Add an object to the file. Gives how another object points to it."""
    xref = doc.get_new_xref()
    doc.update_object(xref, about)
    return f"{xref} 0 R"
