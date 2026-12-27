"""A redacted copy of a document: what the redaction does to it, and the file (M215.5).

A caller makes a :class:`RedactedCopy`, shows the reader what is in :attr:`~RedactedCopy.applied`, and writes it when
they agree. The document itself does not change.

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
from klarpdf.model.redact_page import moved
from klarpdf.model.redaction_checks import faults_in

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Mapping, Sequence

    from klarpdf.model.redact_page import Area
    from klarpdf.model.redaction_checks import Fault
    from klarpdf.model.tuples import Box
    from klarpdf.model.virtual_document import VirtualDocument


class NotRedacted(Exception):
    """A check found something in the file, and the file is gone."""

    def __init__(self, faults: Sequence[Fault]) -> None:
        super().__init__("; ".join(fault.what if fault.page is None else f"page {fault.page + 1}: {fault.what}"
                                   for fault in faults))
        self.faults = tuple(faults)


class RedactedCopy:
    """A copy of ``vdoc``, as it is now, with ``marks`` applied: the areas on each page, counted from 0. The redaction
    marks that the file holds are applied too.

    The marks are placed as if there were no crop that is not saved yet, like every mark in the app. The copy has
    that crop, and places on its pages are measured from the corner of what shows (M216.2)."""

    def __init__(self, vdoc: VirtualDocument, marks: Mapping[int, Sequence[Area]]) -> None:
        self._vdoc = vdoc
        self._marks = {number: _on_the_crop(areas, vdoc.ordered[number].crop_override)
                       for number, areas in marks.items()}
        self._doc = PyMuPDFEngine().render_output(vdoc)
        #: What the redaction does besides removing what is under the marks.
        self.applied = apply_marks(self._doc, self._marks)

    def write(self, path: str) -> None:
        """Write the copy to ``path``. Raises :class:`NotRedacted` when a check finds something, and no file is left
        there then."""
        engine = PyMuPDFEngine()
        try:
            self._doc.save(path, **engine.save_keywords(self._vdoc))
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
        self._doc.close()


def _on_the_crop(areas: Sequence[Area], crop: Box | None) -> Sequence[Area]:
    """``areas``, measured from the corner of ``crop``."""
    if crop is None:
        return areas
    to_corner = fitz.Matrix(1, 0, 0, 1, -crop[0], -crop[1])
    return [area._replace(outline=moved(area.outline, to_corner)) for area in areas]
