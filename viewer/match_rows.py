"""How the rows of a search look: in List All of the find bar, and in Find and Redact (M216.10).

A row holds words of the file, and words that KlarPDF says about them. The label, such as "Covered text", is in a small
tag, so nobody takes it for text of the file. The page and the advice are grey.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPalette
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate, QStyleOptionViewItem

if TYPE_CHECKING:  # named in annotations only
    from PySide6.QtCore import QObject

#: Where a row's item holds its :class:`Said`. The item's own text is what a screen reader says.
SAID = Qt.ItemDataRole.UserRole + 1

#: The colours of a tag and of the words in it, by whether the letters of the list are light, as in a dark theme.
TAGS = {False: (QColor("#cfe4f5"), QColor("#174a6e")), True: (QColor("#1f4a68"), QColor("#d6eaf8"))}
#: A tag in a row that is grey, on a light or a dark list.
_GREY_TAG = QColor(128, 128, 128, 46)
#: How much of the list's own colour lies over letters that are grey, of 255.
_VEIL = 90
#: What a row has between its two lines: Qt draws "\n" as a space. Then where the second line begins.
_BREAK, _INDENT = "\N{LINE SEPARATOR}", " " * 8
#: The room in a tag on each side of its words, and beside the tag.
_INSIDE, _BESIDE = 6, 7


@dataclass(frozen=True)
class Said:
    """What a row says."""

    #: The page, or "File".
    where: str
    #: The words of the file.
    words: str
    label: str = ""
    #: What KlarPDF says besides, such as its advice.
    more: str = ""

    def about(self) -> str:
        """All that KlarPDF says about the words."""
        return ". ".join(filter(None, (self.label, self.more)))


class MatchRows(QStyledItemDelegate):
    """Draws each row that holds a :class:`Said`, and any other as usual. The label is after the words, or with
    ``second_line`` below them, and ``more`` comes after it.

    The system draws all the letters outside the tags, because only it knows their colour in a row that is chosen:
    white on Linux, and black on Windows."""

    def __init__(self, parent: QObject, *, second_line: bool = False) -> None:
        super().__init__(parent)
        self._second_line = second_line

    def initStyleOption(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> None:
        super().initStyleOption(option, index)
        said = index.data(SAID)
        if said is None:
            return
        letters = QFontMetricsF(option.font)
        first = f"{said.where}  "
        if self._second_line or not said.label:
            option.text = first + said.words
        else:   # the words make room for the tag
            room = self._area(option).width() - letters.horizontalAdvance(first) - _BESIDE - _wide(option, said.label)
            option.text = first + letters.elidedText(said.words, Qt.TextElideMode.ElideRight, room)
        if self._second_line and (said.label or said.more):
            option.text += f"{_BREAK}{self._before_more(option, said.label)}{said.more}"

    @staticmethod
    def _before_more(option: QStyleOptionViewItem, label: str) -> str:
        """The spaces before the words after a tag, or before those of a row with no tag."""
        if not label:
            return _INDENT
        letters = QFontMetricsF(option.font)
        room = letters.horizontalAdvance(_INDENT) + _wide(option, label) + _BESIDE
        return " " * math.ceil(room / letters.horizontalAdvance(" "))

    @staticmethod
    def _area(option: QStyleOptionViewItem) -> QRectF:
        """Where the system writes the text of the row."""
        style = _style(option)
        margin = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, option, option.widget) + 1
        area = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, option, option.widget)
        return QRectF(area.adjusted(margin, 0, -margin, 0))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex | QPersistentModelIndex) -> None:
        super().paint(painter, option, index)
        said = index.data(SAID)
        if said is None:
            return
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        letters, area = QFontMetricsF(option.font), self._area(option)
        lines = option.text.split(_BREAK)
        high = letters.height()
        top = area.center().y() - high * len(lines) / 2
        painter.save()
        painter.setClipRect(option.rect, Qt.ClipOperation.IntersectClip)
        state, on = option.state, QStyle.StateFlag
        if state & on.State_Enabled and not state & (on.State_Selected | on.State_MouseOver):
            veil = option.palette.color(QPalette.ColorRole.Base)
            veil.setAlpha(_VEIL)
            painter.fillRect(QRectF(area.x(), top, letters.horizontalAdvance(said.where), high), veil)
            if len(lines) == 2:
                painter.fillRect(QRectF(area.x(), top + high, area.width(), high), veil)
        if said.label:
            before = _INDENT if len(lines) == 2 else lines[0]
            self._draw_tag(painter, option, said.label, area.x() + letters.horizontalAdvance(before)
                           + (0 if len(lines) == 2 else _BESIDE), top + high * (len(lines) - 1))
        painter.restore()

    @staticmethod
    def _draw_tag(painter: QPainter, option: QStyleOptionViewItem, label: str, left: float, top: float) -> None:
        colours = option.palette
        ground, ink = TAGS[colours.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Text).lightnessF() > 0.5]
        if not option.state & QStyle.StateFlag.State_Enabled:
            ground, ink = _GREY_TAG, colours.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
        tag = QRectF(left, top + 0.5, _wide(option, label), QFontMetricsF(option.font).height())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ground)
        painter.drawRoundedRect(tag, 4, 4)
        painter.setPen(ink)
        painter.setFont(_small(option.font))
        painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, label)


def _style(option: QStyleOptionViewItem) -> QStyle:
    return option.widget.style() if option.widget is not None else QApplication.style()


def _small(font: QFont) -> QFont:
    """The letters in a tag, a little smaller than the others."""
    small = QFont(font)
    small.setPointSizeF(font.pointSizeF() * 0.9)
    return small


def _wide(option: QStyleOptionViewItem, label: str) -> float:
    """How wide a tag is."""
    return math.ceil(QFontMetricsF(_small(option.font)).horizontalAdvance(label)) + 2 * _INSIDE
