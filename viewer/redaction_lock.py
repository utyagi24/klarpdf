"""What a mark for redaction touches cannot be moved or changed (M216.8).

A mark covers a place on the page, and not an item. If a text box moved away from under one, its words would stay in the
file, and the reader would take them for gone. Typing in it, or making it narrower, moves the words too. So an item
that a mark touches stays as it is until the mark is gone. It can be deleted, because its words then go too.

What a mark touches is decided as it is when the marks are applied (:mod:`klarpdf.model.apply_marks`). A form field is
under a mark when any copy of it is, because all copies have the same answer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QLabel, QToolTip

from klarpdf.model.foreign_annots import ForeignAnnot, is_free_placed
from klarpdf.model.page_edits import mark_bounds
from klarpdf.model.page_letters import union
from klarpdf.model.page_text import box_outline
from klarpdf.model.pymupdf_constants import PDF_ANNOT_REDACT
from klarpdf.model.redaction_marks import Outlines
from klarpdf.model.redaction_warnings import ITEMS
from viewer.edited_page import shapes_marked

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Sequence

    from klarpdf.model.page_edits import FormField
    from klarpdf.model.tuples import Box
    from viewer.pdf_view import PdfView

#: What the reader calls each of their own items.
_OWN = {"TextBox": "text box", "InkStroke": "drawing", "Line": "line", "Shape": "shape", "Stamp": "stamp",
        "ImageStamp": "image", "NewField": "form field"}


class RedactionLock:
    """Says whether an item can be moved or changed, and tells the reader when it cannot."""

    def __init__(self, view: PdfView) -> None:
        self._view = view
        self.message = ShortMessage(view)

    def why_fixed(self, page: int, items: Sequence[object]) -> str | None:
        """Why ``items`` on ``page``, chosen together, cannot be moved or changed. ``None`` when they can."""
        marks = Outlines(shapes_marked(self._view, page))
        held = [item for item in items if _can_be_held(item) and marks.any_over(box_outline(mark_bounds(item)))]
        if not held:
            return None
        if len(items) > 1:
            return "One of these has a redaction mark on it. Remove the mark to move or change them."
        return f"This {_name_of(held[0])} has a redaction mark on it. Remove the mark to move or change it."

    def refuses(self, page: int, items: Sequence[object]) -> bool:
        """The reader wants to move or change ``items``. If they cannot, tell them why."""
        why = self.why_fixed(page, items)
        if why is None:
            return False
        self.tell(why, page, items)
        return True

    def tell(self, why: str, page: int, items: Iterable[object]) -> None:
        self.message.show_beside(why, page, union(map(mark_bounds, items)))

    def refuses_answer(self, field: FormField, fields: Iterable[FormField]) -> bool:
        """The reader wants to fill in ``field``, one of the ``fields`` of the form. If they cannot, tell them why."""
        copies = [field, *(one for one in fields if one.name == field.name and one is not field)]
        for copy in copies:
            if Outlines(shapes_marked(self._view, copy.page_index)).any_over(box_outline(copy.rect)):
                self.message.show_beside(
                    "This form field has a redaction mark on it. Remove the mark to change it." if copy is field else
                    f"A copy of this form field, on page {copy.page_index + 1}, has a redaction mark on it. Remove the "
                    "mark to change the field.", field.page_index, field.rect)
                return True
        return False


def _can_be_held(item: object) -> bool:
    """A highlight is on words of the page, and does not move. A mark for redaction is not under itself."""
    return not isinstance(item, ForeignAnnot) or (is_free_placed(item) and item.kind != PDF_ANNOT_REDACT)


def _name_of(item: object) -> str:
    return ITEMS.get(item.kind_name, "item") if isinstance(item, ForeignAnnot) else _OWN[type(item).__name__]


class ShortMessage(QLabel):
    """A short message beside a place on a page. It goes after a few seconds, or at the next click.

    A tooltip cannot do this. Qt closes one as soon as the mouse button is let go, and that is how a drag ends."""

    _WIDEST = 320
    _GAP = 6
    _STAYS_MS = 7000

    def __init__(self, view: PdfView) -> None:
        super().__init__(view.viewport())
        self._view = view
        self._place: tuple[int, Box] | None = None
        self.setPalette(QToolTip.palette())
        self.setAutoFillBackground(True)
        self.setFrameShape(QFrame.Shape.Box)
        self.setMargin(6)
        self.setWordWrap(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self._STAYS_MS)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_beside(self, text: str, page: int, box: Box) -> None:
        self._place = (page, box)
        self.setText(text)
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start()

    def reposition(self) -> None:
        """Stay beside the place after a scroll: below it, or above it where there is no room below."""
        if self._place is None:
            return
        page, box = self._place
        self.setWordWrap(False)
        width = min(self.sizeHint().width(), self._WIDEST)
        self.setWordWrap(True)
        self.resize(width, self.heightForWidth(width))
        there = self._view.mapFromScene(self._view.scene_rect_for_box(page, box)).boundingRect()
        room = self._view.viewport().rect()
        top = there.bottom() + self._GAP
        if top + self.height() > room.bottom():
            top = there.top() - self._GAP - self.height()
        self.move(max(room.left(), min(there.left(), room.right() - width)),
                  max(room.top(), min(top, room.bottom() - self.height())))
