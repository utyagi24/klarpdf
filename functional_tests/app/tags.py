"""The small blue tags that hold the labels, in the lists of the app's window."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QApplication

if TYPE_CHECKING:
    from PySide6.QtCore import QModelIndex
    from PySide6.QtWidgets import QAbstractItemView

#: The colour of a tag.
_TAG = (207, 228, 245)


def tags_of(rows: QAbstractItemView, row: QModelIndex) -> int:
    """How many blue tags a row, scrolled to, shows. Each is in one piece: the last ends before the row does."""
    rows.scrollTo(row)
    QApplication.processEvents()
    place = rows.visualRect(row).intersected(rows.viewport().rect())
    looks = rows.viewport().grab(place).toImage()
    lines = [[looks.pixelColor(x, y).getRgb()[:3] for x in range(looks.width())] for y in range(looks.height())]
    lines = [line for line in lines if _TAG in line]
    if not lines:
        return 0
    assert all(line[-1] != _TAG for line in lines), "a tag is cut off at the end of its row"
    middle = lines[len(lines) // 2]
    [(paper, _count)] = Counter(colour for colour in middle if colour != _TAG).most_common(1)
    found, after_a_gap = 0, True
    for colour in middle:   # what is neither blue nor paper is a letter, in a tag or outside it
        if colour == _TAG and after_a_gap:
            found, after_a_gap = found + 1, False
        elif colour == paper:
            after_a_gap = True
    return found
