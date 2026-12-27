"""What Find and Redact found in a window's document, and its shapes over the pages (M216.4).

The search is the core's (:mod:`klarpdf.model.reports`): the matches that can get a mark, the places that it can only
report, and what the options leave out. This runs it, keeps what it finds, and knows which of it lies under a mark.
:mod:`ui.redact_panel` shows it.

**It reads one page at a time**, from page 1, each time the window's event loop runs, as the find bar's search does
(M205.3). So the window can be used while it reads. It reads each page as the reader sees it, less the marks for
redaction: a second search finds what is under a mark of the first one.

**It is about the document as it was when the search started.** After any change to it, what was found may not be true
any more, so it is forgotten. A mark for redaction that comes or goes is no such change.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QAbstractGraphicsShapeItem

from klarpdf.model.page_edits import Redaction
from klarpdf.model.page_letters import union
from klarpdf.model.redaction_marks import Mark, Outlines
from viewer import search
from viewer.edited_page import edited_page
from viewer.page_shapes import shape_item
from viewer.redacting import as_edit

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterable

    from klarpdf.model.reports import Finds, RedactionSearch, Report
    from klarpdf.model.virtual_document import State
    from viewer.pdf_view import PdfView

_OUTLINE = QColor(142, 36, 170)   # around a report
#: Below the marks for redaction, which hide what they are over, and above everything else on the page.
_Z = 8.4


@dataclass(eq=False)
class Place:
    """A match or a report."""

    #: Its page, counted from 0. ``None`` for the whole file.
    page: int | None
    #: The mark that a match can get, or what is only reported.
    found: Mark | Report
    #: A mark lies over all of it.
    marked: bool = False
    #: The reader wants a mark on it. Only for a match.
    ticked: bool = True


class RedactFinds:
    """What the last search of Find and Redact found in the document of ``view``."""

    def __init__(self, view: PdfView) -> None:
        self._view = view
        #: Called when there is something new: a page was read, a mark came or went, or all is forgotten.
        self.on_change: Callable[[], None] = lambda: None
        self._steps = QTimer(view)   # the view's own, so it stops when the view is destroyed
        self._steps.setInterval(0)
        self._steps.timeout.connect(self._step)
        self._forget()

    def _forget(self) -> None:
        self._steps.stop()
        self.matches: list[Place] = []
        self.reports: list[Place] = []
        #: The words of each place that only the options leave out.
        self.left_out: list[tuple[str, ...]] = []
        #: The pages that the second check could not read, counted from 0.
        self.not_checked: list[int] = []
        #: There is a search, and what is above is what it found so far.
        self.searched = False
        #: What was found is forgotten because the document changed.
        self.outdated = False
        self._search: RedactionSearch | None = None   # while it has something left to read
        self._next = 0   # the page to read next
        self._document: State | None = None
        self._marks: dict[int, tuple[Redaction, ...]] = {}   # those on each page, when they were last looked at
        self._current: Place | None = None
        self._items: dict[Place, list[QAbstractGraphicsShapeItem]] = {}

    def clear(self) -> None:
        """Forget what was found, and take its shapes off the pages."""
        self._remove_items()
        self._forget()

    # ---- the search ------------------------------------------------------------------

    def search(self, words: str, *, match_case: bool, whole_words: bool) -> None:
        """Look for ``words`` in the document as it is now."""
        from klarpdf.model.reports import RedactionSearch  # it takes 15 ms to load, which only a search needs

        self.clear()
        vdoc = self._view._vdoc
        self._search = RedactionSearch(vdoc, words, match_case=match_case, whole_words=whole_words)
        self._document = vdoc.without_redactions().snapshot()
        self.searched = True
        if search.SEARCH_IN_STEPS:
            self._steps.start()
        else:
            while self._search is not None:
                self._step()

    def is_running(self) -> bool:
        return self._search is not None

    def _step(self) -> None:
        """Read the next page, or what belongs to no page, which comes last."""
        if self._search is None:
            self._steps.stop()
            return
        page = self._next
        if page < self._view._vdoc.page_count:
            self._add(page, self._search.on_page(page, edited_page(self._view, page, with_redactions=False)))
            self._next += 1   # after it was read: a search that fails never says that it is done
        else:
            self._add(page, self._search.in_file())
            self._search = None
            self._steps.stop()
        self.on_change()

    def _add(self, page: int, finds: Finds) -> None:
        assert self._search is not None
        matches = [Place(page, mark) for mark in finds.marks]
        reports = [Place(report.page, report) for report in finds.reports]
        self.matches += matches
        self.reports += reports
        self.left_out += finds.left_out
        self.not_checked = self._search.not_checked
        if page < self._view._vdoc.page_count:
            self._compare_with_marks(page, [*matches, *reports])
        self._paint([*matches, *reports])

    # ---- the marks ------------------------------------------------------------------

    def edits(self) -> dict[int, list[Redaction]]:
        """A mark for each match that is ticked and has none, by page."""
        edits: dict[int, list[Redaction]] = defaultdict(list)
        for match in self.matches:
            if match.ticked and not match.marked:
                assert match.page is not None and isinstance(match.found, Mark)
                edits[match.page].append(as_edit(match.found))
        return edits

    def document_changed(self) -> None:
        """Call this after every change to the document, and after Undo."""
        if not self.searched:
            return
        vdoc = self._view._vdoc
        if vdoc.without_redactions().snapshot() != self._document:
            self.clear()
            self.outdated = True
        else:
            on_page: dict[int | None, list[Place]] = defaultdict(list)
            for place in (*self.matches, *self.reports):
                on_page[place.page].append(place)
            for page, marks in self._marks.items():
                if self._marks_on(page) != marks:
                    self._compare_with_marks(page, on_page[page])
        self.on_change()

    def file_reloaded(self) -> None:
        """The file was read again, so what was found belongs to a document that is gone."""
        if self.searched:
            self.clear()
            self.outdated = True
            self.on_change()

    def _marks_on(self, page: int) -> tuple[Redaction, ...]:
        return tuple(edit for edit in self._view._vdoc.ordered[page].annotations if isinstance(edit, Redaction))

    def _compare_with_marks(self, page: int, places: Iterable[Place]) -> None:
        """See which of ``places``, all those on ``page``, lie under a mark."""
        self._marks[page] = self._marks_on(page)
        marks = Outlines(shape for mark in self._marks[page] for shape in mark.shapes)
        for place in places:
            place.marked = bool(place.found.outlines) and all(map(marks.any_around, place.found.outlines))

    # ---- on the pages ------------------------------------------------------------------

    def go_to(self, place: Place) -> None:
        """Show ``place``, and make it the current one."""
        before, self._current = self._current, place
        for one in (before, place):
            if one is not None:
                self._colour(one)
        if place.page is None:
            return
        if place.found.outlines:
            box = union((x, y, x, y) for x, y in place.found.outlines[0])
            self._view.ensure_box_visible(place.page, self._view.clamp_to_page(place.page, box))
        else:
            self._view.goto_page(place.page)

    def repaint(self) -> None:
        """Put the shapes on the pages again, after the pages were laid out."""
        self._remove_items()
        self._paint([*self.matches, *self.reports])

    def _paint(self, places: Iterable[Place]) -> None:
        for place in places:
            if place.page is None:
                continue
            shapes = [shape_item(self._view, place.page, outline) for outline in place.found.outlines]
            self._items[place] = [item for item in shapes if item is not None]
            self._colour(place)
            for item in self._items[place]:
                item.setZValue(_Z)
                self._view.scene().addItem(item)

    def _colour(self, place: Place) -> None:
        """A match is filled, as in the find bar, and a report has a line around it. The current one stands out."""
        is_match, current = isinstance(place.found, Mark), place is self._current
        pen = QPen(Qt.PenStyle.NoPen) if is_match else QPen(_OUTLINE, 3 if current else 1.5)
        pen.setCosmetic(True)   # as wide at every zoom
        for item in self._items.get(place, ()):
            item.setPen(pen)
            if is_match:
                item.setBrush(search.CURRENT if current else search.HIT)

    def _remove_items(self) -> None:
        scene = self._view.scene()
        for items in self._items.values():
            for item in items:
                try:
                    if item.scene() is scene:
                        scene.removeItem(item)
                except RuntimeError:
                    pass   # the scene was cleared to be laid out again, and the item went with it
        self._items = {}
