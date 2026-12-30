"""The marks for redaction in a window's document, for their list in Find and Redact (M216.9).

They are those the reader made, and those the file holds from another program. The list is about the document as it is
now, so it is always right: what a mark covers besides its own words can change with every edit. Only a page whose
marks or content changed is read again, one page each time the window's event loop runs. Until then, its rows have what
is known without reading: the page, and the words that the mark was made for.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer

from klarpdf.model.find_text import ReadPage
from klarpdf.model.page_edits import Redaction, Searched
from klarpdf.model.pymupdf_constants import PDF_ANNOT_REDACT
from klarpdf.model.redaction_marks import Mark, Marking
from viewer import search
from viewer.edited_page import edited_page, marks_in_file
from viewer.redact_finds import Place

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable

    from klarpdf.model.find_text import Label
    from klarpdf.model.tuples import Quad
    from klarpdf.model.virtual_document import PageRef
    from viewer.pdf_view import PdfView

#: The groups of the marks that no search made.
SELECTED, AREAS, BEFORE = "Selected text", "Areas", "Marks that were there before"


@dataclass(eq=False)
class Made:
    """A mark that is in the document."""

    #: The search it is from, or one of the groups above.
    group: Searched | str
    #: The edit that made it, or the lasting ID of a mark that the file holds.
    mark: Redaction | str
    outlines: tuple[Quad, ...]
    #: The words it is for with those around them, or the words under an area. ``None`` until its page is read.
    text: str | None = None
    labels: tuple[Label, ...] = ()
    inside: str | None = None
    also_covers: tuple[str, ...] = ()
    words_gone: bool = False


@dataclass(eq=False)
class _OnPage:
    """The marks on one page, as it was when they were read."""

    ref: PageRef
    marks: list[Made]
    is_read: bool = False


class MarksInDocument:
    """The marks in the document of ``view``."""

    def __init__(self, view: PdfView) -> None:
        self._view = view
        #: Called when a page was read.
        self.on_change: Callable[[], None] = lambda: None
        self._steps = QTimer(view)   # the view's own, so it stops when the view is destroyed
        self._steps.setInterval(0)
        self._steps.timeout.connect(self._step)
        self.forget()

    def forget(self) -> None:
        """The file was read again, or the window closes."""
        self._steps.stop()
        self.places: list[Place] = []
        self._pages: list[_OnPage | None] = []   # one for each page of the document. None: it has no marks
        self._holds_marks: dict[tuple[str, int], bool] = {}   # whether the file has marks on a page

    def groups(self) -> dict[Searched | str, list[Place]]:
        """The marks by what they are from. The searches come first."""
        groups: dict[Searched | str, list[Place]] = {}
        for place in self.places:
            assert isinstance(place.found, Made)
            groups.setdefault(place.found.group, []).append(place)
        last = (SELECTED, AREAS, BEFORE)
        return dict(sorted(groups.items(), key=lambda one: last.index(one[0]) + 1 if isinstance(one[0], str) else 0))

    def refresh(self) -> None:
        """Bring the list up to date with the document. A mark that was there keeps its place in it, and what is known
        about it until its page is read again. An answer in a form changes nothing here: a field under a mark is
        locked."""
        vdoc = self._view._vdoc
        there = {(place.page, id(place.found)): place for place in self.places}
        # A page that moved is the same object, and one that changed is at the same number.
        by_page = {id(one.ref): one for one in self._pages if one is not None}
        before, self._pages, self.places = self._pages, [], []
        for number, ref in enumerate(vdoc.ordered):
            on_page = by_page.get(id(ref))
            if on_page is None:
                old = before[number] if number < len(before) else None
                marks = self._marks_on(number, ref, old.marks if old is not None else [])
                on_page = _OnPage(ref, marks) if marks else None
            self._pages.append(on_page)
            if on_page is not None:
                self.places += sorted((there.get((number, id(made))) or Place(number, made) for made in on_page.marks),
                                      key=_down_the_page)
        if search.SEARCH_IN_STEPS:
            self._steps.start()
        else:
            while self._unread() is not None:
                self._step()

    def _marks_on(self, number: int, ref: PageRef, before: list[Made]) -> list[Made]:
        """The marks on a page, with what is known before the page is read. ``before``: those that were there."""
        known = {id(one.mark) if isinstance(one.mark, Redaction) else (one.mark, one.outlines): one for one in before}
        made = []
        for edit in ref.annotations:
            if isinstance(edit, Redaction):
                made.append(known.get(id(edit)) or Made(
                    edit.search or (SELECTED if edit.outlines else AREAS), edit, edit.shapes,
                    edit.snippet if edit.outlines else None, edit.labels, edit.inside))
        where = ref.source_id, ref.source_page_index
        if where not in self._holds_marks:
            page = self._view._vdoc.page_of(ref)
            self._holds_marks[where] = any(kind == PDF_ANNOT_REDACT for _xref, kind, _name in page.annot_xrefs())
        if self._holds_marks[where]:
            made += [known.get(one) or Made(BEFORE, *one) for one in marks_in_file(self._view, number)]
        return made

    def _unread(self) -> int | None:
        return next((number for number, one in enumerate(self._pages) if one is not None and not one.is_read), None)

    def _step(self) -> None:
        """Read one more page, and see what its marks cover."""
        number = self._unread()
        if number is None:
            self._steps.stop()
            return
        there = self._pages[number]
        assert there is not None
        there.is_read = True   # before it is read: a page that cannot be read is not tried for ever
        parts = edited_page(self._view, number, with_redactions=False)
        marking = Marking(ReadPage(parts, there.ref.crop_override))
        marks = [Mark(made.outlines, own=made.mark.own if isinstance(made.mark, Redaction) else frozenset(),
                      is_area=made.group in (AREAS, BEFORE)) for made in there.marks]
        for made, mark in zip(there.marks, marking.flagged(marks), strict=True):
            made.also_covers, made.words_gone = mark.also_covers, mark.words_gone
            if mark.is_area:
                made.text = marking.words_under(mark)
        self.on_change()


def _down_the_page(place: Place) -> tuple[float, float]:
    x, y = place.found.outlines[0][0]
    return round(y), x
