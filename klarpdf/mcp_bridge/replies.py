"""What each tool sends back: every field of every reply, named once (M174.2).

These are types for mypy only. When the code runs, every reply is a plain ``dict``, built exactly as
before, and an agent receives exactly what it received before M174.2.

The tools in :mod:`mcp_bridge.server` do not name these types in their own signatures, and must
not. The MCP library reads a tool's return type to build the reply schema it advertises, and checks
each reply against that schema. Measured on mcp 2.0.0: a type it cannot resolve, as it cannot
resolve these, makes it drop the schema and the structured copy of every reply, saying so only in a
log line. So a tool says it returns ``dict[str, Any]``, which gives the schema it always had, and
hands its reply over through ``server._sent`` (`PLAN.md` §M174).

A field marked ``NotRequired`` is sent only in some replies: a warning, a note when a reply was cut
short, or the fields of a document that opened.

**The tools' documentation is checked against these types (M179.5).** Each tool's `# Reply` part,
in `text/tools/<tool>.md`, must list the fields its type names, and `tests/test_mcp_replies.py`
calls every tool and checks its reply against its type. So a field added, renamed or removed here
fails a test until the tool's file says the same.
"""

from __future__ import annotations

from typing import NotRequired, TypedDict

# Imported when the code runs, not for type checking only: tests/test_mcp_replies.py reads these
# types with `typing.get_type_hints`, which needs every name they use.
from klarpdf.model.find_text import Label
from klarpdf.model.flattened_copy import FlatKind
from klarpdf.model.hidden_text import HiddenReason
from klarpdf.model.redaction_warnings import Kind as WarningKind
from klarpdf.model.reports import Kind as ReportKind

# ---- reads ---------------------------------------------------------------------


class PageSize(TypedDict):
    width_pt: float
    height_pt: float
    rotation: int
    pages: list[int]


class InfoReply(TypedDict):
    """``get_info``. A document that needs a password reports only what can be known without one."""

    path: str
    pages: NotRequired[int]
    size_bytes: int
    encrypted: bool
    encryption: NotRequired[str | None]
    needs_password: bool
    permissions: NotRequired[dict[str, bool]]
    has_text_layer: NotRequired[bool]
    first_page_with_text: NotRequired[int | None]
    has_outline: NotRequired[bool]
    title: NotRequired[str | None]
    author: NotRequired[str | None]
    page_sizes: NotRequired[list[PageSize]]


class OutlineEntry(TypedDict):
    level: int
    title: str
    page: int
    top: float | None


class OutlineReply(TypedDict):
    count: int
    entries: list[OutlineEntry]


class LinkEntry(TypedDict):
    page: int
    rect: list[float]
    kind: str
    target_page: int | None
    target_top: float | None
    uri: str | None
    file: str | None
    text: str | None


class LinksReply(TypedDict):
    count: int
    total_links: int
    offset: int
    links: list[LinkEntry]
    kinds: dict[str, int]
    links_without_action: int
    links_with_unresolved_target: int
    pages_scanned: list[int]
    source: str
    more_available: bool
    warnings: NotRequired[list[str]]


class SearchHit(TypedDict):
    page: int
    snippet: str
    boxes: list[list[float]]
    labels: list[Label]
    outlines: NotRequired[list[list[list[float]]]]


class SearchReply(TypedDict):
    count: int
    hits: list[SearchHit]
    truncated: NotRequired[bool]
    total_matches: NotRequired[int]
    note: NotRequired[str]


class HiddenText(TypedDict):
    text: str
    reason: HiddenReason
    line: str


class ExtractedPage(TypedDict):
    page: int
    text: str
    hidden_text: NotRequired[list[HiddenText]]


class ExtractTextReply(TypedDict):
    page_count: int
    pages: list[ExtractedPage]
    table_pages: list[int]
    other_text: NotRequired[dict[str, list[int]]]
    truncated: NotRequired[bool]
    pages_omitted: NotRequired[list[int]]
    note: NotRequired[str]


