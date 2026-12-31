"""The place that a window beside the document talks about: its page, and an outline around it (M219.3)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QPen

from klarpdf.model.page_letters import union
from viewer.page_shapes import OUTLINE, shape_item

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Sequence

    from PySide6.QtWidgets import QAbstractGraphicsShapeItem

    from klarpdf.model.tuples import Quad
    from viewer.pdf_view import PdfView

#: Above everything else on the page.
_Z = 8.7


class ShownPlace:
    def __init__(self, view: PdfView) -> None:
        self._view = view
        self._place: tuple[int, tuple[Quad, ...]] | None = None
        self._items: list[QAbstractGraphicsShapeItem] = []

    def show(self, page: int, outlines: Sequence[Quad]) -> None:
        """Go to ``page``, counted from 0, and draw ``outlines`` there. They are measured on the unturned page, as a
        save writes it: from the corner of a crop, also of one that is not saved yet. With no outline, only go to the
        page."""
        left, top, _right, _bottom = self._view.page_box(page)
        moved = tuple(((ul[0] + left, ul[1] + top), (ur[0] + left, ur[1] + top),
                       (ll[0] + left, ll[1] + top), (lr[0] + left, lr[1] + top)) for ul, ur, ll, lr in outlines)
        self._place = page, moved
        self.repaint()
        if not moved:
            self._view.goto_page(page)
            return
        # The first that is on the page. With none there, the view goes to the edge that is nearest.
        first = next((one for one in moved if shape_item(self._view, page, one) is not None), moved[0])
        self._view.ensure_box_visible(page, union((x, y, x, y) for x, y in first))

    def clear(self) -> None:
        self._place = None
        self.repaint()

    def repaint(self) -> None:
        """Draw the outlines, also after the pages were laid out again."""
        scene = self._view.scene()
        for old in self._items:
            try:
                scene.removeItem(old)
            except RuntimeError:
                pass   # the scene was cleared, and the item went with it
        self._items = []
        if self._place is None:
            return
        page, outlines = self._place
        pen = QPen(OUTLINE, 3)
        pen.setCosmetic(True)   # as wide at every zoom
        self._items = [shape for one in outlines if (shape := shape_item(self._view, page, one)) is not None]
        for item in self._items:
            item.setPen(pen)
            item.setZValue(_Z)
            scene.addItem(item)
