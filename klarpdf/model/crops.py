"""The crop of a page: which part of it shows (M228). The file calls it ``/CropBox``.

Every place on a page is measured from the top left corner of what shows. So when the crop of a page changes, the same
spot has other numbers. A caller that changes a crop does it before it reads any place on the page, or moves the places
that it has already.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.tuples import Box

_mupdf = fitz.mupdf


def from_file(page: fitz.Page) -> fitz.Matrix:
    """How a place in the file's own measure is turned into one on the unturned page."""
    box, to_page = _mupdf.FzRect(), _mupdf.FzMatrix()
    _mupdf.pdf_page_transform(_mupdf.pdf_page_from_fz_page(page.this), box, to_page)
    return fitz.Matrix(to_page) * page.derotation_matrix


def is_cropped(page: fitz.Page) -> bool:
    """Does ``page`` show less than all of its paper?"""
    shown, paper = page.cropbox, page.mediabox
    return (shown.width, shown.height) != (paper.width, paper.height)


def crop_to(page: fitz.Page, area: Box) -> None:
    """Show only ``area`` of the unturned page. What is outside it stays in the file."""
    _show(page, fitz.Rect(area) * ~from_file(page) & page.mediabox)


def show_whole(page: fitz.Page) -> None:
    """Show all of ``page``."""
    if is_cropped(page):
        _show(page, page.mediabox)


def _show(page: fitz.Page, box: fitz.Rect) -> None:
    """Write the crop. ``box`` is in the file's own measure."""
    numbers = " ".join(str(round(side, 4)) for side in (box.x0, box.y0, box.x1, box.y1))
    page.parent.xref_set_key(page.xref, "CropBox", f"[{numbers}]")
