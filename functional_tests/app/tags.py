"""The small blue tags that hold the labels, in the lists of the app's window."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QApplication

if TYPE_CHECKING:
    from PySide6.QtCore import QModelIndex
    from PySide6.QtWidgets import QAbstractItemView

#: The colour of a tag.
_TAG = (207, 228, 245)


def has_tag(rows: QAbstractItemView, row: QModelIndex) -> bool:
    """Whether a row, scrolled to, shows a blue tag in one piece: it ends before the row does."""
    rows.scrollTo(row)
    QApplication.processEvents()
    place = rows.visualRect(row).intersected(rows.viewport().rect())
    looks = rows.viewport().grab(place).toImage()
    blue = {x for x in range(looks.width()) for y in range(0, looks.height(), 2)
            if looks.pixelColor(x, y).getRgb()[:3] == _TAG}
    assert looks.width() - 1 not in blue, "a tag is cut off at the end of its row"
    return bool(blue)
