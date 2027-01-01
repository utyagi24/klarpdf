"""Every mark's ID: the name an agent uses to say which mark to change (M112).

An editing tool has to say *which* mark to act on, and the ID must not change while the mark
stays the same. Otherwise an agent that read the marks once and then edits two of them in a row
finds its second ID pointing somewhere else. The owner decided on 2026-11-30 how each mark gets
one (``docs/milestones/M112.md``):

* **A mark KlarPDF makes** gets a new ID when it is made (:func:`new_mark_id`). Every save writes
  it into the mark's ``/NM``, the PDF's own optional name for an annotation, and opening the file
  reads it back. So it stays the same through every edit, save and reopening.
* **A mark from another program** keeps the name that program gave it, when the name can be
  trusted. Acrobat, Edge, iText and EO.Pdf all write a name such as
  ``4383abe1-a826-4d4c-8981-23cc2eede812`` (measured on the test files, 2026-12-01).
* **A mark with no usable name** gets a code computed from what the file says about it:
  its type, box, note, author, colours and dates (:func:`_computed_code`). Nothing is written when
  the code is read, so a read never changes the file. The bridge remembers nothing between calls,
  so the code has to come out the same on every read, and it does. When such a mark is changed,
  the save writes its code into ``/NM``, and from then on it has a written ID like any other.

**Which names cannot be trusted.** PyMuPDF names each new mark by its place on the page:
``fitz-A0``, ``fitz-A1`` and so on, the lowest number not in use. Our own marks before M112
carry such names, and so do marks from other programs built on PyMuPDF. Such a name is not the
mark's: KlarPDF's saves remove and redraw every one of its marks, so the numbers are handed out
again in the new order. Measured on 2026-08-21: three marks LEFT, MIDDLE and RIGHT, one call
takes MIDDLE's text over, and RIGHT's name moves from ``fitz-A2`` to ``fitz-A1``, the name that
meant MIDDLE before. An edit sent to ``fitz-A1`` would then change RIGHT, with no error. So a
position name counts as no name (:func:`is_position_name`). A name that two marks on one page
share counts as no name too, since it does not say which of the two is meant.

**Identical marks.** Two marks with no usable name that are identical in everything the code
reads get the same code. They are then told apart by their order on the page: ``<code>-1``,
``<code>-2``. Deleting the first renames the second, but the two are identical, so an edit that
lands on the other one changes nothing a reader can tell apart.

**An ID is unique on its page, and almost always in the document.** Our own IDs are random, and
the app gives a copied mark a new one, so they are unique in the document. Another program's
names, and two identical marks on different pages, can repeat across pages. A tool that finds an
ID on two pages must refuse and ask which page, rather than pick one.

Stamps, images and signatures have no ID. A save draws them into the page itself (M61), so after
the save there is no separate object left to name.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from collections import Counter
from collections.abc import Sequence

import pymupdf as fitz

# The name PyMuPDF gives a new mark: a stem (``fitz`` unless a program changes it with
# ``TOOLS.set_annot_stem``), then ``-A`` and the lowest number not yet used on the page. The stem
# can be anything, so only the ending is matched. A real name that happens to end the same way is
# then treated as no name, which only costs it a computed code instead: safe in that direction.
_POSITION_NAME = re.compile(r"-A\d+\Z")

# Rounding for the box in a computed code. A box read back after a save can differ in the last
# digits, because numbers go out and back through the PDF's decimal text. A tenth of a point is
# far below anything placed by hand and far above that noise.
_RECT_PRECISION = 1

# Rounding for colours in a computed code, for the same reason.
_COLOR_PRECISION = 3

# How many hex digits of the hash a computed code keeps: 80 bits.
_CODE_DIGITS = 20


def new_mark_id() -> str:
    """A new ID for a mark KlarPDF makes. Random, so two marks never share one by chance."""
    return str(uuid.uuid4())


def annot_name(annot: fitz.Annot) -> str:
    """The annotation's ``/NM`` name, or ``""``.

    Read from the object dictionary, **not** from ``annot.info``: PyMuPDF's ``info`` dict exposes a
    ``"name"`` key that is always empty for this purpose (it reports the icon name for a few types,
    never ``/NM``), so trusting it would silently send every annotation down the computed path.
    """
    try:
        kind, value = annot.parent.parent.xref_get_key(annot.xref, "NM")
    except Exception:  # noqa: BLE001 — an /NM we cannot read is no /NM, and the computed code takes over
        return ""
    return value.strip() if kind == "string" and value else ""


def is_position_name(name: str) -> bool:
    """Is ``name`` one PyMuPDF gave by position on the page, such as ``fitz-A1``?"""
    return bool(_POSITION_NAME.search(name))


def _rounded(values: Sequence[float] | None, places: int) -> tuple[float, ...]:
    return tuple(round(float(v), places) for v in values or ())


def _computed_code(annot: fitz.Annot) -> str:
    """A code for a mark with no usable name, made from what the file says about it.

    Everything that tells two marks apart goes in, so that two marks share a code only when they
    are identical: type, box, note, author, the two colours and the two dates. ``/M`` and
    ``/CreationDate`` are the dates. A save of ours never changes a mark that nobody edited, so
    none of these move on their own (measured on the copy, rebuild and append routes, M112).

    The box is the one the file has. ``annot.rect`` is not steady: for a note that has no drawing of its own, it is 16
    points wide or as wide as the file says, by what was read before. So a note that was deleted stayed in the file
    (M239.3). It also changes with the page's crop.
    """
    info = annot.info or {}
    colors = annot.colors or {}
    rect = fitz.mupdf.pdf_to_rect(fitz.mupdf.pdf_dict_gets(fitz.mupdf.pdf_annot_obj(annot.this), "Rect"))
    payload = repr((
        annot.type[0],
        _rounded((rect.x0, rect.y0, rect.x1, rect.y1), _RECT_PRECISION),
        info.get("content", ""),
        info.get("title", ""),
        _rounded(colors.get("stroke"), _COLOR_PRECISION),
        _rounded(colors.get("fill"), _COLOR_PRECISION),
        info.get("creationDate", ""),
        info.get("modDate", ""),
    ))
    return "c-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:_CODE_DIGITS]


def page_mark_ids(page: fitz.Page) -> dict[int, str]:
    """The ID of every mark on ``page``, keyed by the mark's xref.

    ``page.annots()`` already leaves out links, form fields and pop-up windows, so every annotation
    it returns is a mark. The whole page is read at once because a mark's ID depends on its
    neighbours in two cases: a name another mark on the page shares, and identical marks.

    Keep ``page`` in a variable while using the result's xrefs: an annotation dies with its page.
    """
    marks = [(annot.xref, annot_name(annot), annot) for annot in page.annots()]
    name_counts = Counter(name for _, name, _ in marks if name)
    ids: dict[int, str] = {}
    codes: dict[int, str] = {}
    for xref, name, annot in marks:
        if name and not is_position_name(name) and name_counts[name] == 1:
            ids[xref] = name
        else:
            codes[xref] = _computed_code(annot)
    code_counts = Counter(codes.values())
    seen: Counter[str] = Counter()
    for xref, code in codes.items():          # in page order: a dict keeps the order it was filled
        if code_counts[code] > 1:
            seen[code] += 1
            ids[xref] = f"{code}-{seen[code]}"
        else:
            ids[xref] = code
    return ids


def mark_id_of(annot: fitz.Annot) -> str:
    """The ID of one mark. Reads its whole page; for many marks, use :func:`page_mark_ids`."""
    return page_mark_ids(annot.parent)[annot.xref]


def write_mark_id(annot: fitz.Annot, mark_id: str) -> None:
    """Write ``mark_id`` into the mark's ``/NM``.

    Written straight into the object, after everything else, so nothing PyMuPDF redraws can put
    its own position name back. Measured: ``update()`` and ``set_info()`` both keep it.
    """
    annot.parent.parent.xref_set_key(annot.xref, "NM", fitz.get_pdf_str(mark_id))
