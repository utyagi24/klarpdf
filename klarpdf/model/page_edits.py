"""Page-content edits layer (PLAN.md §Next-release roadmap, M14).

The virtual-document model so far only *reorders* read-only source pages. This module is the home
for edits to page **content** — starting with **AcroForm field values** (M14) and extended with
annotations (highlight / text-box, M20) and **destructive redaction** (M21) in v0.4.0.

The hard constraint: source ``fitz.Document``s are shared across windows, so we never mutate them.
Instead the edit state lives in :class:`~model.virtual_document.VirtualDocument` (snapshotted for
undo/redo) and is applied only at **materialise**, on the freshly written *output* copy.

Form-field values are **document-level**: an AcroForm field is identified by name across the whole
document (the same field can have widgets on several pages, sharing one value), so values are keyed
by field name — not by page. This module provides:

* :func:`read_form_fields` — enumerate the fillable widgets (name/type/geometry/page) for the UI;
* :func:`apply_form_values` — write the stored values onto a materialised output document;
* :func:`describe_xfa` — report whether a document is an XFA form, which changes what filling
  its AcroForm widgets actually accomplishes (M94).

All three are GUI-free and headless-testable.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, NamedTuple, TypeAlias, TypeVar

import pymupdf as fitz

from klarpdf.model.button_answers import fill_button, is_button, on_state, shown_state, states_of
from klarpdf.model.field_drawing import field_box
from klarpdf.model.form_choices import Choices, choices_of, fill_choice, stored_answer
from klarpdf.model.mark_ids import new_mark_id, write_mark_id
from klarpdf.model.markup_palette import as_rgb
from klarpdf.model.page_text import box_outline
from klarpdf.model.pymupdf_constants import (
    PDF_ANNOT_CIRCLE,
    PDF_ANNOT_FREE_TEXT,
    PDF_ANNOT_HIGHLIGHT,
    PDF_ANNOT_INK,
    PDF_ANNOT_IS_HIDDEN,
    PDF_ANNOT_IS_NO_VIEW,
    PDF_ANNOT_LE_NONE,
    PDF_ANNOT_LE_OPEN_ARROW,
    PDF_ANNOT_LINE,
    PDF_ANNOT_SQUARE,
    PDF_ANNOT_STRIKE_OUT,
    PDF_ANNOT_UNDERLINE,
    PDF_FIELD_IS_READ_ONLY,
    PDF_FIELD_IS_REQUIRED,
    PDF_TX_FIELD_IS_MULTILINE,
    PDF_TX_FIELD_IS_PASSWORD,
    PDF_WIDGET_TYPE_CHECKBOX,
    PDF_WIDGET_TYPE_COMBOBOX,
    PDF_WIDGET_TYPE_LISTBOX,
    PDF_WIDGET_TYPE_RADIOBUTTON,
    PDF_WIDGET_TYPE_TEXT,
)
from klarpdf.model.text_answers import fill_text_field
from klarpdf.model.tuples import Box, Color, Point, Quad
from klarpdf.model.upright import turned_box, turned_point

# Widget types we treat as fillable (text, the button family, and the choice family).
FILLABLE_TYPES = frozenset(
    {
        PDF_WIDGET_TYPE_TEXT,
        PDF_WIDGET_TYPE_CHECKBOX,
        PDF_WIDGET_TYPE_RADIOBUTTON,
        PDF_WIDGET_TYPE_COMBOBOX,
        PDF_WIDGET_TYPE_LISTBOX,
    }
)


@dataclass(frozen=True)
class FormField:
    """One fillable widget occurrence, located in the *current* page order.

    A field may appear on more than one page (same ``name`` → shared value); each occurrence is a
    separate ``FormField`` so the UI can place an editor over every widget.
    """

    name: str
    type: int                       # a PDF_WIDGET_TYPE_* value
    type_string: str
    page_index: int                 # index into VirtualDocument.ordered (live page order)
    rect: tuple[float, float, float, float]  # widget box in unrotated page points
    choices: Choices | None          # what a dropdown or a list offers, else None
    current_value: object            # the source widget's existing value. A dropdown or list: Chosen, or a text
    # What it takes to *fill* this widget, as opposed to locate it (M94). Defaulted because a
    # NewField has none of it yet: it is not a widget until materialise, so its export values do
    # not exist to be reported.
    on_state: str | None = None      # a button's "on" export value — per widget, not a convention
    states: tuple[str, ...] = ()     # every appearance state it defines, e.g. ("Off", "2")
    flags: int = 0                   # raw /Ff
    max_len: int | None = None       # a text field's /MaxLen, else None
    hidden: bool = False             # the page does not show it
    size: float = 0.0                # the size of its letters in points, or 0 when the form leaves it open
    turn: int = 0                    # how far the page has to be turned for it to read upright: see `upright`

    # `read_only` / `required` are /Ff bits 1 and 2 and mean the same on every field type; the
    # rest do not, which is why only these four are named. Bit 13 is `multiline` on a text field,
    # `edit` on a choice field and unused on a button, so it is read only where it means that.
    @property
    def read_only(self) -> bool:
        return bool(self.flags & PDF_FIELD_IS_READ_ONLY)

    @property
    def required(self) -> bool:
        return bool(self.flags & PDF_FIELD_IS_REQUIRED)

    @property
    def multiline(self) -> bool:
        return self.type == PDF_WIDGET_TYPE_TEXT and bool(
            self.flags & PDF_TX_FIELD_IS_MULTILINE
        )

    @property
    def password(self) -> bool:
        """Whether it shows a star for each character of its answer."""
        return self.type == PDF_WIDGET_TYPE_TEXT and bool(self.flags & PDF_TX_FIELD_IS_PASSWORD)


def _current_value(widget: fitz.Widget, choices: Choices | None) -> object:
    if choices is not None:
        return stored_answer(widget, choices)
    return shown_state(widget) if is_button(widget) else widget.field_value


def read_form_fields(vdoc: VirtualDocument) -> list[FormField]:
    """Enumerate fillable widgets across the document's pages, in current page order.

    Includes fields the user has **placed but not yet saved** (M69 :class:`~model.form_fields.
    NewField`): they only become real widgets at materialise, but the whole point of the milestone is
    that a placed field behaves like any other, so the inline filler has to see it straight away.
    """
    from klarpdf.model.form_fields import NewField, widget_type

    fields: list[FormField] = []
    for page_index in range(vdoc.page_count):
        ref = vdoc.ordered[page_index]
        page = vdoc.page_of(ref)
        for mark in ref.annotations:
            if isinstance(mark, NewField) and mark.name:
                choices = Choices(words=mark.options, codes=mark.options) if mark.kind == "dropdown" else None
                fields.append(
                    FormField(
                        name=mark.name,
                        type=widget_type(mark.kind),
                        type_string=mark.kind,
                        page_index=page_index,
                        rect=mark.rect,
                        choices=choices,
                        current_value=mark.value if choices is None else choices.answer(mark.chosen),
                        turn=mark.turn,
                    )
                )
        for widget in page.widgets() or []:
            if widget.field_type not in FILLABLE_TYPES or not widget.field_name:
                continue
            r = widget.rect
            choices = choices_of(widget)
            fields.append(
                FormField(
                    name=widget.field_name,
                    type=widget.field_type,
                    type_string=widget.field_type_string,
                    page_index=page_index,
                    rect=(r.x0, r.y0, r.x1, r.y1),
                    choices=choices,
                    current_value=_current_value(widget, choices),
                    on_state=on_state(widget),
                    states=states_of(widget),
                    flags=widget.field_flags or 0,
                    max_len=widget.text_maxlen or None,
                    hidden=bool(widget._annot.flags & (PDF_ANNOT_IS_HIDDEN | PDF_ANNOT_IS_NO_VIEW)),
                    size=widget.text_fontsize or 0.0,
                    turn=field_box(widget).turn,
                )
            )
    return fields


# ---- XFA (M94) ---------------------------------------------------------------
#
# An XFA form (Adobe LiveCycle Designer) carries a second, parallel description of itself: an XML
# packet set under `/AcroForm/XFA`, of which `datasets` holds the values. Filling the AcroForm
# widgets does not touch it, so the file ends up asserting two different things — the widgets say
# filled, `datasets` says empty. Whether that matters depends on which half the reader believes:
#
# * **static** XFA (XFAF) — Acrobat renders the AcroForm appearance streams, so the values are
#   visible and correct on screen. Any consumer that reads `datasets` (agency intake tooling,
#   Acrobat's own form-data export) still sees an empty form.
# * **dynamic** XFA — the page content *is* generated from the XFA template, and the AcroForm
#   widgets are a fallback for viewers that cannot do that.
#
# The discriminator is `<dynamicRender>` in the `config` packet, and it must be read by **value**,
# not by presence: the SSA-3 that prompted this contains the element set to `forbidden`, so a
# presence check calls the one form we have measured dynamic when it is static.

# `[(name) N 0 R ...]` — the /XFA array alternates packet names with the streams holding them.
_XFA_PACKET = re.compile(r"\((?P<name>[^()]*)\)\s*(?P<xref>\d+)\s+0\s+R")
_DYNAMIC_RENDER = re.compile(r"<dynamicRender[^>]*>\s*([^<\s]*)")


def describe_xfa(doc: fitz.Document) -> dict[str, Any] | None:
    """Describe ``doc``'s XFA form, or ``None`` if it has none.

    Returns ``{"packets": [...], "dynamic": bool}``. ``dynamic`` is conservative in the direction
    that matters: an unreadable or absent ``config`` packet reports ``False``, matching the PDF
    spec's default (static), while anything that says ``required`` reports ``True``.
    """
    try:
        kind, value = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/XFA")
    except Exception:  # noqa: BLE001 — not a PDF with a catalog we can read; not an XFA form
        return None
    if kind == "null" or not value:
        return None
    packets = {name: int(xref) for name, xref in _XFA_PACKET.findall(value)}
    if not packets:
        # `/XFA` may be a single stream rather than the named-packet array. It is still XFA; we
        # just cannot name its parts, and `config` is not separately addressable.
        return {"packets": [], "dynamic": False}
    return {"packets": sorted(packets), "dynamic": _is_dynamic(doc, packets.get("config"))}


def _is_dynamic(doc: fitz.Document, config_xref: int | None) -> bool:
    """Does the ``config`` packet ask for dynamic rendering?"""
    if not config_xref:
        return False
    try:
        config = doc.xref_stream(config_xref).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 — a packet we cannot read tells us nothing; assume static
        return False
    match = _DYNAMIC_RENDER.search(config)
    return match is not None and match.group(1).strip() == "required"


# ---- annotations (per-page; ride the PageRef, applied at materialise — v0.4.0) ----
#
# Frozen + hashable so they can live inside a frozen PageRef and be snapshotted for undo/redo.
# Geometry is in unrotated page points (the same space text selection + the viewer overlays use).

# Author tag stamped on every annotation KlarPDF bakes in. It is the hook a future "round-trip"
# milestone (re-open + edit/remove saved annotations — PLAN.md §Future enhancements) needs to tell
# *our* annotations from ones other tools wrote, so it can read only ours back into the model and
# strip-then-re-add them at save without duplicating. Costs nothing today.
KLARPDF_AUTHOR = "klarpdf"


# A note is a *field of its host mark*, not an object of its own (M81). That is what makes the
# owner's rules 2 and 5 — "removing the mark removes its note", "a later mark over the same text
# neither moves nor copies it" — fall out with no code: there is no second object, no parent
# pointer and no referential integrity to keep. The PDF side already exists: a markup annotation's
# ``/Contents`` *is* a comment on that mark, which is what Acrobat, Preview and Edge read and write,
# so the note round-trips through :func:`apply_annotations` / :func:`parse_annotation` with no new
# PDF construct. Verified on the pinned PyMuPDF: the text reaches neither ``search_for`` nor
# ``get_text``, so notes stay invisible to Find (annotation text is not body text — PR #190).


@dataclass(frozen=True)
class Highlight:
    """A text highlight over one or more word boxes (non-destructive — the text stays intact)."""

    rects: tuple[tuple[float, float, float, float], ...]
    color: tuple[float, float, float] = (1.0, 0.86, 0.10)  # marker yellow
    note: str = ""    # the mark's comment — its PDF /Contents (M81); "" writes no key at all
    id: str = field(default_factory=new_mark_id, compare=False)  # the lasting ID (M112): see `mark_ids`


@dataclass(frozen=True)
class Underline:
    """A text underline over one or more line bars (M56 — same text-quad path as Highlight)."""

    rects: tuple[tuple[float, float, float, float], ...]
    color: tuple[float, float, float] = (0.86, 0.10, 0.10)  # redline red
    note: str = ""
    id: str = field(default_factory=new_mark_id, compare=False)  # the lasting ID (M112): see `mark_ids`


@dataclass(frozen=True)
class Strikeout:
    """A text strike-through over one or more line bars (M56 — the Highlight quad path)."""

    rects: tuple[tuple[float, float, float, float], ...]
    color: tuple[float, float, float] = (0.86, 0.10, 0.10)
    note: str = ""
    id: str = field(default_factory=new_mark_id, compare=False)  # the lasting ID (M112): see `mark_ids`


@dataclass(frozen=True)
class InkStroke:
    """A freehand pen mark: one or more point paths, fixed width (M57).

    PDF ink carries no pressure, so the width is uniform by design (PLAN.md M58). ``paths`` is a
    tuple of paths, each a tuple of ``(x, y)`` points in unrotated page points — one descriptor
    holds one drawn gesture (possibly multi-path later; the M58 pen commits one path per stroke).
    """

    paths: tuple[tuple[tuple[float, float], ...], ...]
    color: tuple[float, float, float] = (0.86, 0.10, 0.10)
    width: float = 2.0
    opacity: float = 1.0
    dashed: bool = False   # dashed stroke (a PDF /BS /D border), else solid
    id: str = field(default_factory=new_mark_id, compare=False)  # the lasting ID (M112): see `mark_ids`

    def bounding_rect(self) -> tuple[float, float, float, float]:
        xs = [p[0] for path in self.paths for p in path]
        ys = [p[1] for path in self.paths for p in path]
        return (min(xs), min(ys), max(xs), max(ys))


@dataclass(frozen=True)
class Line:
    """A straight line, optionally arrow-ended (M57). Arrow heads are open arrows — booleans in
    the model (we write one style); any non-plain PDF end style reads back as ``True``. Since M74
    the ends are *style* (Preview's model — set from the picker, restyled in place like colour),
    which is also what made a both-ended line drawable; a pre-R6 Arrow reads back as
    ``Line(arrow_end=True)`` unchanged."""

    start: tuple[float, float]
    end: tuple[float, float]
    color: tuple[float, float, float] = (0.86, 0.10, 0.10)
    width: float = 2.0
    arrow_start: bool = False
    arrow_end: bool = False
    opacity: float = 1.0
    dashed: bool = False   # dashed stroke (a PDF /BS /D border), else solid
    id: str = field(default_factory=new_mark_id, compare=False)  # the lasting ID (M112): see `mark_ids`

    def bounding_rect(self) -> tuple[float, float, float, float]:
        return (
            min(self.start[0], self.end[0]),
            min(self.start[1], self.end[1]),
            max(self.start[0], self.end[0]),
            max(self.start[1], self.end[1]),
        )


@dataclass(frozen=True)
class Shape:
    """A rectangle or ellipse (M57). ``kind`` is ``"rect"`` or ``"ellipse"``; ``fill_color``
    ``None`` leaves the interior transparent (outline only).

    ``color`` is the border's colour, and ``None`` means the shape has no border (M155). That is
    how the file says it too: an empty border colour (``/C []``), which MuPDF draws as the fill
    alone. ``width`` stays when the border goes, so a border turned back on comes back as thick as
    it was. A ``width`` of 0 is a file's own zero width, kept as it came: MuPDF and Qt both draw it
    one pixel wide.
    """

    kind: str
    rect: tuple[float, float, float, float]
    color: tuple[float, float, float] | None = (0.86, 0.10, 0.10)
    width: float = 2.0
    fill_color: tuple[float, float, float] | None = None
    # Constant opacity for the whole mark (PDF ``/CA``), 0..1. PDF applies it to outline *and*
    # fill together — there is no fill-only alpha on an annotation — so a translucent fill means
    # a translucent mark. This is the lever for "my filled box hides the text underneath":
    # annotations always paint above the page content, so z-order can never put one behind text.
    opacity: float = 1.0
    dashed: bool = False   # dashed outline (a PDF /BS /D border), else solid
    id: str = field(default_factory=new_mark_id, compare=False)  # the lasting ID (M112): see `mark_ids`

    def bounding_rect(self) -> tuple[float, float, float, float]:
        return self.rect


@dataclass(frozen=True)
class TextBox:
    """A free-text note box, with optional styling baked at materialise (M27 — styled text boxes).

    Every style field rides the descriptor (not hard-coded at materialise), so it snapshots for
    undo/redo and carries across windows exactly like the geometry:

    * ``fontname`` — a PyMuPDF base-14 **family** selector: ``helv`` (Helvetica, the default),
      ``tiro`` (Times), ``cour`` (Courier). On the FreeText *appearance* path a base-14 name encodes
      only the family: PyMuPDF collapses the bold/italic variant names (``hebo`` / ``heit`` …) onto
      the same ``/Helv`` font in the DA string and renders them identically, so weight/slant cannot
      be carried this way (it would need the richtext path — out of scope for M27, see PLAN.md §M27).
    * ``fontsize`` / ``color`` — point size + RGB text colour (baked into the annot's DA string).
    * ``fill_color`` — the box's background fill (annot ``/C``); ``None`` = no fill (transparent).
      Read back only when the box's own drawing paints it (:func:`_freetext_fill`).
    * ``border_width`` — the box outline thickness in points (annot ``/BS /W``); ``0`` = no outline.
      A drawn outline is black — the simple FreeText path carries no separate border colour (setting
      ``border_color`` there raises; that, too, needs richtext).
    """

    rect: tuple[float, float, float, float]
    text: str
    fontsize: float = 11.0
    color: tuple[float, float, float] = (0.0, 0.0, 0.0)
    fontname: str = "helv"
    fill_color: tuple[float, float, float] | None = None
    border_width: float = 0.0
    # M78.3: whether the box hugs its longest line (``True``, the default — a new box grows to fit
    # its text) or its ``rect`` **width is authoritative** and the text wraps inside it (``False`` —
    # set by dragging the right-edge width handle). Height always auto-fits the (wrapped) text. Not
    # written to the PDF: on round-trip it is inferred from whether the drawing wrapped the text
    # (see :func:`parse_annotation`).
    auto_width: bool = True
    # M164: where this box's drawing starts its first line, as ``(x, baseline)`` from the box's
    # top-left. Set on a box read back from a file, so that text already saved stays where the file
    # has it; ``None`` on a box being authored, which takes the layout in :func:`textbox_origin`.
    # Not compared: it says where the text was drawn, not what the box is, so a box re-opened and
    # left as it was is still the same box.
    origin: tuple[float, float] | None = field(default=None, compare=False)
    # How far the page was turned when the box was added (M238): the text reads upright on that page. ``origin`` and the
    # layout below are in the box's upright frame. See `upright`.
    turn: int = 0
    id: str = field(default_factory=new_mark_id, compare=False)  # the lasting ID (M112): see `mark_ids`


class Searched(NamedTuple):
    """The words that somebody searched for, and the options of the search."""

    words: str
    match_case: bool = False
    whole_words: bool = False


@dataclass(frozen=True)
class Redaction:
    """One or more regions to **destructively** remove (M21).

    Unlike :class:`Highlight` / :class:`TextBox` (which merely overlay), a redaction deletes everything under its
    shapes, and each is painted with an opaque ``fill`` (black by default).
    :class:`~klarpdf.model.redacted_copy.RedactedCopy` writes the file.

    ``rects`` is a tuple (mirroring :class:`Highlight`): a region drag is a single rect, while a
    text-flow "Redact Selection" is one rect **per line** — unioned into a continuous bar so the
    redaction reveals neither word boundaries nor word lengths (a known de-anonymisation leak).
    Rides the PageRef like the others, so it follows the page through reorder and snapshots for
    undo/redo.
    """

    rects: tuple[Box, ...]
    fill: Color = (0.0, 0.0, 0.0)
    #: The shape in each of ``rects``, which tilts with text drawn at an angle. Empty when all of them are upright.
    outlines: tuple[Quad, ...] = ()
    #: The letters it is for. A region that the reader drew has none.
    own: frozenset[LetterId] = frozenset()
    #: The search it is from, and the longer word that the match is only a part of.
    search: Searched | None = None
    inside: str | None = None
    #: The words it is for with those around them, and the labels of the match, such as "Covered text". For the list of
    #: marks (M216.9). An area has none.
    snippet: str = ""
    labels: tuple[Label, ...] = ()

    @property
    def shapes(self) -> tuple[Quad, ...]:
        """What it covers."""
        return self.outlines or tuple(map(box_outline, self.rects))


#: The mark kinds a save can write by **appending** to the file it was given (M116) — the
#: whitelist the incremental route is gated on, and exactly the set :func:`apply_annotations`
#: draws. Each one adds a PDF annotation object to a page and touches nothing else: no page
#: content is rewritten, nothing already in the file is removed, and the document's own furniture
#: is not read, let alone changed.
#:
#: **A whitelist, not a blacklist, and the asymmetry is the reason.** A kind wrongly left out costs
#: a full rewrite, which is what every save did before M116. A kind wrongly let in appends over
#: something that was supposed to be *destroyed* — a redaction, whose original bytes then stay in
#: the file's previous revision, recoverable by anything that reads a PDF properly. So the next
#: descriptor added to this module is non-additive on the day it lands rather than on the day
#: somebody remembers this paragraph, and `tests/test_incremental_save.py` fails until its
#: classification is written down either way.
#:
#: What is deliberately **not** here, and why:
#:
#: * :class:`Redaction` — destructive; see above. Excluded twice over, since the append also runs
#:   below the ``garbage=1`` orphan floor (`GARBAGE_COPY` in `klarpdf/model/edit_engine.py`).
#: * ``Stamp`` / ``ImageStamp`` (:mod:`model.content_marks`) — they bake into the page's *content
#:   stream*, which is a rewrite of the page rather than an addition to it.
#: * ``ForeignDeletion`` / ``ForeignMove`` / ``ForeignRename`` (:mod:`model.foreign_annots`) — all
#:   act on an annotation the file already carries: one removes it, one moves it, one renames a
#:   copy of it. None is additive, and the deletion leaks the same way a redaction does.
#: * ``NewField`` (:mod:`model.form_fields`) — adds a widget *and* enrols it in the document's
#:   AcroForm field tree. Appendable in principle; left out because "only annotations" is a claim
#:   this milestone can prove, and the form paths were not measured.
ADDITIVE_MARK_TYPES = (Highlight, Underline, Strikeout, InkStroke, Line, Shape, TextBox)

#: The three marks laid over text. They share ``rects``, ``color`` and ``note``.
TextMarkup = Highlight | Underline | Strikeout


#: A mark this module can read back from a saved file: :func:`parse_annotation`. The same classes
#: as :data:`ADDITIVE_MARK_TYPES`, as a type.
AdditiveMark = TextMarkup | InkStroke | Line | Shape | TextBox

if TYPE_CHECKING:  # named in annotations only: these modules import this one
    from klarpdf.model.content_marks import ImageStamp, Stamp
    from klarpdf.model.find_text import Label
    from klarpdf.model.foreign_annots import ForeignDeletion, ForeignMove, ForeignRename
    from klarpdf.model.form_fields import NewField
    from klarpdf.model.page_letters import LetterId
    from klarpdf.model.virtual_document import VirtualDocument

    #: Every kind of mark a page can carry.
    Mark = AdditiveMark | Redaction | Stamp | ImageStamp | NewField

    #: Everything a page's ``annotations`` can hold: its marks, and the records of the file's own
    #: annotations that were moved, deleted (M66, M67) or copied with a new ID (M112).
    PageEdit: TypeAlias = Mark | ForeignDeletion | ForeignMove | ForeignRename

#: One kind of mark, the same on the way out as on the way in: a mark moved is the same kind of mark.
_M = TypeVar("_M", bound="Mark")

#: Anything a page's ``annotations`` holds, the same on the way out as on the way in.
_E = TypeVar("_E", bound="PageEdit")


def mark_id(mark: object) -> str | None:
    """The lasting ID of a mark that has one (M112), else ``None``.

    The seven kinds a save writes as annotations have one. A redaction, a stamp, an image, a new
    form field and the records of another program's marks do not: see :mod:`model.mark_ids`.
    """
    return mark.id if isinstance(mark, ADDITIVE_MARK_TYPES) else None


def with_new_ids(marks: Iterable[_E], taken: set[str]) -> tuple[_E, ...]:
    """``marks`` with a new ID for each one whose ID is in ``taken`` (M112).

    For a paste: a copied mark must not share its ID with the mark it was copied from, or an ID
    would name two marks. A mark whose ID is not in the document keeps it, so pages or marks that
    were cut and pasted keep their IDs, as a move should. ``taken`` grows with every ID kept or
    given, so two copies pasted at once do not share one either.
    """
    result: list[_E] = []
    for mark in marks:
        if isinstance(mark, ADDITIVE_MARK_TYPES):
            renamed = replace(mark, id=new_mark_id()) if mark.id in taken else mark
            taken.add(renamed.id)
            result.append(renamed)
        else:
            result.append(mark)
    return tuple(result)


def is_additive_mark(mark: object) -> bool:
    """Is ``mark`` one of the kinds a save can write by appending? See :data:`ADDITIVE_MARK_TYPES`.

    Unknown kinds answer **False** — that is the whole point of asking here rather than testing
    for the destructive ones at the call site.
    """
    return isinstance(mark, ADDITIVE_MARK_TYPES)


def translate_mark(mark: _M, dx: float, dy: float) -> _M:
    """The same descriptor moved by ``(dx, dy)`` — the one move primitive for every free-placed
    geometry (M58 drag-move, M59 paste-with-offset). Frozen value objects in, new ones out."""
    from dataclasses import replace

    from klarpdf.model.content_marks import CONTENT_MARK_TYPES
    from klarpdf.model.form_fields import NewField

    if isinstance(mark, (TextBox, Shape, NewField) + CONTENT_MARK_TYPES):
        x0, y0, x1, y1 = mark.rect
        return replace(mark, rect=(x0 + dx, y0 + dy, x1 + dx, y1 + dy))
    if isinstance(mark, Line):
        return replace(mark, start=(mark.start[0] + dx, mark.start[1] + dy),
                       end=(mark.end[0] + dx, mark.end[1] + dy))
    if isinstance(mark, InkStroke):
        return replace(mark, paths=tuple(tuple((x + dx, y + dy) for x, y in path)
                                         for path in mark.paths))
    raise TypeError(f"not a movable mark: {type(mark).__name__}")


def turned_mark(mark: _M, by: int) -> _M:
    """``mark`` for a page that shows turned ``by`` degrees further clockwise than its own, so that it looks the same
    there (M238). Where it is has to be set after this."""
    from klarpdf.model.content_marks import CONTENT_MARK_TYPES
    from klarpdf.model.form_fields import NewField

    if isinstance(mark, (TextBox, NewField) + CONTENT_MARK_TYPES):
        return replace(mark, rect=turned_box(mark.rect, -by), turn=(mark.turn + by) % 360)
    if isinstance(mark, Shape):
        return replace(mark, rect=turned_box(mark.rect, -by))
    if isinstance(mark, Line):
        return replace(mark, start=turned_point(mark.start, -by), end=turned_point(mark.end, -by))
    if isinstance(mark, InkStroke):
        return replace(mark, paths=tuple(tuple(turned_point(point, -by) for point in path) for path in mark.paths))
    raise TypeError(f"not a movable mark: {type(mark).__name__}")


def moved_with_page(edit: PageEdit, dx: float, dy: float, renamed: Mapping[str, str]) -> PageEdit:
    """``edit`` where it was on the page, after the corner that places are measured from moved (M228): the page is shown
    without the crop its file gives it. ``renamed`` has the new IDs of the other programs' marks on the page."""
    from klarpdf.model.foreign_annots import ForeignDeletion, ForeignMove, ForeignRename
    from klarpdf.model.redact_page import moved

    if isinstance(edit, (ForeignDeletion, ForeignMove, ForeignRename)):
        return replace(edit, mark_id=renamed.get(edit.mark_id, edit.mark_id))
    if isinstance(edit, Redaction):
        return replace(edit, rects=_moved_boxes(edit.rects, dx, dy),
                       outlines=tuple(moved(outline, fitz.Matrix(1, 0, 0, 1, dx, dy)) for outline in edit.outlines),
                       own=frozenset((ch, (x + dx, y + dy), n) for ch, (x, y), n in edit.own))
    if isinstance(edit, (Highlight, Underline, Strikeout)):
        return replace(edit, rects=_moved_boxes(edit.rects, dx, dy))
    return translate_mark(edit, dx, dy)


def _moved_boxes(boxes: Iterable[Box], dx: float, dy: float) -> tuple[Box, ...]:
    return tuple((x0 + dx, y0 + dy, x1 + dx, y1 + dy) for x0, y0, x1, y1 in boxes)


# ---- the geometry chokepoint (M83.2) --------------------------------------------
#
# A ``PageRef.annotations`` tuple is **heterogeneous**: real marks plus non-geometric bookkeeping
# descriptors — `ForeignDeletion` (mark_id, label), `ForeignMove` (mark_id, dx, dy, label) and
# `ForeignRename` (mark_id, new_id). Riding the same tuple is deliberate (M66/M67): it is how they
# snapshot for undo and follow their page through a reorder. But nothing enforced the split. Five
# places walked the tuple; four happened to `isinstance`-guard first and one resolved geometry with
# `annot.rects if hasattr(annot, "rects") else annot.rect`, which assumed every entry had some. On a
# document with a foreign annotation deleted, moved or adopted it raised `AttributeError` inside a
# Qt virtual — Qt swallows those, so the app survived and **every right-click in the page view went
# dead**, silently (M83.1).
#
# So the question "does this descriptor describe a region of the page?" gets exactly one answer,
# here, and every hit-test asks it. `rects_of` is **total**: it never raises, and a descriptor that
# declares no geometry at all yields `()` — so the hit-tests skip it by iterating zero times rather
# than by remembering to guard. That is the direction that fails safe, and it is what makes the
# next non-geometric descriptor a no-op instead of a repeat of this bug.


def rects_of(mark: object) -> tuple[Box, ...]:
    """Every box ``mark`` paints, in unrotated page points — ``()`` if it paints none.

    The single source of "what geometry does this descriptor have". Text markup and redactions carry
    ``rects`` (one bar per text line); drawn marks derive one box from their own points via
    ``bounding_rect()``; free-placed marks carry a ``rect``. Anything else — the foreign-annotation
    bookkeeping — has no geometry and says so.
    """
    rects = getattr(mark, "rects", None)
    if rects is not None:
        return tuple(rects)
    if hasattr(mark, "bounding_rect"):
        return (mark.bounding_rect(),)
    rect = getattr(mark, "rect", None)
    return (rect,) if rect is not None else ()


def mark_bounds(mark: object) -> Box:
    """A mark's single bounding rect — the union of :func:`rects_of`, so it shares one geometry
    source with the hit-tests rather than re-deriving it (a text box's own rect, a drawn mark's
    ``bounding_rect()``, and now also the union of a multi-line markup's bars).

    Raises ``ValueError`` on a descriptor with no geometry: every caller here is asking "where do I
    draw this mark's outline / handles", a question a ``ForeignDeletion`` has no answer to, and a
    silent zero rect would put selection chrome at the page corner.
    """
    boxes = rects_of(mark)
    if not boxes:
        raise ValueError(f"no geometry on {type(mark).__name__}")
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


# A page's annotation tuple **is** its z-order: later entries paint on top (both in the viewer
# overlay and in the saved PDF, since :func:`apply_annotations` writes them in order), and the
# hit-tests walk it reversed so the topmost wins. So "bring to front" is just a list reorder —
# no new state, and it moves paint order and click order together, which is what users expect.
Z_ORDER_ACTIONS = ("front", "forward", "backward", "back")


def _mark_positions(annotations: tuple[PageEdit, ...], marks: Iterable[object]) -> list[int]:
    """Where each of ``marks`` sits in ``annotations`` — identity first, then the first unclaimed
    value-equal entry (frozen value objects can be handed back as equal-but-distinct copies), so a
    reorder never silently skips a mark. Unfound marks are dropped."""
    used: set[int] = set()
    found = []
    for mark in marks:
        position = next((i for i, a in enumerate(annotations) if i not in used and a is mark), -1)
        if position < 0:
            position = next((i for i, a in enumerate(annotations) if i not in used and a == mark), -1)
        if position >= 0:
            used.add(position)
            found.append(position)
    return found


def reorder_marks(annotations: tuple[PageEdit, ...], marks: Iterable[object], action: str) -> tuple[PageEdit, ...]:
    """``annotations`` with ``marks`` moved in z-order (M59.8).

    ``front`` / ``back`` jump the whole set to the top / bottom, keeping the moved marks in their
    existing relative order; ``forward`` / ``backward`` step each one past its nearest unselected
    neighbour (walking from the far end, so a run of selected marks shifts together instead of
    piling up). Returns the tuple unchanged when there is nothing to do.
    """
    positions = set(_mark_positions(annotations, marks))
    if not positions or action not in Z_ORDER_ACTIONS:
        return annotations
    items = list(annotations)
    if action in ("front", "back"):
        moved = [items[i] for i in sorted(positions)]
        rest = [a for i, a in enumerate(items) if i not in positions]
        return tuple(rest + moved if action == "front" else moved + rest)
    step = 1 if action == "forward" else -1
    # Walk from the end the marks are heading towards, so each moves at most one place and a
    # contiguous run keeps its shape.
    sweep = range(len(items) - 2, -1, -1) if step > 0 else range(1, len(items))
    live = set(positions)
    for i in sweep:
        j = i + step
        if i in live and j not in live:
            items[i], items[j] = items[j], items[i]
            live.discard(i)
            live.add(j)
    return tuple(items)


# ---- text-markup merge (M59.10): one layer per type, per region ----------------
#
# Highlight / underline / strikeout are *paint on text*, not stacked objects: marking a span that
# is already marked must fold into what is there, never add a second descriptor on top of it. Two
# copies looked identical but took two Removes to clear (the hit-test returns the topmost only),
# and a re-colour left the old colour hidden underneath.
#
# The merge is scoped **per type** — a yellow highlight and a red underline on the same words are
# independent layers and stay so — and runs at the granularity the marks are already stored in:
# one unioned bar per text line (see MainWindow._selection_line_bars). So resolving an overlap is
# 1-D interval arithmetic on x *within* a line band, not 2-D clipping.

# A surviving sliver narrower than this is whitespace, not a mark — dropped rather than left as a
# hairline the user can see but not easily hit.
_MIN_BAR_WIDTH = 1.0
# Float-noise slack for "these bars touch" / "this is the same colour". Colours matter because a
# saved-and-reopened mark comes back through PDF floats (read_klarpdf_annotations), so an exact
# == against a palette tuple would miss and wrongly treat a re-highlight as a colour change.
_TOL = 0.01
# Separator when a merge absorbs several noted marks into one (M81.2). A blank line, so two
# inherited notes read as the two separate remarks they were rather than one run-on sentence.
_NOTE_JOIN = "\n\n"

# How much `add_rect_annot` / `add_circle_annot` grow a shape's `/Rect` per side when they bake its
# appearance — which :func:`parse_annotation` has to undo to recover the box the user drew.
#
# **A measured constant, not `width / 2`, and the difference was a silent corruption** (#292). The
# reasonable assumption is that a stroke centred on the path overhangs by half its width, so the
# grown rect should track the border. PyMuPDF does not do that: measured on the pinned 1.27.2.3
# across widths **0.25 to 20.0**, for `add_rect_annot` and `add_circle_annot` alike, the growth is
# **exactly 1.0 pt per side at every width**.
#
# The two agree at exactly **2.0** — which is `Shape.width`'s own default, and the only reason this
# went unseen for so long. At any other width the mismatch is a per-save drift in the authored box:
# a 6 pt shape shrank 2 pt a side per save, a 0.5 pt one grew 0.75, silently, on every save that
# redraws the mark. Since M117 an appending save leaves marks it is not changing alone, so it takes
# a rewriting save (a rotation, a redaction, a page move, a form fill, a flatten) to move them.
#
# **`FreeText` is genuinely different and keeps `border_width / 2`** — its growth really does track
# the border, measured separately. Two insets in one module that look like they should match and
# must not, which is why both now carry their measurement.
_SHAPE_RECT_GROWTH = 1.0


def _same_line(a: Sequence[float], b: Sequence[float]) -> bool:
    """Do two bars sit on the same text line? Midpoint-containment either way, rather than equal
    y-bounds: a partial selection can omit a tall word and shrink the band it produces."""
    a_mid, b_mid = (a[1] + a[3]) / 2, (b[1] + b[3]) / 2
    return b[1] <= a_mid <= b[3] or a[1] <= b_mid <= a[3]


def _x_overlap(a: Sequence[float], b: Sequence[float]) -> bool:
    return _same_line(a, b) and a[0] < b[2] - _TOL and b[0] < a[2] - _TOL


def _same_color(a: Sequence[float], b: Sequence[float]) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= _TOL for x, y in zip(a, b, strict=True))


def _union_bars(bars: Iterable[Sequence[float]]) -> tuple[Box, ...]:
    """Fold bars into the fewest rects: same-line ones that overlap or touch become one, each
    taking the union y-band so a taller word in either pass keeps its coverage. Bars separated by
    a real gap stay separate rects **of the same mark** — the gap is whitespace the user did not
    select, and one mark is all it takes for one Remove to clear the lot."""
    merged: list[list[float]] = []
    for bar in sorted(bars, key=lambda r: (r[1], r[0])):
        for other in merged:
            if _same_line(bar, other) and bar[0] <= other[2] + _TOL and other[0] <= bar[2] + _TOL:
                other[0], other[1] = min(other[0], bar[0]), min(other[1], bar[1])
                other[2], other[3] = max(other[2], bar[2]), max(other[3], bar[3])
                break
        else:
            merged.append(list(bar))
    return tuple((bar[0], bar[1], bar[2], bar[3]) for bar in merged)


def _subtract_bars(bars: Iterable[Sequence[float]], cutters: Collection[Sequence[float]]) -> tuple[Box, ...]:
    """``bars`` with every ``cutters`` span cut out of it, per line. A cut through the middle
    leaves two runs (the mark splits around the new colour); a fully covered bar disappears."""
    result: list[Box] = []
    for bar in bars:
        pieces = [(bar[0], bar[2])]
        for cutter in cutters:
            if not _same_line(bar, cutter):
                continue
            nxt = []
            for x0, x1 in pieces:
                if cutter[2] <= x0 or cutter[0] >= x1:
                    nxt.append((x0, x1))
                    continue
                if cutter[0] > x0:
                    nxt.append((x0, cutter[0]))
                if cutter[2] < x1:
                    nxt.append((cutter[2], x1))
            pieces = nxt
        result.extend((x0, bar[1], x1, bar[3]) for x0, x1 in pieces if x1 - x0 >= _MIN_BAR_WIDTH)
    return tuple(result)


def merge_markup(
    annotations: tuple[PageEdit, ...], bars: Iterable[Sequence[float]], mark_type: type[TextMarkup], color: Color
) -> tuple[PageEdit, ...]:
    """A page's annotations with ``bars`` painted on as ``mark_type`` in ``color`` (M59.10).

    Returns the whole new tuple (pushed as one :class:`SetAnnotationsCommand`), so a pass that
    absorbs, trims and adds is a single undo step. Same-type marks the new bars touch resolve by
    colour:

    * **same colour → absorbed** — the old mark is dropped and its bars folded into the new one,
      so re-marking an already-marked span is a no-op and extending one grows it in place. Chains:
      a pass that bridges two same-colour marks merges all three into one.
    * **different colour → trimmed** — the covered span is cut out of the old mark and the new
      colour takes it. Full coverage removes the old mark outright; a cut through its middle
      splits it, leaving the parts you did *not* select in their original colour.

    The merged mark inherits the earliest absorbed mark's z-position (else it is appended), so
    re-marking never shuffles paint order against a co-located mark of another type. Other types
    and foreign annotations are passed through untouched.

    **Notes survive the fold (M81).** The survivor is rebuilt from scratch, so an absorbed mark's
    ``note`` would otherwise be destroyed by a user who deleted nothing — they highlighted adjacent
    text and their typed note vanished. Inherited notes join in document order, separated by
    :data:`_NOTE_JOIN` when several marks carry one.

    **The rule is "no note is lost unless its mark was deleted", and it takes both branches**
    (owner-reported 2026-07-29). M81.2 fixed the absorb path and reasoned that the trim path beside
    it was already safe *because it uses* ``replace`` — true only while something **survives the
    cut to be replaced**. A **recolour covers the mark completely**: the trim leaves nothing, the
    mark is dropped, and its note went with a mark the user never deleted. So a fully-consumed
    mark's note is inherited too, and the distinction that matters is not same-colour vs
    different-colour but *did a host survive*: a partial recolour leaves the original standing, and
    its note stays with **its own** host (owner rule 5) rather than being copied onto the new
    colour. Deleting a layer outright is :func:`remove_markup`, where the note is *meant* to go
    with it (rule 2).

    **The result keeps the ID of the oldest mark it replaces** (owner, 2026-12-01, M112). A mark it
    replaces is one it absorbed, or one another colour covered completely, which is how a recolour
    through ``annotate`` looks. The oldest is the first in the page's order. An agent holding that
    ID can still edit the mark; one holding the ID of another replaced mark gets an error saying
    no mark has it, rather than an edit to the wrong mark. A mark that replaced none gets a new ID.
    """
    from dataclasses import replace

    new_bars = tuple(tuple(bar) for bar in bars)
    if not new_bars:
        return annotations
    absorbed = list(new_bars)      # grows as same-colour marks are folded in
    notes: list[str] = []          # …and so do their notes — a fold must not destroy typed text
    kept_id: str | None = None     # …and the first replaced mark's ID is the one the result keeps
    result: list[PageEdit] = []
    insert_at = None
    for mark in annotations:
        if not isinstance(mark, mark_type) or not any(
            _x_overlap(bar, other) for bar in mark.rects for other in absorbed
        ):
            result.append(mark)
            continue
        if _same_color(mark.color, color):
            absorbed.extend(mark.rects)
            if mark.note:
                notes.append(mark.note)
            kept_id = kept_id or mark.id
            if insert_at is None:
                insert_at = len(result)          # take over the topmost slot we vacate
            continue
        # Only what the user *just* painted erases — absorbed geometry was already on the page.
        trimmed = _subtract_bars(mark.rects, new_bars)
        if trimmed:
            result.append(replace(mark, rects=trimmed))     # survives, and `replace` keeps its note
            continue
        # Nothing survived the cut, so there is no host left to carry the note — inherit it,
        # exactly as the absorb path above does. This is the recolour case: covering a mark
        # completely in another colour deletes nothing, so nothing typed may be lost.
        if mark.note:
            notes.append(mark.note)
        kept_id = kept_id or mark.id
    merged = mark_type(_union_bars(absorbed), color=color, note=_NOTE_JOIN.join(notes))
    if kept_id is not None:
        merged = replace(merged, id=kept_id)
    result.insert(len(result) if insert_at is None else insert_at, merged)
    return tuple(result)


def remove_markup(
    annotations: tuple[PageEdit, ...], bars: Iterable[Sequence[float]], mark_type: type[TextMarkup]
) -> tuple[PageEdit, ...]:
    """A page's annotations with ``mark_type`` **erased over** ``bars`` — the removal half of the
    M59.10 merge, for the M76 markup context menu ("remove one layer leaving the other").

    Covered same-type marks are trimmed by exactly the span the bars cover (the same
    :func:`_subtract_bars` cut merge's different-colour path uses): full coverage drops the mark,
    a cut through the middle splits it. Other types and foreign annotations pass through
    untouched. Returns the whole new tuple (pushed as one ``SetAnnotationsCommand`` → one undo
    step), unchanged (``is``-comparable by equality) when nothing overlapped.
    """
    from dataclasses import replace

    erase = tuple(tuple(bar) for bar in bars)
    if not erase:
        return annotations
    result: list[PageEdit] = []
    for mark in annotations:
        if not isinstance(mark, mark_type) or not any(
            _x_overlap(bar, cutter) for bar in mark.rects for cutter in erase
        ):
            result.append(mark)
            continue
        trimmed = _subtract_bars(mark.rects, erase)
        if trimmed:
            result.append(replace(mark, rects=trimmed))
    return tuple(result)


def marks_over(
    annotations: tuple[PageEdit, ...], bars: Iterable[Sequence[float]],
    mark_type: type[TextMarkup] | tuple[type[TextMarkup], ...],
) -> list[TextMarkup]:
    """The ``mark_type`` marks among ``annotations`` overlapping any of ``bars``, in z-order — the
    existence / tick-state query behind the M76 layer toggles (same overlap test the merge
    machinery uses). ``mark_type`` may be a tuple of types, as ``isinstance`` takes: that is how
    :func:`resolve_note_host` asks for "any underline or strikeout" in one pass."""
    probe = tuple(tuple(bar) for bar in bars)
    return [
        mark for mark in annotations
        if isinstance(mark, mark_type) and any(
            _x_overlap(bar, other) for bar in mark.rects for other in probe
        )
    ]


def resolve_note_host(annotations: tuple[PageEdit, ...], bars: Collection[Sequence[float]]) -> TextMarkup | None:
    """The HUS mark a note applied to ``bars`` attaches to — or ``None`` when that span carries no
    text markup at all and the caller must create a Highlight for it (M90.1, owner rule 4).

    **Attaching is the primary act**: a note applied to a selection lands on the mark already
    there, unchanged in geometry and colour, and only plain text creates anything. Where several
    marks qualify — the app deliberately allows layered HUS, since M59.10 scopes merging *per
    type* — owner rule 6 decides: **a Highlight wins; failing that, the topmost** underline /
    strikeout. Deterministic, and it keeps a note's background (rule 3) the highlight colour a
    reader already associates with the passage.

    "Topmost" is the last qualifying mark in the tuple, because the page's annotation tuple *is*
    its z-order (:func:`reorder_marks` — ``front`` moves to the end).
    """
    highlights = marks_over(annotations, bars, Highlight)
    if highlights:
        return highlights[-1]
    lines = marks_over(annotations, bars, (Underline, Strikeout))
    return lines[-1] if lines else None


def scale_mark(mark: Mark, sx: float, sy: float, ox: float, oy: float) -> Mark | None:
    """A mark scaled by ``(sx, sy)`` about the origin ``(ox, oy)`` — the M59.7 resize primitive,
    the geometry twin of :func:`translate_mark`. Frozen value objects in, new ones out.

    A :class:`TextBox` is **repositioned, not resized**: its top-left scales with the group so it
    travels along, but its box keeps its size — a text box hugs its text, so its dimensions are
    really a function of the text + font size (owned by the format bar), and stretching the box
    alone would just detach it from its content. Anything else unrecognised returns ``None``.

    An R4 content mark (:class:`~model.content_marks.Stamp` /
    :class:`~model.content_marks.ImageStamp`) **does** stretch, like a shape: its rect is the box the
    artwork is fitted into, so scaling the rect is exactly how you resize a stamp.
    """
    from dataclasses import replace

    from klarpdf.model.content_marks import CONTENT_MARK_TYPES, Stamp
    from klarpdf.model.form_fields import NewField

    def point(x: float, y: float) -> Point:
        return (ox + (x - ox) * sx, oy + (y - oy) * sy)

    if isinstance(mark, (Shape, NewField) + CONTENT_MARK_TYPES):
        x0, y0, x1, y1 = mark.rect
        nx0, ny0 = point(x0, y0)
        nx1, ny1 = point(x1, y1)
        box = (min(nx0, nx1), min(ny0, ny1), max(nx0, nx1), max(ny0, ny1))
        # A stamp at a **pinned** font size is a box shaped *by* its text, so it cannot simply take
        # whatever rectangle a corner-drag produces: stretching one axis would leave the artwork
        # sitting in a box the wrong shape for it, which reads as the stamp distorting. Instead the
        # drag sets the **size** — the smaller axis governs, so it never grows past what was asked
        # — and the box is re-derived from it, keeping the hug exact at every step.
        if isinstance(mark, Stamp) and mark.fontsize:
            from klarpdf.model.content_marks import placement_size

            resized = replace(mark, fontsize=mark.fontsize * min(abs(sx), abs(sy)))
            width, height = placement_size(resized)
            # Anchor the corner the drag is pulling *against* (the one at the scale origin), so the
            # stamp grows away from the handle the user is holding rather than sliding under it.
            x0 = box[0] if abs(box[0] - ox) <= abs(box[2] - ox) else box[2] - width
            y0 = box[1] if abs(box[1] - oy) <= abs(box[3] - oy) else box[3] - height
            return replace(resized, rect=(x0, y0, x0 + width, y0 + height))
        return replace(mark, rect=box)
    if isinstance(mark, Line):
        return replace(mark, start=point(*mark.start), end=point(*mark.end))
    if isinstance(mark, InkStroke):
        return replace(mark, paths=tuple(tuple(point(x, y) for x, y in path)
                                         for path in mark.paths))
    if isinstance(mark, TextBox):
        x0, y0, x1, y1 = mark.rect
        nx0, ny0 = point(x0, y0)                      # move with the group, keep the box's size
        return replace(mark, rect=(nx0, ny0, nx0 + (x1 - x0), ny0 + (y1 - y0)))
    return None


def restyle_mark(mark: object, color: Color | None, width: float, fill_color: Color | None,
                 opacity: float = 1.0, line_ends: tuple[bool, bool] | None = None,
                 dashed: bool | None = None) -> Shape | Line | InkStroke | None:
    """A drawn mark re-coloured / re-widthed (and, for shapes, re-filled) in place — the M59.5
    "restyle the selected object" primitive, the style twin of :func:`translate_mark`. Only the
    drawn types carry a shared stroke style; a :class:`TextBox` (its own font/fill/border live in
    the format bar) or anything else returns ``None`` — nothing to restyle this way. ``fill_color``
    is ignored for the fill-less :class:`Line` / :class:`InkStroke`; ``line_ends`` (M74 —
    ``(arrow_start, arrow_end)``) applies to a :class:`Line` only; both ``line_ends`` and
    ``dashed`` (the solid/dashed stroke) keep the mark's current value when ``None``.

    ``color`` ``None`` gives a :class:`Shape` no border (M155). A line or a pen stroke is nothing
    but its stroke, so for those ``None`` keeps the mark's own colour, the way they ignore
    ``fill_color``."""
    from dataclasses import replace

    if not isinstance(mark, (Shape, Line, InkStroke)):
        return None
    dash = mark.dashed if dashed is None else dashed
    if isinstance(mark, Shape):
        return replace(mark, color=color, width=width, fill_color=fill_color, opacity=opacity,
                       dashed=dash)
    stroke = mark.color if color is None else color
    if isinstance(mark, Line):
        ends = line_ends if line_ends is not None else (mark.arrow_start, mark.arrow_end)
        return replace(mark, color=stroke, width=width, opacity=opacity,
                       arrow_start=ends[0], arrow_end=ends[1], dashed=dash)
    return replace(mark, color=stroke, width=width, opacity=opacity, dashed=dash)


def _dash_array(width: float) -> list[int]:
    """The PDF dash pattern (``/BS /D``) for a dashed stroke of ``width`` points — dash then gap,
    scaled to the width so a thick line dashes as boldly as a thin one dashes finely. **Integer**
    values: PyMuPDF's ``set_border`` silently writes no ``/D`` array for float dashes (verified),
    so a float pattern would round-trip as *solid*. Kept in step with the viewer's Qt dash pattern
    (units of pen width) so the preview matches the baked mark."""
    return [max(2, round(width * 3)), max(2, round(width * 2))]


def _set_stroke_border(annot: fitz.Annot, width: float, dashed: bool) -> None:
    """Set a drawn mark's border — width, plus a dash pattern (``/BS /D``) when ``dashed``.
    PyMuPDF bakes the dashes into the annotation's border style and reads them back on reopen, so
    the solid/dashed choice round-trips without any extra model state beyond the boolean."""
    if dashed:
        annot.set_border(width=width, dashes=_dash_array(width))
    else:
        annot.set_border(width=width)


# ---- where a text box's text goes (M164) ----
#
# One layout for the view and the saved drawing, so the two cannot disagree (#427). The text is
# centred in the box, as the view has shown it since #53, and a save moves the text of PyMuPDF's
# drawing there. Left alone, that drawing puts the text at the top of the box, and pads it by the
# outline's width, so turning an outline on moved it.

TEXTBOX_PAD = 2.0       # the gap between a box's edge and its text, in page points
TEXTBOX_PITCH = 1.2     # baseline to baseline, in font sizes: the pitch PyMuPDF draws
# How tall a capital is in each font, in font sizes (`CapHeight` in the base-14 font metrics). The
# text is centred by its capitals, which is what the eye compares with the box's edges.
_CAP_HEIGHT = {"helv": 0.718, "tiro": 0.662, "cour": 0.562}
# Where PyMuPDF puts a FreeText's text, measured on 1.27.2.3 for helv, tiro and cour at 8 to 24 pt
# with borders 0 and 2: this many border widths in from the box's edges, and the first baseline this
# many font sizes below that. It wraps inside the same padding. `tests/test_textbox_layout.py` pins
# both against the library, so an upgrade that moves one fails there.
_FREETEXT_INSET = 1.5
# How far below the baseline a font's letters reach, as a fraction of the size: the deepest ink of
# every printable Latin-1 character, measured on 1.27.2.3 with TEXT_ACCURATE_BBOXES (the `g` in
# Helvetica, the `|` in Times and Courier). Not the font's own descender, which is its outer box
# (0.299 for Helvetica) and would call a line clipped that is not. A test pins these.
_DESCENT = {"helv": 0.220, "tiro": 0.249, "cour": 0.250}
_FREETEXT_BASELINE = 0.8
# The line of that drawing that places its text. The fill and the outline are drawn before it, so
# changing it moves the text alone.
_TEXT_MATRIX = re.compile(r"^(\S+ \S+ \S+ \S+) (\S+) (\S+) cm$", re.M)


def textbox_pad(border_width: float) -> float:
    """The gap between a box's edge and its text, the same with or without an outline, so turning
    one on moves nothing. Only an outline too thick for it widens the gap, because PyMuPDF will not
    wrap inside any less."""
    return max(TEXTBOX_PAD, _FREETEXT_INSET * border_width)


def wrap_text(text: str, fontname: str, fontsize: float, avail_pt: float) -> list[str]:
    """Greedy word-wrap ``text`` to ``avail_pt`` page points, honouring explicit newlines (each
    paragraph wrapped on its own, blank lines kept). **A word wider than the box breaks between its
    characters** (#435), each piece on its own line. Left whole, it ran past the box: the view showed
    it, and the file's drawing, which is clipped to the box, cut it off in every viewer. A piece is
    never less than one character, and :func:`textbox_min_width` keeps a box wide enough for one.

    Measured with the widths PyMuPDF wraps by, so a line that fits here fits there. The view uses
    these lines as well, so it breaks a line exactly where the saved drawing does.

    **A paragraph's leading whitespace is its indent, and the wrap keeps it** (M91.1). It is held
    out of the word loop rather than passed through it: ``"    a b".split(" ")`` yields four empty
    tokens that the ``if current and …`` guard discards, which is how the indent used to be
    destroyed on *every* paragraph, not just a wrapped one. Only the first line of the paragraph
    carries it, and it is charged against ``avail_pt`` there, so an indented first line wraps
    earlier, as it must."""
    lines: list[str] = []
    for para in text.split("\n"):
        body = para.lstrip()
        indent = para[: len(para) - len(body)]
        current = ""
        for word in body.split(" "):
            trial = word if not current else current + " " + word
            width = fitz.get_text_length(indent + trial, fontname=fontname, fontsize=fontsize)
            if current and width > avail_pt:
                lines.append(indent + current)
                indent = ""                       # only the paragraph's own first line
                current = word
            else:
                current = trial
            # Only a lone word can be too wide here: a word that did not fit after others started
            # a line of its own above. So break it, keeping the widest piece that fits each time.
            while len(current) > 1 and fitz.get_text_length(
                    indent + current, fontname=fontname, fontsize=fontsize) > avail_pt:
                cut = max(1, max((k for k in range(1, len(current))
                                  if fitz.get_text_length(indent + current[:k], fontname=fontname,
                                                          fontsize=fontsize) <= avail_pt), default=1))
                lines.append(indent + current[:cut])
                indent = ""
                current = current[cut:]
        lines.append(indent + current)
    return lines


def textbox_lines(box: TextBox) -> list[str]:
    """The lines ``box`` shows, in the view and in the file: a fixed-width box (M78.3) wraps inside
    its pad, and an auto-width box keeps its explicit lines and hugs the longest."""
    if box.auto_width:
        return box.text.split("\n")
    x0, _y0, x1, _y1 = turned_box(box.rect, box.turn)
    width = x1 - x0 - 2 * textbox_pad(box.border_width)
    return wrap_text(box.text, box.fontname, box.fontsize, max(1.0, width))


def textbox_height(lines: int, fontsize: float, border_width: float) -> float:
    """The least a box may be to hold ``lines`` lines: their pitch, and the pad above and below.

    The drawing clips its text to the box, so a shorter box loses the bottom of its last line in
    every viewer. A box used to take its height from Qt's line spacing, which is tighter than the
    file's (13.4 pt against 14.4 at 12 pt), and that cut the last line off from 5 lines on."""
    return lines * TEXTBOX_PITCH * fontsize + 2 * textbox_pad(border_width)


def textbox_origin(box: TextBox, lines: int) -> tuple[float, float]:
    """Where ``box``'s first line starts, as ``(x, baseline)`` in its upright frame (:mod:`~klarpdf.model.upright`).

    A box read back from a file keeps the place its drawing gave it (:attr:`TextBox.origin`). Any
    other box has its ``lines`` lines centred by their capitals, and never starts higher than the
    top of the box, so text too tall for its box runs off the bottom, as PyMuPDF's does."""
    x0, y0, _x1, y1 = turned_box(box.rect, box.turn)
    if box.origin is not None:
        return x0 + box.origin[0], y0 + box.origin[1]
    cap = _CAP_HEIGHT.get(box.fontname, _CAP_HEIGHT["helv"]) * box.fontsize
    block = (lines - 1) * TEXTBOX_PITCH * box.fontsize + cap
    top = _FREETEXT_INSET * box.border_width + _FREETEXT_BASELINE * box.fontsize
    return x0 + textbox_pad(box.border_width), y0 + max(top, (y1 - y0 - block) / 2 + cap)


def _place_textbox_text(doc: fitz.Document, annot: fitz.Annot, box: TextBox, lines: list[str]) -> None:
    """Move the text of the FreeText PyMuPDF just drew to where :func:`textbox_origin` puts it, and
    give it back ``box``'s own text if the drawing was handed the wrapped lines.

    Written straight to the objects, because anything that goes through the annotation makes
    MuPDF redraw it, which would undo both. The drawing has to be the last thing done to it."""
    xref = int(doc.xref_get_key(annot.xref, "AP/N")[1].split()[0])
    x, baseline = textbox_origin(box, len(lines))
    inset = _FREETEXT_INSET * box.border_width
    left, top, _right, _bottom = turned_box(box.rect, box.turn)
    dx, dy = turned_point((x - (left + inset), baseline - (top + inset + _FREETEXT_BASELINE * box.fontsize)), -box.turn)
    drawing = doc.xref_stream(xref).decode("latin-1")
    moved = _TEXT_MATRIX.sub(
        lambda m: f"{m[1]} {float(m[2]) + dx:.5f} {float(m[3]) - dy:.5f} cm", drawing, count=1)
    doc.update_stream(xref, moved.encode("latin-1"))
    if "\n".join(lines) != box.text:
        doc.xref_set_key(annot.xref, "Contents", fitz.get_pdf_str(box.text))


def apply_annotations(page: fitz.Page, annotations: tuple[PageEdit, ...]) -> None:
    """Write a page's *non-destructive* annotation descriptors onto a materialised output page.

    Each baked annotation is tagged with :data:`KLARPDF_AUTHOR`. A :class:`Redaction` never comes here: the engine
    refuses a document that has one.
    """
    for annotation in annotations:
        annot: fitz.Annot | None = None
        if isinstance(annotation, Highlight):
            annot = page.add_highlight_annot([fitz.Rect(r) for r in annotation.rects])
            annot.set_colors(stroke=annotation.color)
            annot.set_info(title=KLARPDF_AUTHOR, content=annotation.note)
            annot.update()
        elif isinstance(annotation, (Underline, Strikeout)):
            add = (
                page.add_underline_annot
                if isinstance(annotation, Underline)
                else page.add_strikeout_annot
            )
            annot = add([fitz.Rect(r) for r in annotation.rects])
            annot.set_colors(stroke=annotation.color)
            annot.set_info(title=KLARPDF_AUTHOR, content=annotation.note)
            annot.update()
        elif isinstance(annotation, InkStroke):
            annot = page.add_ink_annot([list(path) for path in annotation.paths])  # seq of (x, y)
            annot.set_colors(stroke=annotation.color)
            _set_stroke_border(annot, annotation.width, annotation.dashed)
            annot.set_opacity(annotation.opacity)
            annot.set_info(title=KLARPDF_AUTHOR)
            annot.update()
        elif isinstance(annotation, Line):
            annot = page.add_line_annot(fitz.Point(annotation.start), fitz.Point(annotation.end))
            if annotation.arrow_start or annotation.arrow_end:
                annot.set_line_ends(
                    PDF_ANNOT_LE_OPEN_ARROW if annotation.arrow_start else PDF_ANNOT_LE_NONE,
                    PDF_ANNOT_LE_OPEN_ARROW if annotation.arrow_end else PDF_ANNOT_LE_NONE,
                )
            annot.set_colors(stroke=annotation.color)
            _set_stroke_border(annot, annotation.width, annotation.dashed)
            annot.set_opacity(annotation.opacity)
            annot.set_info(title=KLARPDF_AUTHOR)
            annot.update()
        elif isinstance(annotation, Shape):
            add_shape = page.add_rect_annot if annotation.kind == "rect" else page.add_circle_annot
            annot = add_shape(fitz.Rect(annotation.rect))
            # No border is an empty border colour (M155). Not `stroke=None`: PyMuPDF reads that as
            # "leave it", and a new annotation's border is red.
            stroke = annotation.color if annotation.color is not None else []
            annot.set_colors(stroke=stroke, fill=annotation.fill_color)
            _set_stroke_border(annot, annotation.width, annotation.dashed)
            annot.set_opacity(annotation.opacity)
            annot.set_info(title=KLARPDF_AUTHOR)
            annot.update()
        elif isinstance(annotation, TextBox):
            lines = textbox_lines(annotation)
            annot = page.add_freetext_annot(
                fitz.Rect(annotation.rect),
                "\n".join(lines),                      # wrapped here, so it breaks where the view does
                fontsize=annotation.fontsize,
                fontname=annotation.fontname,
                text_color=annotation.color,
                fill_color=annotation.fill_color,      # None → no background fill
                border_width=annotation.border_width,  # 0 → no outline (black when > 0)
                rotate=annotation.turn,
            )
            annot.set_info(title=KLARPDF_AUTHOR)
            annot.update()
            _place_textbox_text(page.parent, annot, annotation, lines)
        # The mark's lasting ID (M112), written last so nothing PyMuPDF redraws replaces it with
        # the position name it gives every new mark.
        if annot is not None and isinstance(annotation, ADDITIVE_MARK_TYPES):
            write_mark_id(annot, annotation.id)


# ---- round-trip read-back (M31): reconstruct our own annotations from a saved page ----
#
# The inverse of :func:`apply_annotations`: re-parse the highlights / text-boxes a previous KlarPDF
# save baked in, back into the descriptors above, so a reopened document's annotations become
# movable / re-editable / removable again. Only *our* annotations round-trip (matched by the
# :data:`KLARPDF_AUTHOR` title); foreign annotations and consumed redactions are left alone.
# Geometry comes back in unrotated page points — the space the model + viewer overlays use.

# A base-14 DA font name (``/Helv`` / ``/TiRo`` / ``/Cour``) → our :class:`TextBox` ``fontname``.
_DA_FONT_TO_NAME = {"helv": "helv", "tiro": "tiro", "cour": "cour"}

# Slack (page points) added to a box width before deciding it fits one line, so an *auto-width* box
# — whose stored width is the longest line plus author-time padding — never round-trips as wrapped
# just because Qt sized it a hair wider than PyMuPDF's ``get_text_length`` measures it.
_FIT_ONE_LINE_TOL = 2.0


def _textbox_fits_one_line(text: str, fontname: str, fontsize: float, rect: Box) -> bool:
    """Whether ``text``'s longest line fits within ``rect``'s width — how a round-tripped FreeText
    whose drawing shows no text infers :attr:`TextBox.auto_width` (M78.3). Fits → the box was
    hugging its text (auto width); overflows → its width was deliberately narrowed and the text
    wrapped, so the fold is preserved on reopen. Explicit newlines are honoured (each paragraph
    measured on its own)."""
    width = rect[2] - rect[0]
    longest = max((fitz.get_text_length(line, fontname=fontname, fontsize=fontsize)
                   for line in text.split("\n")), default=0.0)
    return longest <= width + _FIT_ONE_LINE_TOL


# MuPDF measures in 32-bit floats, so a box exactly as wide as its text can land a hair under it.
_WRAP_SLACK = 0.01


def textbox_min_width(box: TextBox) -> float:
    """The narrowest a fixed-width box may be (#435): its widest character, and the gap each side.
    A word wider than the box breaks between characters, but a character cannot break."""
    widest = max((fitz.get_text_length(ch, fontname=box.fontname, fontsize=box.fontsize)
                  for ch in set(box.text) if not ch.isspace()), default=0.0)
    return widest + 2 * textbox_pad(box.border_width) + _WRAP_SLACK


def fitted_to_its_lines(box: TextBox, page: Box | None = None) -> TextBox:
    """``box`` with room for the lines it shows: wider if a line would not fit, taller if one would
    be clipped. Its left and top edges, and its text, stay where they are, and a box that already
    has room is returned as it was. All of this is meant as the box reads upright.

    The drawing is clipped to the box, so whatever does not fit is lost in every viewer while
    KlarPDF still shows it. Three ways in, one rule:

    * **An auto-width box narrower than its text** (#430). MuPDF wraps any line wider than the box
      less three borders, with no slack at all, so the new line fell below the box. Microsoft Edge
      leaves boxes like this when it moves one, shrunk to its own font's widths.
    * **A word wider than a fixed-width box** (#435) breaks between its characters
      (:func:`wrap_text`), so the box only has to hold its widest character.
    * **A box shorter than its lines**, which a word broken into pieces makes of a box read back
      from a file, and which a line cut off by an earlier save already is.

    It grows no lower than the bottom of ``page``, as the editor and the width
    handle already stop there. Lines that still do not fit are cut off at the box, in the view as in
    the file.

    Applied where boxes enter the model, as a file is read and as the editor commits (#434), so that
    the view, a selection and a save all see the same box."""
    if box.turn:
        upright = replace(box, rect=turned_box(box.rect, box.turn), turn=0)
        fitted = fitted_to_its_lines(upright, page and turned_box(page, box.turn))
        return box if fitted is upright else replace(fitted, rect=turned_box(fitted.rect, -box.turn), turn=box.turn)
    x0, y0, x1, y1 = box.rect
    if box.auto_width:
        longest = max(fitz.get_text_length(line.rstrip(), fontname=box.fontname,
                                           fontsize=box.fontsize)
                      for line in box.text.split("\n"))
        left = textbox_origin(box, 1)[0] - x0
        needed = longest + _WRAP_SLACK + max(left + box.border_width / 2,
                                             2 * _FREETEXT_INSET * box.border_width)
    else:
        needed = textbox_min_width(box)
    if x1 - x0 < needed:
        x1 = x0 + needed
        box = replace(box, rect=(x0, y0, x1, y1))
    lines = textbox_lines(box)
    inked = [row for row, line in enumerate(lines) if line.strip()]
    if not inked:
        return box
    _x, baseline = textbox_origin(box, len(lines))
    bottom = (baseline + inked[-1] * TEXTBOX_PITCH * box.fontsize
              + _DESCENT.get(box.fontname, _DESCENT["helv"]) * box.fontsize)
    if bottom <= y1 - box.border_width / 2:
        return box
    # A box laid out afresh is centred, and textbox_height always holds centred lines. One read back
    # keeps where its drawing put the text, so it grows to the last line and the gap below it.
    height = (textbox_height(len(lines), box.fontsize, box.border_width) if box.origin is None
              else bottom - y0 + textbox_pad(box.border_width))
    lowest = y0 + height if page is None else min(y0 + height, max(page[3], y1))
    return replace(box, rect=(x0, y0, x1, lowest))


def _drawn_lines(annot: fitz.Annot) -> tuple[int, list[tuple[float, float]]]:
    """How far a page has to be turned for a FreeText's text to read upright, and where its drawing starts each line
    that has ink, as ``(x, baseline)`` in that upright frame, top first.

    Read from what MuPDF finds when it runs the drawing, so another program's drawing reads the
    same way ours does. A line wholly outside the box is clipped away and does not appear. A line of
    only spaces is left out, because MuPDF reports some of those and not others. The first line that has ink says
    how the text reads. Text at an angle, such as 45 degrees, counts as upright on the unturned page."""
    turn: int | None = None
    starts: dict[float, tuple[float, float]] = {}
    back = annot.parent.derotation_matrix
    for block in annot.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            chars = [char for span in line["spans"] for char in span["chars"]]
            if "".join(char["c"] for char in chars).strip():
                if turn is None:
                    along = fitz.Point(line["dir"]) * fitz.Matrix(back.a, back.b, back.c, back.d, 0, 0)
                    turn = {(0, -1): 90, (-1, 0): 180, (0, 1): 270}.get((round(along.x, 3), round(along.y, 3)), 0)
                point = fitz.Point(chars[0]["origin"]) * back
                x, y = turned_point((point.x, point.y), turn)
                starts.setdefault(round(y, 2), (x, y))  # one baseline, one line
    return turn or 0, [starts[y] for y in sorted(starts)]


def _parse_freetext_da(da: str) -> tuple[float, tuple[float, float, float], str]:
    """Parse a FreeText DA string → ``(fontsize, text_color, fontname)``.

    A simple-appearance DA looks like ``1 0 0 rg /TiRo 14.0 Tf`` (RGB text), ``0 g /Helv 11 Tf``
    (grey) or ``0 1 1 0 k /Helv 11 Tf`` (printing ink, which becomes the RGB it is drawn in — #398).
    Anything we can't read falls back to the :class:`TextBox` defaults (11 pt, black, helv), so a
    hand-edited or foreign-but-tagged DA never raises.
    """
    fontsize, color, fontname = 11.0, (0.0, 0.0, 0.0), "helv"
    tokens = da.split()
    for i, tok in enumerate(tokens):
        if tok == "rg" and i >= 3:
            try:
                color = (float(tokens[i - 3]), float(tokens[i - 2]), float(tokens[i - 1]))
            except ValueError:
                pass
        elif tok == "g" and i >= 1:
            try:
                gray = float(tokens[i - 1])
                color = (gray, gray, gray)
            except ValueError:
                pass
        elif tok == "k" and i >= 4:
            try:
                ink = as_rgb([float(value) for value in tokens[i - 4:i]])
            except ValueError:
                ink = None
            if ink is not None:
                color = ink
        elif tok == "Tf" and i >= 2:
            try:
                fontsize = float(tokens[i - 1])
            except ValueError:
                pass
            fontname = _DA_FONT_TO_NAME.get(tokens[i - 2].lstrip("/").lower(), "helv")
    return fontsize, color, fontname


def _file_color(values: Sequence[float] | None) -> Color | None:
    """A colour as a file stores it, as the RGB the page is drawn in, or ``None`` when it has none.

    A PDF colour has one value (grey), three (RGB) or four (printing ink), and a mark holds RGB only:
    the viewer draws every colour as red, green and blue. Kept as the file gave it, an adopted grey
    mark stopped the page's marks drawing and an ink one was drawn see-through (#398). Found by
    M174.1, once a mark's colour was typed. See :func:`~model.markup_palette.as_rgb`.
    """
    return as_rgb(values) if values else None


def _stroke_color(annot: fitz.Annot, default: Color) -> Color:
    """An annot's stroke colour, or ``default`` when unset (M57 read-back — style via
    ``annot.colors``, no DA parsing)."""
    return _file_color(annot.colors.get("stroke")) or default


def _opacity(annot: fitz.Annot) -> float:
    """An annot's constant opacity (``/CA``) as 0..1, defaulting to fully opaque. PyMuPDF reports
    an unset ``/CA`` as a negative sentinel, so anything outside the range means "not set"."""
    try:
        value = float(annot.opacity)
    except (TypeError, ValueError):
        return 1.0
    return value if 0.0 <= value <= 1.0 else 1.0


def _border_width(annot: fitz.Annot) -> float:
    """An annot's border width, as the file gives it (M155).

    **A width of 0 stays 0.** The PDF rules call it "no border", but the annotation's own drawing
    says ``0 w``, the thinnest line the screen can show, and MuPDF and Qt both draw it one pixel
    wide. So keeping the number keeps the mark as it arrived, in every viewer. It used to become
    2 pt, the drawn-mark default: a hair-thin border on another program's shape became a thick
    black one on its first edit (#395).

    **A file that sets no width gets 1 pt**, the PDF's own default and what every viewer draws.
    PyMuPDF reports that case as -1. It also used to become 2 pt, doubling the line on an edit.
    Our own marks always set a width, so this only ever reads another program's.
    """
    width = (annot.border or {}).get("width")
    if width is None or width < 0:
        return 1.0
    return float(width)


def _dashed(annot: fitz.Annot) -> bool:
    """Whether an annot's border carries a dash pattern (``/BS /D``) — the round-trip read of the
    solid/dashed stroke. Presence of any dash array is enough; the exact array is re-derived from
    the width at bake, so only the boolean is modeled."""
    return bool((annot.border or {}).get("dashes"))


# The operators that paint the inside of a path (ISO 32000-1 Table 60), and `sh`, which paints a
# shading into the clip. `S` and `s` only stroke, and `n` ends a clip path without painting it.
_FILL_OPERATORS = frozenset({"f", "F", "f*", "B", "B*", "b", "b*", "sh"})
_PDF_SPACE = frozenset(b"\x00\t\n\x0c\r ")
_PDF_DELIMITER = frozenset(b"()<>[]{}/%")
# An inline image's data runs from `ID` to the first `EI` that stands on its own.
_INLINE_IMAGE_END = re.compile(rb"\sEI(?=\s|$)")


def _content_operators(data: bytes) -> Iterator[tuple[str, str | None]]:
    """Each token of a content stream that is not a string or a name, with the last name before it,
    so ``/Fm0 Do`` yields ``("Do", "Fm0")``. Numbers come through too; nothing asks for them.

    Just enough lexing to tell an operator from what the stream draws: a string, a comment and an
    inline image's data are skipped whole, so a text box that says ``a f b`` does not read as one
    that paints a fill."""
    i, n, name = 0, len(data), None
    while i < n:
        c = data[i]
        if c in _PDF_SPACE or c in b")>[]{}":
            i += 1
        elif c == ord("%"):                         # a comment, to the end of its line
            while i < n and data[i] not in b"\r\n":
                i += 1
        elif c == ord("("):                         # a string, whose parentheses balance
            depth = 0
            while i < n:
                if data[i] == ord("\\"):
                    i += 2
                    continue
                depth += {ord("("): 1, ord(")"): -1}.get(data[i], 0)
                i += 1
                if depth == 0:
                    break
        elif c == ord("<"):                         # a hex string, or `<<` opening a dictionary
            if data[i + 1 : i + 2] == b"<":
                i += 2
            else:
                end = data.find(b">", i)
                i = n if end < 0 else end + 1
        else:
            start = i + 1 if c == ord("/") else i
            i = start
            while i < n and data[i] not in _PDF_SPACE and data[i] not in _PDF_DELIMITER:
                i += 1
            token = data[start:i].decode("latin-1")
            if c == ord("/"):
                name = token
            elif token == "ID":
                image_end = _INLINE_IMAGE_END.search(data, i)
                i = n if image_end is None else image_end.end()
            else:
                yield token, name


def _draws_fill(doc: fitz.Document, xref: int, seen: set[int]) -> bool:
    """Whether the form XObject ``xref`` paints a fill, itself or through a form it draws."""
    seen.add(xref)
    for op, name in _content_operators(doc.xref_stream(xref) or b""):
        if op in _FILL_OPERATORS:
            return True
        if op == "Do" and name is not None:
            kind, value = doc.xref_get_key(xref, f"Resources/XObject/{name}")
            if kind != "xref":
                continue
            inner = int(value.split()[0])
            if (inner not in seen and doc.xref_get_key(inner, "Subtype")[1] == "/Form"
                    and _draws_fill(doc, inner, seen)):
                return True
    return False


def _freetext_fill(annot: fitz.Annot) -> Color | None:
    """A FreeText's background: its ``/C``, but only when the box's own drawing paints a fill (#426).

    MuPDF reads a FreeText's ``/C`` as its background, and so does KlarPDF, which writes its fill
    there. Other programs do not all agree. Microsoft Edge keeps our author tag when it moves one of
    our boxes, adds ``/C [0 0 0]`` and draws the box with no background, and every viewer shows that
    drawing, not ``/C``. Read as a fill, it made the box solid black under black text, in the view
    and in every file a rewriting save wrote. So the check compares what the file claims with what
    it draws. A box with no drawing at all keeps ``/C``, because MuPDF draws one from it.
    """
    fill = _file_color(annot.colors.get("stroke"))   # a FreeText's /C surfaces as 'stroke' in PyMuPDF
    if fill is None:
        return None
    doc = annot.parent.parent
    kind, value = doc.xref_get_key(annot.xref, "AP/N")
    if kind != "xref":
        return fill
    return fill if _draws_fill(doc, int(value.split()[0]), set()) else None


def _quads_to_rects(vertices: Sequence[Sequence[float]]) -> tuple[tuple[float, float, float, float], ...]:
    """Group a highlight's quad-point list (4 points per marked span) into per-span bounding rects."""
    rects = []
    for i in range(0, len(vertices) - 3, 4):
        quad = vertices[i : i + 4]
        xs = [p[0] for p in quad]
        ys = [p[1] for p in quad]
        rects.append((min(xs), min(ys), max(xs), max(ys)))
    return tuple(rects)


def read_klarpdf_annotations(page: fitz.Page) -> tuple[AdditiveMark, ...]:
    """Re-parse this page's KlarPDF-authored highlights / text-boxes into model descriptors.

    The inverse of :func:`apply_annotations`. Matches annotations by the :data:`KLARPDF_AUTHOR`
    title, so only marks KlarPDF itself wrote come back into the editable model; foreign
    annotations are ignored (and copied through verbatim at materialise). Redactions are
    *destructive* and leave nothing tagged to read, so they never round-trip — a redacted save
    stays a point of no return.

    Each mark comes back with its lasting ID (M112): the one a save wrote into it, or, for a mark
    saved before M112, the code :func:`~model.mark_ids.page_mark_ids` computes for it. The next
    save that redraws the mark writes that code, so from then on it is written like any other.
    """
    from klarpdf.model.mark_ids import page_mark_ids

    ids = page_mark_ids(page)
    return tuple(
        parsed
        for annot in page.annots()
        if annot.info.get("title") == KLARPDF_AUTHOR
        for parsed in (parse_annotation(annot, ids.get(annot.xref)),)
        if parsed is not None
    )


def parse_annotation(annot: fitz.Annot, mark_id: str | None = None) -> AdditiveMark | None:
    """One annotation → its model descriptor, or ``None`` for a type the model does not represent.

    Split out of :func:`read_klarpdf_annotations` so **M68's adopt-on-edit** can reuse exactly the
    same parsing for a *foreign* annotation. The two callers differ only in which annotations they
    offer it: the round-trip path filters to our own author tag first, adoption passes a foreign one
    deliberately. Keeping one parser is what stops an adopted mark and a round-tripped one drifting
    apart.

    ``mark_id`` is the mark's lasting ID (M112), which the caller reads with the rest of the page
    (:func:`~model.mark_ids.page_mark_ids`). Without one the descriptor gets a new ID, which is
    right only for a caller that does not keep it.
    """
    parsed = _parse_annotation(annot)
    if parsed is None or mark_id is None:
        return parsed
    return replace(parsed, id=mark_id)


def _parse_annotation(annot: fitz.Annot) -> AdditiveMark | None:
    """:func:`parse_annotation`'s reading of the annotation, before the ID is set."""
    doc = annot.parent.parent
    result: list[AdditiveMark] = []
    kind = annot.type[0]
    if kind == PDF_ANNOT_HIGHLIGHT:
        color = _file_color(annot.colors.get("stroke")) or Highlight.color
        result.append(Highlight(_quads_to_rects(annot.vertices), color=color,
                                note=annot.info.get("content", "")))
    elif kind in (PDF_ANNOT_UNDERLINE, PDF_ANNOT_STRIKE_OUT):
        cls = Underline if kind == PDF_ANNOT_UNDERLINE else Strikeout
        color = _file_color(annot.colors.get("stroke")) or cls.color
        result.append(cls(_quads_to_rects(annot.vertices), color=color,
                          note=annot.info.get("content", "")))
    elif kind == PDF_ANNOT_INK:
        paths = tuple(tuple((p[0], p[1]) for p in path) for path in annot.vertices)
        result.append(InkStroke(paths, color=_stroke_color(annot, InkStroke.color),
                                width=_border_width(annot), opacity=_opacity(annot),
                                dashed=_dashed(annot)))
    elif kind == PDF_ANNOT_LINE:
        start, end = annot.vertices[0], annot.vertices[1]
        ends = annot.line_ends or (PDF_ANNOT_LE_NONE, PDF_ANNOT_LE_NONE)
        result.append(
            Line(
                (start[0], start[1]),
                (end[0], end[1]),
                color=_stroke_color(annot, Line.color),
                width=_border_width(annot),
                arrow_start=ends[0] != PDF_ANNOT_LE_NONE,
                arrow_end=ends[1] != PDF_ANNOT_LE_NONE,
                opacity=_opacity(annot),
                dashed=_dashed(annot),
            )
        )
    elif kind in (PDF_ANNOT_SQUARE, PDF_ANNOT_CIRCLE):
        # Undo the growth `add_rect_annot` / `add_circle_annot` applied when the appearance was
        # baked, to recover the authored shape box — see :data:`_SHAPE_RECT_GROWTH` for why that
        # is a constant rather than a function of the border width (#292).
        width = _border_width(annot)
        r = annot.rect
        inset = _SHAPE_RECT_GROWTH
        rect = (r.x0 + inset, r.y0 + inset, r.x1 - inset, r.y1 - inset)
        fill = _file_color(annot.colors.get("fill"))
        # No border colour means no border (M155), not the default red it used to become (#395).
        stroke = _file_color(annot.colors.get("stroke"))
        result.append(
            Shape(
                "rect" if kind == PDF_ANNOT_SQUARE else "ellipse",
                rect,
                color=stroke,
                width=width,
                fill_color=fill,
                opacity=_opacity(annot),
                dashed=_dashed(annot),
            )
        )
    elif kind == PDF_ANNOT_FREE_TEXT:
        # PyMuPDF grows a FreeText /Rect by border_width/2 on each side when it bakes the
        # outline (RD stays zero), so inset by that to recover the authored box — otherwise the
        # box would creep outward by half the border on every save→reopen→save round-trip.
        border_width = (annot.border or {}).get("width") or 0.0
        inset = border_width / 2.0
        r = annot.rect
        rect = (r.x0 + inset, r.y0 + inset, r.x1 - inset, r.y1 - inset)
        da = doc.xref_get_key(annot.xref, "DA")
        fontsize, color, fontname = _parse_freetext_da(da[1] if da[0] == "string" else "")
        content = annot.info.get("content", "")
        # What the drawing shows decides both of these, not what the text's width suggests: more
        # lines than the text has paragraphs means it wrapped, and the first line says where the
        # text sits. Blank lines above that line are counted back, or a redraw would move it down.
        turn, drawn = _drawn_lines(annot)
        left, top, _right, _bottom = turned_box(rect, turn)
        paragraphs = content.split("\n")
        filled = [row for row, line in enumerate(paragraphs) if line.strip()]
        if drawn and filled:
            auto_width = len(drawn) <= len(filled)
            x, baseline = drawn[0]
            origin = (x - left, baseline - top - filled[0] * TEXTBOX_PITCH * fontsize)
        else:
            auto_width = _textbox_fits_one_line(content, fontname, fontsize, rect)
            origin = None
        result.append(
            fitted_to_its_lines(TextBox(
                rect,
                content,
                fontsize=fontsize,
                color=color,
                fontname=fontname,
                fill_color=_freetext_fill(annot),
                border_width=border_width,
                auto_width=auto_width,
                origin=origin,
                turn=turn,
            ), page=tuple(annot.parent.rect * annot.parent.derotation_matrix))
        )
    return result[0] if result else None


def page_has_klarpdf_annotations(page: fitz.Page) -> bool:
    """True if the page carries any baked KlarPDF-authored (:data:`KLARPDF_AUTHOR`-tagged) mark.

    The viewer / thumbnails use this to decide whether a page must render from an edits-applied
    copy — our baked annotations stripped and redrawn from the (editable) model — instead of
    straight from the shared source, which would otherwise show the original mark twice (the baked
    one pinned under the editable overlay).
    """
    return any(annot.info.get("title") == KLARPDF_AUTHOR for annot in page.annots())


def strip_klarpdf_annotations(page: fitz.Page) -> None:
    """Delete this page's KlarPDF-authored annotations (matched by :data:`KLARPDF_AUTHOR`).

    Used at materialise: ``insert_pdf(annots=True)`` copies every source annotation — *including*
    the KlarPDF marks a prior save baked in — so before re-adding them from the model (which now
    owns them, with any move / edit / removal applied) we strip the copies, leaving the model the
    single source of truth. Foreign annotations are preserved. Uses the documented
    delete-while-iterating idiom (:meth:`Page.delete_annot` returns the next annot), and is a no-op
    on a page with no KlarPDF annotations (so clean pages are never rewritten).
    """
    annot = page.first_annot
    while annot:
        if annot.info.get("title") == KLARPDF_AUTHOR:
            annot = page.delete_annot(annot)
        else:
            annot = annot.next


def apply_form_values(out_doc: fitz.Document, values: dict[str, object]) -> None:
    """Write ``values`` (field name → value) onto matching widgets in a materialised output.

    Called during materialise after ``insert_pdf(widgets=True)`` has copied the widgets. A value
    whose field no longer exists in the output (its page was deleted) is simply skipped. A dropdown or a list is
    filled by :func:`klarpdf.model.form_choices.fill_choice`, a text field by
    :func:`klarpdf.model.text_answers.fill_text_field`, and a radio button or a tick box by
    :func:`klarpdf.model.button_answers.fill_button`.
    """
    if not values:
        return
    for page in out_doc.pages():
        for widget in page.widgets() or []:
            name = widget.field_name
            if name not in values:
                continue
            value = values[name]
            choices = choices_of(widget)
            if choices is not None:
                fill_choice(widget, choices, value)
            elif widget.field_type == PDF_WIDGET_TYPE_TEXT:
                fill_text_field(widget, value)
            elif is_button(widget):
                fill_button(widget, value)
