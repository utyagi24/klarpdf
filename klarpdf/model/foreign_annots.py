"""Foreign annotations — the ones *other* tools wrote (PLAN.md §R5, M66).

Everything before this milestone treated a PDF's existing annotations as untouchable scenery: they
are copied through by ``insert_pdf(annots=True)`` and otherwise ignored, because only annotations
carrying the :data:`~model.page_edits.KLARPDF_AUTHOR` tag round-trip into the editable model. That
is the right default — it is what guarantees a document edited here comes back byte-identical
wherever we did not touch it — but it also means a stray comment from Acrobat cannot be removed.

This module is the shared infrastructure for reaching them, built once and consumed by three verbs
across R5: **delete** (M66), **move** (M67), and **adopt-on-edit** (M68).

**Identity is the hard part, and it is why this is the keystone.** The obvious handle — the object's
``xref`` — is worthless to us: ``insert_pdf`` renumbers every object as it copies, so the xref a
foreign annotation has in the *source* is not the one it has in the *output*, and a descriptor
holding one would silently target the wrong annotation (or nothing) at materialise. So a foreign
annotation is named by its **lasting ID** (M112, :mod:`model.mark_ids`): its own ``/NM`` name when
that can be trusted, else a code computed from its type, box, note, author, colours and dates.

Until M112 the identity was a "fingerprint" of type, box and note alone, with no colour. Two marks
that differed only in colour got the same fingerprint and were told apart by their order on the
page, so a delete aimed at the second deleted the first. The ID puts everything that tells marks
apart into the code, and gives marks identical in all of it ``-1`` and ``-2`` by their order.

**Zero fidelity risk.** A deletion removes an annotation; it never rewrites one. Every annotation not
named by a :class:`ForeignDeletion` is copied through exactly as before, so this works for **every**
annotation type — including ones the model has no idea how to draw — and costs nothing in fidelity.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.mark_ids import mark_id_of, page_mark_ids, write_mark_id
from klarpdf.model.page_edits import KLARPDF_AUTHOR, AdditiveMark
from klarpdf.model.page_parts import Part
from klarpdf.model.pymupdf_constants import (
    PDF_ANNOT_CIRCLE,
    PDF_ANNOT_FREE_TEXT,
    PDF_ANNOT_HIGHLIGHT,
    PDF_ANNOT_INK,
    PDF_ANNOT_LINE,
    PDF_ANNOT_LINK,
    PDF_ANNOT_POPUP,
    PDF_ANNOT_SQUARE,
    PDF_ANNOT_SQUIGGLY,
    PDF_ANNOT_STRIKE_OUT,
    PDF_ANNOT_UNDERLINE,
    PDF_ANNOT_WIDGET,
)

if TYPE_CHECKING:  # named in annotations only: PageEdit is a name for the type checker alone
    from klarpdf.model.page_edits import PageEdit
    from klarpdf.model.tuples import Color

_mupdf = fitz.mupdf

# The annotations `page.annots()` leaves out: they are not marks.
_NOT_MARKS = frozenset({PDF_ANNOT_LINK, PDF_ANNOT_POPUP, PDF_ANNOT_WIDGET})


def is_foreign(annot: fitz.Annot) -> bool:
    """True for an annotation KlarPDF did not write.

    Our own marks are matched by author tag and round-trip into editable descriptors (M31), so they
    are emphatically *not* foreign: the model holds them, ID and all.
    """
    return (annot.info or {}).get("title") != KLARPDF_AUTHOR


@dataclass(frozen=True)
class ForeignAnnot:
    """A read-only view of one foreign annotation, for hit-testing and the UI.

    Not an editable descriptor — it never rides a ``PageRef``. It is what the viewer enumerates to
    draw a selection outline and offer a verb; the editable state is the :class:`ForeignDeletion`
    that a verb produces.
    """

    id: str                                      # its lasting ID (M112, `model.mark_ids`)
    kind: int                                    # a PDF_ANNOT_* value
    kind_name: str
    rect: tuple[float, float, float, float]
    contents: str
    author: str
    #: False for a mark that is hidden, or whose layer is off. Acrobat hides a note for each review status, such as
    #: "Accepted set by Priya", in the same place as the note it is about.
    on_screen: bool = True

    def bounding_rect(self) -> tuple[float, float, float, float]:
        """Its box — so ``mark_bounds`` and the viewer's outline helper work on it unchanged."""
        return self.rect

    @property
    def label(self) -> str:
        """What to call it in a menu — the type, plus the author when the file names one."""
        name = "Redaction Mark" if self.kind_name == "Redact" else self.kind_name   # "Delete Redact" is not clear
        return f"{name}{f' by {self.author}' if self.author else ''}"


