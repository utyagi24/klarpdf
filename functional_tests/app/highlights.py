"""The coloured shapes that the app's window draws over its pages, for the app's functional tests.

The find bar's matches are yellow, the current one is orange, and selected text is blue. A redaction mark that waits is
black. An outline around a report is purple, with nothing inside it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPolygonF
from PySide6.QtWidgets import QAbstractGraphicsShapeItem, QGraphicsPolygonItem, QGraphicsRectItem

from functional_tests.letters import letters_under

if TYPE_CHECKING:
    import pymupdf as fitz

    from functional_tests.app.window import Window


Colour = tuple[int, int, int]

YELLOW: Colour = (255, 235, 59)
ORANGE: Colour = (255, 138, 0)
BLUE: Colour = (0, 120, 215)
BLACK: Colour = (0, 0, 0)
PURPLE: Colour = (142, 36, 170)


@dataclass(frozen=True)
class Highlight:
    """One coloured shape over the page. A match or a selection that runs over two lines has two."""

    #: The place of the page in the window, counting from 1.
    page: int
    colour: Colour
    #: Its corners, in points on the unturned page.
    corners: list[tuple[float, float]]
    #: The letters it covers, without spaces.
    covers: str
    #: Whether all of it is inside the window.
    on_screen: bool

    @property
    def current(self) -> bool:
        """Whether it is the current match."""
        return self.colour == ORANGE

    def around(self, area: fitz.Rect) -> bool:
        """Whether its own box reaches round all of ``area``, to within a point."""
        ys = [y for _x, y in self.corners]
        return (self.left() <= area.x0 + 1 and min(ys) <= area.y0 + 1
                and self.right() >= area.x1 - 1 and max(ys) >= area.y1 - 1)

    def touches(self, other: Highlight) -> bool:
        """Whether the boxes round the two meet, on one page."""
        (ys, others) = ([y for _x, y in shape.corners] for shape in (self, other))
        return (self.page == other.page and self.left() <= other.right() + 0.1 and other.left() <= self.right() + 0.1
                and min(ys) <= max(others) + 0.1 and min(others) <= max(ys) + 0.1)

    def left(self) -> float:
        """Its left edge."""
        return min(x for x, _y in self.corners)

    def right(self) -> float:
        """Its right edge."""
        return max(x for x, _y in self.corners)

    def width(self) -> float:
        return self.right() - self.left()

    def height(self) -> float:
        return max(y for _x, y in self.corners) - min(y for _x, y in self.corners)


def highlights(window: Window, colours: tuple[Colour, ...], page: int | None = None, *,
               lines: bool = False) -> list[Highlight]:
    """The shapes in these colours over the pages, in the order of the pages. With ``page``, only those on the page
    at that place in the window. With ``lines``, the shapes that have a line in the colour and nothing inside."""
    view = window.qt.view
    by_page: dict[int, list[tuple[QPolygonF, Colour]]] = {}
    for item in view.scene().items(Qt.SortOrder.AscendingOrder):
        if not isinstance(item, QAbstractGraphicsShapeItem) or not item.isVisible():
            continue
        empty = item.brush().style() == Qt.BrushStyle.NoBrush
        colour = (item.pen() if lines else item.brush()).color().getRgb()[:3]
        if empty != lines or colour not in colours:
            continue
        outline = item.mapToScene(_filled(item))
        place = window.page_at(outline.boundingRect().center())
        assert place is not None, "a highlight lies on no page"
        if page in (None, place):
            by_page.setdefault(place, []).append((outline, colour))
    on_screen = view.mapToScene(view.viewport().rect()).boundingRect()
    found = []
    for place in sorted(by_page):
        with window.sheet(place) as sheet:
            for outline, colour in by_page[place]:
                corners = [sheet.to_points(QPointF(p)) for p in outline.toList()]
                if corners[0] == corners[-1]:
                    corners.pop()
                covers = letters_under(window.path, sheet.number, [corners])
                found.append(Highlight(place, colour, corners, covers, on_screen.contains(outline.boundingRect())))
    return found


def _filled(item: QAbstractGraphicsShapeItem) -> QPolygonF:
    """The part of a shape that is coloured in, without the outline around it."""
    if isinstance(item, QGraphicsPolygonItem):
        return item.polygon()
    if isinstance(item, QGraphicsRectItem):
        return QPolygonF(item.rect())
    return QPolygonF(item.boundingRect())


def tilted(corners: list[tuple[float, float]]) -> bool:
    """Whether a shape's edges are at an angle to the page's."""
    (x0, y0), (x1, y1) = corners[0], corners[1]
    return abs(x1 - x0) > 1 and abs(y1 - y0) > 1
