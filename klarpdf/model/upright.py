"""Marks that read upright on a page that is turned (M238, #718).

A mark with text or a picture reads upright on the page as it showed when the mark was added. So a text box, a stamp,
an image and a new form field each keep ``turn``: how far the page was turned then, clockwise, as 0, 90, 180 or 270. A
page that is turned later takes its marks with it, and their ``turn`` stays.

The box of a mark is in points of the unturned page, as every place on a page is. Its **upright frame** is that page
turned by ``turn``, around the page's top left corner. There the text runs from left to right, and the box is as wide
and as high as the reader drew it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from klarpdf.model.tuples import Box, Point


def turned_point(point: Point, by: int) -> Point:
    """``point`` after a turn of the page by ``by`` degrees clockwise, around its top left corner."""
    x, y = point
    return {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[by % 360]


def turned_box(box: Box, by: int) -> Box:
    """``box`` after the same turn. A box in the upright frame of a mark goes back to the page with ``-turn``."""
    (x0, y0), (x1, y1) = turned_point((box[0], box[1]), by), turned_point((box[2], box[3]), by)
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
