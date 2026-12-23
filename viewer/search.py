"""Find-in-document: highlighting + hit navigation (PLAN.md, Viewer).

:class:`SearchController` collects every hit across the document — each with a **context
snippet** (M47) — paints them, and tracks a "current" hit for next/prev navigation (wrapping),
scrolling each into view. :class:`FindBar` is the small UI (text field + Match case / Whole words
toggles (M75) + prev/next/close + List All) MainWindow shows on Ctrl+F; :class:`SearchResultsPanel`
is the M47 doc-wide hit list
(page + snippet, click-to-jump) that appears only on List All — and is the reviewable-hit-list
surface M64 (search & redact) later extends with checkboxes. What each should find is in
``docs/redaction-scope.md``.

**The matches come from the core's search**, :class:`klarpdf.model.find_text.Search` (M213), which the
bridge's ``search`` and ``redact_text`` use too. It gives each match its boxes, its line and its
label. Live typing is debounced (``SEARCH_DEBOUNCE_MS``, M78.7).

**The find bar looks through what the reader sees** (M213.3): the page's text, text boxes, stamps,
form fields and comments, with the changes not saved yet (:mod:`viewer.edited_page`). A match that is
not ordinary text on the page has a label: in the bar while it is the current one, and at the end of
its row in the list. Hidden and covered text is always found, because other programs read it (M200,
#526). A match with no letter in the part of the page a viewer shows is left out. Until M213 a
**Hidden text** box turned hidden text on (M203, #532), and text boxes and form fields were left out.

**Find and Redact looks through less, until M216**: the page's text and its stamps, as the file has
them. It marks what it finds, and no mark can remove a comment or a text box not saved yet. It keeps
the matches with no letter in view, so that they are removed too.

**A comment that holds the current match is open**, with the match marked in it. The main window
opens and closes it, whenever :attr:`SearchController.on_current` says the current match changed.

**A search reads one page at a time** (M205.3, #558). After each page the window handles any
clicks and keys that are waiting, so it stays usable while a search runs. Each page's hits are
added, painted and listed as it is read, and the count grows with them. Next and Previous act at
once on the hits found so far, as they would once the search has ended: the owner's choice
(2026-12-10). Find and Redact can mark only once every page has been read. A new search, or closing
the bar or the window, stops the one before. Not a second thread: PyMuPDF does not support one
(``docs/milestones/M152.md``).

**The find bar's search starts where the reader is** (M206). It reads the page at the top of the
view, then the pages after and before it in turn, outward. The first hit at or below the top of the
view is current. When no page after has one, the closest hit before it is. Hits stay in the order of
the document, so hits found on earlier pages go in above the current one, and its number grows.
Find and Redact reads from page 1, so its rows are only ever added at the end. All of this is the
owner's choice (2026-12-10).

**Closing the find bar keeps its hits** (M205.4). It takes their highlights off the page, and
reopening it shows them again with the same current hit, unless an edit since may have changed
them: then it searches again. A search closed before it ended stops where it is, and carries on
from there when the bar opens again. Both are the owner's choices (2026-12-10).
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QHideEvent, QKeyEvent, QPolygonF, QShowEvent
from PySide6.QtWidgets import (
    QAbstractGraphicsShapeItem,
    QCheckBox,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QWidget,
)

from klarpdf.model.find_text import Search
from klarpdf.model.form_fields import NewField
from klarpdf.model.page_parts import PageParts
from klarpdf.model.page_text import is_tilted
from viewer.edited_page import edited_page

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterable

    from klarpdf.model.find_text import Found, InComment, Label
    from klarpdf.model.page_edits import PageEdit
    from klarpdf.model.tuples import Box
    from viewer.pdf_view import PdfView

_HIT = QColor(255, 235, 59, 90)        # all matches: translucent yellow
_CURRENT = QColor(255, 138, 0, 150)    # current match: stronger orange

#: What each label means, for a row's tooltip.
_LABEL_SENTENCES: dict[Label, str] = {
    "Hidden text": "The file holds this text, but at least part of it does not show: it has the colour of what is "
                   "behind it, or it is transparent or too small.",
    "Covered text": "The file holds this text, but at least part of it is under something else on the page.",
    "Partly cut off": "The file holds this text, but the page shows only part of it.",
    "Screen-reader text": "The page shows something else here. The file gives these words to screen readers.",
    "Comment": "This is in the comment on a mark, not on the page itself.",
    "Text box": "This is in a text box.",
    "Stamp": "This is in a stamp.",
    "Form field": "This is in a form field.",
    "Cut off": "The file holds this text, but the page cuts it off.",
    "Outside the page": "The file holds this text, but it lies outside the part of the page a viewer shows.",
}
#: The labels of text the reader does not see, or not all of it, and how the count sums them up.
_UNSEEN: dict[Label, str] = {
    "Hidden text": "hidden", "Covered text": "covered", "Partly cut off": "partly cut off", "Cut off": "cut off",
    "Outside the page": "outside the page"}

#: Live search-as-you-type is coalesced over this idle gap (ms). Read at call time so tests can
#: set it to 0 for a synchronous search — see :meth:`FindBar._on_text`.
SEARCH_DEBOUNCE_MS = 250

#: A search reads one page at a time, and the window handles clicks and keys between two pages
#: (M205.3, #558). Read at call time, so the tests can turn it off: a search then reads every page
#: before :meth:`SearchController.search` returns. The same code reads each page either way.
SEARCH_IN_STEPS = True


class _Hit(NamedTuple):
    """One match, and the page it is on."""

    page_index: int
    found: Found


class _Place(NamedTuple):
    """Where a hit is, so that it can be found again in another reading of the document: the file and the page it
    comes from, its boxes, and its place in a comment."""

    page_index: int
    source_id: str
    source_page: int
    boxes: tuple[tuple[float, ...], ...]
    comment: tuple[str, int] | None

    def same_place(self, other: _Place) -> bool:
        return self[1:] == other[1:]


@dataclass
class _Run:
    """A search that has pages left to read (M205.3)."""

    keep_current: bool
    #: The hit that was current before a search run again, to find again: at the end after an edit
    #: (#553), and once its page is read after a change of option (M206.1).
    was: _Place | None
    #: The pages, in the order they are read: from page 1, or outward from the reader (M206).
    pages: list[int]
    #: The pages at the top of the view when the search started, and how far down them the top was,
    #: in points (:meth:`~viewer.pdf_view.PdfView.top_of_view`). No pages for a search from page 1.
    top_pages: range
    top: float
    #: How many of ``pages`` are read.
    read: int = 0
    #: The reader moved to a hit before the search ended, so the search leaves the current hit
    #: alone: it no longer makes the first hit current, or finds the old one again.
    moved: bool = False


def _outward(start: int, count: int) -> list[int]:
    """Pages 0 to ``count`` - 1, outward from ``start``: the page itself, the one after it, the one
    before it, the second after, and so on (M206)."""
    order = [start]
    for distance in range(1, count):
        order += [page for page in (start + distance, start - distance) if 0 <= page < count]
    return order


def _page_of(hit: _Hit) -> int:
    return hit.page_index


def _rounded(box: Box) -> tuple[float, ...]:
    """A box to compare with another reading of the same text: both give it the same numbers."""
    return tuple(round(v, 2) for v in box)


class SearchController:
    def __init__(self, view: PdfView) -> None:
        self._view = view
        self._hits: list[_Hit] = []
        self._pages: list[tuple[str, int, Box | None]] | None = []   # the pages it read (#553)
        # The marks on each page it has read so far, and the answers in the form fields then (M213.3).
        self._marks: dict[int, tuple[PageEdit, ...]] = {}
        self._answers: dict[str, object] = {}
        self._idx = -1
        # How many hits have each label, counted as they come: the find bar says it after every page (M213.3).
        self._labels: Counter[Label | None] = Counter()
        # Called when another match is current, or none is, for the main window to open the comment
        # it is in (M213.3). Called with ``False`` when it is the same match, and its page was read again.
        self.on_current: Callable[[bool], None] | None = None
        # Called with the hits taken out because their page was read again, for the list's rows (M213.3).
        self.on_dropped: Callable[[range], None] | None = None
        # Each hit's highlights, one for each line of it on the page, so a new current hit
        # changes two colours rather than painting every hit again (M205.3).
        self._items_of: list[list[QAbstractGraphicsShapeItem]] = []
        # The pages with hits, in the order they were read. The results panel adds each page's rows
        # once, at their place among those it has (M206).
        self._found_on: list[int] = []
        self._query = ""
        # What the last search looks for, and Match case and Whole words, as it ran with them (M205.4).
        self._looking_for = Search("")
        self._to_redact = False
        self._options: tuple[bool, bool] | None = None
        # The highlights are on the page. The find bar takes them off when it closes, and keeps
        # the hits to show again when it opens (M205.4).
        self._visible = True
        # A search the find bar stopped when it closed, to carry on when it opens (M205.4).
        self._paused = False
        # The pages are read one at a time, from the event loop (M205.3). The timer belongs to the
        # view, so it stops when the view is destroyed.
        self._steps = QTimer(view)
        self._steps.setInterval(0)
        self._steps.timeout.connect(self._step)
        self._run: _Run | None = None
        self._on_change: Callable[[], None] | None = None

    def search(self, query: str, case_sensitive: bool = False,
               whole_word: bool = False, to_redact: bool = False,
               keep_current: bool = False, keep_if_found: bool = False, from_view: bool = False,
               on_change: Callable[[], None] | None = None) -> int:
        """Find all matches for ``query``, one page at a time, and select the first.

        **It reads one page each time the window's event loop runs** (M205.3, #558), so the window
        handles clicks and keys between two pages. Each page's hits are added, and painted, as it
        is read, and ``on_change`` is called after each page and once at the end:
        :meth:`running` then says ``False``. A new search, or :meth:`clear`, stops the one before.
        Returns the number of hits found so far: all of them when :data:`SEARCH_IN_STEPS` is off,
        as in the tests.

        The query is one phrase: its words together, in order (M211). ``whole_word`` off, either
        end may sit inside a longer word, so "fast car" finds "superfast cars". On, neither may.
        ``case_sensitive`` keeps the matches with the same capitals.

        ``to_redact`` is Find and Redact's search (the module's docstring): only the page's text and its
        stamps, as the file has them, and the matches with no letter in view too.

        ``keep_current`` is for a search run again after an edit (#553): the view stays where it is,
        and the hit that was current stays current if it is still found (:meth:`_find_again`).
        Otherwise there is no current hit, and Next and Previous start from the page in view. The
        owner's choice (2026-12-09), after the first version made the first hit on or after that
        page current without showing it, so the first Next passed it (TC-054 P1). Without
        ``keep_current``, the first hit is current and is brought into view.

        ``keep_if_found`` is for a find option ticked or unticked (M206.1): the current hit stays
        current if it is still found, and the view stays where it is. If it is not, the first hit is
        current, as without it.

        ``from_view`` reads the pages outward from the top of the view, and the first hit is the
        one nearest the reader (M206, :meth:`_choose_first`). Without it, the pages are read from
        page 1, and the first hit is the first in the document.
        """
        was = self._current_hit() if keep_current or keep_if_found else None
        self._steps.stop()
        self._run = None
        self._query = query or ""
        self._forget_hits()
        self._pages = self._page_keys()
        self._answers = self._view._vdoc.form_values
        self._on_change = on_change
        self._options = (case_sensitive, whole_word)
        self._to_redact = to_redact
        self._visible = True
        self._paused = False
        self._looking_for = Search(self._query, match_case=case_sensitive, whole_words=whole_word)
        if not self._looking_for:   # an empty query matches nothing (#537)
            self._done()
            return 0
        top_pages, top = self._view.top_of_view() if from_view else (range(0), 0.0)
        count = self._view._vdoc.page_count
        pages = _outward(top_pages.start, count) if top_pages else list(range(count))
        self._run = _Run(keep_current, was, pages, top_pages, top)
        self._read_on()
        return len(self._hits)

    def _forget_hits(self) -> None:
        self._clear_items()
        self._hits = []
        self._labels.clear()
        self._items_of = []
        self._found_on = []
        self._marks = {}
        self._idx = -1
        self._current_changed()

    def _read_on(self) -> None:
        """Read the pages left: one each time the event loop runs, or all of them now when
        :data:`SEARCH_IN_STEPS` is off."""
        if SEARCH_IN_STEPS:
            self._steps.start()
        else:
            while self._run is not None:
                self._step()

    def running(self) -> bool:
        """Has the search pages left to read? (M205.3)"""
        return self._run is not None

    def holds(self, query: str, case_sensitive: bool, whole_word: bool) -> bool:
        """Are the hits the answer to this search, as it would run now? (M205.4)

        Yes when the last search was for the same query with the same options, read every page or
        was stopped when the find bar closed, and nothing since has changed which pages there are: no
        page added, removed, moved or cropped, and the file not read again (:meth:`pages_changed`). A
        rotation changes no hit (#553). What a mark changes, :meth:`catch_up` puts right.
        """
        if (self._run is not None and not self._paused) or not self._query or self._to_redact:
            return False
        return (query == self._query and self._options == (case_sensitive, whole_word)
                and not self.pages_changed())

    def hide_highlights(self) -> None:
        """Take the highlights off the page, and keep the hits and the current one, for the find
        bar to show again (M205.4). A search with pages left to read stops where it is, and
        carries on from there when the bar opens again: the owner's choice (2026-12-10)."""
        self._steps.stop()
        self._paused = self._run is not None
        self._visible = False
        self._clear_items()
        self._current_changed()

    def show_highlights(self) -> None:
        """Put the highlights of the kept hits back on the page, and carry on with a search the
        find bar stopped when it closed (M205.4)."""
        self._visible = True
        self.repaint()
        if self._paused:
            self._paused = False
            self._read_on()

    def _step(self) -> None:
        """Read the next page, add its hits, and say so to the caller."""
        run = self._run
        if run is None:
            self._steps.stop()
            return
        if run.read < len(run.pages):
            page_index = run.pages[run.read]
            run.read += 1
            new = self._read_page(page_index) if page_index < self._view._vdoc.page_count else range(0)
            self._paint(new)
            if self._idx < 0 and not run.keep_current and not run.moved:
                self._choose_first(run, new)
        if run.read >= len(run.pages):
            self._done()
            return
        self._changed()

    def _choose_first(self, run: _Run, new: range) -> None:
        """Make the hit nearest the reader current and show it, once it is known (M206).

        It is the first hit at or below the top of the view when the search started. The pages from
        there on are read in order, so it is the first such hit found: one of ``new``, the hits of
        the page just read. When those pages are all read and have none, it is the closest hit
        before the top: the last of those found. A search from page 1 has every hit after its top,
        so its first hit is the first in the document.

        With an old hit to keep if it is found again (M206.1), nothing is chosen until its page has
        been read. If it is gone, the choice is made among all the hits found by then.
        """
        if run.was is not None:
            if run.was[0] in run.pages[run.read:]:
                return
            kept, run.was = self._find_again(run.was), None
            if kept >= 0:
                self._set_current(kept)
                return
            new = range(len(self._hits))
        first = next((i for i in new if self._is_after_top(run, i)), -1)
        if first < 0 and self._hits and self._view._vdoc.page_count - 1 in run.pages[:run.read]:
            first = len(self._hits) - 1
        if first >= 0:
            self._set_current(first, reveal=True)

    def _is_after_top(self, run: _Run, index: int) -> bool:
        """Does hit ``index`` start at or below the top of the view the search started from?"""
        page_index, found = self._hits[index]
        if page_index not in run.top_pages:
            return page_index >= run.top_pages.stop
        box = self._view.clamp_to_page(page_index, found.boxes[0])   # where the view goes to show it
        down = self._view.scene_rect_for_box(page_index, box).top() - self._view.page_scene_rect(page_index).top()
        return down / self._view.scene_scale >= run.top

    def _read_page(self, page_index: int) -> range:
        """Put the hits on page ``page_index`` at their place among those found, in reading order,
        and return where they are."""
        ref = self._view._vdoc.ordered[page_index]
        self._marks[page_index] = ref.annotations
        if self._to_redact:
            page = self._view._vdoc.sources[ref.source_id][ref.source_page_index]
            parts = PageParts(page, searched=("page", "stamp", "mark"))
        else:
            parts = edited_page(self._view, page_index)
        # A crop not yet saved shows less of the page than the file does (M48).
        hits = [_Hit(page_index, found) for found in self._looking_for.among(parts, ref.crop_override)
                if found.in_view or self._to_redact]
        old = self.hits_on(page_index)
        if hits == self._hits[old.start:old.stop]:   # none, or a page read again that finds the same
            return range(0)
        was = self._current_hit() if self._idx in old else None
        self._drop(page_index, old)
        at = old.start
        self._hits[at:at] = hits
        self._labels.update(hit.found.label for hit in hits)
        self._items_of[at:at] = [[] for _ in hits]
        if hits:
            self._found_on.append(page_index)
        if self._idx >= at:   # the current hit stays the same one, and its number goes up (M206)
            self._idx += len(hits)
        if was is not None:
            self._idx = self._find_again(was)
            if self._run is not None:
                self._run.moved = True   # if it is gone, the search does not go to another
            self._current_changed(moved=self._idx < 0)
        return range(at, at + len(hits))

    def _drop(self, page_index: int, gone: range) -> None:
        """Take ``gone``, the hits of page ``page_index``, out, and their highlights off the page. If the current
        hit is one of them, none is current."""
        if not gone:
            return
        self._remove_items(item for i in gone for item in self._items_of[i])
        self._labels.subtract(hit.found.label for hit in self._hits[gone.start:gone.stop])
        del self._hits[gone.start:gone.stop], self._items_of[gone.start:gone.stop]
        self._found_on.remove(page_index)
        if self._idx in gone:
            self._idx = -1
        elif self._idx >= gone.stop:
            self._idx -= len(gone)
        if self.on_dropped is not None:
            self.on_dropped(gone)

    def catch_up(self, on_change: Callable[[], None]) -> None:
        """Read again each page whose marks or form fields were changed since it was read (M213.3).

        A text box, a note, a filled field and what covers a word are all searched, so an edit to one can
        change the hits, and Undo can change them back. A page keeps its hits until it is read, and after that if
        they are the same. The current hit stays current if it is still there. The first page is read at once,
        so an edit to one page never says "Searching…". The rest are read as a search reads them, as an edit can
        change every page of a long document: a watermark does.
        """
        vdoc = self._view._vdoc
        changed = {index for index, marks in self._marks.items() if vdoc.ordered[index].annotations is not marks}
        if vdoc.form_values != self._answers:
            self._answers = vdoc.form_values
            changed |= {index for index in self._marks if self._has_fields(index)}
        if not changed or self._to_redact:
            return
        if self._run is not None:
            left = self._run.pages[self._run.read:]
            self._run.pages += sorted(changed.difference(left))
            return
        self._on_change = on_change
        self._run = _Run(False, None, sorted(changed), range(0), 0.0, moved=True)
        self._step()
        if self._run is not None:
            self._read_on()

    def _has_fields(self, page_index: int) -> bool:
        """Is there a form field on page ``page_index``, in the file or placed on it since?"""
        ref = self._view._vdoc.ordered[page_index]
        page = self._view._vdoc.sources[ref.source_id][ref.source_page_index]
        return page.first_widget is not None or any(isinstance(mark, NewField) for mark in ref.annotations)

    def _done(self) -> None:
        """The search has read every page: find the old current hit again, and say so to the
        caller."""
        run = self._run
        self._run = None
        self._steps.stop()
        if run is not None and run.keep_current and not run.moved:
            self._set_current(self._find_again(run.was))
        self._changed()
        self._on_change = None

    def _changed(self) -> None:
        if self._on_change is not None:
            self._on_change()

    def _current_hit(self) -> _Place | None:
        """Where the current hit is: what :meth:`_find_again` looks for. ``None`` with no current hit,
        or after the file was read again, when the same place may hold other text."""
        return self._place(self._hits[self._idx]) if self._idx >= 0 and self._pages is not None else None

    def _place(self, hit: _Hit) -> _Place:
        assert self._pages is not None
        source_id, source_page, _crop = self._pages[hit.page_index]
        comment = hit.found.comment
        return _Place(hit.page_index, source_id, source_page, tuple(_rounded(box) for box in hit.found.boxes),
                      (comment.mark_id, comment.start) if comment else None)

    def _find_again(self, was: _Place | None) -> int:
        """The index of the hit at the same place on the same page of the same file as ``was``, or
        -1. Compared, not guessed: a page keeps its file and page through every edit, and its text
        does not move. The one nearest the old place wins when a page appears twice."""
        if was is None or self._pages is None:
            return -1
        found = [i for i, hit in enumerate(self._hits)
                 if self._pages[hit.page_index][:2] == (was.source_id, was.source_page)
                 and self._place(hit).same_place(was)]
        return min(found, key=lambda i: abs(self._hits[i].page_index - was.page_index), default=-1)

    def _page_keys(self) -> list[tuple[str, int, Box | None]]:
        """Each page as the file it comes from, its page in that file, and its crop."""
        return [(ref.source_id, ref.source_page_index, ref.crop_override)
                for ref in self._view._vdoc.ordered]

    def pages_changed(self) -> bool:
        """Do the pages differ from those the last search read? (#553)

        A page added, removed or moved changes which page a hit is on, and a crop changes which
        hits the page shows. A rotation changes neither: a hit is kept as its page and its box on
        the unturned page, and the view turns the box when it draws it. So after a rotation the
        hits stay, and the current one with them.
        """
        return bool(self._query) and self._pages != self._page_keys()

    def file_reloaded(self) -> None:
        """The file was read again, as Revert and a save with redactions do, so its text may
        differ on the same pages. The next :meth:`pages_changed` says yes, once (#553)."""
        self._pages = None

    def hits(self, at: range | None = None) -> list[tuple[int, tuple[Box, ...], str]]:
        """Every hit as ``(page_index, boxes, snippet)`` in document order (M47 results panel), or those ``at``
        some places among them.

        ``boxes`` is a tuple of one box per line the match occupies — normally one, and two when
        the match wraps a line break. It is a *match*, not a rectangle: the count, next/prev and
        the results panel all speak in occurrences.
        """
        hits = self._hits if at is None else self._hits[at.start:at.stop]
        return [(page_index, found.boxes, found.snippet) for page_index, found in hits]

    def found_on(self) -> list[int]:
        """The pages with hits, in the order they were read: a caller that keeps how many it has
        seen knows which are new (M205.3, M206)."""
        return list(self._found_on)

    def hits_on(self, page_index: int) -> range:
        """Where the hits of page ``page_index`` are among :meth:`hits`."""
        return range(bisect_left(self._hits, page_index, key=_page_of),
                     bisect_right(self._hits, page_index, key=_page_of))

    def label(self, index: int) -> Label | None:
        """What hit ``index`` is labelled, or ``None`` for ordinary text the reader can see."""
        return self._hits[index].found.label if 0 <= index < len(self._hits) else None

    def unseen_summary(self) -> str:
        """How many hits the reader does not see, or not all of, in a few words: ``2 hidden, 1 covered``.
        Empty when there are none (M200)."""
        return ", ".join(f"{self._labels[label]} {words}" for label, words in _UNSEEN.items() if self._labels[label])

    def current_comment(self) -> tuple[int, InComment] | None:
        """The page and the comment the current hit is in, if it is in one and the hits are on the page."""
        if self._idx < 0 or not self._visible:
            return None
        page_index, found = self._hits[self._idx]
        return (page_index, found.comment) if found.comment else None

    def position(self) -> tuple[int, int]:
        """``(current_index, total)`` — current is -1 when there are no hits, and after a search
        run again lost the current one (:meth:`search`'s ``keep_current``)."""
        return self._idx, len(self._hits)

    def goto(self, index: int) -> None:
        """Make hit ``index`` current and scroll it into view (M47 click-to-jump)."""
        if 0 <= index < len(self._hits):
            self._go(index)

    def next(self) -> None:
        """The hit after the current one, wrapping to the first. With none current, the first on
        or after the page in view, so nothing on or after it is passed (M203).

        While the search runs, it acts on the hits found so far, at once, as it would once the
        search has ended (M205.3, the owner's choice, 2026-12-10). After the last hit found so far,
        it wraps to the first. Before the first is found, it does nothing. A first version waited
        for a hit not found yet, and lost or merged presses (TC-056 P3).

        With the highlights off the page, as the closed find bar keeps its hits (M205.4), it does
        nothing: Find Next would move through hits the reader cannot see.
        """
        if self._hits and self._visible:
            if self._idx < 0:
                page = self._view.current_page
                self._go(next((i for i, hit in enumerate(self._hits) if hit.page_index >= page), 0))
            else:
                self._go((self._idx + 1) % len(self._hits))

    def prev(self) -> None:
        """The hit before the current one, wrapping to the last. With none current, the last
        before the page in view. While the search runs, it acts on the hits found so far, as
        :meth:`next` does: from the first hit, it goes to the last hit found so far. With the
        highlights off the page, it does nothing (M205.4)."""
        if self._hits and self._visible:
            if self._idx < 0:
                page = self._view.current_page
                before = [i for i, hit in enumerate(self._hits) if hit.page_index < page]
                self._go(before[-1] if before else len(self._hits) - 1)
            else:
                self._go((self._idx - 1) % len(self._hits))

    def _go(self, index: int) -> None:
        """Make hit ``index`` current and show it. A search still running then leaves the current
        hit alone: it no longer makes its first hit current, or finds the old one again."""
        if self._run is not None:
            self._run.moved = True
        self._set_current(index, reveal=True)

    def _set_current(self, index: int, *, reveal: bool = False) -> None:
        """Make hit ``index`` current, or none with -1, and change the colour of the two hits
        whose colour changes. Painting every hit again took half a second for each Next with
        15,474 hits, and as long at the end of a search (M205.3). ``reveal`` brings it into view."""
        old, self._idx = self._idx, index
        try:
            for i, colour in ((old, _HIT), (index, _CURRENT)):
                for item in self._items_of[i] if i >= 0 else []:
                    item.setBrush(QBrush(colour))
        except RuntimeError:   # a scene rebuilt without its highlights painted again
            self.repaint()
        if reveal:
            page_index, found = self._hits[index]
            # A wrapped match starts on line 1. A match outside the page is brought to the page's edge
            # nearest it, rather than to the gap or the next page (M200).
            self._view.ensure_box_visible(page_index, self._view.clamp_to_page(page_index, found.boxes[0]))
        self._current_changed()

    def _current_changed(self, *, moved: bool = True) -> None:
        if self.on_current is not None:
            self.on_current(moved)

    def clear(self) -> None:
        self._steps.stop()
        self._run = None
        self._on_change = None
        self._query = ""
        self._options = None
        self._visible = True
        self._paused = False
        self._pages = []
        self._forget_hits()

    @property
    def _items(self) -> list[QAbstractGraphicsShapeItem]:
        """Every highlight on the page, in the order of the hits."""
        return [item for items in self._items_of for item in items]

    def _clear_items(self) -> None:
        self._remove_items(self._items)
        self._items_of = [[] for _ in self._hits]

    def _remove_items(self, items: Iterable[QAbstractGraphicsShapeItem]) -> None:
        scene = self._view.scene()
        for item in items:
            try:
                if item.scene() is scene:
                    scene.removeItem(item)
            except RuntimeError:
                pass  # already destroyed by scene.clear() during a rebuild

    def repaint(self) -> None:
        self._clear_items()
        self._paint(range(len(self._hits)))

    def _paint(self, indices: range) -> None:
        """Paint the hits at ``indices``. A running search paints only the hits each page adds, so
        the work does not grow with every page it reads (M205.3). Nothing is painted while the find
        bar keeps the hits closed (M205.4)."""
        if not self._visible:
            return
        scene = self._view.scene()
        page_count = len(self._view._pages)
        for i in indices:
            page_index, found = self._hits[i]
            if page_index >= page_count:
                continue  # a structural edit shrank the doc; these stale hits are about to be cleared
            for box, outline in zip(found.boxes, found.outlines, strict=True):   # one per line
                # Only the part on the page: a match outside it must not paint the gap or the
                # next page (M200).
                page_rect = self._view.page_scene_rect(page_index)
                item: QAbstractGraphicsShapeItem
                if is_tilted(outline, box):
                    # A word drawn at an angle: its upright box covers the text around it, and its
                    # outline covers only its letters (M208.2, #573).
                    ul, ur, ll, lr = outline
                    shape = QPolygonF([self._view.scene_point_for(page_index, corner)
                                       for corner in (ul, ur, lr, ll)])
                    if not page_rect.contains(shape.boundingRect()):
                        shape = shape.intersected(QPolygonF(page_rect))
                    if shape.isEmpty():
                        continue
                    item = QGraphicsPolygonItem(shape)
                else:
                    rect = self._view.scene_rect_for_box(page_index, box).intersected(page_rect)
                    if rect.isEmpty():
                        continue
                    item = QGraphicsRectItem(rect)
                item.setBrush(QBrush(_CURRENT if i == self._idx else _HIT))
                item.setPen(QColor(0, 0, 0, 0))
                item.setZValue(9)
                scene.addItem(item)
                self._items_of[i].append(item)


def search_of(view: PdfView) -> SearchController:
    """The view's search controller. MainWindow gives the view one before it builds the bar or the
    results panel, so a missing one is a wiring mistake, and this says so rather than failing on
    `None`."""
    if view.search is None:
        raise RuntimeError("the page view has no search controller; MainWindow sets it first")
    return view.search


class SearchResultsPanel(QListWidget):
    """The M47 doc-wide hit list: one row per hit — "p. N   …snippet…" — click to jump, or press
    Enter on the highlighted row (M204). Up and Down move only the highlight. Exists in
    the layout but stays hidden until the FindBar's List All toggle shows it (no dead chrome).

    In **checkable** mode (M64) each row gains a checkbox and the list becomes the review step of
    search-&-redact: the snippet is what lets you untick the "Smithsonian" that a search for "Smith"
    turned up. Clicking a row still jumps to the hit, so a doubtful one can be inspected on the page
    before deciding — which is the point of reviewing on the real panel rather than in a bare list.

    :attr:`hitChosen` fires after a click or Enter has made a row's hit current, so the find bar
    can redraw its count (M203, #531).
    """

    hitChosen = Signal()

    def __init__(self, view: PdfView, parent: QWidget | None = None, checkable: bool = False) -> None:
        super().__init__(parent)
        self._view = view
        self._checkable = checkable
        self._listed = 0   # how many of the controller's found_on() pages have rows
        self.setUniformItemSizes(True)
        self.setMaximumHeight(180)  # a band under the find bar, never crowding out the page
        self.itemClicked.connect(self._on_item_clicked)
        self.hide()

    def refresh(self) -> None:
        """Rebuild the rows from the controller's current hits and mark the current one."""
        self.clear()
        self.extend()

    def extend(self) -> None:
        """Add a row for each hit found since the rows were last built, and mark the current hit.

        While a search runs, its hits arrive page by page, and the rows already there keep their
        ticks (M205.3). A new row arrives ticked. Each page's rows go in at their place in the
        document, so row ``i`` is always hit ``i``. The find bar's search finds earlier pages too
        (M206). Their rows go in above, and the list scrolls by as many, so the rows on screen stay
        where they are. With too few rows below them to fill the list, it scrolls as far as it can,
        and they move down.
        """
        search = search_of(self._view)
        if not self.count():
            self._listed = 0   # cleared for a new search
        found_on = search.found_on()
        # Every row on screen moves by as many as go in above the first of them.
        first = self.itemAt(0, 0)
        row_before = self.row(first) if first is not None else 0
        # In document order, each page's hits are at the place their rows go: those before them
        # all have their rows by then.
        for page_index in sorted(found_on[self._listed:]):
            self._insert_rows(search, search.hits_on(page_index))
        self._listed = len(found_on)
        if first is not None and self.row(first) > row_before:
            scrolled = self.verticalScrollBar().value() + self.row(first) - row_before
            self.doItemsLayout()   # or the scrollbar still ends at the old last row
            self.verticalScrollBar().setValue(scrolled)
        idx, _total = search.position()
        if idx >= 0 and self.currentRow() != idx:
            self.setCurrentRow(idx)

    def drop(self, rows: range) -> None:
        """Take out ``rows``, those of a page whose hits changed, and keep the rows on screen where they are."""
        top = self.verticalScrollBar().value()
        for _ in rows:
            self.takeItem(rows.start)
        self._listed -= 1
        self.doItemsLayout()   # or the row at the top is still read from the old layout
        self.verticalScrollBar().setValue(top - sum(row < top for row in rows))

    def _insert_rows(self, search: SearchController, indices: range) -> None:
        """A row for each of the hits at ``indices``, at the same place in the list."""
        for i, (page_index, _boxes, snippet) in zip(indices, search.hits(indices), strict=True):
            label = search.label(i)
            text = f"p. {page_index + 1}   {snippet}"
            tip = f"Page {page_index + 1}"
            if label is not None:   # where it is, or why it cannot be seen
                text += f"   [{label}]"
                tip += f". {_LABEL_SENTENCES[label]}"
            item = QListWidgetItem(text)
            item.setToolTip(tip)
            if self._checkable:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked)   # opt-out, not opt-in: the user asked
            self.insertItem(i, item)                        # for all of them, then prunes

    def checked_hits(self) -> list[tuple[int, Box]]:
        """``(page_index, box)`` for every ticked row — what a redaction would actually cover.

        One row can yield **more than one box**: a match wrapping a line break occupies a rectangle
        on each, and redacting only the first is what leaves the tail of the phrase readable under
        a black box. A row is a match; redaction works in rectangles, so the rows are flattened.
        """
        hits = search_of(self._view).hits()
        return [
            (page_index, box)
            for row, (page_index, boxes, _snippet) in zip(range(self.count()), hits, strict=False)
            if self.item(row).checkState() == Qt.CheckState.Checked
            for box in boxes
        ]

    def set_all_checked(self, checked: bool) -> None:
        """Tick or untick every row. Without :attr:`itemChanged` for each: a caller that counts the
        ticked rows on each change would count 23,964 rows 23,964 times."""
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        blocked = self.blockSignals(True)
        for row in range(self.count()):
            self.item(row).setCheckState(state)
        self.blockSignals(blocked)

    def any_checked(self) -> bool:
        """Is any row ticked? (TC-056 P1)"""
        return any(self.item(row).checkState() == Qt.CheckState.Checked for row in range(self.count()))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Enter goes to the highlighted row's hit, as a click does (M204, #556). The arrow keys
        # only move the highlight, and the page stays: the owner's choice (2026-12-09). Accepting
        # Enter here keeps it from reaching Find and Redact's Search button, which Enter presses
        # where no button has the focus (M205.1).
        item = self.currentItem()
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and item is not None:
            self._on_item_clicked(item)
            event.accept()
            return
        super().keyPressEvent(event)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        search_of(self._view).goto(self.row(item))
        self.hitChosen.emit()


class FindBar(QWidget):
    """Text field + match options + prev/next/List All/close, wired to a view's
    :class:`SearchController`.

    **Match case** and **Whole words** (M75) are M64's existing ``search()`` filters, surfaced on
    the interactive bar at last — same labels as the Find-and-Redact dialog, both off by default.
    Toggling one re-runs the live query in place, so the hits, the count label and a visible results
    panel all follow without retyping. A query of several words is a phrase either way
    (see :meth:`SearchController.search`).

    Previous / Next / List All are disabled while the search has no hits — see
    :meth:`_sync_controls`.

    ``results_panel`` (given by MainWindow through :meth:`set_results_panel`) is the
    :class:`SearchResultsPanel` this bar drives: the List All toggle shows/hides it, a re-typed
    query refreshes it while visible, a click on a row redraws the count, and closing the bar
    hides it with everything else.

    :attr:`visibilityChanged` fires whenever the bar shows or hides, from *any* path — the ✕, Esc,
    a document change, the fullscreen chrome save/restore's direct ``setVisible`` — so the toolbar's
    checkable Find button can mirror the bar's state without each caller remembering to. Emitted
    from :meth:`showEvent` / :meth:`hideEvent`, the one chokepoint Qt routes all of those through."""

    visibilityChanged = Signal(bool)

    def __init__(self, view: PdfView, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view = view
        self.results_panel: SearchResultsPanel | None = None
        self._edit = QLineEdit()
        self._edit.setPlaceholderText("Find in document")
        self._label = QLabel("")
        self._case_box = QCheckBox("Match case")
        self._word_box = QCheckBox("Whole words")
        self._word_box.setToolTip("On: find the text only as whole words\n"
                                  "Off: find it inside longer words too")
        self._prev_btn = QPushButton("Previous")
        self._next_btn = QPushButton("Next")
        self._list_btn = QPushButton("List All")
        self._list_btn.setCheckable(True)
        self._list_btn.setToolTip("List every match with its context.\n"
                                  "Click a row, or press Enter on it, to go to that match")
        close_btn = QPushButton("✕")
        close_btn.setMaximumWidth(32)
        close_btn.setToolTip("Close (Esc)")  # a bare glyph, so name it — screen readers say "✕"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.addWidget(self._edit, 1)
        layout.addWidget(self._case_box)
        layout.addWidget(self._word_box)
        layout.addWidget(self._label)
        layout.addWidget(self._prev_btn)
        layout.addWidget(self._next_btn)
        layout.addWidget(self._list_btn)
        layout.addWidget(close_btn)

        self._pending = QTimer(self)   # the debounce behind live search — see _on_text
        self._pending.setSingleShot(True)
        self._pending.timeout.connect(self._run_query)

        self._edit.textChanged.connect(self._on_text)
        self._edit.returnPressed.connect(self._on_next)
        self._case_box.toggled.connect(self._on_options_changed)
        self._word_box.toggled.connect(self._on_options_changed)
        self._prev_btn.clicked.connect(self._on_prev)
        self._next_btn.clicked.connect(self._on_next)
        self._list_btn.toggled.connect(self._on_list_toggled)
        close_btn.clicked.connect(self.hide_bar)
        self._sync_controls()   # nothing searched yet: the three hit verbs start dead
        self.hide()

    def set_results_panel(self, panel: SearchResultsPanel) -> None:
        """Drive ``panel`` as this bar's List All list, and redraw the count when a click on one of
        its rows chooses a hit (#531)."""
        self.results_panel = panel
        panel.hitChosen.connect(self._update_label)
        search_of(self._view).on_dropped = self._on_dropped

    def show_bar(self) -> None:
        was_open = not self.isHidden()
        self.show()
        self._edit.setFocus()
        self._edit.selectAll()
        if was_open or not self._edit.text():
            return   # Ctrl+F while open keeps the current hit
        # Closing the bar keeps its hits and the current one, and takes their highlights off the
        # page. Reopened, it shows them again, and a search closed before it ended carries on from
        # the page where it stopped. Unless they may no longer be the answer: then it searches
        # again, and keeps the current hit if it is still found (#553). The owner's choices
        # (2026-12-10), in place of searching again every time (M47, 2026-07-18).
        search = search_of(self._view)
        if search.holds(self._edit.text(), self._case_box.isChecked(), self._word_box.isChecked()):
            search.show_highlights()
            search.catch_up(self._on_progress)   # with the marks made while the bar was closed
            self._update_label()
        else:
            self._run_query(keep_current=True)

    def hide_bar(self) -> None:
        self._pending.stop()   # a queued keystroke must not re-populate hits behind a closed bar
        search_of(self._view).hide_highlights()   # kept for reopening (M205.4)
        self._list_btn.setChecked(False)  # also hides the results panel (toggled handler)
        self.hide()
        self._view.setFocus()

    def find_next(self) -> None:
        self.flush_pending_search()   # Enter mid-debounce searches what was typed, not the last run
        search_of(self._view).next()
        self._sync_results()
        self._update_label()

    def find_prev(self) -> None:
        self.flush_pending_search()
        search_of(self._view).prev()
        self._sync_results()
        self._update_label()

    def refresh_after_edit(self) -> None:
        """After an edit, bring the hits up to date.

        If the pages changed under the search, it runs again: a page added, removed or moved, a crop, or
        the file read again (#553). The page stays where it is, and the current hit is the first on or
        after the page the reader is on: the owner's choice (2026-12-09). If only marks or form fields
        changed, only their pages are read again (M213.3). After a rotation, nothing changes.

        A closed bar searches nothing: when it opens, it checks whether its hits are still the
        answer (M205.4, :meth:`show_bar`).
        """
        if self.isHidden():
            return
        search = search_of(self._view)
        if search.pages_changed():
            self._pending.stop()
            self._run_query(keep_current=True)
        else:
            search.catch_up(self._on_progress)

    def flush_pending_search(self) -> None:
        """Run a debounced query now, if one is waiting."""
        if self._pending.isActive():
            self._pending.stop()
            self._run_query()

    def _on_text(self, _text: str = "") -> None:
        """A keystroke schedules the search rather than running it (``SEARCH_DEBOUNCE_MS``).

        Every prefix of a query is a throwaway search, and the *first* one — a single letter — is
        the most expensive search the document has: on a 320-page file "s" matches ~72 000 times,
        so typing a five-letter word ran five full-document scans, the worst of them first. Coalescing
        the burst means one scan, for the query the user actually meant. A 0 interval runs
        synchronously, which is what the tests assert against."""
        if SEARCH_DEBOUNCE_MS > 0:
            self._pending.start(SEARCH_DEBOUNCE_MS)
        else:
            self._run_query()

    def _run_query(self, keep_current: bool = False, keep_if_found: bool = False) -> None:
        if self.results_panel is not None:
            self.results_panel.clear()   # the rows of the search before; this one's come as found
        search_of(self._view).search(
            self._edit.text(), case_sensitive=self._case_box.isChecked(),
            whole_word=self._word_box.isChecked(),
            keep_current=keep_current, keep_if_found=keep_if_found, from_view=True,
            on_change=self._on_progress)
        self._update_label()   # "Searching…" from the start, not the count of the search before

    def _on_dropped(self, rows: range) -> None:
        if self.results_panel is not None and self._list_btn.isChecked():
            self.results_panel.drop(rows)

    def _on_progress(self) -> None:
        """The search read a page, or ended (M205.3): the count, the list and the buttons follow
        the hits found so far."""
        if self.results_panel is not None and self._list_btn.isChecked():
            self.results_panel.extend()  # a live panel follows the query as it is typed
        self._update_label()

    def _on_options_changed(self) -> None:
        """A match option toggled → re-run the live query under the new filters (M75). The label,
        highlights and a visible results panel all refresh through the ordinary ``_run_query`` path;
        an empty field is a cheap no-op search. Not debounced: a deliberate click has no burst to
        coalesce, so it answers at once. The match the reader is on stays current if it is still
        found: the owner's choice (M206.1, 2026-12-19)."""
        self._pending.stop()
        self._run_query(keep_if_found=True)

    def _on_next(self) -> None:
        self.find_next()

    def _on_prev(self) -> None:
        self.find_prev()

    def _on_list_toggled(self, checked: bool) -> None:
        if self.results_panel is None:
            return
        if checked:
            self.results_panel.refresh()
        self._sync_controls()

    def _sync_controls(self) -> None:
        """Previous / Next / List All act on hits, so with none they are **dead verbs** — disabled
        rather than clickable no-ops, which is the same rule as the outline tab that only exists
        when the document has one. The list panel goes with them: an empty band under the bar says
        nothing the "No results" label doesn't, and it returns (still listing) the moment the query
        matches again."""
        _idx, total = search_of(self._view).position()
        for button in (self._prev_btn, self._next_btn, self._list_btn):
            button.setEnabled(total > 0)
        if self.results_panel is not None:
            self.results_panel.setVisible(self._list_btn.isChecked() and total > 0)

    def _sync_results(self) -> None:
        """Keep the visible panel's current-row marker on the controller's current hit."""
        if self.results_panel is not None and self.results_panel.isVisible():
            idx, _total = search_of(self._view).position()
            if idx >= 0:
                self.results_panel.setCurrentRow(idx)

    def _update_label(self) -> None:
        search = search_of(self._view)
        idx, total = search.position()
        # The current hit's label. On a hit with none, or with no hit current (M203), how many hits the
        # reader does not see, so they know from the first hit, not only on reaching one. The owner's
        # choice (2026-12-04), after the first version said nothing until then.
        note = search.label(idx) or search.unseen_summary()
        if idx >= 0:
            count = f"{idx + 1} of {total}"   # the total grows while the search runs (M205.3)
        elif total:   # none current after an edit (M203)
            count = f"{total} match{'es' if total != 1 else ''}"
        elif search.running():
            count = "Searching…"   # nothing found yet is not "No results" (M205.3)
        else:
            count = "No results" if self._edit.text() else ""
        self._label.setText(f"{count} · {note}" if note else count)
        self._sync_controls()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide_bar()
            return
        super().keyPressEvent(event)

    # -- visibility signal ---------------------------------------------------------------------
    # show/hide is the one thing every open/close path passes through (show_bar/hide_bar, Esc, a
    # document change, the fullscreen save/restore's direct setVisible), so emitting here — rather
    # than from each caller — is what lets the toolbar's Find toggle stay in sync no matter who
    # moved the bar. The emitted bool is redundant with isVisible(); the receiver reads it directly.
    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.visibilityChanged.emit(True)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.visibilityChanged.emit(False)
