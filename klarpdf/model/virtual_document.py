"""Virtual-document / edit-list model (lossless).

PLAN.md, "Key design idea": never mutate the on-disk PDF while editing. A ``VirtualDocument``
holds an ordered list of :class:`PageRef` (``source_id`` + ``source_page_index`` +
``rotation_override``) plus a registry of open read-only source ``fitz.Document`` objects. Every
edit — reorder, delete, merge/insert, rotate, cross-window paste — is a cheap list edit on
``ordered``. Nothing is written until :mod:`model.edit_engine` materialises on Save.

This module is GUI-free and headless-testable (no Qt). The undo/redo wiring lives in
:mod:`edit_commands`, which snapshots/restores this object's state.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

import pymupdf as fitz

from klarpdf.model.destinations import RAW_TAIL_KEY, read_outline_destinations, xyz_tail
from klarpdf.model.pymupdf_constants import (
    PDF_ENCRYPT_KEEP,
    PDF_ENCRYPT_NONE,
    PDF_PERM_ACCESSIBILITY,
    PDF_PERM_ANNOTATE,
    PDF_PERM_ASSEMBLE,
    PDF_PERM_COPY,
    PDF_PERM_FORM,
    PDF_PERM_MODIFY,
    PDF_PERM_PRINT,
    PDF_PERM_PRINT_HQ,
)
from klarpdf.model.tuples import Box
from klarpdf.util.paths import normalize_path

if TYPE_CHECKING:  # named in annotations only: these modules import this one
    from klarpdf.model.destinations import Destination
    from klarpdf.model.page_edits import PageEdit
    from klarpdf.model.toc_remap import TocEntry

# A snapshot is the full mutable state captured for undo: the pages in order, the form values,
# the metadata override, the encryption choice (password, permissions, whether one was made) and
# the dirty flag. PageRefs are frozen, so a shallow tuple copy is a safe, cheap point-in-time
# snapshot.
State = tuple[
    tuple["PageRef", ...], dict[str, object], dict[str, str] | None, tuple[str | None, int, bool], bool
]

# Raster image formats we import as a one-page PDF page (M35). PyMuPDF opens each as a 1-page
# document and converts it to PDF, after which it is just another read-only source.
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff"})


class PasswordRequired(Exception):
    """An encrypted source needs a password we don't have — no provider, or the user cancelled.

    Raised out of :meth:`VirtualDocument.open_source` / :meth:`~VirtualDocument.from_path`; the GUI
    catches it and simply doesn't open a window (cancelling the prompt is a normal outcome, not an
    error to surface)."""


#: Asks for a document's password: ``provider(path, retry)`` returns it, or ``None`` to cancel.
#: ``retry`` is True when the password just given was wrong.
PasswordProvider = Callable[[str, bool], str | None]

#: What ``Document.authenticate`` answers for the opening password. It answers 4 for the owner
#: password, and 6 for one password that is both.
OPENING_PASSWORD = 2


@dataclass(frozen=True, slots=True)
class SourceLock:
    """A source file's lock as it was when the file was opened, so it can travel with its pages
    into another document (M202).

    A lock is a file's encryption: its passwords and its limits. Pages copied from one window into
    another bring this along, so the second document can refuse pages from a file that needs a
    password (:meth:`VirtualDocument.refusal_for_pages_from`) and keep their limits.

    ``needs_password`` says whether the file needs a password to open. ``password`` is the one that
    opened it, and ``opened_with`` what ``authenticate`` answered for it. ``limits`` are the file's
    permission flags (-1 = none). ``encryption`` names the method, ``""`` for no lock, and ``data``
    is the file's bytes, so a save can keep this lock (:meth:`VirtualDocument.locked_source_copy`).
    """

    needs_password: bool = False
    limits: int = -1
    encryption: str = ""
    password: str | None = None
    opened_with: int = 0
    data: bytes | None = None


def file_needs_password(path: str) -> bool:
    """Does the PDF at ``path`` need a password to open? Asked before asking for one (M202)."""
    with fitz.open(stream=Path(path).read_bytes(), filetype="pdf") as doc:
        return bool(doc.needs_pass)


def _authenticate_and_decrypt(
    doc: fitz.Document, path: str, password_provider: PasswordProvider | None
) -> tuple[fitz.Document, str, int, str, int]:
    """Authenticate an encrypted ``doc`` (prompting via ``password_provider``), then return a fresh
    **decrypted** in-memory copy plus the password that worked (M32; M54 records the password) and
    the two facts the decrypt is about to erase: the algorithm label and the permission flags.

    ``password_provider(path, retry)`` returns a password string, or ``None`` to cancel. The model
    loops on a wrong password (re-calling with ``retry=True``) until it succeeds or the user
    cancels. On success the document is re-serialised with encryption removed, so nothing downstream
    — fresh source copies, materialise, render — ever needs the password again; the password is
    returned so a save can **carry the encryption through** (M54 — it supersedes M32's
    save-unencrypted deferral). Raises :class:`PasswordRequired` when no password is available.

    NB: ``authenticate`` returns a truthy bitfield on success (``needs_pass`` stays set even then),
    and the decrypt ``tobytes`` passes no ``garbage``/``deflate`` — garbage-collecting an AES doc
    mid-decrypt corrupts its content streams; the materialise save cleans the decrypted output later.

    **Both facts are read between the authenticate and the decrypt, and that window is the whole
    reason they are read here at all.** Before authenticating, ``metadata`` is ``None`` and
    ``permissions`` is 0 — the document has not been unlocked. After the ``tobytes``, the copy is a
    plain unencrypted PDF that grants everything. Read a moment too early or too late and a file
    that forbids copying and modification reports the opposite; that was M94's defect, a
    user-password document round-tripping through Save to *fully permitted* (measured: -1052 in,
    -4 out) while M93 had already fixed the owner-password case that never gets decrypted here.
    """
    if password_provider is None:
        doc.close()
        raise PasswordRequired(path)
    retry = False
    while True:
        password = password_provider(path, retry)
        if password is None:  # user cancelled the prompt
            doc.close()
            raise PasswordRequired(path)
        opened_with = doc.authenticate(password)
        if opened_with:
            break
        retry = True
    encryption = (doc.metadata or {}).get("encryption") or ""
    restrictions = _restrictions_of(doc)
    decrypted = doc.tobytes(encryption=PDF_ENCRYPT_NONE)
    doc.close()
    return fitz.open(stream=decrypted, filetype="pdf"), password, opened_with, encryption, restrictions


_ALL_PERMISSIONS = (
    PDF_PERM_PRINT | PDF_PERM_MODIFY | PDF_PERM_COPY | PDF_PERM_ANNOTATE
    | PDF_PERM_FORM | PDF_PERM_ACCESSIBILITY | PDF_PERM_ASSEMBLE
    | PDF_PERM_PRINT_HQ
)


def _restrictions_of(doc: fitz.Document) -> int:
    """A document's advisory permission flags, normalised to the model's ``-1 = unrestricted``.

    PyMuPDF answers ``-4`` for a document that restricts nothing — the raw ``/P`` value with only
    the two reserved low bits clear — while this model has always used ``-1`` as its
    "everything allowed" sentinel, and :func:`~model.edit_engine._encryption_args` keys on it to
    decide whether the owner password may equal the user password. Passing ``-4`` straight through
    would quietly retire that rule for every ordinary document, so anything granting the full set
    normalises back to ``-1`` and only a genuinely restricted file keeps its exact bits.
    """
    permissions = doc.permissions
    return -1 if permissions & _ALL_PERMISSIONS == _ALL_PERMISSIONS else permissions


def pin_file_id(doc: fitz.Document) -> None:
    """Give an encrypted ``doc`` that has no file identifier the one its key was made from (M161).

    RC4 and AES-128 encryption (revisions 2–4) derive the document's key from the password *and the
    first element of the trailer's* ``/ID``, and a file with no ``/ID`` is read as if that element
    were the empty string. The spec requires ``/ID`` whenever ``/Encrypt`` is present; some
    producers leave it out anyway, and every reader copes. MuPDF does too, until it writes: on
    **every** save it invents a fresh ``/ID``, while ``PDF_ENCRYPT_KEEP`` keeps the old key. The
    output is keyed to one identifier and names another, so nothing can open it — not even with
    the empty password it opened with. Measured on 1.27.2.3 against an owner-password RC4 document
    from the field: an appended highlight, a full rewrite and a rewrite with no edits at all all
    came back ``needs_pass``, and :meth:`VirtualDocument.fresh_source`, which reopens what it has
    just written, raised *document closed or encrypted* — so every save that was not an append
    failed outright, and the append wrote a file its owner could no longer open.

    An empty first element is the identifier the key already uses, so this changes nothing a
    reader computes, and MuPDF keeps a first element it finds and regenerates only the second.
    AES-256 (revision 6) does not use ``/ID`` and is unaffected either way. A document with no
    encryption, or with an identifier of its own, is left alone.
    """
    if doc.xref_get_key(-1, "Encrypt")[0] == "null" or doc.xref_get_key(-1, "ID")[0] != "null":
        return
    doc.xref_set_key(-1, "ID", "[<> <>]")


@dataclass(frozen=True, slots=True)
class PageRef:
    """A reference to one source page. Immutable so snapshots are cheap and safe.

    ``rotation_override`` is an **absolute** final angle (0/90/180/270) or ``None`` to inherit
    the source page's own rotation. Rotating produces a *new* PageRef (see ``with_rotation``).

    ``annotations`` is an immutable tuple of page-edit descriptors (``model.page_edits`` —
    highlight / text-box / redaction, v0.4.0) that live **on the page**: because they ride the
    PageRef, they follow the page through reorder / delete / cross-window copy, and are snapshotted
    with ``ordered[]`` for undo/redo. They are applied to the output page at materialize (the
    highlight/text-box overlays non-destructively; a redaction destructively removes its region).

    ``crop_override`` (M48) is an **absolute** visible rect ``(x0, y0, x1, y1)`` in the page's
    unrotated content coordinates (the frame word boxes / annotations live in — the source
    CropBox frame, top-left origin), or ``None`` to inherit the source page's own CropBox. Like
    the rotation override it rides the PageRef (follows reorder / copy, snapshots for undo) and
    is applied at materialize via ``set_cropbox`` — the crop *hides* the rest of the page, it
    does not remove content (Redact does that). A reset ("show the full MediaBox") is an
    explicit override too, which may extend beyond the frame origin (negative coords) when the
    source arrived pre-cropped.
    """

    source_id: str
    source_page_index: int
    rotation_override: int | None = None
    annotations: tuple[PageEdit, ...] = ()
    crop_override: Box | None = None

    def with_rotation(self, angle: int | None) -> PageRef:
        if angle is not None:
            angle %= 360
            if angle % 90 != 0:
                raise ValueError(f"rotation must be a multiple of 90, got {angle}")
        return replace(self, rotation_override=angle)

    def with_annotations(self, annotations: Iterable[PageEdit]) -> PageRef:
        return replace(self, annotations=tuple(annotations))

    def with_crop(self, rect: Sequence[float] | None) -> PageRef:
        if rect is not None:
            x0, y0, x1, y1 = (float(v) for v in rect)
            if x1 <= x0 or y1 <= y0:
                raise ValueError(f"crop rect must have positive area, got {rect}")
            return replace(self, crop_override=(x0, y0, x1, y1))
        return replace(self, crop_override=None)


class VirtualDocument:
    """An ordered list of page references over a set of read-only source documents."""

    def __init__(self) -> None:
        self.sources: dict[str, fitz.Document] = {}
        self.ordered: list[PageRef] = []
        self.path: str | None = None
        self.dirty: bool = False
        # AcroForm field values the user has entered (field name -> value), applied to the output
        # at materialise (model.page_edits). Document-level: AcroForm fields are name-identified
        # across the whole doc. Part of the snapshot so undo/redo restores fills too.
        self._form_values: dict[str, object] = {}
        # The document this virtual doc was opened from. Its outline is the one we rebuild on
        # save (merged-in sources contribute no outline, matching insert_pdf's behaviour).
        self.origin_source_id: str | None = None
        self._origin_toc: list[TocEntry] = []
        # Each origin bookmark's destination exactly as the file spells it (M150), one per row of
        # `_origin_toc`. Captured together with it, and for the same reason: read back off the live
        # source it would be whatever the last save wrote, not what the reader opened.
        self._origin_dests: list[Destination | None] = []
        # Document metadata (M53): the origin's two stores as read (Info dict + raw XMP packet),
        # and the user's override — None = untouched (carry the origin's through at materialise),
        # a dict = edited values (both stores rewritten consistently), {} = removed (both stores
        # cleared). Like _form_values it is document-level and part of the snapshot, so metadata
        # edits ride undo/redo. Merged-in sources contribute no metadata, matching the outline.
        self._origin_info: dict[str, str] = {}
        self._origin_xmp: str = ""
        self._metadata_override: dict[str, str] | None = None
        # A table of contents the caller has authored, to be written in place of whatever outline
        # the document arrived with (M139). ``None`` = untouched, so ``remapped_toc`` keeps doing
        # what it always did; a list of ``[level, title, page]`` = write exactly this.
        #
        # Held as *output* page numbers, which is what the author of a TOC is looking at, and
        # validated against the page count **as it stands when it is set**. That is the whole of
        # the contract, and the part worth naming is what it does not cover: moving or deleting a
        # page afterwards would leave these entries pointing at the old positions, and nothing
        # here would re-point them the way `remap_toc` re-points a document's own outline. The
        # bridge cannot reach that — `set_outline` authors and materialises in one call, with no
        # page edit in between — so this is a constraint on the *next* writer rather than a live
        # defect, and it is why the override is also left out of `subset()` and of the undo
        # snapshot. A GUI outline editor has to either re-point it on every page edit or drop it;
        # `PROGRESS.md` §Open follow-ups carries the item.
        self._outline_override: list[TocEntry] | None = None
        # Document encryption (M54) — a save-path capability: the password a Save applies
        # (AES-256), or None to save unencrypted, plus the advisory permission flags (-1 = all
        # allowed). Held in memory only, never persisted anywhere but the encrypted output
        # itself. Seeded by from_path for an encrypted original (carry-through — supersedes
        # M32's save-unencrypted deferral); _source_passwords records what opened each source.
        self._password: str | None = None
        self._permissions: int = -1
        # Has the user made an explicit encryption decision this session? It is the difference
        # between "no password set" and "password deliberately removed", which are the same
        # ``_password is None`` but must save differently: the first keeps whatever protection the
        # document arrived with, the second is a request to drop it.
        self._encryption_staged: bool = False
        self._source_passwords: dict[str, str] = {}
        # What each source file said about its own protection *on disk*, captured at open (M94).
        # Separate from the two fields above because they answer different questions: those are
        # what the next Save will apply, these are what the file that was opened carries. They
        # cannot be recovered later — a source that needed a password is stored decrypted — and
        # without them a user-password document reports, and saves as, fully permitted.
        self._source_encryption: dict[str, str] = {}    # source id -> algorithm label, "" = none
        self._source_restrictions: dict[str, int] = {}  # source id -> flags (-1 = all allowed)
        # What `authenticate` answered for the password that opened each source that needed one
        # (M202): 2 for the opening password, 4 for the owner password, 6 for both.
        self._source_opened_with: dict[str, int] = {}
        # Cache: does a registered source carry baked KlarPDF annotations? Keyed by source id;
        # source bytes are immutable, so this never changes for a given source (cleared only when
        # sources are reset in reload_from_file). Lets the viewer / thumbnails keep the fast
        # straight-from-source render for clean documents and switch to the edits-applied copy
        # (our marks stripped, redrawn editable) only for documents that actually have our marks.
        self._source_has_ours: dict[str, bool] = {}
        # Cache: the IDs of the marks other programs left on each source page (M112), keyed by
        # (source id, page index). Read-only sources never change, so neither does this; cleared
        # with the cache above. See :meth:`_foreign_ids`.
        self._source_foreign_ids: dict[tuple[str, int], tuple[str, ...]] = {}
        # The exact bytes each PDF source's file held on disk when it was opened (M116), and the
        # KlarPDF marks each of its pages arrived carrying. Both are what an **appending** save
        # needs and neither can be recovered later: `tobytes()` re-serialises rather than handing
        # back the original, and the marks in `ordered` are the *edited* set by the time a save
        # asks. The bytes cost nothing to keep — `fitz.open(stream=…)` holds a reference to the
        # same object, so this dict adds a pointer, not a copy. See :meth:`origin_bytes` and
        # :meth:`edits_are_additive`.
        self._source_bytes: dict[str, bytes] = {}
        self._source_marks: dict[str, tuple[tuple[PageEdit, ...], ...]] = {}
        # How to obtain a password for an encrypted source (set by from_path). Stored so a later
        # reload_from_file (Revert of an encrypted original) can re-prompt the same way. GUI-free:
        # callers inject a callable (the GUI's password dialog; a lambda in tests). None = no prompt.
        self._password_provider: PasswordProvider | None = None

    # ---- construction / sources -------------------------------------------------

    @classmethod
    def from_path(cls, path: str, password_provider: PasswordProvider | None = None) -> VirtualDocument:
        """Open ``path`` as the origin document and seed ``ordered`` with all its pages.

        ``password_provider`` (``(path, retry) -> str | None``) is consulted if the document is
        encrypted; it raises :class:`PasswordRequired` if no password is supplied (M32)."""
        vd = cls()
        vd._password_provider = password_provider
        source_id = vd.open_source(path, password_provider)
        vd.origin_source_id = source_id
        vd.path = path
        vd._origin_toc = vd.sources[source_id].get_toc(simple=False)
        vd._origin_dests = read_outline_destinations(vd.sources[source_id], len(vd._origin_toc))
        vd._capture_origin_metadata(source_id)
        # Carry-through (M54): a document opened with a password saves back with that password
        # unless the user changes/removes it. None for an unencrypted original.
        vd._password = vd._source_passwords.get(source_id)
        # …and so do its **restrictions**. Left at the -1 default, "allow everything" was the
        # answer to a question nobody had asked: the password dialog pre-ticks its boxes from
        # `vdoc.permissions` (`ui/encrypt_dialog.py`), so every box arrived ticked whatever the
        # document actually said, and setting a password on a restricted file silently granted
        # copying, modification and assembly. Seeding from the origin makes the dialog show what
        # the document restricts and makes accepting it unchanged a no-op (M93). Read from what
        # was captured at open rather than from the stored source, which is the decrypted copy for
        # a user-password document and grants everything (M94).
        vd._permissions = vd._source_restrictions.get(source_id, -1)
        vd.ordered = vd._seed_ordered(source_id)
        vd.dirty = False
        return vd

    def _capture_origin_metadata(self, source_id: str) -> None:
        """Read the origin's two metadata stores (M53) so materialise can carry them through —
        ``insert_pdf`` copies neither the Info dict nor the XMP packet."""
        from klarpdf.model.metadata import read_info

        src = self.sources[source_id]
        self._origin_info = read_info(src)
        self._origin_xmp = src.get_xml_metadata() or ""

    def _seed_ordered(self, source_id: str) -> list[PageRef]:
        """Build the initial page list for a freshly-opened origin source, seeding each page with
        the KlarPDF annotations baked into it (M31 round-trip read-back) so saved highlights /
        text-boxes reopen as editable model descriptors. Used by ``from_path`` + ``reload_from_file``.
        """
        refs = self.source_pages(source_id)
        # Captured from the same read-back scan, so no second pass over the source pages.
        self._source_has_ours[source_id] = any(ref.annotations for ref in refs)
        # …and so is the per-page baseline an appending save compares against (M116): what these
        # pages *arrived* carrying, which is the only way to tell "a mark was added" from "a mark
        # was edited or removed" once `ordered` has been through an editing session.
        self._source_marks[source_id] = tuple(ref.annotations for ref in refs)
        return refs

    def source_pages(self, source_id: str) -> list[PageRef]:
        """Every page of the registered source ``source_id``, each carrying the KlarPDF marks
        saved on it, read back as editable descriptors (M195).

        For every way a file's pages arrive: opened, inserted from a file, dropped on the Pages
        panel, merged. The save strips our baked marks from every source page and draws the ones
        the model holds, so a page that arrived without its marks read back lost them (#493).
        Another program's marks need nothing here: the save copies them through.

        Pass the result through :meth:`pages_with_new_ids` before adding it to a document that may
        already hold the same marks. Opening a file does not need to.
        """
        from klarpdf.model.page_edits import read_klarpdf_annotations

        src = self.sources[source_id]
        return [
            PageRef(source_id, i, annotations=read_klarpdf_annotations(src[i]))
            for i in range(src.page_count)
        ]

    def source_has_klarpdf_annotations(self, source_id: str) -> bool:
        """Whether ``source_id``'s pages carry baked KlarPDF annotations (cached).

        Pre-populated by :meth:`_seed_ordered` for the origin; computed lazily on miss for sources
        registered later (a cross-window paste), so a pasted page that brought our marks along still
        renders from the stripped copy rather than double-drawing the baked originals.
        """
        cached = self._source_has_ours.get(source_id)
        if cached is None:
            from klarpdf.model.page_edits import page_has_klarpdf_annotations

            src = self.sources[source_id]
            cached = any(page_has_klarpdf_annotations(src[i]) for i in range(src.page_count))
            self._source_has_ours[source_id] = cached
        return cached

    def has_baked_klarpdf_annotations(self) -> bool:
        """True if any registered source carries baked KlarPDF annotations (doc-level)."""
        return any(self.source_has_klarpdf_annotations(sid) for sid in self.sources)

    def open_source(self, path: str, password_provider: PasswordProvider | None = None) -> str:
        """Open and register a source by path (idempotent). Returns its source id.

        Opened from an **in-memory copy** of the file, never a live file handle: on Windows an open
        handle blocks the atomic ``os.replace`` used by in-place Save, so holding the file open
        would make saving over the currently-open document fail with "access denied".

        If the document is **encrypted** (``needs_pass``), it is authenticated via
        ``password_provider`` and stored **decrypted** (M32 — see :func:`_authenticate_and_decrypt`);
        :class:`PasswordRequired` propagates if no password is available. What the file on disk
        said about its own protection is recorded first (M94), because the stored copy no longer
        knows: see :meth:`source_encryption`.
        """
        source_id = normalize_path(path)
        if source_id not in self.sources:
            data = Path(path).read_bytes()
            # Kept, not re-read at save time (M116): an appending save writes these bytes out as
            # its starting point, and they have to be the ones this source was *opened* from. The
            # file on disk can have moved on since — an external editor, a sync client — and
            # appending our edits to a document nobody has looked at is how a save quietly ships
            # somebody else's pages. `fitz.open(stream=…)` holds this same object, so keeping it
            # costs nothing.
            self._source_bytes[source_id] = data
            doc = fitz.open(stream=data, filetype="pdf")
            if doc.needs_pass:
                doc, password, opened_with, encryption, restrictions = _authenticate_and_decrypt(
                    doc, path, password_provider
                )
                self._source_passwords[source_id] = password
                self._source_opened_with[source_id] = opened_with
            else:
                # Opened without a password — but that does not mean unprotected. An
                # owner-password document opens freely and still restricts copying, and this copy
                # is still the encrypted one, so both facts read straight off it.
                encryption = (doc.metadata or {}).get("encryption") or ""
                restrictions = _restrictions_of(doc)
                # …and it keeps that encryption through every copy made of it, so its key has to
                # survive a write. The pin reaches `fresh_source` and so every route but the
                # append, which reopens the file's own bytes and pins its own copy.
                pin_file_id(doc)
            self._source_encryption[source_id] = encryption
            self._source_restrictions[source_id] = restrictions
            self.sources[source_id] = doc
        return source_id

    def open_blank_source(self, width: float, height: float) -> str:
        """Register a one-page **blank** in-memory source of ``width`` × ``height`` points (M51
        Insert ▸ Blank Page) and return its source id.

        Built via ``fitz.Document.new_page`` — an empty page, no content stream to inherit. The id
        is synthetic (``blank:WxH`` — never a path), and one source is shared by every blank page
        of the same size, so the insert itself stays a plain ``PageRef`` list edit like any other:
        it rides the undo stack, materialises object-level, and travels cross-window for free.
        Idempotent per size.
        """
        source_id = f"blank:{width:g}x{height:g}"
        if source_id not in self.sources:
            doc = fitz.open()
            doc.new_page(width=width, height=height)
            self.sources[source_id] = doc
        return source_id

    def open_image_source(self, path: str) -> str:
        """Open a raster image as a **one-page PDF** source (M35 image import) and register it.

        PyMuPDF opens the image as a 1-page document; ``convert_to_pdf()`` renders it to PDF bytes,
        which we register exactly like a PDF source (keyed by the image's normalized path) — so the
        image is just another read-only source and flows through reorder / materialize / export
        unchanged. Like :meth:`open_source`, the registered source is in-memory bytes, never a live
        file handle, so the image file isn't held open (no Save-time lock). Idempotent.
        """
        source_id = normalize_path(path)
        if source_id not in self.sources:
            with fitz.open(path) as image:  # opens the raster image as a 1-page document
                pdf_bytes = image.convert_to_pdf()
            self.sources[source_id] = fitz.open(stream=pdf_bytes, filetype="pdf")
        return source_id

    def register_source(
        self, source_id: str, doc: fitz.Document, lock: SourceLock | None = None
    ) -> None:
        """Register an already-open source document (e.g. shared from another window).

        ``lock`` is the source's lock in the window it came from (:meth:`source_lock`), so a save
        here keeps its limits, and can keep its owner password (M202). The source in memory
        cannot say: a source that needed a password is held decrypted.
        """
        if source_id in self.sources:
            return
        self.sources[source_id] = doc
        if lock is None:
            return
        self._source_restrictions[source_id] = lock.limits
        self._source_encryption[source_id] = lock.encryption
        if lock.password is not None:
            self._source_passwords[source_id] = lock.password
            self._source_opened_with[source_id] = lock.opened_with
        if lock.data is not None:
            self._source_bytes[source_id] = lock.data

    def fresh_source(self, source_id: str) -> fitz.Document:
        """A fresh, independent in-memory copy of a registered source.

        Reusing one ``fitz`` source object across multiple ``insert_pdf`` calls drops its widgets
        after the first call (a PyMuPDF graft-state quirk), which would silently strip form fields
        from a second save and from re-rendered filled pages. A fresh copy resets that state.

        ``PDF_ENCRYPT_KEEP`` because ``tobytes()`` defaults to writing the copy **unencrypted**.
        That did not matter while the copy was only ever a donor for ``insert_pdf``, but the copy is
        also the *starting point* of an unchanged-page-set save when the reader has changed the
        lock (see :meth:`~model.edit_engine.PyMuPDFEngine._build_output`). Measured on an
        owner-password form: without the flag the copy came back ``permissions=-4``, encryption
        ``None``; with it, ``-1052`` and AES-128, matching the source. A save that keeps the lock
        starts from :meth:`locked_source_copy` instead (M202).
        """
        return fitz.open(
            stream=self.sources[source_id].tobytes(encryption=PDF_ENCRYPT_KEEP),
            filetype="pdf",
        )

    def page_set_unchanged(self) -> bool:
        """Is the output exactly the origin's pages, all of them, in their original order?

        True when nothing structural has happened — no reorder, no delete, no insert, no page from
        a second document. Per-page edits (rotation, crop, annotations, redactions, form fills) do
        **not** affect this: they are applied to a page, whichever document that page ends up in.

        This is the question that decides whether a save has to *rebuild* the document or can edit a
        copy of it. It matters because everything a PDF keeps at the document level rather than on a
        page — the accessibility structure tree, ``/MarkInfo``, Reader-Extensions ``/Perms``, the
        ``/Names`` tree, encryption — is invisible to ``insert_pdf``, which copies pages. Those
        cannot be reconstructed afterwards the way the outline and the metadata are (M33, M53); the
        only way to keep them is not to throw them away.
        """
        origin = self.origin_source_id
        if origin is None or origin not in self.sources:
            return False
        if len(self.ordered) != self.sources[origin].page_count:
            return False
        return all(ref.source_id == origin and ref.source_page_index == i
                   for i, ref in enumerate(self.ordered))

    def edits_are_additive(self) -> bool:
        """Is every edit here the **addition** of a mark to a page the document already had?

        The finer question :meth:`page_set_unchanged` is too coarse to answer, and the one an
        *appending* save turns on (M116). A PDF can be updated by leaving the file alone and
        writing the changed objects onto the end of it, which is what Microsoft Edge does for one
        highlight on a 572-page prospectus: **2,680 bytes appended, the first 9,015,879 untouched**.
        The format offers that for exactly this case — something added, nothing disturbed — and the
        job of this method is to be sure that is what happened.

        **True demands all of the following**, and anything unrecognised answers False:

        * the page set is unchanged (:meth:`page_set_unchanged`) — a reorder, a deletion or a page
          from a second document has to rebuild the document, and there is nothing to append *to*;
        * every mark on every page is an additive kind
          (:data:`~model.page_edits.ADDITIVE_MARK_TYPES` — a whitelist, so tomorrow's descriptor is
          refused until somebody classifies it);
        * every mark the pages **arrived** carrying is still there. Appending cannot take something
          away: the previous revision stays in the file, so a removed mark is still recoverable from
          it and a save that removed one would have lied. Editing a mark is removing one, by the
          same argument — the old wording of a text box would still be in there;
        * no page is rotated or cropped, no form field is filled, the metadata stores are untouched,
          and the user has not staged an encryption change. Each of those rewrites something the
          file already had rather than adding to it.
        * an **authored outline** (M139) is judged by the same test, and it is the one edit here
          that can answer either way. Giving an outline to a document that has none adds an object
          and takes nothing away, so it appends: measured, +772 B on a 40-page file with the first
          16,925 byte-identical, encryption and permissions intact. *Replacing* an outline is a
          removal wearing a write — the entries being replaced stay in the previous revision, and
          measured, the old bookmark titles are still readable in the output's bytes. So a document
          that already has one takes the full rewrite, which is not a fallback but the same rule
          this method applies to a removed mark, asked of a different object.

        Note what this is *not* asked about: whether the origin's pages already carry KlarPDF marks.
        They may — a document annotated last week, opened again, and given one more highlight is
        still purely additive, and refusing that case would send the commonest markup session
        straight back to the full rewrite.

        A :meth:`subset` view answers False by construction: it shares the sources but not the
        per-page baseline, so there is nothing to prove the claim against. That is the right answer
        anyway — an extract is a new document.
        """
        from collections import Counter

        from klarpdf.model.page_edits import is_additive_mark, mark_id

        if not self.page_set_unchanged():
            return False
        if self._metadata_override is not None or self._form_values or self._encryption_staged:
            return False
        if self._outline_override is not None and self._origin_toc:
            return False
        origin = self.origin_source_id
        arrived_with = None if origin is None else self._source_marks.get(origin)
        if arrived_with is None or len(arrived_with) != len(self.ordered):
            return False
        for ref, arrived in zip(self.ordered, arrived_with, strict=True):
            if ref.rotation_override is not None or ref.crop_override is not None:
                return False
            if not all(is_additive_mark(mark) for mark in ref.annotations):
                return False
            # With their IDs (M112): a mark with the same values and a new ID is a different mark,
            # and leaving the file's copy in place would keep the old ID in the file.
            if not Counter((m, mark_id(m)) for m in arrived) <= Counter(
                (m, mark_id(m)) for m in ref.annotations
            ):
                return False
        return True

    def marks_to_append(self, page_index: int) -> tuple[PageEdit, ...] | None:
        """The marks on page ``page_index`` an appending save still has to **draw** — the ones the
        origin's file does not already carry (M117). ``None`` when it has to draw them all.

        :meth:`edits_are_additive` proves the model's marks are a superset of the file's, so on the
        append route the file's own copies can simply be left where they are and only the
        difference needs writing. Without this the save strips every KlarPDF mark off the page and
        redraws the lot (M31's round trip — see
        :func:`~model.page_edits.strip_klarpdf_annotations`), which an append cannot do cheaply:
        it cannot delete, so redrawing 200 marks writes 200 fresh copies at the end of the file and
        orphans the 200 already in it. Measured, that is ``marks already in the file × ~800 B`` on
        every save, so a 30-page document marked heavily in one sitting and reopened six times for
        one more highlight each went 239,692 → **933,069 B** for about 4,800 bytes of new marks.
        With this it lands at **246,527 B**.

        **The comparison is a prefix, not a set, and that is the whole subtlety.** A PDF paints
        annotations in ``/Annots`` order, and the marks the page arrived with are already in it, in
        their own order; anything drawn now goes on the end. So leaving them alone is only correct
        while the model still *starts* with them in that order. `Bring to Front` is the case that
        makes this load-bearing: it leaves the multiset identical, so :meth:`edits_are_additive`
        says yes and the save appends — and it works today only because the strip-and-redraw
        re-lays every mark in the model's order. Answering with the plain set difference would make
        it a silent no-op: a save that reports success and writes a file where nothing moved. A
        page whose order moved answers ``None`` and pays for the full redraw, which is the right
        price for the one edit that is *about* the order.

        ``None`` too for a page this baseline cannot speak for — one that is not the origin's own
        page at the same index. The append route never has such a page (its predicate demands
        :meth:`page_set_unchanged`), and asking here rather than trusting that keeps the method
        answerable on its own.
        """
        ref = self.ordered[page_index]
        if ref.source_id != self.origin_source_id or ref.source_page_index != page_index:
            return None
        arrived_with = self._source_marks.get(self.origin_source_id)
        if arrived_with is None or page_index >= len(arrived_with):
            return None
        arrived = arrived_with[page_index]
        from klarpdf.model.page_edits import mark_id

        # The IDs must match too (M112): the file's copies carry the IDs they arrived with.
        kept = ref.annotations[: len(arrived)]
        if kept != arrived or [mark_id(m) for m in kept] != [mark_id(m) for m in arrived]:
            return None
        return ref.annotations[len(arrived) :]

    def origin_bytes(self) -> bytes | None:
        """The origin's file exactly as it was read from disk — the seed an appending save writes
        out before appending to it (M116). ``None`` when there is no such thing to hand back.

        The bytes are the ones captured in :meth:`open_source`, not a re-read: the file may have
        moved on since (an external editor, a sync client), and appending this session's edits to
        pages nobody has seen is how a save quietly ships somebody else's document.

        ``None`` for a document that needed a **password** to open, and that is the load-bearing
        case rather than a formality. Such a source is stored *decrypted* (M32), so the file's
        bytes and the model's source are two different documents, and the honest contract for this
        method is "the file the origin source is a view of", which for that document does not
        exist. An owner-password document is the opposite case and works: it opens without a
        password, is never decrypted, and its encryption rides through untouched. (A full save of
        either kind writes from the file's bytes too, to keep its lock: see
        :meth:`locked_source_copy`.)
        """
        origin = self.origin_source_id
        if origin is None or origin in self._source_passwords:
            return None
        return self._source_bytes.get(origin)

    def origin_needed_repair(self) -> bool:
        """Did MuPDF have to rebuild the origin's cross-reference table to open it?

        A file that arrived damaged cannot be appended to — measured, MuPDF refuses outright
        (*"Can't do incremental writes on a repaired file"*), and rightly: the offsets an
        incremental update chains onto are the ones it just had to guess. Such a document takes the
        full rewrite, which is also what fixes it.
        """
        origin = self.origin_source_id
        if origin is None or origin not in self.sources:
            return False
        return bool(self.sources[origin].is_repaired)

    def _lock_sources(self) -> list[str]:
        """The sources whose locks count for the next save: the origin, then every other source
        that gives the document a page, in the order their first page appears (M202)."""
        found: list[str] = [] if self.origin_source_id is None else [self.origin_source_id]
        for ref in self.ordered:
            if ref.source_id not in found:
                found.append(ref.source_id)
        return found

    def _combined_limits(self) -> int:
        """Every limit any of :meth:`_lock_sources` has, as one set of permission flags (M202).

        The owner, 2026-12-07: "the limits on merged file should be a superset of the limits on the
        files being merged." A permission survives only if every file grants it, so the flags are
        and-ed. A blank page or an image has no lock and grants everything.
        """
        combined = -1
        for source_id in self._lock_sources():
            combined &= self._source_restrictions.get(source_id, -1)
        return -1 if combined & _ALL_PERMISSIONS == _ALL_PERMISSIONS else combined

    def lock_donor(self) -> str | None:
        """The source whose lock the next save writes exactly as its file has it, or ``None``
        when the save writes a new lock or none (M202).

        A lock is a file's encryption: its passwords and its limits. Keeping one is the only way to
        keep a password KlarPDF was not given: a file opened with its opening password keeps its
        owner password, and one opened with no password keeps the owner password it has. Such a
        save is written inside a copy of the donor's own file (:meth:`locked_source_copy`) with
        ``PDF_ENCRYPT_KEEP``. Before M202 a save rebuilt the lock from the password that opened the
        file, which lost the owner password (#534) and, on a file with one password for both, the
        limits (#543). A save that changed the page set, and three of the exports, wrote no lock at
        all (#539, #540, #541, #542).

        ``None`` when the reader staged a change in the Password Protection window: the save writes
        what they asked for (M54). Otherwise the donor is chosen so the saved file has every limit
        any of its files has (:meth:`_combined_limits`):

        * An origin that needs a password is the donor when its limits are all of them. Its
          password is the one the saved file needs, so no other file's lock can stand in for it.
          With more limits from other files the save writes a new lock, with the origin's opening
          password (:meth:`refusal_for_pages_from` refuses the pages when that password is not
          known).
        * Otherwise, with no limits anywhere, the origin's lock if it has one.
        * Otherwise the first of :meth:`_lock_sources` whose lock has exactly those limits, so
          the saved file keeps that file's owner password. With none, the save writes a new lock
          that opens without a password and has the limits (``_encryption_args``).
        """
        if self._encryption_staged:
            return None         # the user has said what they want; do not second-guess it
        origin = self.origin_source_id
        if origin is None:
            return None
        combined = self._combined_limits()
        if origin in self._source_passwords:
            return origin if self._source_restrictions.get(origin, -1) == combined else None
        if combined == -1:
            return origin if self._source_encryption.get(origin) else None
        for source_id in self._lock_sources():
            if (self._source_encryption.get(source_id)
                    and source_id in self._source_bytes
                    and source_id not in self._source_passwords
                    and self._source_restrictions.get(source_id, -1) == combined):
                return source_id
        return None

    def locked_source_copy(self, source_id: str) -> fitz.Document:
        """A copy of a source's own file, unlocked with the password that opened it (M202).

        The document a save that keeps a lock writes from: :meth:`lock_donor`. It is made from the
        bytes the file was opened from, not from the source in memory, because a source that
        needed a password is held decrypted (M32), and a decrypted copy cannot be written back with
        its old lock. MuPDF can write an unlocked document back with the lock it was opened with
        (``PDF_ENCRYPT_KEEP``), and needs no password to do it but the one that unlocked it. Both
        passwords and the limits come through unchanged, measured on AES-256, AES-128 and RC4,
        opened with either password.

        The key of an RC4 or AES-128 file is made from its ``/ID``, so the copy is pinned the way
        every source is (M161).
        """
        data = self._source_bytes.get(source_id)
        if data is None:
            raise ValueError("only a document opened from a file has a lock to keep")
        doc = fitz.open(stream=data, filetype="pdf")
        if doc.needs_pass and not doc.authenticate(self._source_passwords.get(source_id, "")):
            doc.close()
            raise ValueError("the password that opened this document no longer opens its file")
        pin_file_id(doc)
        return doc

    def source_lock(self, source_id: str) -> SourceLock:
        """``source_id``'s lock, to travel with its pages into another document (M202)."""
        return SourceLock(
            needs_password=source_id in self._source_passwords,
            limits=self._source_restrictions.get(source_id, -1),
            encryption=self._source_encryption.get(source_id, ""),
            password=self._source_passwords.get(source_id),
            opened_with=self._source_opened_with.get(source_id, 0),
            data=self._source_bytes.get(source_id),
        )

    def refusal_for_pages_from(
        self, lock: SourceLock, name: str, *, whole_file: bool
    ) -> str | None:
        """Why pages from a file locked with ``lock`` cannot be added here, or ``None`` (M202).

        For the app, which adds pages from another file or another window. Two refusals:

        * **A whole file that needs a password, into one that opens without one** (``whole_file``:
          Insert Pages from PDF, or a file dropped on the Pages panel). The owner, 2026-12-07:
          "Merging a password protected file into a passwordless file should not be allowed. User
          need to open the password protected file and merge the passwordless file into it." And
          the same day: "dragging individual pages from a password protected file into a passwsord
          free file should still be supported". So pages dragged or pasted from another window come
          in, and the saved file opens without a password and keeps their file's limits. A
          password set in the Password Protection window counts: the saved file will need it.
        * **New limits, into a file opened with its owner password.** The saved file must have
          every limit (:meth:`_combined_limits`), which needs a new lock with the file's opening
          password, and KlarPDF was not given it. Not asked once the reader has staged a change
          of lock: the save then writes their password and their limits.
        """
        will_need_password = self._password is not None
        if whole_file and lock.needs_password and not will_need_password:
            return (
                f"“{name}” needs a password to open, and this file does not. KlarPDF does not add "
                "a whole password-protected file to a file without a password. To combine them, "
                f"open “{name}” and add this file's pages to it. You can still copy or drag single "
                "pages from its window into this one."
            )
        origin = self.origin_source_id
        if self._encryption_staged or origin is None or origin not in self._source_passwords:
            return None
        if self._source_opened_with.get(origin, 0) & OPENING_PASSWORD:
            return None
        combined = self._combined_limits()
        if (combined & lock.limits) == combined:
            return None
        return (
            f"“{name}” limits printing, copying or changes in ways this file does not. The saved "
            "file must keep those limits too, and to write them KlarPDF needs the password that "
            "opens this file. This file was opened with its owner password. Open it with the "
            "password that opens it, then add the pages."
        )

    def source_encryption(self, source_id: str) -> str | None:
        """The encryption the source **file** carries, e.g. ``'Standard V4 R4 128-bit AES'``.

        ``None`` for an unprotected file. It answers what the file on disk was, for both kinds of
        protection, which is what a *reader* is asking. The source in memory cannot say: a source
        that needed a password is held decrypted. Captured at open; see :meth:`open_source`.
        """
        return self._source_encryption.get(source_id) or None

    def origin_encryption(self) -> str | None:
        """:meth:`source_encryption` for the document this was opened from."""
        origin = self.origin_source_id
        return None if origin is None else self.source_encryption(origin)

    # ---- queries ----------------------------------------------------------------

    @property
    def page_count(self) -> int:
        return len(self.ordered)

    def build_index_map(self, source_id: str | None = None) -> dict[int, int]:
        """Map a source's page index (0-based) -> output index (0-based) for surviving pages.

        Defaults to the **origin** source, which is every caller but the outline remap. If a
        duplicated page survives more than once, the first occurrence wins — an outline target is
        single-valued.
        """
        wanted = self.origin_source_id if source_id is None else source_id
        index_map: dict[int, int] = {}
        for new_index, ref in enumerate(self.ordered):
            if ref.source_id == wanted:
                index_map.setdefault(ref.source_page_index, new_index)
        return index_map

    def _sources_in_output_order(self) -> list[str]:
        """Every source contributing a page, ordered by where its first page lands in the output.

        So a merged document's bookmarks read in the order a reader meets them, rather than in the
        order the sources happened to be opened.
        """
        seen: dict[str, int] = {}
        for new_index, ref in enumerate(self.ordered):
            seen.setdefault(ref.source_id, new_index)
        return sorted(seen, key=seen.__getitem__)

    def source_toc(self, source_id: str) -> list[TocEntry]:
        """``source_id``'s own outline, as ``get_toc(simple=False)`` reports it.

        The origin's is the copy captured when it was opened — reading it back off the live source
        would pick up an outline a save had already rewritten. Every other source is read on
        demand: nothing edits one, so there is no earlier state to preserve.
        """
        if source_id == self.origin_source_id:
            return self._origin_toc
        source = self.sources.get(source_id)
        return source.get_toc(simple=False) if source is not None else []

    def source_dests(self, source_id: str) -> list[Destination | None]:
        """``source_id``'s bookmark destinations, aligned with :meth:`source_toc`'s rows.

        The origin's are the copy captured when it was opened, for the reason :meth:`source_toc`
        gives. Every other source is read on demand. An empty list means *no tails for this
        source* — a document with no outline, or one whose outline tree and ``get_toc`` disagree
        — and every caller then falls back to the page-only behaviour that predates M150.
        """
        if source_id == self.origin_source_id:
            return self._origin_dests
        source = self.sources.get(source_id)
        if source is None:
            return []
        return read_outline_destinations(source, len(source.get_toc(simple=False)))

    def remapped_toc(self) -> list[TocEntry]:
        """The output's outline: **every** contributing source's bookmarks, each re-pointed.

        **Not just the origin's** (M138.5). This used to remap `_origin_toc` alone, on the stated
        assumption that other sources "carry no outline" — true when the only way to gain one was
        the app splicing a page or two in, and false the moment `merge` made documents 2..n
        first-class. Merging a 175-page annual report carrying **223 bookmarks nested eight levels
        deep** into another document dropped all 223 of them, silently, while re-pointing all 281
        of its links perfectly in the same call.

        Each source is remapped through its **own** index map, so the offsets differ per source and
        come out right without any arithmetic here. The outlines are then concatenated in the order
        the sources appear in the output, which is the order a reader meets them. Each source's own
        level structure is preserved and normalised independently (`remap_toc` repairs levels), so
        concatenating two trees that each start at level 1 stays valid for `set_toc`.

        Deliberately **not** nested under a synthetic per-document parent. That would invent a
        bookmark present in neither input; a reader who wants one can add it.

        An **authored** outline (M139) short-circuits all of it: when the caller has said what the
        table of contents should be, there is nothing to remap and nothing to merge — their entries
        *are* the answer, already expressed in output page numbers. Returning them from here rather
        than from a second method is what keeps the one guarantee M139 was scoped around: every
        route that writes an outline reads it from this method, so the graft route
        (:meth:`~model.edit_engine.PyMuPDFEngine._graft_output`) picks the authored one up without
        knowing it exists.
        """
        from klarpdf.model.toc_remap import remap_toc

        if self._outline_override is not None:
            return [list(entry) for entry in self._outline_override]

        entries: list[TocEntry] = []
        for source_id in self._sources_in_output_order():
            toc = self.source_toc(source_id)
            if toc:
                entries.extend(
                    remap_toc(
                        toc,
                        self.build_index_map(source_id),
                        self.source_dests(source_id),
                    )
                )
        return entries

    def entry_top(self, entry: TocEntry) -> float | None:
        """How far down its page a :meth:`remapped_toc` row lands, or ``None``.

        Measured in the target page's own points, from the top of its visible area — the frame
        every box this project hands out uses. ``None`` means the bookmark names no spot on its
        page, only the page itself, which is what most outlines do.

        Here rather than at either caller because both reach it: the bridge's ``get_outline``
        reports the number, and the app's **Outline** tab scrolls to it. Two copies of this would
        be two chances for the two surfaces to answer "where does this bookmark go" differently
        (CLAUDE.md §*Two consumers share one core*).
        """
        from klarpdf.model.destinations import Destination, carried_tail, content_point

        tail = carried_tail(entry)
        page0 = entry[2] - 1
        if tail is None or not 0 <= page0 < len(self.ordered):
            return None
        ref = self.ordered[page0]
        page = self.sources[ref.source_id][ref.source_page_index]
        return content_point(page, Destination(page0, tail))[1]

    def subset(self, indices: Iterable[int]) -> VirtualDocument:
        """A throwaway extract view holding only the pages at ``indices``, in document order (M51
        Export ▸ Selected Pages as PDF…).

        Shares this document's live source objects (so **never** ``close()`` the subset) and copies
        the refs + form fills; the origin outline rides along so ``remapped_toc`` keeps the
        bookmarks whose target pages were extracted and drops the rest. Materialising the subset is
        the ordinary lossless path — object-level page copy, per-page edits, TOC + internal-link
        remap — applied to just these pages.
        """
        sub = VirtualDocument()
        sub.sources = self.sources
        sub.ordered = [self.ordered[i] for i in sorted(set(indices))]
        sub.origin_source_id = self.origin_source_id
        sub._origin_toc = self._origin_toc
        sub._origin_dests = self._origin_dests
        sub._form_values = dict(self._form_values)
        # The document-level metadata state rides along too (M53): the extract carries the
        # origin's stores — or the user's pending edit/removal — like a Save would.
        sub._origin_info = dict(self._origin_info)
        sub._origin_xmp = self._origin_xmp
        sub._metadata_override = self.metadata_override
        # The authored outline (M139) deliberately does **not** ride along: it is pinned to *this*
        # document's page numbers, and an extract renumbers every one of them. Carrying it would
        # point each entry at whatever page happened to land at that index. The subset keeps the
        # origin outline instead, which `remapped_toc` re-points correctly because it knows how.
        #
        # The lock does ride along (M202, #540, #542): an extract keeps the origin's passwords and
        # limits, or takes the change the reader staged, as a Save would. The marks each page
        # arrived with stay behind, so an extract never appends (see `edits_are_additive`).
        sub._source_bytes = dict(self._source_bytes)
        sub._source_passwords = dict(self._source_passwords)
        sub._source_encryption = dict(self._source_encryption)
        sub._source_restrictions = dict(self._source_restrictions)
        sub._source_opened_with = dict(self._source_opened_with)
        sub._password, sub._permissions = self._password, self._permissions
        sub._encryption_staged = self._encryption_staged
        return sub

    def page_visible_size(self, index: int) -> tuple[float, float]:
        """The on-screen ``(width, height)`` of the page at ``index`` — its (cropped) content
        frame with the effective rotation applied. Sizes an inserted blank page to match the page
        it follows (M51)."""
        ref = self.ordered[index]
        if ref.crop_override is not None:
            w = ref.crop_override[2] - ref.crop_override[0]
            h = ref.crop_override[3] - ref.crop_override[1]
        else:
            _x0, _y0, w, h = self.page_base_rect(index)
        native = self.sources[ref.source_id][ref.source_page_index].rotation
        rotation = native if ref.rotation_override is None else ref.rotation_override
        return (h, w) if rotation % 180 else (w, h)

    def has_outline(self) -> bool:
        """Whether the **origin** document carries an outline (M45 — decides if the sidebar grows an
        Outline tab). Keyed to the origin, not the live remap: deleting every bookmarked page leaves
        the tab in place showing an empty tree (undo brings the entries back), rather than tearing
        the switcher down mid-session."""
        return bool(self._origin_toc)

    # ---- snapshot / restore (used by edit_commands for undo/redo) ---------------

    def snapshot(self) -> State:
        override = self._metadata_override
        return (
            tuple(self.ordered),
            dict(self._form_values),
            None if override is None else dict(override),
            (self._password, self._permissions, self._encryption_staged),
            self.dirty,
        )

    def restore(self, state: State) -> None:
        ordered, form_values, metadata_override, encryption, dirty = state
        self.ordered = list(ordered)
        self._form_values = dict(form_values)
        self._metadata_override = None if metadata_override is None else dict(metadata_override)
        self._password, self._permissions, self._encryption_staged = encryption
        self.dirty = dirty

    # ---- list edits (each marks the document dirty) -----------------------------

    def move_pages(self, src_indices: Iterable[int], before_index: int) -> None:
        """Move pages ``src_indices`` so they sit just before ``before_index`` in the new order.

        ``before_index`` is a position in the *current* list (0..page_count). Handles
        non-contiguous multi-selection; moved pages keep their relative order.
        """
        src = sorted(set(src_indices))
        if not src:
            return
        refs = [self.ordered[i] for i in src]
        shift = sum(1 for i in src if i < before_index)
        remaining = [r for i, r in enumerate(self.ordered) if i not in set(src)]
        pos = max(0, min(before_index - shift, len(remaining)))
        remaining[pos:pos] = refs
        self.ordered = remaining
        self.dirty = True

    def delete_pages(self, indices: Iterable[int]) -> None:
        for i in sorted(set(indices), reverse=True):
            del self.ordered[i]
        self.dirty = True

    def insert_pages(self, at_index: int, refs: Iterable[PageRef]) -> None:
        """Splice ``refs`` into ``ordered`` at ``at_index`` (merge / insert / paste)."""
        refs = list(refs)
        for r in refs:
            if r.source_id not in self.sources:
                raise KeyError(f"source {r.source_id!r} not registered; register it first")
        self.ordered[at_index:at_index] = refs
        self.dirty = True

    def append_pages(self, refs: Iterable[PageRef]) -> None:
        self.insert_pages(self.page_count, refs)

    def rotate_pages(self, indices: Iterable[int], delta: int) -> None:
        """Rotate each page in ``indices`` by ``delta`` degrees from its current angle.

        The current angle is the page's existing override, or — when it has none — its source
        page's own ``/Rotate``; the result is stored as a new **absolute** override. ``delta`` is
        a relative quarter-turn (±90, 180, …); ``with_rotation`` enforces the multiple-of-90 rule.
        """
        for i in indices:
            ref = self.ordered[i]
            native = self.sources[ref.source_id][ref.source_page_index].rotation
            current = native if ref.rotation_override is None else ref.rotation_override
            self.ordered[i] = ref.with_rotation((current + delta) % 360)
        self.dirty = True

    # ---- crop (M48; rides the PageRef like rotation, applied at materialise) ----

    def page_base_rect(self, index: int) -> Box:
        """The page's full visible frame ``(0, 0, w, h)`` in unrotated content coordinates — the
        space word boxes, annotations, and ``crop_override`` live in (the source CropBox frame)."""
        ref = self.ordered[index]
        cropbox = self.sources[ref.source_id][ref.source_page_index].cropbox
        return (0.0, 0.0, float(cropbox.width), float(cropbox.height))

    def set_crop(self, indices: Iterable[int], rect: Box | None) -> None:
        """Set (or clear, with ``None``) the absolute crop on each page, clamped to that page's
        frame. A page where the clamped rect has no area (the drag lies wholly off that page's
        frame — possible when one rect is applied to differently-sized pages) is left unchanged."""
        for i in indices:
            clamped = rect
            if rect is not None:
                base = self.page_base_rect(i)
                clamped = (max(rect[0], 0.0), max(rect[1], 0.0),
                           min(rect[2], base[2]), min(rect[3], base[3]))
                if clamped[2] <= clamped[0] or clamped[3] <= clamped[1]:
                    continue
            self.ordered[i] = self.ordered[i].with_crop(clamped)
        self.dirty = True

    def reset_crop(self, indices: Iterable[int]) -> None:
        """Restore each page to its **full MediaBox** — undoes our override *and* un-hides a crop
        the source arrived with (the MediaBox expressed in content coordinates reaches beyond the
        frame origin for a pre-cropped source, hence the possibly-negative rect)."""
        for i in indices:
            ref = self.ordered[i]
            page = self.sources[ref.source_id][ref.source_page_index]
            cx, cy = page.cropbox_position
            mediabox = page.mediabox
            if cx or cy or page.cropbox.width != mediabox.width or page.cropbox.height != mediabox.height:
                full = (-cx, -cy, mediabox.width - cx, mediabox.height - cy)
            else:
                full = None  # source is already full-page — clearing the override is the reset
            self.ordered[i] = self.ordered[i].with_crop(full)
        self.dirty = True

    def page_is_cropped(self, index: int) -> bool:
        """Whether the page has an explicit crop override or a source CropBox smaller than its
        MediaBox — i.e. whether Remove Crop has anything to act on. (A reset override counts;
        resetting again is harmlessly idempotent.)"""
        ref = self.ordered[index]
        if ref.crop_override is not None:
            return True
        page = self.sources[ref.source_id][ref.source_page_index]
        return tuple(page.cropbox) != tuple(page.mediabox)

    # ---- document metadata (M53; document-level, applied at materialise) --------

    @property
    def origin_metadata(self) -> dict[str, str]:
        """The origin file's Info-dict fields as read (what an untouched save carries through)."""
        return dict(self._origin_info)

    @property
    def origin_xmp(self) -> str:
        """The origin file's raw XMP packet as read (``""`` when it has none)."""
        return self._origin_xmp

    @property
    def metadata_override(self) -> dict[str, str] | None:
        """The user's metadata verb: ``None`` untouched, a dict = edited, ``{}`` = removed."""
        override = self._metadata_override
        return None if override is None else dict(override)

    def effective_metadata(self) -> dict[str, str]:
        """What the Properties dialog shows and a Save writes — the override when one is set,
        else the origin's fields."""
        if self._metadata_override is not None:
            return dict(self._metadata_override)
        return dict(self._origin_info)

    def set_metadata_override(self, values: dict[str, str] | None) -> None:
        """Set the metadata verb: a dict of Info fields (edit), ``{}`` (remove all — both stores
        cleared at materialise), or ``None`` (revert to the origin's)."""
        self._metadata_override = None if values is None else dict(values)
        self.dirty = True

    def metadata_is_removed(self) -> bool:
        return self._metadata_override == {}

    # ---- authored outline (M139; a save-path capability) ------------------------

    @property
    def outline_override(self) -> list[TocEntry] | None:
        """The table of contents the caller authored, or ``None`` when the document's own is to be
        kept. Entries are ``[level, title, page]`` with ``page`` **1-based**, the shape
        :meth:`remapped_toc` returns and ``Document.set_toc`` takes. An entry that named a height
        carries a fourth item: the destination :meth:`set_outline_override` built from it."""
        override = self._outline_override
        return None if override is None else [list(entry) for entry in override]

    def set_outline_override(self, entries: Sequence[Sequence[object]] | None) -> None:
        """Author the outline a Save writes, or pass ``None`` to keep the document's own.

        ``entries`` is ``[[level, title, page], ...]`` or ``[[level, title, page, top], ...]``,
        1-based pages. ``top`` is **how far down that page the bookmark should land**, in the
        page's own points measured from the top of its visible area — the frame
        ``get_heading_candidates`` and ``search`` report boxes in, so a heading's box feeds
        straight in (M150.2, #361). Omit it, or pass ``None``, and the bookmark opens at the top of
        its page, which is what every authored outline did before.

        **A left edge is never written**, at any caller's request: a bookmark moves the page up and
        down only (owner's rule, 2026-09-20), the same rule the viewer follows.

        **A ``top`` outside the page is converted and written, not refused** (owner's call,
        2026-09-20). Real documents do it constantly — 51 bookmarks and 232 links in the 123-file
        corpus name a spot their own page does not contain — so refusing would break the read →
        edit → write round trip on documents that already work. The bridge reports it as a warning
        instead, which is where a report belongs; a viewer pulls such a spot back onto the page.

        Everything else is validated **here** rather than at the caller — this is the chokepoint
        both consumers reach, and the things being checked for are ones ``set_toc`` does not check
        for itself:

        * **A page outside the document is silently clamped, not refused.** Measured on 1.27.2.3
          against a 6-page document: ``page=99`` writes a bookmark to page 6, ``page=0`` writes one
          to page 1, and ``page=-1`` writes ``{'kind': 0}`` — a bookmark that appears in the
          outline and navigates nowhere, which is exactly the failure M138.4 was about. An agent
          that miscounts gets a plausible-looking outline and a success report, so the miscount is
          invisible. That is the ``fill_form`` unknown-field argument (*"a typo that writes nothing
          and reports success is the worst outcome here"*) applied to the one argument that carries
          the meaning.
        * **A level sequence ``set_toc`` will reject**, which it signals late and obscurely
          (``ValueError: hierarchy level of item 0 must be 1``, ``bad hierarchy level in row 1``).
          Levels are repaired rather than refused — see below.

        Levels go through :func:`~model.toc_remap.repair_levels`, the same normaliser the remap
        already uses, so an authored outline and a remapped one are levelled by one implementation.
        It does more than the ``min(level, previous + 1)`` this milestone was planned around: it
        keeps a stack, so relative nesting survives and an entry whose parent level never appeared
        is promoted to where it belongs rather than flattened to its neighbour's depth. Levels that
        need repair are not an error — a contents page that opens at the second indent is ordinary,
        and the caller is told what changed rather than made to fix it.
        """
        if entries is None:
            self._outline_override = None
            self.dirty = True
            return
        from klarpdf.model.toc_remap import repair_levels

        cleaned: list[TocEntry] = []
        # Numbered from 1 in the messages, as `annotate` numbers marks and `edit_annotations` edits
        # (M199, #527). Numbered from 0, "entry 1" sent the caller to the first entry, not the
        # second.
        for number, entry in enumerate(entries, start=1):
            level, title, page = entry[0], entry[1], entry[2]
            if not isinstance(page, int) or isinstance(page, bool):
                raise ValueError(
                    f"entry {number} ({title!r}) has page {page!r}; pages are integers from 1. "
                    "Nothing was written."
                )
            if not 1 <= page <= self.page_count:
                raise ValueError(
                    f"entry {number} ({title!r}) points at page {page}, and the document has "
                    f"{self.page_count} page(s). Nothing was written. Pages are 1-based; an "
                    "out-of-range page is not refused by the PDF layer, it is silently moved to "
                    "the nearest real page, so this is checked here instead."
                )
            if not isinstance(level, int) or isinstance(level, bool) or level < 1:
                raise ValueError(
                    f"entry {number} ({title!r}) has level {level!r}; levels are integers from "
                    "1 (top). Nothing was written."
                )
            if not isinstance(title, str):
                # Worded apart from a blank title (#528): this entry has a title, but not as text.
                raise ValueError(
                    f"entry {number} has title {title!r}, which is not text. A title must be "
                    "text. Nothing was written."
                )
            if not title.strip():
                raise ValueError(
                    f"entry {number} has no title ({title!r}). A bookmark with no text is a row "
                    "a reader cannot read or click meaningfully. Nothing was written."
                )
            top = entry[3] if len(entry) > 3 else None
            if top is None:
                cleaned.append([level, title, page])
                continue
            if isinstance(top, bool) or not isinstance(top, (int, float)):
                raise ValueError(
                    f"entry {number} ({title!r}) has top {top!r}; top is how far down the page "
                    "to land, in points, as a number. Nothing was written."
                )
            ref = self.ordered[page - 1]
            target = self.sources[ref.source_id][ref.source_page_index]
            # Built here, where the page's own geometry is in hand, and carried to the save inside
            # the dict `set_toc` is handed (M150.1): `set_toc` writes a bookmark it understands and
            # `apply_outline_destinations` writes this over it.
            cleaned.append([
                level, title, page,
                {"kind": 1, "page": page - 1, "zoom": 0.0,
                 RAW_TAIL_KEY: xyz_tail(target, float(top))},
            ])
        for entry, repaired in zip(cleaned, repair_levels([e[0] for e in cleaned]), strict=True):
            entry[0] = repaired
        self._outline_override = cleaned
        self.dirty = True

    # ---- document encryption (M54; a save-path capability) ----------------------

    @property
    def password(self) -> str | None:
        """The password a Save applies (AES-256), or ``None`` to save unencrypted. In memory
        only — never persisted anywhere but the encrypted output itself."""
        return self._password

    @property
    def permissions(self) -> int:
        """The advisory permission flags a Save writes (-1 = everything allowed). Advisory:
        honored by most viewers, not cryptographically enforced — only the password is.

        Seeded from the origin at open, so a document that arrived restricted stays restricted
        unless the user says otherwise. PyMuPDF reports these in the same encoding ``save`` takes,
        so the value round-trips exactly (verified: -1052 in, -1052 out).

        Pages from other files bring their limits (M202): until the reader stages a change in the
        Password Protection window, this is every limit any of the document's files has
        (:meth:`_combined_limits`). A staged change is what the reader chose, and wins."""
        return self._permissions if self._encryption_staged else self._combined_limits()

    def set_encryption(self, password: str | None, permissions: int = -1) -> None:
        """Set / change / remove the password the next Save applies (+ advisory flags).

        Removing the password (``None``) resets the flags too: PDF permission bits live inside
        the encryption dictionary, so restrictions without a password don't exist."""
        self._password = password
        self._permissions = -1 if password is None else int(permissions)
        self._encryption_staged = True
        self.dirty = True

    # ---- form field values (document-level; applied at materialise) -------------

    @property
    def form_values(self) -> dict[str, object]:
        """Current AcroForm fills (field name -> value)."""
        return dict(self._form_values)

    def field_value(self, name: str) -> object:
        """The user-entered value for ``name``, or ``None`` if unset."""
        return self._form_values.get(name)

    def set_field_value(self, name: str, value: object) -> None:
        """Set (or clear, when ``value`` is None) an AcroForm field value."""
        if value is None:
            self._form_values.pop(name, None)
        else:
            self._form_values[name] = value
        self.dirty = True

    # ---- per-page annotations (ride the PageRef; applied at materialise) ---------

    def page_annotations(self, index: int) -> tuple[PageEdit, ...]:
        """The annotation descriptors on the page at ``index``."""
        return self.ordered[index].annotations

    def _foreign_ids(self, source_id: str, page_index: int) -> tuple[str, ...]:
        """The IDs other programs' marks have on one source page, as the page arrived (M112)."""
        key = (source_id, page_index)
        cached = self._source_foreign_ids.get(key)
        if cached is None:
            from klarpdf.model.foreign_annots import read_foreign_annotations

            page = self.sources[source_id][page_index]   # kept in a variable: marks die with it
            cached = tuple(annot.id for annot in read_foreign_annotations(page))
            self._source_foreign_ids[key] = cached
        return cached

    def _page_mark_ids(self, ref: PageRef) -> list[str]:
        """The IDs of every mark on one page as the next save will write them (M112): ours, and
        other programs' marks that are not pending deletion, under any new ID a copy was given."""
        from klarpdf.model.foreign_annots import ForeignDeletion, ForeignRename
        from klarpdf.model.page_edits import mark_id

        ours = [i for m in ref.annotations if (i := mark_id(m)) is not None]
        deleted = {m.mark_id for m in ref.annotations if isinstance(m, ForeignDeletion)}
        renamed = {m.mark_id: m.new_id for m in ref.annotations if isinstance(m, ForeignRename)}
        theirs = [renamed.get(i, i) for i in self._foreign_ids(ref.source_id, ref.source_page_index)
                  if i not in deleted]
        return ours + theirs

    def mark_ids(self) -> set[str]:
        """The lasting IDs of every mark in the document (M112), ours and other programs', for
        giving a pasted copy a new one."""
        return {i for ref in self.ordered for i in self._page_mark_ids(ref)}

    def pages_with_new_ids(self, refs: Iterable[PageRef]) -> list[PageRef]:
        """``refs`` ready to be added to the document, with a new ID for every mark on them whose
        ID the document already has (M112).

        For every way a page arrives: duplicated, pasted, inserted from a file, merged. A copy of a
        page carries copies of its marks, and an ID must name one mark. Our marks get a new ID
        through :func:`~model.page_edits.with_new_ids`. Another program's mark gets a
        :class:`~model.foreign_annots.ForeignRename`, which the save writes into the copy.

        The test is the ID, not where the page came from, so it also catches a page from another
        file that is a copy of this one. A page that was cut and is now pasted back finds its IDs
        free, and keeps them, as a move should. Each ref's new IDs count as taken for the next, so
        a page pasted twice in one go gets two sets.
        """
        from klarpdf.model.foreign_annots import ForeignDeletion, ForeignRename
        from klarpdf.model.mark_ids import new_mark_id
        from klarpdf.model.page_edits import with_new_ids

        taken = self.mark_ids()
        result = []
        for ref in refs:
            annotations = with_new_ids(ref.annotations, taken)
            deleted = {m.mark_id for m in annotations if isinstance(m, ForeignDeletion)}
            renamed = {m.mark_id: m.new_id for m in annotations if isinstance(m, ForeignRename)}
            fresh: dict[str, str] = {}
            for arrived in self._foreign_ids(ref.source_id, ref.source_page_index):
                if arrived in deleted:
                    continue
                current = renamed.get(arrived, arrived)
                if current in taken:
                    current = fresh[arrived] = new_mark_id()
                taken.add(current)
            if fresh:
                kept = tuple(m for m in annotations
                             if not (isinstance(m, ForeignRename) and m.mark_id in fresh))
                annotations = kept + tuple(ForeignRename(old, new) for old, new in fresh.items())
            result.append(ref.with_annotations(annotations))
        return result

    # Annotation edits match the target by **identity** first: descriptors are frozen value
    # objects, so two separately-built copies of "the same" mark compare equal, and identity is
    # what tells genuine duplicates apart (a paste clamped back onto its original, say).
    #
    # But identity alone makes a stale-but-equal handle fail *silently* — the edit just doesn't
    # happen, which reads to the user as a broken tool (it did: a moved object's re-selection once
    # held a distinct copy, so the next resize no-opped). So each edit falls back to the first
    # value-equal match. That is safe precisely because the descriptors are value objects: equal
    # ones are interchangeable, so whichever is chosen the resulting page is identical.

    @staticmethod
    def _first_equal_index(annotations: tuple[PageEdit, ...], target: object) -> int:
        """The first mark equal to ``target``, preferring one that also has its ID (M112).

        A mark's ID is not part of its equality, so two marks with the same values compare equal
        while having different IDs. Either is the same page, but only the one with ``target``'s ID
        keeps the ID an agent may hold, so that one is taken when it is there.
        """
        from klarpdf.model.page_edits import mark_id

        wanted = mark_id(target)
        first = -1
        for i, annotation in enumerate(annotations):
            if annotation == target:
                if mark_id(annotation) == wanted:
                    return i
                if first < 0:
                    first = i
        return first

    def add_annotation(self, index: int, annotation: PageEdit) -> None:
        """Append an annotation descriptor to the page at ``index``."""
        ref = self.ordered[index]
        self.ordered[index] = ref.with_annotations(ref.annotations + (annotation,))
        self.dirty = True

    @staticmethod
    def _same_marks(a: tuple[PageEdit, ...], b: tuple[PageEdit, ...]) -> bool:
        """Equal values **and** equal IDs (M112). A mark's ID is not part of its equality, so a
        change of ID alone would otherwise read as no change and be dropped."""
        from klarpdf.model.page_edits import mark_id

        return a == b and [mark_id(m) for m in a] == [mark_id(m) for m in b]

    def set_annotations(self, index: int, annotations: Iterable[PageEdit]) -> None:
        """Replace the page's whole annotation tuple — used by the z-order reorder (M59.8), where
        the *order* is the edit. Same contents in a new order still counts as dirty."""
        ref = self.ordered[index]
        new = tuple(annotations)
        if not self._same_marks(new, ref.annotations):
            self.ordered[index] = ref.with_annotations(new)
            self.dirty = True

    def remove_annotation(self, index: int, annotation: object) -> None:
        """Remove one specific annotation instance from the page at ``index``."""
        ref = self.ordered[index]
        remaining = tuple(a for a in ref.annotations if a is not annotation)
        if len(remaining) == len(ref.annotations):     # identity missed → fall back to value
            i = self._first_equal_index(ref.annotations, annotation)
            if i >= 0:
                remaining = ref.annotations[:i] + ref.annotations[i + 1:]
        if len(remaining) != len(ref.annotations):
            self.ordered[index] = ref.with_annotations(remaining)
            self.dirty = True

    def replace_annotation(self, index: int, old: object, new: PageEdit) -> None:
        """Swap ``old`` for ``new`` **in place** on the page at ``index`` (preserving z-order).

        Used when an annotation is mutated rather than added/removed — moving a text box or
        re-editing its text replaces the (immutable) descriptor with an updated one without
        disturbing the stacking order, so it reads as one undoable edit.
        """
        ref = self.ordered[index]
        annotations = tuple(new if a is old else a for a in ref.annotations)
        if not any(a is old for a in ref.annotations):  # identity missed → fall back to value
            i = self._first_equal_index(ref.annotations, old)
            if i >= 0:
                annotations = ref.annotations[:i] + (new,) + ref.annotations[i + 1:]
        if not self._same_marks(annotations, ref.annotations):
            self.ordered[index] = ref.with_annotations(annotations)
            self.dirty = True

    # ---- reload (point-of-no-return after a destructive save) -------------------

    def reload_from_file(self, path: str) -> None:
        """Re-seed this document **in place** from a freshly-saved file (the redaction commit).

        After a save that applied redactions, the on-disk file is clean but the in-memory sources
        still hold the original (un-redacted) bytes — so an undo + re-save could resurrect the
        removed content. Reloading from the clean output drops those bytes from memory and resets
        ``ordered`` to the saved page set; the caller then clears the undo stack, making the
        redaction a true point of no return (the secret is gone from disk *and* RAM).

        Mutates this same object (so the view / thumbnails / overlays keep their reference). The old
        ``sources`` dict is **dropped, not closed**: some entries may be shared with other windows
        (cross-window paste registers another window's source), and closing those would corrupt them.
        """
        self.sources = {}
        self._source_has_ours = {}  # new file's bytes → recompute whether our marks are baked in
        self._source_foreign_ids = {}
        self._source_passwords = {}
        self._source_encryption = {}
        self._source_restrictions = {}
        self._source_opened_with = {}
        # …and the saved file is the new baseline for an appending save (M116): its bytes are what
        # a further edit would append to, and the marks it carries are what those pages now
        # "arrived" with. Re-seeded by open_source / _seed_ordered below.
        self._source_bytes = {}
        self._source_marks = {}

        def known_then_prompt(path_: str, retry: bool) -> str | None:
            # A carry-through save (M54) wrote the file with the password we hold, so try it
            # silently first — a redaction commit / Revert on an encrypted document must not
            # re-prompt for a password we know. Fall back to the stored provider (an external
            # program may have re-encrypted the file with a different password).
            if not retry and self._password is not None:
                return self._password
            if self._password_provider is not None:
                return self._password_provider(path_, retry)
            return None

        source_id = self.open_source(path, known_then_prompt)
        # Re-baseline the carry-through from what actually opened the file: the fallback may
        # have collected a different password, and a now-unencrypted file clears it.
        self._password = self._source_passwords.get(source_id)
        # …and re-baseline the restrictions from the reloaded file too. Zeroing them whenever no
        # password came back was right for the case it was written for (a file that is simply no
        # longer encrypted) and wrong for the other one: an owner-password document opens without
        # a password and still forbids copying, so a redaction commit made `permissions` read
        # "everything allowed" for a document that allowed nothing — M93's defect, re-entered
        # through the reload door (M94).
        self._permissions = self._source_restrictions.get(source_id, -1)
        self.origin_source_id = source_id
        self.path = path
        self._origin_toc = self.sources[source_id].get_toc(simple=False)
        self._origin_dests = read_outline_destinations(
            self.sources[source_id], len(self._origin_toc)
        )
        self._capture_origin_metadata(source_id)  # the saved file's stores are the new baseline
        self._metadata_override = None
        self.ordered = self._seed_ordered(source_id)  # re-read our annotations from the clean file
        self._form_values = {}
        self.dirty = False

    def has_redactions(self) -> bool:
        """True if any page carries a redaction (so a save must commit it irreversibly)."""
        from klarpdf.model.page_edits import Redaction

        return any(isinstance(a, Redaction) for ref in self.ordered for a in ref.annotations)

    def has_content_marks(self) -> bool:
        """True if any page carries a stamp / signature / watermark (M61).

        Content marks bake into the page's **content stream**, so — unlike our annotations — they
        leave nothing author-tagged to read back, and the model's copy would re-bake a second one on
        the next save. A save that writes one is therefore committed the same way a redaction is:
        confirm, write, then reload from the clean file so the model no longer holds a mark that is
        already in the page.
        """
        from klarpdf.model.content_marks import is_content_mark

        return any(is_content_mark(a) for ref in self.ordered for a in ref.annotations)

    # ---- dirty tracking ---------------------------------------------------------

    def mark_clean(self) -> None:
        self.dirty = False

    def close(self) -> None:
        for doc in self.sources.values():
            doc.close()
        self.sources.clear()
        # The captured source bytes are a *reference* to what each ``fitz.open(stream=…)`` already
        # held (M116), so they cost nothing while a document is open and everything after it is
        # closed: without this, closing a 75 MB PDF would free the MuPDF side and leave 75 MB of
        # Python bytes alive for as long as anything still points at this object — and a
        # ``MainWindow`` reference cycle outliving its window is a thing this project has measured
        # (M89). The per-page marks go with them; both are re-seeded by ``open_source`` /
        # ``_seed_ordered`` if this document is ever reloaded.
        self._source_bytes.clear()
        self._source_marks.clear()
