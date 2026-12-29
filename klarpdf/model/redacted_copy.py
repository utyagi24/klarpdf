"""A redacted copy of a document: what the redaction does to it, and the file (M215.5).

A caller makes a :class:`RedactedCopy`, shows the reader what is in :attr:`~RedactedCopy.applied`, and writes it when
they agree. The document itself does not change. To print a document or to make pictures of it, :func:`as_saved` gives
it as a save would write it.

**A clean file** (``docs/redaction-scope.md``, "Every write that removes content makes a clean file"). It is always
written whole, and never added to the end of the old one. What nothing points to any more is left out of it, and so is
everything that the old file had after its end. It keeps the lock that the document has.

**Checked, or not there.** :meth:`~RedactedCopy.write` reads the file from the disk again and checks it
(:mod:`klarpdf.model.redaction_checks`). When a check finds something, it takes the file away and says what it was.
Nobody gets a file that only looks redacted.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pymupdf as fitz

from klarpdf.model.apply_marks import all_marks, apply_marks
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.page_edits import Redaction
from klarpdf.model.redact_page import Area, moved
from klarpdf.model.redaction_checks import faults_in

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Sequence

    from klarpdf.model.redaction_checks import Fault
    from klarpdf.model.virtual_document import PageRef, VirtualDocument


class NotRedacted(Exception):
    """A check found something in the file, and the file is gone. As text, it is what each check found."""

    def __init__(self, faults: Sequence[Fault]) -> None:
        super().__init__(" ".join(fault.sentence for fault in faults))


class RedactedCopy:
    """A copy of ``vdoc``, as it is now, with its marks for redaction applied. The redaction marks that the file holds
    are applied too."""

    def __init__(self, vdoc: VirtualDocument) -> None:
        self._vdoc = vdoc.without_redactions()
        self._marks = {number: areas for number, ref in enumerate(vdoc.ordered) if (areas := areas_on(ref))}
        #: How many of the marks are the document's own, and not in the file yet.
        self.own_marks = sum(isinstance(edit, Redaction) for ref in vdoc.ordered for edit in ref.annotations)
        #: The copy itself.
        self.doc = PyMuPDFEngine().render_output(self._vdoc)
        #: What the redaction does besides removing what is under the marks.
        self.applied = apply_marks(self.doc, self._marks)

    def write(self, path: str) -> None:
        """Write the copy to ``path``. Raises :class:`NotRedacted` when a check finds something, and no file is left
        there then."""
        engine = PyMuPDFEngine()
        try:
            self.doc.save(path, **engine.save_keywords(self._vdoc))
            before = engine.render_output(self._vdoc)
            try:
                areas, _in_file = all_marks(before, self._marks)
                faults = faults_in(Path(path).read_bytes(), self._vdoc.password, before, areas, self.applied.removed)
            finally:
                before.close()
            if faults:
                raise NotRedacted(faults)
        except BaseException:
            Path(path).unlink(missing_ok=True)
            raise

    def close(self) -> None:
        self.doc.close()


def areas_on(ref: PageRef) -> list[Area]:
    """What the marks for redaction on a page cover.

    The app places its marks as if there were no crop that is not saved yet. A copy of the document has that crop, and
    places on its pages are measured from the corner of what shows (M216.2). So are these."""
    left, top, _right, _bottom = ref.crop_override or (0.0, 0.0, 0.0, 0.0)
    to_corner = fitz.Matrix(1, 0, 0, 1, -left, -top)
    return [Area(moved(shape, to_corner), edit.fill)
            for edit in ref.annotations if isinstance(edit, Redaction) for shape in edit.shapes]


def as_saved(vdoc: VirtualDocument) -> fitz.Document:
    """``vdoc`` as a save would write it, to print it or to make pictures of it. The caller closes it."""
    return RedactedCopy(vdoc).doc if vdoc.has_redactions() else PyMuPDFEngine().render_output(vdoc)