@dataclass(frozen=True)
class ForeignDeletion:
    """A foreign annotation marked for removal at materialise (M66).

    Rides the ``PageRef`` like every other page edit, so it snapshots for undo/redo and follows its
    page through a reorder. Holds only the mark's ID — nothing about the annotation's content — so
    it stays a small frozen value.
    """

    mark_id: str
    label: str = ""          # what the UI called it, for a readable undo entry


@dataclass(frozen=True)
class ForeignMove:
    """A foreign annotation translated by ``(dx, dy)``, applied at materialise (M67).

    Deltas are in **fitz page coordinates** (y grows downward, the frame every other descriptor in
    this codebase uses); the conversion to PDF's y-up array values happens at apply time.

    Moves for one annotation **combine rather than stack**: dragging a mark twice replaces its
    descriptor with the summed delta. That matters for more than tidiness — a computed ID is made
    from the annotation's *box*, so a second descriptor keyed on the moved position would no longer
    match the annotation as it arrives at materialise. One descriptor per mark, always holding the
    ID the page arrived with, keeps identity stable. The save then writes that ID into the moved
    mark (M112), so it keeps the ID after the move as well.
    """

    mark_id: str
    dx: float
    dy: float
    label: str = ""


@dataclass(frozen=True)
class ForeignRename:
    """A copy of another program's mark, given an ID of its own (M112).

    Duplicating or pasting a page copies the marks on it, and a copy of another program's mark
    arrives with the original's name. Two marks would then share one ID, and an ID must name one
    mark. Our own marks are copied as descriptors and simply get a new ID
    (:func:`~model.page_edits.with_new_ids`), but another program's mark stays in its source page
    until the save copies it. So the page carries this record instead, and the save writes
    ``new_id`` into the copy (:func:`apply_foreign_edits`). The original keeps its name.

    Keyed, like the deletion and the move, on the ID the mark has on its source page. The app's
    other records for the copy keep using that ID, since they only need to find the mark on the
    page; ``new_id`` is the name the mark is saved with, and what an agent reads afterwards.
    """

    mark_id: str
    new_id: str


# ---- what may be dragged (M82) --------------------------------------------------
#
# A text markup's quads *describe text*: move it and it marks nothing — the reader is left with a
# yellow bar floating beside the sentence it was drawn on. Our **own** Highlight / Underline /
# Strikeout are deliberately undraggable for exactly that reason (they are not in
# `viewer.annotations.OBJECT_TYPES`), but the foreign path
# had no equivalent gate, so marks from another tool got a capability our identical ones are denied
# — and, because the move is applied at materialise, the displacement became permanent in the file.
#
# Squiggly rides along: it is text markup by the same definition, even though it is not among
# MODELED_KINDS and so cannot be adopted.
TEXT_MARKUP_KINDS = frozenset({
    PDF_ANNOT_HIGHLIGHT,
    PDF_ANNOT_UNDERLINE,
    PDF_ANNOT_STRIKE_OUT,
    PDF_ANNOT_SQUIGGLY,
})

# The three text marks the model holds, and the only kinds whose model carries a note (M81).
_TEXT_MARKS = frozenset({PDF_ANNOT_HIGHLIGHT, PDF_ANNOT_UNDERLINE, PDF_ANNOT_STRIKE_OUT})


def is_free_placed(mark: ForeignAnnot) -> bool:
    """Does this foreign mark sit **free on the page**, rather than describing text under it?

    The drag gate, and only the drag gate. Delete (M66) and adopt (M68) stay available for every
    type — nothing about *removing* or *editing* a mark depends on it being movable.
    """
    return mark.kind not in TEXT_MARKUP_KINDS


# Annotation dictionary keys holding page geometry as flat number arrays (x y x y …). All of them
# have to travel with a move, or the drawn appearance and the annotation's own geometry desync —
# a highlight whose /Rect moved but whose /QuadPoints did not would be re-derived back to its old
# position by any viewer that regenerates appearances from the quads.
_GEOMETRY_KEYS = ("Rect", "QuadPoints", "Vertices", "L", "CL", "InkList")