class RenderedPage(TypedDict):
    """``render_page``'s picture and its measurements. The tool sends the picture alone."""

    page: int
    dpi: int
    clip: list[float] | None
    width_px: int
    height_px: int
    png: bytes


class TableEntry(TypedDict):
    page: int
    bbox: list[float]
    rows: list[list[str]]
    header: list[str] | None
    title: str | None
    title_from_previous_page: bool
    row_count: int
    col_count: int
    continues_from: int | None
    continuation_checked: bool


class UnreadRegion(TypedDict):
    page: int
    bbox: list[float]
    reason: str
    suggestion: str


class TablesReply(TypedDict):
    count: int
    total_tables: int
    offset: int
    tables: list[TableEntry]
    unread_regions: list[UnreadRegion]
    pages_scanned: list[int]
    source: str
    more_available: bool
    warnings: NotRequired[list[str]]


class StyleInfo(TypedDict):
    font: str
    size: float
    bold: bool
    italic: bool


class StyleEntry(TypedDict):
    style: str
    font: str
    size: float
    bold: bool
    italic: bool
    count: int
    distinct: int
    pages: int
    examples: list[str]
    in_table: NotRequired[int]


class HeadingCandidate(TypedDict):
    page: int
    bbox: list[float]
    text: str
    style: str
    run_in: bool
    in_table: NotRequired[bool]


class HeadingsReply(TypedDict):
    count: int
    total_candidates: int
    offset: int
    candidates: list[HeadingCandidate]
    body: StyleInfo | None
    styles: list[StyleEntry]
    tables_checked: bool
    pages_without_visible_text: list[int]
    pages_scanned: list[int]
    source: str
    more_available: bool
    warnings: NotRequired[list[str]]


class FormFieldEntry(TypedDict):
    name: str
    type: str
    page: int
    rect: list[float]
    choices: list[str] | None
    codes: list[str] | None
    other_allowed: bool | None
    value: object
    code: str | list[str] | None
    on_state: str | None
    states: list[str] | None
    read_only: bool
    required: bool
    multiline: bool
    max_len: int | None
    hidden: bool


class FormFieldsReply(TypedDict):
    count: int
    fields: list[FormFieldEntry]


class AnnotationEntry(TypedDict):
    id: str
    page: int
    type: str
    boxes: list[list[float]]
    snippet: str
    text_length: int
    color: list[float] | None
    color_name: str | None
    color_exact: bool
    note: str
    shows: NotRequired[str]
    author: str
    mine: bool
    editable: bool
    note_truncated: NotRequired[bool]
    note_length: NotRequired[int]


class AnnotationsReply(TypedDict):
    count: int
    total_annotations: int
    offset: int
    annotations: list[AnnotationEntry]
    pages_scanned: list[int]
    source: str
    more_available: bool
    warnings: NotRequired[list[str]]


class PictureEntry(TypedDict):
    page: int
    box: list[float]
    outlines: NotRequired[list[list[list[float]]]]
    same_picture_on: list[int]


class PicturesReply(TypedDict):
    count: int
    total_pictures: int
    offset: int
    pictures: list[PictureEntry]
    more_available: bool
    outside_the_page: NotRequired[int]


# ---- writes --------------------------------------------------------------------


class WriteReply(TypedDict):
    """What every write that produces one document reports first."""

    out: str
    pages: int
    bytes: int
    source: str
    source_unchanged: bool


class DeleteReply(WriteReply):
    deleted: list[int]


class OrganizeReply(WriteReply):
    copied: list[str]
    left_out: list[str]


class RotateReply(WriteReply):
    rotated: list[int]
    degrees: int


class ThingFlattened(TypedDict):
    """A form field, a comment or another item that ``flatten`` changed or left."""

    kind: FlatKind
    text: str
    pages: list[int]


