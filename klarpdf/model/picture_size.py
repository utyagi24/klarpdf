"""How large a picture of a page may be (M232, #691).

Drawing a page takes memory for each pixel of the picture: 3 bytes to draw it, and 3 to 6 more to write it to a file or to
show it. A page can be 200 inches wide, and a file can say that it is much larger. An ordinary page can be asked for at
any number of dots per inch. So the size is worked out first, and a picture that is too large is never begun.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable

#: The most pixels in one picture: an A0 page at 300 dpi, or an A4 page at 1,200. Measured, that takes 0.9 GB as a PNG
#: file and 1.3 GB as a JPEG file.
MOST_PIXELS = 140_000_000


def _pixels(shape: fitz.Rect, zoom: float) -> tuple[int, int]:
    """How wide and how high the picture of ``shape`` is. MuPDF rounds outward to whole pixels."""
    drawn = (shape * fitz.Matrix(zoom, zoom)).irect
    return drawn.width, drawn.height


def zoom_within(shape: fitz.Rect, zoom: float, most: int) -> float:
    """``zoom``, or the largest below it at which the picture of ``shape`` has at most ``most`` pixels."""
    wide, high = _pixels(shape, zoom)
    if wide * high <= most:
        return zoom
    # One pixel less each way, because of the rounding. A side that is a pixel or two wide leaves the other one all.
    fits = math.sqrt(most / (shape.width * shape.height))
    while math.prod(_pixels(shape, fits)) > most:
        fits *= 0.99
    return fits


def most_dpi(shapes: Iterable[fitz.Rect]) -> int:
    """The highest whole number of dots per inch at which a picture of each of ``shapes`` can be made. 0 for none."""
    return min((math.floor(zoom_within(shape, 1000.0, MOST_PIXELS) * 72 + 1e-6) for shape in shapes), default=0)


def check_picture(page: int, shape: fitz.Rect, dpi: int) -> None:
    """Refuse a picture of ``shape`` that is too large. ``page`` is its page, counted from 1."""
    wide, high = _pixels(shape, dpi / 72)
    if wide * high <= MOST_PIXELS:
        return
    best = most_dpi([shape])
    raise ValueError(
        f"At {dpi} dpi, the picture of page {page} would be {wide:,} \N{MULTIPLICATION SIGN} {high:,} pixels. KlarPDF "
        f"draws at most {MOST_PIXELS // 1_000_000} million pixels at once, because each takes memory. "
        + (f"Ask for {best} dpi or less, or for a smaller part of the page." if best else
           "Ask for a small part of the page."))