def _shifted(array: Any, dx: float, dy: float) -> str:
    """MuPDF's ``array`` of places as PDF text, with each ``x y`` pair moved.

    The numbers are read as numbers, and not found in the array's text, because a file can write them in many ways
    (#399): ``.75`` for 0.75, or ``12 0 R`` for an array that is an object of its own, which MuPDF looks up here. An
    array in the array, as in ``/InkList``, holds whole pairs. So the count starts again in each.

    They are written with five decimals and never as ``1.5e-06``, which PDF does not have: MuPDF wrote ``null`` for it.
    A mark that is dragged to the page's edge often gets such a number.

    **``dy`` is subtracted**: these arrays are in PDF user space, whose y axis grows *upward*, while the callers' deltas
    are in fitz page space, whose y grows downward.
    """
    moved = []
    for i in range(_mupdf.pdf_array_len(array)):
        item = _mupdf.pdf_array_get(array, i)
        if _mupdf.pdf_is_array(item):
            moved.append(_shifted(item, dx, dy))
        else:
            place = _mupdf.pdf_to_real(item) + (-dy if i % 2 else dx)
            moved.append(f"{place:.5f}".rstrip("0").rstrip("."))
    return f"[{' '.join(moved)}]"


def _translate_annot(annot: fitz.Annot, dx: float, dy: float) -> None:
    """Move one annotation by editing its geometry keys directly.

    Deliberately **not** ``Annot.set_rect``: that raises outright on the quad-based text markup types
    ("Highlight annotations have no Rect property"), so it cannot be the one path for "every
    annotation type". Editing the dictionary works for all of them and never goes near the
    appearance stream, which is what makes the "appearance preserved verbatim" guarantee literal —
    a rich callout box with a custom appearance moves with exactly zero degradation, because nothing
    re-renders it. The PDF spec maps an appearance's ``/BBox`` into ``/Rect``, so moving the rect
    moves what is drawn.
    """
    doc = annot.parent.parent
    for key in _GEOMETRY_KEYS:
        places = _mupdf.pdf_dict_gets(_mupdf.pdf_annot_obj(annot.this), key)
        if _mupdf.pdf_array_len(places):
            doc.xref_set_key(annot.xref, key, _shifted(places, dx, dy))


def read_foreign_annotations(page: fitz.Page) -> tuple[ForeignAnnot, ...]:
    """Every foreign annotation on ``page``, in the page's annotation order."""
    ids = page_mark_ids(page)
    found = []
    for annot in page.annots():
        if not is_foreign(annot):
            continue
        info = annot.info or {}
        rect = annot.rect
        found.append(
            ForeignAnnot(
                id=ids[annot.xref],
                kind=annot.type[0],
                kind_name=annot.type[1] or "Annotation",
                rect=(rect.x0, rect.y0, rect.x1, rect.y1),
                contents=info.get("content", ""),
                author=(info.get("title") or "").strip(),
                on_screen=Part("mark", page, annot.this).on_screen,
            )
        )
    return tuple(found)


# ---- adopt-on-edit (M68) --------------------------------------------------------
#
# Delete and move never look *inside* an annotation — that is what makes them safe for every type.
# Adoption is the opposite: it parses a foreign annotation into one of our descriptors so it becomes
# fully editable, which is only possible for the types the model actually represents, and only
# faithful when the annotation uses nothing the model cannot carry.
#
# The mechanism reuses M66 wholesale: adopting is a `ForeignDeletion` of the original plus the
# parsed descriptor added to the page. At materialise the original is stripped and ours is re-added,
# author-tagged — so an adopted mark round-trips from then on exactly like one we drew.

MODELED_KINDS = frozenset({
    PDF_ANNOT_HIGHLIGHT,
    PDF_ANNOT_UNDERLINE,
    PDF_ANNOT_STRIKE_OUT,
    PDF_ANNOT_INK,
    PDF_ANNOT_LINE,
    PDF_ANNOT_SQUARE,
    PDF_ANNOT_CIRCLE,
    PDF_ANNOT_FREE_TEXT,
})

# Base-14 DA font names the TextBox descriptor can represent. Anything else is a font we would
# silently swap for Helvetica.
_BASE14_DA = frozenset({"helv", "tiro", "cour"})

# The kinds the model draws as a stroke: a pen stroke, a line, a rectangle and an ellipse. Their
# descriptors hold a width, a dash and an opacity, but no comment.
_DRAWN_KINDS = frozenset({
    PDF_ANNOT_INK,
    PDF_ANNOT_LINE,
    PDF_ANNOT_SQUARE,
    PDF_ANNOT_CIRCLE,
})


