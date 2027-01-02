"""A sanitized copy of a document: without what the file holds and its pages do not show (M219.2).

``docs/redaction-scope.md`` decides what goes, in its Sanitize column. In short:

* KlarPDF looks first, and lists what it found by kind (:mod:`klarpdf.model.hidden_data`). The reader chooses the kinds.
* What the pages show stays, and it looks as it did. Form fields can still be filled in.
* What a signature shows becomes a part of its page, and the signature goes. The reader has to agree to that first.
* **KlarPDF looks through the new file again.** When something is still there that was to go, it keeps no file.

**A document with redaction marks is refused**, as with Flatten (:mod:`klarpdf.model.flattened_copy`). It is always
written whole, as a clean file, and it keeps the lock that the document has.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pymupdf as fitz

from klarpdf.model.apply_marks import Applied
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.flatten import draw_into, forget_fields, items_of, take_off
from klarpdf.model.flattened_copy import NotClean
from klarpdf.model.hidden_data import FORM_DATA, KINDS, HiddenData
from klarpdf.model.hidden_data_removal import remove
from klarpdf.model.marks_in_file import marks_in
from klarpdf.model.page_items import break_seals, field_name, form_of, is_sealed, list_of, signers
from klarpdf.model.page_parts import parts_of
from klarpdf.model.redaction_checks import faults_in_file
from klarpdf.model.shared_drawings import place_of

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Collection, Sequence

    from klarpdf.model.hidden_data import NeedsFlatten, Thing
    from klarpdf.model.virtual_document import State, VirtualDocument

_mupdf = fitz.mupdf
#: How many of the things that are still there an error names.
_NAMED = 5


class Sanitized(NamedTuple):
    """What Sanitize removed, and what it left."""

    removed: tuple[Thing, ...] = ()
    #: What was found, and is of a kind that the reader did not tick.
    still: tuple[Thing, ...] = ()
    #: Who had signed the file, one for each signature. Empty text for one that gives no name.
    signed_by: tuple[str, ...] = ()
    #: The file had extensions for Adobe Reader.
    reader_extensions: bool = False
    #: What shows something else than it holds. Only Flatten removes what it holds.
    needs_flatten: tuple[NeedsFlatten, ...] = ()
    #: The pages on which KlarPDF did not look for covered shapes, counted from 0.
    shapes_left_out: tuple[int, ...] = ()


class StillThere(Exception):
    """Something that was to go is still in the new file, and that file is gone. As text, it says what."""

    def __init__(self, things: Sequence[Thing]) -> None:
        named = "; ".join(f"{KINDS[thing.kind]}: {thing.text}" for thing in things[:_NAMED])
        more = f"; and {len(things) - _NAMED} more" if len(things) > _NAMED else ""
        super().__init__(f"This was to go, and is still in it: {named}{more}.")


class Look(NamedTuple):
    """What the last look at a document found on its pages. It counts as long as the document is the same."""

    #: The document as it was (:meth:`~klarpdf.model.virtual_document.VirtualDocument.snapshot`).
    state: State
    #: For each page, in packed form (:class:`~klarpdf.model.unseen.Seen`). Fewer when the reader chose Cancel.
    pages: list[bytes]


class SanitizedCopy:
    """A copy of ``vdoc``, as it is now, to be sanitized. Raises ``ValueError`` when that has a redaction mark.

    A file with many pages takes long to look through and to write. So ``step`` is called again and again with the part
    that is done, from 0 to 1. An error that it raises stops the work, and no file is left. It is never called while
    MuPDF draws or reads something, so it may do that too.

    ``vdoc`` remembers what was found on each page. The next copy of it does not look at a page again, as long as
    nothing in ``vdoc`` has changed."""

    def __init__(self, vdoc: VirtualDocument, step: Callable[[float], None] = lambda part: None) -> None:
        self._step = step
        self._keywords, self._password = PyMuPDFEngine().save_keywords(vdoc), vdoc.password   # ``vdoc`` can change
        self._share = 1.0   # how much of the work it is to go through the pages of the copy
        self._doc = PyMuPDFEngine().render_output(vdoc)
        try:
            if marks_in(self._doc):
                raise ValueError("this document has redaction marks that are not applied: apply or remove them first")
            #: What the reader has to agree to first: that the signatures go.
            self.applied = Applied(signed_by=tuple(signers(self._doc).values()), reader_extensions=is_sealed(self._doc))
            self._signatures = _draw_signatures(self._doc)
            if vdoc.last_look is None or vdoc.last_look.state != vdoc.snapshot():
                vdoc.last_look = Look(vdoc.snapshot(), [])
            self._data = HiddenData(self._doc, step=self._on_page, known=vdoc.last_look.pages)
        except BaseException:
            self._doc.close()
            raise

    @property
    def asks_first(self) -> bool:
        """Whether the reader has to agree before the copy is written."""
        return bool(self.applied.signed_by or self.applied.reader_extensions)

    @property
    def found(self) -> tuple[Thing, ...]:
        """Everything that the document holds and its pages do not show, by kind and then by page."""
        return tuple(self._data.found)

    @property
    def shapes_left_out(self) -> tuple[int, ...]:
        """The pages with too many shapes on each other to look for the covered ones, counted from 0 (M249)."""
        return tuple(self._data.shapes_left_out)

    def write(self, path: str, kinds: Collection[str]) -> Sanitized:
        """Write the copy to ``path``, without ``kinds``. It can be called once. Raises :class:`NotClean` or
        :class:`StillThere` when a check finds something, and no file is left there then."""
        try:
            self._share = 1 / 3   # the look at the new file is the rest
            remove(self._data, self._doc, kinds, self._signatures, self._on_page)
            self._doc.save(path, **self._keywords)
            self._check(path, kinds)
        except BaseException:
            Path(path).unlink(missing_ok=True)
            raise
        differs = self._data.differing_fields if FORM_DATA in kinds else []
        return Sanitized(tuple(thing for thing in self.found if thing.kind in kinds),
                         tuple(thing for thing in self.found if thing.kind not in kinds),
                         self.applied.signed_by, self.applied.reader_extensions, (*self._data.cut_boxes, *differs),
                         self.shapes_left_out)

    def _on_page(self, part: float) -> None:
        self._step(part * self._share)

    def _check(self, path: str, kinds: Collection[str]) -> None:
        data = Path(path).read_bytes()
        if faults := faults_in_file(data, self._password):
            raise NotClean(faults)
        with fitz.open(stream=data, filetype="pdf") as written:
            if written.needs_pass:
                written.authenticate(self._password or "")
            again = HiddenData(written, (page.staying(kinds) for page in self._data.pages),
                               lambda part: self._step((1 + 2 * part) / 3))
            if left := [thing for thing in again.found if thing.kind in kinds]:
                raise StillThere(left)

    def close(self) -> None:
        self._data.pages.clear()   # they hold pages of the copy
        self._doc.close()


def _draw_signatures(doc: fitz.Document) -> set[int]:
    """Draw what each signature shows into its page, and take out the signatures. Gives the numbers of their boxes."""
    signed = signers(doc)
    gone: set[int] = set()
    for number in range(doc.page_count) if signed else ():
        page = doc[number]
        boxes = [part for part in parts_of(page) if part.kind == "field" and field_name(part.object) in signed]
        if not boxes:
            continue
        numbers = {part.xref for part in boxes}
        draw_into(page, boxes)
        items = list_of(doc, number)
        take_off(items, {place_of(item) for item in items_of(items) if _mupdf.pdf_to_num(item) in numbers})
        gone |= numbers
    if signed:
        forget_fields(form_of(doc), lambda field: field_name(field) in signed)
    break_seals(doc)
    _mupdf.pdf_sync_open_pages(_mupdf.pdf_document_from_fz_document(doc.this))
    return gone
