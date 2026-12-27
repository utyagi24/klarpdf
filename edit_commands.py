"""Undo/redo commands for page edits (PLAN.md, "Undo/redo").

Each mutating op is a ``QUndoCommand`` that snapshots ``VirtualDocument`` state before applying
and restores it on undo — cheap, because the state is mostly a tuple of small frozen ``PageRef``s.
``QUndoStack`` (owned by the MainWindow) wires these to Ctrl+Z / Ctrl+Y and
supplies the "Undo *reorder*" labels for free.

Qt's ``QUndoStack``/``QUndoCommand`` live in ``QtGui`` but need **no** ``QApplication`` and no
display, so this module is headless-testable (verified in M1's tests).

Cross-window move is two independent commands on two stacks (delete in B, insert in A) — a known,
documented limitation: undoing the paste in A does not restore the page in B.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtGui import QUndoCommand

from klarpdf.model.foreign_annots import ForeignDeletion
from klarpdf.model.page_edits import Redaction
from klarpdf.model.virtual_document import PageRef, VirtualDocument

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_edits import PageEdit
    from klarpdf.model.tuples import Box
    from klarpdf.model.virtual_document import State


class _SnapshotCommand(QUndoCommand):
    """Base: snapshot-before / snapshot-after, restore either side on undo/redo.

    Subclasses implement :meth:`_apply` (the concrete mutation). The first ``redo`` (Qt calls it
    on push) captures the before/after states; subsequent redo/undo just restore them, so the
    behaviour is identical no matter how complex the op.
    """

    def __init__(self, vdoc: VirtualDocument, text: str) -> None:
        super().__init__(text)
        self._vdoc = vdoc
        self._before: State | None = None   # both taken on the first redo, which the stack runs on push
        self._after: State | None = None

    def _apply(self) -> None:  # pragma: no cover - overridden
        raise NotImplementedError

    def redo(self) -> None:
        if self._after is None:
            self._before = self._vdoc.snapshot()
            self._apply()
            self._after = self._vdoc.snapshot()
        else:
            self._vdoc.restore(self._after)

    def undo(self) -> None:
        if self._before is not None:
            self._vdoc.restore(self._before)


class MovePagesCommand(_SnapshotCommand):
    """Drag-reorder of one or more selected pages to a drop position."""

    def __init__(self, vdoc: VirtualDocument, src_indices: Iterable[int], before_index: int) -> None:
        self._src = sorted(set(src_indices))
        self._before_index = before_index  # NB: _before is the base class's snapshot slot
        # The pages it moves, so the view can tell the reader's page moving from pages moving
        # around it (M203). Undo and redo move the same ones.
        self.moved: tuple[PageRef, ...] = ()
        label = "Move page" if len(self._src) == 1 else f"Move {len(self._src)} pages"
        super().__init__(vdoc, label)

    def _apply(self) -> None:
        self.moved = tuple(self._vdoc.ordered[i] for i in self._src)
        self._vdoc.move_pages(self._src, self._before_index)


class DeleteCommand(_SnapshotCommand):
    def __init__(self, vdoc: VirtualDocument, indices: Iterable[int]) -> None:
        self._indices = sorted(set(indices))
        label = (
            f"Delete page {self._indices[0] + 1}"
            if len(self._indices) == 1
            else f"Delete {len(self._indices)} pages"
        )
        super().__init__(vdoc, label)

    def _apply(self) -> None:
        self._vdoc.delete_pages(self._indices)


class InsertCommand(_SnapshotCommand):
    """Insert/merge/paste refs at a position (refs' sources must already be registered)."""

    def __init__(
        self, vdoc: VirtualDocument, at_index: int, refs: Iterable[PageRef], text: str = "Insert pages"
    ) -> None:
        super().__init__(vdoc, text)
        self._at, self._refs = at_index, list(refs)

    def _apply(self) -> None:
        self._vdoc.insert_pages(self._at, self._refs)


class RotatePagesCommand(_SnapshotCommand):
    """Rotate one or more pages by a relative ``delta`` (each from its own current angle)."""

    def __init__(self, vdoc: VirtualDocument, indices: Iterable[int], delta: int) -> None:
        self._indices = sorted(set(indices))
        self._delta = delta
        label = "Rotate page" if len(self._indices) == 1 else f"Rotate {len(self._indices)} pages"
        super().__init__(vdoc, label)

    def _apply(self) -> None:
        self._vdoc.rotate_pages(self._indices, self._delta)


class CropPagesCommand(_SnapshotCommand):
    """Crop one or more pages to an absolute rect (M48). Snapshot-based, so undo restores the
    prior crops exactly (including a mix of crops across the pages)."""

    def __init__(self, vdoc: VirtualDocument, indices: Iterable[int], rect: Box) -> None:
        self._indices = sorted(set(indices))
        label = "Crop page" if len(self._indices) == 1 else f"Crop {len(self._indices)} pages"
        super().__init__(vdoc, label)
        self._rect = rect

    def _apply(self) -> None:
        self._vdoc.set_crop(self._indices, self._rect)


class ResetCropCommand(_SnapshotCommand):
    """Remove the crop from one or more pages — back to the full MediaBox (M48)."""

    def __init__(self, vdoc: VirtualDocument, indices: Iterable[int]) -> None:
        self._indices = sorted(set(indices))
        label = "Remove crop" if len(self._indices) == 1 else f"Remove crop on {len(self._indices)} pages"
        super().__init__(vdoc, label)

    def _apply(self) -> None:
        self._vdoc.reset_crop(self._indices)


class SetMetadataCommand(_SnapshotCommand):
    """Edit or remove the document metadata (M53). ``override`` is a dict of Info fields (edit),
    ``{}`` (remove all — both stores cleared at materialise), or ``None`` (revert to the
    origin's). Snapshot-based, so undo restores the prior state exactly."""

    def __init__(self, vdoc: VirtualDocument, override: dict[str, str] | None) -> None:
        label = "Remove document metadata" if override == {} else "Edit document properties"
        super().__init__(vdoc, label)
        self._override = override

    def _apply(self) -> None:
        self._vdoc.set_metadata_override(self._override)


@dataclass(frozen=True, slots=True)
class LockChange:
    """What the reader asked for in the Password Protection window (M202.2).

    The opening password and the limits change separately. ``password`` is a new opening password,
    and ``None`` keeps the one the document has; ``remove_password`` takes it off. ``limits`` are
    the limits the next save writes (-1 = none).
    """

    limits: int
    password: str | None = None
    remove_password: bool = False


class SetEncryptionCommand(_SnapshotCommand):
    """Change the opening password, the limits, or both, for the next save (M54, M202.2).
    Snapshot-based like every edit: nothing is written until materialise, so undoing a pending
    change is safe — the password lives only in memory either way."""

    def __init__(self, vdoc: VirtualDocument, change: LockChange) -> None:
        if change.remove_password:
            label = "Remove password"
        elif change.password is None:
            label = "Change limits"
        elif vdoc.password is None:
            label = "Set password"
        else:
            label = "Change password"
        if label != "Change limits" and change.limits != vdoc.permissions:
            label += " and change limits"      # both in one OK (TC-053, note 3)
        super().__init__(vdoc, label)
        self._change = change

    def _apply(self) -> None:
        if self._change.remove_password:
            self._vdoc.set_opening_password(None)
        elif self._change.password is not None:
            self._vdoc.set_opening_password(self._change.password)
        self._vdoc.set_limits(self._change.limits)


class SetFieldValueCommand(_SnapshotCommand):
    """Fill an AcroForm field (M14). Snapshot-based, so undo/redo restores the prior value."""

    def __init__(self, vdoc: VirtualDocument, name: str, value: object) -> None:
        super().__init__(vdoc, f"Fill field “{name}”")
        self._name, self._value = name, value

    def _apply(self) -> None:
        self._vdoc.set_field_value(self._name, self._value)


class AddAnnotationCommand(_SnapshotCommand):
    """Add a highlight / text-box to a page (M20). Snapshot-based, so undo removes it.

    ``text`` overrides the undo label, for descriptors whose class name is not what the user did —
    a :class:`~model.foreign_annots.ForeignDeletion` is *added* to the page's edits but reads as
    "Delete Sticky note" (M66).
    """

    def __init__(self, vdoc: VirtualDocument, index: int, annotation: PageEdit, text: str | None = None) -> None:
        super().__init__(vdoc, text or f"Add {type(annotation).__name__.lower()}")
        self._index, self._annotation = index, annotation

    def _apply(self) -> None:
        self._vdoc.add_annotation(self._index, self._annotation)


class AddMarksCommand(_SnapshotCommand):
    """Add several edits to several pages in one step. One command for each of thousands of marks takes seconds."""

    def __init__(self, vdoc: VirtualDocument, marks: Mapping[int, Sequence[PageEdit]], text: str) -> None:
        super().__init__(vdoc, text)
        self._marks = marks

    def _apply(self) -> None:
        for index, marks in self._marks.items():
            self._vdoc.set_annotations(index, (*self._vdoc.ordered[index].annotations, *marks))


class RemoveMarksCommand(_SnapshotCommand):
    """Take several marks for redaction away from several pages in one step (M216.9). A mark of another program is in
    the file, so an edit of its page says that it goes."""

    def __init__(self, vdoc: VirtualDocument, marks: Mapping[int, Sequence[Redaction | ForeignDeletion]],
                 text: str) -> None:
        super().__init__(vdoc, text)
        self._marks = marks

    def _apply(self) -> None:
        for index, marks in self._marks.items():
            gone = {id(mark) for mark in marks if isinstance(mark, Redaction)}
            left = [edit for edit in self._vdoc.ordered[index].annotations if id(edit) not in gone]
            self._vdoc.set_annotations(index, (*left, *(mark for mark in marks if isinstance(mark, ForeignDeletion))))


class RemoveAnnotationCommand(_SnapshotCommand):
    """Remove a highlight / text-box from a page (M20). Snapshot-based, so undo restores it."""

    def __init__(self, vdoc: VirtualDocument, index: int, annotation: object) -> None:
        super().__init__(vdoc, f"Remove {type(annotation).__name__.lower()}")
        self._index, self._annotation = index, annotation

    def _apply(self) -> None:
        self._vdoc.remove_annotation(self._index, self._annotation)


class SetAnnotationsCommand(_SnapshotCommand):
    """Set a page's whole annotation tuple in one undoable step — the z-order reorder (M59.8),
    where the ordering *is* the edit (paint order in the saved PDF + topmost-wins hit order)."""

    def __init__(self, vdoc: VirtualDocument, index: int, annotations: tuple[PageEdit, ...], text: str) -> None:
        super().__init__(vdoc, text)
        self._index, self._annotations = index, annotations

    def _apply(self) -> None:
        self._vdoc.set_annotations(self._index, self._annotations)


class ReplaceAnnotationCommand(_SnapshotCommand):
    """Swap one annotation descriptor for an updated one in place — moving a text box or editing
    its text (M21 follow-up). Snapshot-based, so it is one undo step and keeps z-order."""

    def __init__(self, vdoc: VirtualDocument, index: int, old: object, new: PageEdit, text: str | None = None) -> None:
        super().__init__(vdoc, text or f"Edit {type(old).__name__.lower()}")
        self._index, self._old, self._new = index, old, new

    def _apply(self) -> None:
        self._vdoc.replace_annotation(self._index, self._old, self._new)


# A stable, non-negative command id so consecutive nudges can merge on the QUndoStack (Qt merges
# only same-id commands whose mergeWith returns True). Arbitrary constant — just has to be unique
# among our mergeable commands, of which this is the only one.
NUDGE_COMMAND_ID = 0x4E75  # "Nu"


class NudgeCommand(_SnapshotCommand):
    """Arrow-key nudge of an object selection (M78.2): translate one page's ``pairs`` of
    ``(old, new)`` descriptors by a fixed step. Snapshot-based like every object edit, but
    **mergeable** so a held key's auto-repeat sweep collapses into a single undo step while each
    discrete tap stays its own step.

    Qt calls :meth:`redo` on push (applying the step and snapshotting), then — for a same-id
    successor — :meth:`mergeWith`. We absorb the successor only when it is an auto-repeat continuing
    *this* selection on the same page (its ``old`` marks are the marks we just produced), extending
    our after-snapshot so one Undo returns the objects to where the sweep began — never throwing
    them back to the origin on the first press of a held key.
    """

    def __init__(self, vdoc: VirtualDocument, index: int, pairs: Iterable[tuple[object, PageEdit]], auto_repeat: bool,
                 text: str) -> None:
        super().__init__(vdoc, text)
        self._index = index
        self._pairs = list(pairs)
        self._auto_repeat = auto_repeat
        self._old_marks = [old for old, _new in self._pairs]
        self._new_marks = [new for _old, new in self._pairs]

    def id(self) -> int:
        return NUDGE_COMMAND_ID

    def _apply(self) -> None:
        for old, new in self._pairs:
            self._vdoc.replace_annotation(self._index, old, new)

    def mergeWith(self, other: QUndoCommand) -> bool:
        if not isinstance(other, NudgeCommand):
            return False
        # Only holding a key (auto-repeat) coalesces; a discrete tap is its own undo step.
        if not other._auto_repeat:
            return False
        # Same page, and a continuation of the marks this command produced (so nudging a *different*
        # selection — or the same one after it was re-picked — starts a fresh step).
        if other._index != self._index or other._old_marks != self._new_marks:
            return False
        self._after = other._after
        self._new_marks = other._new_marks
        return True
