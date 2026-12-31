"""What the app says after Flatten: a summary of everything that it changed (M218.3).

``docs/redaction-scope.md`` decides what is in it (``flatten-summary``). The table "What KlarPDF says after" in
``functional_tests/cases/FLATTEN.md`` has each line.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, get_args

from klarpdf.model.flattened_copy import FlatKind
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from ui.after_export import AfterExport
from ui.redact_parts import count, listed

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator

    from PySide6.QtWidgets import QWidget

    from klarpdf.model.flattened_copy import Flattened, Thing


class AfterFlatten(AfterExport):
    def __init__(self, parent: QWidget, done: Flattened, path: str) -> None:
        super().__init__(parent, "File flattened", path, summary(done))


def summary(done: Flattened) -> Iterator[str]:
    """A line for each kind of change, and none for what there was none of."""
    if done.nothing:
        yield "Nothing in the file had to be flattened."
    if done.shown:
        yield f"Part of the pages now: {_counts(done.shown)}"
    if done.unseen:
        yield f"Removed, because no page showed them: {_counts(done.unseen)}"
    if done.notes:
        yield f"Notes removed: {len(done.notes)}"
    if done.files:
        yield (f"Files moved: {len(done.files)}. {'It is' if len(done.files) == 1 else 'They are'} attached to the "
               "whole document now.")
    if done.scripts:
        yield f"Scripts removed: {len(done.scripts)}"
    if done.second_copy:
        yield "Second copy of the answers removed: The form kept its answers in an older format too."
    if signed := [*done.signed_by, *([ADOBES_SEAL] if done.reader_extensions else [])]:
        yield f"Signature{'' if len(signed) == 1 else 's'} removed: {listed([name or 'no name' for name in signed])}"
    if done.in_layers_off:
        yield (f"Still in a layer that is off: {_counts(done.in_layers_off)}. No page shows this. A reader who turns "
               "the layer on sees it. To remove it, use Sanitized PDF.")


def _counts(things: Iterable[Thing]) -> str:
    """``7 form fields, 1 text box and 1 highlight``."""
    many = Counter(thing.kind for thing in things)
    return listed([count(many[kind], kind) for kind in get_args(FlatKind) if many[kind]])
