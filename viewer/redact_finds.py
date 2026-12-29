"""What Find and Redact found in a window's document, and its shapes over the pages (M216.4, M216.9).

The search is the core's (:mod:`klarpdf.model.reports`): the matches that can get a mark, the places that it can only
report, and what the options leave out. This runs it, keeps what each search found, and knows which of it lies under a
mark. :mod:`ui.redact_panel` shows it.

**It reads one page at a time**, from page 1, each time the window's event loop runs, as the find bar's search does
(M205.3). So the window can be used while it reads. It reads each page as the reader sees it, less the marks for
redaction: a second search finds what is under a mark of the first one.

**What a search found is about the document as it was then.** After any change to it, that may not be true any more, so
it is out of date, and the words are looked for again. A mark for redaction that comes or goes is no such change. A
match that the reader took the tick off gets none in the new search, if it is still at the same place.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QAbstractGraphicsShapeItem

from klarpdf.model.page_edits import Redaction, Searched
from klarpdf.model.page_letters import box_outline, union
from klarpdf.model.redaction_marks import Mark, Outlines
from viewer import search
from viewer.edited_page import edited_page
from viewer.page_shapes import shape_item
from viewer.redacting import as_edit

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterable

    from klarpdf.model.page_parts import PageParts
    from klarpdf.model.reports import Report
    from klarpdf.model.tuples import Box, Quad
    from klarpdf.model.virtual_document import PageRef, State, VirtualDocument
    from viewer.pdf_view import PdfView
    from viewer.redact_marks import Made

_OUTLINE = QColor(142, 36, 170)   # around a report, and around the place that the reader went to
#: Below the marks for redaction, which hide what they are over, and above everything else on the page.
_Z = 8.4
#: Above those marks: the outline around the one that the reader went to.
_Z_ON_A_MARK = 8.6


class LeftWhole(NamedTuple):
    """A drawn shape that crosses the edge of a mark. KlarPDF cannot cut one, so all of it is still there."""

    box: Box

    @property
    def outlines(self) -> tuple[Quad, ...]:
        return (box_outline(self.box),)


@dataclass(eq=False)
class Place:
    """A match, a report, a shape that was left whole, or a mark."""

    #: Its page, counted from 0. ``None`` for the whole file.
    page: int | None
    #: The mark that a match can get, or what is only reported, or the mark that is there.
    found: Mark | Report | LeftWhole | Made
    #: The search that found it.
    asked: Searched | None = None
    #: The words that it holds, when only the options leave it out.
    left_out: tuple[str, ...] = ()
    #: A mark of the reader's lies over all of it.
    marked: bool = False
    #: The reader wants a mark on it. Only for a match.
    ticked: bool = True


#: Where a match is: the file and the page that it is on, whether that page is shown whole, and its outlines there. It
#: stays the same when pages are moved. Remove Crop changes it on a page that its file crops.
Where = tuple[str, int, bool, "tuple[Quad, ...]"]


@dataclass(eq=False)
class Found:
    """What one search found."""

    #: The document as it was, less its marks for redaction. ``None`` when that document is gone.
    document: State | None
    matches: list[Place] = field(default_factory=list)
    reports: list[Place] = field(default_factory=list)
    #: What only the options leave out.
    left_out: list[Place] = field(default_factory=list)
    #: The pages that the second check could not read, counted from 0.
    not_checked: list[int] = field(default_factory=list)
    #: Every page was read.
    done: bool = False
    #: The document has changed since, or not every page was read.
    outdated: bool = False
    #: The marks on each page, when they were last compared with what is there.
    marks: dict[int, tuple[Redaction, ...]] = field(default_factory=dict)
    #: What the same search found before the document changed, until this one is done.
    before: Found | None = None
    #: Where the reader took the tick off a match, before the document changed.
    refused: frozenset[Where] = frozenset()

    def has_only_reports(self) -> bool:
        """Is there nothing to mark, and something to say? Until the search is done, as it was before."""
        known = self if self.done else self.before
        return known is not None and bool(known.reports) and not known.matches


class Look:
    """One search through a document, a page at a time. ``parts`` gives a page as the reader sees it, when that is not
    as the file has it."""

    def __init__(self, vdoc: VirtualDocument, asked: Searched,
                 parts: Callable[[int], PageParts | None] = lambda _page: None, before: Found | None = None) -> None:
        """``before``: what the same search found before the document changed."""
        from klarpdf.model.reports import RedactionSearch  # it takes 15 ms to load, which only a search needs

        self.found = Found(vdoc.without_redactions().snapshot())
        if before is not None:
            self.found.before = before if before.done else before.before
            self.found.refused = _refused(before)
        self._vdoc = vdoc
        self._asked = asked
        self._pages = vdoc.page_count
        self._parts = parts
        self._search = RedactionSearch(vdoc, asked.words, match_case=asked.match_case, whole_words=asked.whole_words)
        self._next = 0   # the page to read next

    def step(self) -> None:
        """Read the next page, or what belongs to no page, which comes last."""
        found, page, asked = self.found, self._next, self._asked
        finds = self._search.on_page(page, self._parts(page)) if page < self._pages else self._search.in_file()
        found.matches += [Place(page, mark, asked, ticked=not found.refused or
                                _where(self._vdoc.ordered[page], mark) not in found.refused) for mark in finds.marks]
        found.reports += [Place(report.page, report, asked) for report in finds.reports]
        found.left_out += [Place(page if isinstance(left.found, Mark) else left.found.page, left.found, asked,
                                 left.words) for left in finds.left_out]
        found.not_checked = self._search.not_checked
        self._next += 1   # after it was read: a search that fails never says that it is done
        found.done = page == self._pages
        if found.done:
            found.before = None


def _where(ref: PageRef, mark: Mark) -> Where:
    return ref.source_id, ref.source_page_index, ref.uncropped, mark.outlines


def _refused(found: Found) -> frozenset[Where]:
    """Where the reader took the tick off, in this search or before it. A match that was not found this time, such as
    one that a crop cut off, can come back with Undo."""
    if found.document is None:
        return found.refused   # its pages are gone
    pages, matches = found.document[0], [match for match in found.matches if isinstance(match.found, Mark)]
    seen = {match: _where(pages[match.page or 0], match.found) for match in matches if isinstance(match.found, Mark)}
    return found.refused.difference(seen.values()) | {seen[match] for match in matches if not match.ticked}


class RedactFinds:
    """What the searches of Find and Redact found in the document of ``view``."""

    def __init__(self, view: PdfView) -> None:
        self._view = view
        #: Called when there is something new to show.
        self.on_change: Callable[[], None] = lambda: None
        self._steps = QTimer(view)   # the view's own, so it stops when the view is destroyed
        self._steps.setInterval(0)
        self._steps.timeout.connect(self._step)
        self._shown = False   # the panel is open, so its shapes are on the pages
        self._items: dict[Place, list[QAbstractGraphicsShapeItem]] = {}
        self._forget()

    def _forget(self) -> None:
        self._steps.stop()
        self._found: dict[Searched, Found] = {}   # in the order the searches were made
        #: The search whose matches the reader decides on: the last one, until they type other words.
        self.last: Searched | None = None
        #: The searches that were made again after a save.
        self.saved: tuple[Searched, ...] = ()
        #: The file of that save. Its reports are the shapes that were left whole.
        self.after_save: Found | None = None
        #: The document in which the last search could not read all pages.
        self._failed_in: State | None = None
        self._to_do: list[Searched] = []   # to look for, the first one now
        self._look: Look | None = None
        self._current: Place | None = None

    def clear(self) -> None:
        """Forget all that was found, and take its shapes off the pages."""
        self._forget()
        self._show_shapes()

    # ---- what there is ------------------------------------------------------------------

    def shown(self) -> list[Searched]:
        """The searches to speak of: the last one, each that a mark is from, each that found reports and no match, and
        those of the last save. In the order they were made."""
        also = (self.last, *self.saved, *self.searches_of(self._view._vdoc))
        return [one for one in dict.fromkeys((*self._found, *also)) if one is not None and one in also]

    def searches_of(self, vdoc: VirtualDocument) -> tuple[Searched, ...]:
        """The searches to speak of once the marks in ``vdoc`` are applied: each that a mark is from, and each that
        found reports and no match. In the order they were made. A page from another window brings its own."""
        marked = _searches_marked(vdoc)
        return tuple(dict.fromkeys((*(asked for asked, found in self._found.items() if asked in marked or
                                      found.has_only_reports()), *marked)))

    def of(self, asked: Searched | None) -> Found | None:
        """What a search found, if it was made in this window."""
        return self._found.get(asked) if asked is not None else None

    def up_to_date(self, asked: Searched | None) -> Found | None:
        """What a search found, if the document is still the same. After Undo, it can be so again."""
        found = self.of(asked)
        return found if found is not None and not found.outdated else None

    def is_running(self) -> bool:
        return bool(self._to_do)

    def is_outdated(self) -> bool:
        """The document has changed since one of the searches, or its words were not looked for in this window."""
        return any(found is None or found.outdated for found in map(self.of, self.shown()))

    def has_failed(self) -> bool:
        """The last search could not read all pages, and no other has begun since."""
        return self._failed_in is not None and self.is_outdated()

    # ---- the search ------------------------------------------------------------------

    def search(self, asked: Searched) -> None:
        """Look for the words in the document as it is now, and for those of each other search that is out of date."""
        marked = _searches_marked(self._view._vdoc)
        for other in [one for one in self._found if one.words == asked.words and (one == asked or one not in marked)]:
            del self._found[other]   # the same words, also with other options: this search takes its place
        self.last = asked
        self._start([asked, *(one for one in self._out_of_date() if one != asked)])

    def look_again(self) -> None:
        """Make each search again that is out of date."""
        self._start(self._out_of_date())

    def is_behind(self) -> bool:
        """The document changed, and nothing looks for the words again yet. Not after a search that failed: it would
        fail again, so the reader decides about that."""
        return not self._to_do and self._failed_in is None and self.is_outdated()

    def _out_of_date(self) -> list[Searched]:
        """The last search first, because the reader looks at that one."""
        found = {one: self.of(one) for one in self.shown()}
        return sorted((one for one, there in found.items() if there is None or there.outdated),
                      key=lambda one: one != self.last)

    def leave(self) -> None:
        """The reader types other words, so the last search is behind them."""
        if self.last is not None:
            self._stop()
            self.last = self._current = None
            self._show_shapes()

    def _start(self, searches: list[Searched]) -> None:
        self._failed_in = None
        self._current = self._look = None
        self._to_do = searches
        self._begin_next()
        self._show_shapes()
        if search.SEARCH_IN_STEPS:
            self._steps.start()
        else:
            while self._to_do:
                self._step()

    def _begin_next(self) -> None:
        """Begin the next search. From now on, there is only what this one finds."""
        if self._to_do:
            asked = self._to_do[0]
            self._look = Look(self._view._vdoc, asked, self._as_seen, self.of(asked))
            self._found[asked] = self._look.found

    def _stop(self) -> None:
        """Stop reading. What a search found so far is not all, so it is out of date."""
        self._steps.stop()
        if self._look is not None:
            self._look.found.outdated = True
        self._to_do, self._look = [], None

    def _step(self) -> None:
        """Read one more page."""
        if self._look is None:
            self._steps.stop()
            return
        found = self._look.found
        try:
            self._look.step()
        except Exception:
            self._failed_in = found.document
            self._stop()
            self.on_change()
            raise
        self._compare_with_marks(found)
        if found.done:
            del self._to_do[0]
            self._look = None
            self._begin_next()
        self._show_shapes()
        self.on_change()

    def _as_seen(self, page: int) -> PageParts:
        return edited_page(self._view, page, with_redactions=False)

    # ---- the document changed ------------------------------------------------------------------

    def document_changed(self) -> None:
        """Call this after every change to the document, and after Undo."""
        self._current = None   # its mark can be gone
        if self._found or self.after_save is not None:
            now = self._view._vdoc.without_redactions().snapshot()
            if self._look is not None and self._look.found.document != now:
                self._stop()
            if self._failed_in != now:
                self._failed_in = None
            if self.after_save is not None:
                self.after_save.outdated = self.after_save.document != now
            for found in self._found.values():
                found.outdated = found.document != now or not found.done and self._look is None
                if not found.outdated:
                    self._compare_with_marks(found)
        self._show_shapes()

    def file_reloaded(self) -> None:
        """The file was read again, so what was found belongs to a document that is gone."""
        self._stop()
        self.after_save = self._failed_in = None
        for found in self._found.values():
            found.refused = _refused(found)
            found.document, found.outdated = None, True
        self._current = None
        self._show_shapes()

    def show_saved(self, searches: tuple[Searched, ...], left_whole: Iterable[tuple[int, Box]]) -> None:
        """The marks were applied. Look for the same words again, in the new file."""
        self._forget()
        self.saved = searches
        self.after_save = Found(self._view._vdoc.without_redactions().snapshot(), done=True,
                                reports=[Place(page, LeftWhole(box)) for page, box in left_whole])
        self._start(list(searches))

    # ---- the marks ------------------------------------------------------------------

    def to_mark(self) -> list[Place]:
        """The matches that Mark for Redaction puts a mark on."""
        found = self.of(self.last)
        return [match for match in found.matches if match.ticked and not match.marked] if found is not None else []

    def _compare_with_marks(self, found: Found) -> None:
        """See which places lie under a mark, on each page where the marks are not those of the last time."""
        on_page: dict[int, list[Place]] = defaultdict(list)
        for place in (*found.matches, *found.reports, *found.left_out):
            if place.page is not None:
                on_page[place.page].append(place)
        for page, places in on_page.items():
            marks = tuple(edit for edit in self._view._vdoc.ordered[page].annotations if isinstance(edit, Redaction))
            if found.marks.get(page) == marks:
                continue
            found.marks[page] = marks
            outlines = Outlines(shape for mark in marks for shape in mark.shapes)
            for place in places:
                place.marked = bool(place.found.outlines) and all(map(outlines.any_around, place.found.outlines))

    # ---- on the pages ------------------------------------------------------------------

    def show(self, shown: bool) -> None:
        """Put the shapes on the pages, or take them off. A search that is not at its end waits while they are off."""
        self._shown = shown
        if not shown:
            self._steps.stop()
        elif self._to_do:
            self._steps.start()
        self._show_shapes()

    def go_to(self, place: Place) -> None:
        """Show ``place``, and make it the current one."""
        before, self._current = self._current, place
        self._show_shapes()
        for one in (before, place):
            if one is not None:
                self._colour(one)
        if place.page is None:
            return
        if place.found.outlines:
            self._view.ensure_box_visible(place.page, union((x, y, x, y) for x, y in place.found.outlines[0]))
        else:
            self._view.goto_page(place.page)

    def repaint(self) -> None:
        """Put the shapes on the pages again, after the pages were laid out."""
        self._remove(list(self._items))
        self._show_shapes()

    def _to_show(self) -> dict[Place, None]:
        """The matches that the reader decides on, the reports, and the current place."""
        if not self._shown:
            return {}
        places: dict[Place, None] = {}
        for asked in self.shown():
            found = self.of(asked)
            if found is not None and not found.outdated:
                there = [*found.matches, *found.reports] if asked == self.last else found.reports
                places.update((place, None) for place in there if not place.marked)
        if self._current is not None:
            places[self._current] = None
        return places

    def _show_shapes(self) -> None:
        """Bring the shapes on the pages up to date."""
        places = self._to_show()
        self._remove([place for place in self._items if place not in places])
        for place in places:
            if place.page is not None and place not in self._items:
                shapes = [shape_item(self._view, place.page, outline) for outline in place.found.outlines]
                self._items[place] = [item for item in shapes if item is not None]
                self._colour(place)
                for item in self._items[place]:
                    self._view.scene().addItem(item)

    def _colour(self, place: Place) -> None:
        """A match to decide on is filled, as in the find bar. All else has a line around it. The current one stands
        out."""
        current = place is self._current
        filled = isinstance(place.found, Mark) and place.asked == self.last and not place.left_out
        pen = QPen(Qt.PenStyle.NoPen) if filled else QPen(_OUTLINE, 3 if current else 1.5)
        pen.setCosmetic(True)   # as wide at every zoom
        for item in self._items.get(place, ()):
            item.setPen(pen)
            if filled:
                item.setBrush(search.CURRENT if current else search.HIT)
            item.setZValue(_Z_ON_A_MARK if current and not filled else _Z)

    def _remove(self, places: Iterable[Place]) -> None:
        scene = self._view.scene()
        for place in places:
            for item in self._items.pop(place):
                try:
                    if item.scene() is scene:
                        scene.removeItem(item)
                except RuntimeError:
                    pass   # the scene was cleared to be laid out again, and the item went with it


def _searches_marked(vdoc: VirtualDocument) -> dict[Searched, None]:
    """The searches that the marks in ``vdoc`` are from."""
    return dict.fromkeys(edit.search for ref in vdoc.ordered for edit in ref.annotations
                         if isinstance(edit, Redaction) and edit.search is not None)


def edits_for(places: Iterable[Place]) -> dict[int, list[Redaction]]:
    """A mark for each of ``places``, by page."""
    edits: dict[int, list[Redaction]] = defaultdict(list)
    for place in places:
        assert place.page is not None and isinstance(place.found, Mark)
        edits[place.page].append(as_edit(place.found, place.asked))
    return edits