def _dash_pattern(annot: fitz.Annot) -> list[float]:
    """The annotation's dash pattern as the file spells it, or ``[]`` when it is solid.

    Read from ``/BS /D`` directly where there is one, because PyMuPDF's ``annot.border`` rounds
    each dash to a whole number (``[3.5 1.5]`` comes back as ``(4, 2)``). A file with no ``/BS``
    can still dash through the older ``/Border`` array, which PyMuPDF reports only rounded.
    """
    kind, value = annot.parent.parent.xref_get_key(annot.xref, "BS/D")
    if kind == "array":
        try:
            return [float(token) for token in value.strip("[]").split()]
        except ValueError:
            pass                    # not plain numbers: a damaged file; take PyMuPDF's reading
    return [float(d) for d in (annot.border or {}).get("dashes") or ()]


def is_adoptable(annot: fitz.Annot) -> bool:
    """Can this foreign annotation be parsed into an editable model descriptor at all?"""
    return annot.type[0] in MODELED_KINDS


def _default_color_name(kind: int) -> str | None:
    """The name of the colour a mark of ``kind`` is given when its file gives it none, or ``None``
    for a kind whose model can hold no colour (a shape's border, a text box's fill)."""
    from klarpdf.model.markup_palette import nearest_name
    from klarpdf.model.page_edits import Highlight, InkStroke, Line, Strikeout, Underline

    defaults: dict[int, tuple[Color, str | None]] = {
        PDF_ANNOT_HIGHLIGHT: (Highlight.color, "highlight"),
        PDF_ANNOT_UNDERLINE: (Underline.color, "underline"),
        PDF_ANNOT_STRIKE_OUT: (Strikeout.color, "strikeout"),
        PDF_ANNOT_INK: (InkStroke.color, None),
        PDF_ANNOT_LINE: (Line.color, None),
    }
    if kind not in defaults:
        return None
    color, palette = defaults[kind]
    name = nearest_name(color, palette)
    return name.lower() if name else "the default colour"