class FlattenReply(TypedDict):
    """What is not required depends on ``written``."""

    written: bool
    note: str
    out: str | None
    source: str
    source_unchanged: bool
    when_flattened: NotRequired[list[WhenApplied]]
    pages: NotRequired[int]
    bytes: NotRequired[int]
    flattened: NotRequired[list[ThingFlattened]]
    flattened_not_listed: NotRequired[int]
    unseen: NotRequired[list[ThingFlattened]]
    unseen_not_listed: NotRequired[int]
    in_layers_off: NotRequired[list[ThingFlattened]]
    in_layers_off_not_listed: NotRequired[int]
    notes_removed: NotRequired[list[ThingFlattened]]
    notes_removed_not_listed: NotRequired[int]
    files_moved: NotRequired[list[ThingFlattened]]
    files_moved_not_listed: NotRequired[int]
    scripts_removed: NotRequired[list[ThingFlattened]]
    scripts_removed_not_listed: NotRequired[int]
    second_copy_removed: NotRequired[bool]
    signatures_removed: NotRequired[list[str]]


class ThingFound(TypedDict):
    page: int | None
    text: str


class KindFound(TypedDict):
    kind: str
    name: str
    ticked: bool
    count: int
    things: list[ThingFound]
    not_listed: NotRequired[int]


class NeedsFlatten(TypedDict):
    """A field or a text box that shows something else than it holds."""

    kind: str
    text: str
    pages: list[int]


class SanitizeReply(TypedDict):
    """What is not required depends on ``written``."""

    written: bool
    note: str
    out: str | None
    source: str
    source_unchanged: bool
    found: NotRequired[list[KindFound]]
    shapes_not_checked: NotRequired[list[int]]
    when_sanitized: NotRequired[list[WhenApplied]]
    pages: NotRequired[int]
    bytes: NotRequired[int]
    removed: NotRequired[list[KindFound]]
    still_there: NotRequired[list[KindFound]]
    signatures_removed: NotRequired[list[str]]
    needs_flatten: NotRequired[list[NeedsFlatten]]
    needs_flatten_not_listed: NotRequired[int]


class XfaInfo(TypedDict):
    present: bool
    dynamic: bool
    datasets_updated: bool


class FillFormReply(WriteReply):
    filled: list[str]
    xfa: NotRequired[XfaInfo]
    warnings: NotRequired[list[str]]


class TopOutsideItsPage(TypedDict):
    index: int
    title: object
    top: float
    page: object
    page_height: float


# `from` is a keyword, so this is written in the form that takes any key.
LevelChange = TypedDict("LevelChange", {"index": int, "title": str, "from": int, "to": int})


class SetOutlineReply(WriteReply):
    entries: int
    replaced: int
    positions_discarded: NotRequired[int]
    tops_outside_the_page: NotRequired[list[TopOutsideItsPage]]
    levels_normalised: NotRequired[list[LevelChange]]
    warnings: NotRequired[list[str]]


class SplitPart(TypedDict):
    out: str
    pages: int
    source_pages: list[int]


class SplitReply(TypedDict):
    parts: list[SplitPart]
    count: int
    source: str
    source_unchanged: bool


class MergeReply(TypedDict):
    out: str
    pages: int
    bytes: int
    sources: list[str]
    source_unchanged: bool
    warnings: NotRequired[list[str]]


class ExportImagesReply(TypedDict):
    files: list[str]
    count: int
    out_dir: str
    dpi: int
    clip: list[float] | None
    source: str
    source_unchanged: bool
    truncated: NotRequired[bool]
    note: NotRequired[str]


class AnnotateReply(TypedDict):
    out: str
    source: str
    source_unchanged: bool
    pages: int
    bytes: int
    marks_requested: int
    pages_annotated: list[int]
    marks_added: int
    removed: list[str]
    annotations: list[AnnotationEntry]
    warnings: NotRequired[list[str]]


class Loss(TypedDict):
    """What one of another program's marks lost when an edit made it KlarPDF's."""

    id: str
    lost: list[str]


class EditAnnotationsReply(TypedDict):
    out: str
    source: str
    source_unchanged: bool
    pages: int
    bytes: int
    deleted: list[str]
    changed: list[str]
    adopted: list[str]
    losses: list[Loss]
    warnings: NotRequired[list[str]]


# ---- redaction -----------------------------------------------------------------


