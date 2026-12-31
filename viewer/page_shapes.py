"""Shapes over a page, from outlines measured on the unturned page: a match, a mark for redaction (M216.3).

An outline has four corners, and tilts with text drawn at an angle. Its upright box then covers the text around it as
well (M208.2, #573).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPolygonF
from PySide6.QtWidgets import QAbstractGraphicsShapeItem, QGraphicsPolygonItem, QGraphicsRectItem

from klarpdf.model.page_letters import union
from klarpdf.model.page_text import is_tilted

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable

    from klarpdf.model.tuples import Point, Quad
    from viewer.pdf_view import PdfView

#: The line around something that is only reported, and around the place that the reader went to.
OUTLINE = QColor(142, 36, 170)


def polygon(outline: Quad, place: Callable[[Point], QPointF]) -> QPolygonF:
    """``outline``, with each corner where ``place`` says it is."""
    ul, ur, ll, lr = outline
    return QPolygonF([place(corner) for corner in (ul, ur, lr, ll)])


def shape_item(view: PdfView, page_index: int, outline: Quad) -> QAbstractGraphicsShapeItem | None:
    """An item for the scene that covers ``outline`` on a page of ``view``. Only the part on the page: what lies outside
    it must not paint the gap, or the next page (M200). ``None`` when there is no such part."""
    page = view.page_scene_rect(page_index)
    box = union((x, y, x, y) for x, y in outline)
    if not is_tilted(outline, box):
        rect = view.scene_rect_for_box(page_index, box).intersected(page)
        return None if rect.isEmpty() else QGraphicsRectItem(rect)
    shape = polygon(outline, lambda corner: view.scene_point_for(page_index, corner))
    if not page.contains(shape.boundingRect()):
        shape = shape.intersected(QPolygonF(page))
    return None if shape.isEmpty() else QGraphicsPolygonItem(shape)