def degradations(annot: fitz.Annot, *, new_color: bool = False, new_note: bool = False) -> list[str]:
    """Features this annotation carries that adoption would **lose**, in plain words.

    Adoption re-creates the mark from our own descriptor, so anything the descriptor cannot hold is
    dropped — and it must be said *before* the edit, with a way out, rather than discovered
    afterwards when the original is gone. Empty means adoption is lossless.

    ``new_color`` and ``new_note`` say that the same edit gives the mark a new colour or a new note,
    as the bridge's ``edit_annotations`` can (M112.2). The old colour or note is then replaced on
    purpose rather than lost, so what only it had is not listed: the colour items below, and the
    formatting of a text mark's note, which is what ``/RC`` holds on a highlight, underline or
    strike-through. Without this, recolouring a mark with no colour was refused for losing a colour
    it does not have. The app passes neither, because it adopts on a double-click, before any change.
    """
    doc = annot.parent.parent
    lost: list[str] = []

    def has(key: str) -> bool:
        kind, value = doc.xref_get_key(annot.xref, key)
        return kind not in ("null", "unknown") and bool(value)

    kind = annot.type[0]
    # On a text box, `/RC` formats the box's own text, which no note replaces.
    if has("RC") and not (new_note and kind in _TEXT_MARKS):
        lost.append("rich text formatting")
    # A callout is identified by its **intent** (`/IT /FreeTextCallout`), not by `/CL` being
    # present: PyMuPDF writes a degenerate `/CL` on every FreeText it creates, so testing for the
    # key would warn about ordinary text boxes. `/RD` is skipped for the same reason — it is a
    # routine rendering inset (border width), set on most annotations, and our parser already
    # accounts for it. A warning that fires on marks losing nothing is worse than none: it trains
    # people to click through the one that matters.
    if doc.xref_get_key(annot.xref, "IT")[1] == "/FreeTextCallout":
        lost.append("its callout line")
    if has("IRT"):
        lost.append("its reply thread")
    # /Contents — the mark's comment (M81.3). Until M81 this was checked nowhere, so adopting a
    # commented foreign highlight dropped the comment in silence and this function's own contract
    # ("empty means adoption is lossless") was false in two clicks on any reviewed PDF. The text
    # markup kinds now *carry* it (`note` on Highlight/Underline/Strikeout) and a FreeText's
    # /Contents **is** its text, so for those five nothing is lost and nothing is said. The four
    # drawn kinds have no field to hold a comment, so there the loss is real — and must be said.
    if kind in _DRAWN_KINDS and has("Contents"):
        lost.append("its comment")
    # The border (M155). Its colour, its width and whether it is dashed all come through: no
    # border colour stays no border, and a width of 0 stays 0 (#395). Two things about it do not.
    #
    # A dashed line, pen stroke or shape stays dashed, but with our spacing (`_dash_array`), so
    # only a different spacing is a loss. This used to say "its dashed border" for every dash,
    # while the mark came back dashed. A text box cannot hold a dash, so for it the dash is lost.
    pattern = _dash_pattern(annot)
    if pattern:
        if kind not in _DRAWN_KINDS:
            lost.append("its dashed border")
        else:
            from klarpdf.model.page_edits import _border_width, _dash_array

            if pattern != [float(d) for d in _dash_array(_border_width(annot))]:
                lost.append("its dash spacing")
    # A cloud edge (`/BE`), which MuPDF draws only above strength 0. The model has none, so an
    # edit drew the plain border without saying so.
    if (annot.border or {}).get("clouds", -1) > 0:
        lost.append("its cloud-shaped edge")
    # Colour (M174.1, #398). A mark holds RGB only. A grey comes through exactly, but a
    # printing-ink (CMYK) colour becomes the RGB it is drawn in, and the ink value itself is lost.
    # A text box can also give its text an ink colour, in `/DA`.
    colors = annot.colors or {}
    da_tokens = doc.xref_get_key(annot.xref, "DA")[1].split() if kind == PDF_ANNOT_FREE_TEXT else []
    ink = any(len(colors.get(key) or ()) == 4 for key in ("stroke", "fill")) or "k" in da_tokens
    if ink and not new_color:
        lost.append("its printing-ink colour (it will become the screen colour it is drawn in)")
    # A mark of these kinds always has a colour in the model, so one with none gets the default.
    # A shape with no border colour keeps having no border (M155), and a text box no fill.
    default = _default_color_name(kind)
    if default is not None and not colors.get("stroke") and not new_color:
        lost.append(f"its lack of colour (it will become {default})")
    # Opacity: only the drawn types carry /CA in the model (M59.9); the text-markup descriptors and
    # TextBox have no opacity field, so a translucent one would come back solid.
    if kind not in _DRAWN_KINDS:
        try:
            opacity = float(annot.opacity)
        except (TypeError, ValueError):
            opacity = 1.0
        if 0.0 <= opacity < 1.0:
            lost.append("its transparency")
    if kind == PDF_ANNOT_FREE_TEXT:
        from klarpdf.model.page_edits import _parse_freetext_da

        da = doc.xref_get_key(annot.xref, "DA")
        raw = da[1] if da[0] == "string" else ""
        token = next((t.lstrip("/").lower() for t in reversed(raw.split())
                      if t.startswith("/")), "")
        if token and token not in _BASE14_DA:
            lost.append("its font (it will become Helvetica)")
        # A FreeText we model has one text colour and an optional plain border; a coloured border
        # is on the richtext path we deliberately do not take (M27).
        if has("IC") and has("C"):
            lost.append("its separate border colour")
        _ = _parse_freetext_da
    return lost


def adopt_annotation(annot: fitz.Annot) -> AdditiveMark | None:
    """Parse a foreign annotation into an editable model descriptor, or ``None``.

    Uses :func:`model.page_edits.parse_annotation` — the *same* parser the round-trip path uses on
    our own marks — so an adopted annotation and one we drew ourselves cannot drift apart.

    The descriptor keeps the mark's ID (M112): its own name, or the code computed for it. The save
    writes it into the mark it draws, so an agent that read the ID before the adoption can still
    use it after.
    """
    if not is_adoptable(annot):
        return None
    from klarpdf.model.page_edits import parse_annotation

    return parse_annotation(annot, mark_id_of(annot))


def find_annotation(page: fitz.Page, mark_id: str) -> fitz.Annot | None:
    """The foreign annotation on ``page`` whose ID is ``mark_id``, else None."""
    ids = page_mark_ids(page)
    for annot in page.annots():
        if is_foreign(annot) and ids[annot.xref] == mark_id:
            return annot
    return None