class Place(TypedDict):
    """Where on its page a mark or a report is. Each of the three entries below has these fields."""

    boxes: list[list[float]]
    outlines: NotRequired[list[list[list[float]]]]


class MarkedArea(TypedDict):
    """One of ``mark_regions``' marks."""

    id: str
    page: int
    text: str
    boxes: list[list[float]]
    outlines: NotRequired[list[list[list[float]]]]


class MarkedMatch(MarkedArea):
    """One of ``mark_text``'s marks."""

    labels: list[Label]
    inside: NotRequired[str]
    also_covers: NotRequired[list[str]]


class ReportEntry(TypedDict):
    """A place that holds the text and can get no mark."""

    kind: ReportKind
    page: int | None
    text: str
    advice: str
    boxes: list[list[float]]
    outlines: NotRequired[list[list[list[float]]]]


class LeftOutByOptions(TypedDict):
    """What only ``match_case`` and ``whole_words`` leave out."""

    count: int
    words: list[str]
    words_not_listed: NotRequired[int]
    pages: list[int]


class MarkedText(TypedDict):
    """What ``mark_text`` has for one of the texts."""

    text: str
    count: int
    marks: list[MarkedMatch]
    marks_not_listed: NotRequired[int]
    already_marked: int
    reports: list[ReportEntry]
    reports_not_listed: NotRequired[int]
    left_out: NotRequired[LeftOutByOptions]


class AboutApplying(TypedDict):
    about: str
    pages: list[int]
    marks: int


class WhenApplied(TypedDict):
    """One kind of thing that applying the marks does, besides removing what is under them."""

    kind: WarningKind
    means: str
    found: list[AboutApplying]
    not_listed: NotRequired[int]


class MarkTextReply(TypedDict):
    out: str | None
    note: str
    texts: list[MarkedText]
    not_found: list[str]
    pages_searched: NotRequired[list[int]]
    marks_in_copy: int
    marks_before: int
    when_applied: list[WhenApplied]
    warnings: NotRequired[list[str]]


class MarkRegionsReply(TypedDict):
    out: str
    note: str
    marks: list[MarkedArea]
    marks_not_listed: NotRequired[int]
    marks_in_copy: int
    marks_before: int
    when_applied: list[WhenApplied]


class RejectedMark(TypedDict):
    id: str
    page: int
    text: str


class ShapeLeftWhole(TypedDict):
    page: int
    box: list[float]


class ItemTaken(TypedDict):
    """A comment, a form field or another item that a mark touched."""

    kind: str
    text: str
    pages: list[int]


class ApplyReply(TypedDict):
    out: str
    applied: int
    rejected: list[RejectedMark]
    rejected_not_listed: NotRequired[int]
    left_whole: list[ShapeLeftWhole]
    left_whole_not_listed: NotRequired[int]
    flattened: list[ItemTaken]
    flattened_not_listed: NotRequired[int]
    removed: list[ItemTaken]
    removed_not_listed: NotRequired[int]
    checked_with: list[str]


def _keys(*entries: type) -> frozenset[str]:
    return frozenset(key for entry in entries for key in entry.__annotations__)


# The tools' text says that a `search` hit can go into `annotate` whole, and that what any of these tools gives can go
# into `mark_regions` whole. So those two accept these keys beside their own, and do not use them. They are read from
# the types, so a field added to one is accepted too.
SEARCH_HIT_KEYS = _keys(SearchHit)
KEYS_WITH_A_PLACE = _keys(SearchHit, MarkedMatch, ReportEntry, AnnotationEntry, FormFieldEntry, LinkEntry,
                          PictureEntry)


# ---- the environment -----------------------------------------------------------


class EnvironmentReply(TypedDict):
    """``klarpdf://env`` (M176): what the bridge runs on, and the switches it was started with.

    ``allowed_roots`` is empty when ``paths_restricted`` is false. The folders are written the way a
    refusal names them, so the two can be compared.
    """

    klarpdf: str
    pymupdf: str
    mupdf: str
    mcp: str
    python: str
    platform: str
    read_only: bool
    paths_restricted: bool
    allowed_roots: list[str]
