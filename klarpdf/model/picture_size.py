"""How large a picture of a page may be (M232, #691).

Drawing a page takes memory for each pixel of the picture: 3 bytes to draw it, and 3 to 6 more to write it to a file or
to show it. A page can be 200 inches wide, and a file can say that it is much larger. An ordinary page can be asked for
at any number of dots per inch. So the size is worked out first, and a picture that is too large is never begun.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable

#: The most pixels in one picture: an A0 page at 300 dpi, or an A4 page at 1,200. Measured, that takes 0.8 GB as a PNG
#: file.
MOST_PIXELS = 140_000_000
#: The same for a JPEG file: an A0 page at 254 dpi, or an A4 page at 1,017. MuPDF writes a JPEG in several passes, and
#: holds a second, larger copy of the picture for that. The pixels above would take 1.2 GB, and these take 0.9 GB.
MOST_JPEG_PIXELS = 100_000_000


def _pixels(shape: fitz.Rect, zoom: float) -> tuple[int, int]:
    """How wide and how high the picture of ``shape`` is. MuPDF rounds outward to whole pixels."""
    drawn = (shape * fitz.Matrix(zoom, zoom)).irect
    return drawn.width, drawn.height


def zoom_within(shape: fitz.Rect, zoom: float, most: int) -> float:
    """``zoom``, or the largest below it at which the picture of ``shape`` has at most ``most`` pixels."""
    wide, high = _pixels(shape, zoom)
    if wide * high <= most:
        return zoom
    fits = math.sqrt(most / (shape.width * shape.height))
    while math.prod(_pixels(shape, fits)) > most:   # because a part of a pixel counts as a whole one
        fits *= 0.9995
    return fits


def most_dpi(shapes: Iterable[fitz.Rect], *, jpeg: bool = False) -> int:
    """The highest whole number of dots per inch at which a picture of each of ``shapes`` can be made. 0 for none."""
    return min((_most_dpi(shape, MOST_JPEG_PIXELS if jpeg else MOST_PIXELS) for shape in shapes), default=0)


def _most_dpi(shape: fitz.Rect, most: int) -> int:
    dpi = math.floor(math.sqrt(most / (shape.width * shape.height)) * 72 + 1e-6)
    while math.prod(_pixels(shape, dpi / 72)) > most:   # because a part of a pixel counts as a whole one
        dpi -= 1
    return dpi


def check_picture(page: int, shape: fitz.Rect, dpi: int, *, jpeg: bool = False) -> None:
    """Refuse a picture of ``shape`` that is too large. ``page`` is its page, counted from 1."""
    most = MOST_JPEG_PIXELS if jpeg else MOST_PIXELS
    wide, high = _pixels(shape, dpi / 72)
    if wide * high <= most:
        return
    best = most_dpi([shape], jpeg=jpeg)
    raise ValueError(
        f"At {dpi} dpi, the picture of page {page} would be {wide:,} \N{MULTIPLICATION SIGN} {high:,} pixels. KlarPDF "
        f"draws at most {most // 1_000_000} million pixels at once{' for a JPEG' if jpeg else ''}, because each takes "
        f"memory. "
        + (f"Ask for {best} dpi or less, or for a smaller part of the page." if best else
           "Ask for a small part of the page."))