def own_foreign_copies(doc: fitz.Document, page_index: int) -> None:
    """Give the page at ``page_index`` its own copy of each mark another program left on it (#498).

    When a save rebuilds the file and one source page appears twice, as after Duplicate Pages, the
    two output pages point at the **same** annotation objects (measured: both ``/Annots`` arrays
    hold one xref). A deletion still works on one page alone, since it only takes the mark out of
    that page's list. But a move or a new ID writes into the object itself, so it changed the mark
    on both pages. This copies each such object for this page and points the page's list at the
    copy. The drawing and the pop-up window stay shared, since nothing here writes to them.

    PyMuPDF keeps its own list of a page's marks, so the page is reloaded after the swap. It refuses
    while anything else holds the page, and every ``Annot`` does, so the marks are read here by
    object number and author rather than as ``Annot`` objects.
    """
    page = doc[page_index]
    listed = page.annot_xrefs()
    swapped: dict[int, int] = {}
    for xref, kind, _name in listed:
        # The kinds `page.annots()` returns, and of those, the ones another program wrote.
        if kind in _NOT_MARKS or doc.xref_get_key(xref, "T") == ("string", KLARPDF_AUTHOR):
            continue
        copy = doc.get_new_xref()
        doc.update_object(copy, doc.xref_object(xref))
        doc.xref_set_key(copy, "P", f"{page.xref} 0 R")
        swapped[xref] = copy
    if not swapped:
        return
    from klarpdf.model.replies import HELD

    for copy in swapped.values():   # a copied reply answers the copy of its mark (M239.3)
        kind, answered = doc.xref_get_key(copy, HELD)
        if kind == "xref" and int(answered.split()[0]) in swapped:
            doc.xref_set_key(copy, HELD, f"{swapped[int(answered.split()[0])]} 0 R")
    refs = [swapped.get(xref, xref) for xref, *_ in listed]
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{xref} 0 R" for xref in refs) + "]")
    doc.reload_page(page)


def apply_foreign_edits(page: fitz.Page, annotations: tuple[PageEdit, ...]) -> tuple[int, int]:
    """Apply this page's foreign-annotation deletions and moves. Returns ``(deleted, moved)``.

    Runs on the **materialised output page**, never a shared source.

    **IDs are resolved once, up front**, before anything is applied — a computed ID is made from the
    annotation's box, so moving an annotation changes it, and matching descriptor-by-descriptor as
    we went would make a move invalidate every later descriptor aimed at the same mark. Resolving
    first means every descriptor is matched against the page as it arrived. Our own marks have been
    stripped from the page by now, and that cannot change a foreign mark's ID: a computed code
    holds the author, so ours never count as its twins, and no name of ours is a name of theirs.

    A moved mark gets its ID written into it (M112). Its box has changed, and the box is part of a
    computed ID, so without this the next read would give it a different one. A copied mark gets
    the new ID its :class:`ForeignRename` gives it, moved or not.

    A descriptor whose target is not found is silently a no-op — the annotation may have been
    removed by an earlier redaction pass, or the page may have arrived from another document by
    drag/paste. Failing the save over a missing annotation would be much worse.
    """
    deletions = {mark.mark_id for mark in annotations if isinstance(mark, ForeignDeletion)}
    renames = {mark.mark_id: mark.new_id for mark in annotations if isinstance(mark, ForeignRename)}
    moves: dict[str, tuple[float, float]] = {}
    for mark in annotations:
        if isinstance(mark, ForeignMove):
            dx, dy = moves.get(mark.mark_id, (0.0, 0.0))
            moves[mark.mark_id] = (dx + mark.dx, dy + mark.dy)
    if not deletions and not moves and not renames:
        return (0, 0)

    ids = page_mark_ids(page)
    to_delete, to_move, to_name = [], [], []
    for annot in page.annots():
        if not is_foreign(annot):
            continue
        mark_id = ids[annot.xref]
        # Deletion wins over a move for the same mark: dragging something and then deleting it
        # should delete it, and a deleted annotation has no position worth computing.
        if mark_id in deletions:
            to_delete.append(annot)
            continue
        if mark_id in moves:
            to_move.append((annot, mark_id))
        if mark_id in moves or mark_id in renames:
            to_name.append((annot, renames.get(mark_id, mark_id)))

    for annot, mark_id in to_move:
        _translate_annot(annot, *moves[mark_id])
    for annot, saved_id in to_name:
        write_mark_id(annot, saved_id)
    for annot in to_delete:
        page.delete_annot(annot)
    return (len(to_delete), len(to_move))
