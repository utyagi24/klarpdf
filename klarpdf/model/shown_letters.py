"""The letters the page shows (M209, #579).

Every reading of a page's text in KlarPDF comes from :func:`read_page`. Search, copy,
``extract_text``, ``get_tables``, ``get_heading_candidates`` and a redaction's checks all read the
same letters, so what one finds the others agree with.

**Replacement text.** A file tagged for screen readers can give a run of letters a replacement
text. MuPDF reads the replacement text instead of the letters, unless told not to
(``TEXT_IGNORE_ACTUALTEXT``). Page 18 of a bank's fee schedule shows ``Patent No. US``, and its tags
give ``No. US`` the replacement text ``Number United States``. Read with the replacement text, a
search did not find ``No. US``, and copying the line gave ``Patent Number`` (#579). Edge and Brave
read the letters the page shows.

So :func:`read_page` reads the letters the page draws, with two exceptions where the replacement
text is the better reading (the owner, 2026-12-12). Both were found in the owner's test folder, and
both are what Edge and Brave read (``docs/milestones/M209.md``):

* **A letter with no text of its own.** An invoice draws its hyphens with a shape its font says
  nothing about. MuPDF reads such a letter as ``U+FFFD``, or guesses it from the shape's number and
  flags it (``FZ_STEXT_UNICODE_IS_CID``): ``6KNSJA3E՞0001``. Its replacement text says ``-``.
* **The same letter in another form.** A manual draws ``音`` with the look-alike symbol ``⾳``, and
  its replacement text says ``音``. Unicode's plain form (NFKC) of the two is the same.

In both, the replacement letter is taken only where MuPDF puts it in the same place as the drawn
letter: the same origin, one letter for one. That compares two readings of the page.

A shape that joins two letters, such as ``ﬁ``, is read as its letters in every reading
(``TEXT_PRESERVE_LIGATURES`` is left off). Read as one letter, ``specified`` was not found on a
page that draws ``speciﬁed``. The owner chose the plain spelling (2026-12-12).

**Finding replacement text costs a run of the page**, :func:`_notes`. MuPDF meets the replacement
text while it runs the page's content, whether the page holds it or the file's tags do. A file with
no tags holds it in the page's content, written as text, and there it is read without a run
(:func:`_written_says_more`). Most files hold none. Most that do hold only spaces: a no-break space
where the page draws a space, on 203 of the Cisco 10-K's 285 pages. Such text changes nothing a
reader searches or copies, so only a page whose replacement text holds more than spaces is read a
second time.

**Text set to draw nothing.** A file can draw a line and then hold an invisible copy of it at the
same place, as SpaceX's prospectus does. A scan with recognised text holds its words the same way,
set to draw nothing over a picture of the page, and there they are the only text. So a letter set
to draw nothing counts as hidden only when it repeats drawn text: when a drawn letter that is the
same letter lies at the same place, each holding the other's centre (:func:`repeated`, the owner,
2026-12-12, after TC-060). On SpaceX's prospectus that holds for 99.4% of its 1,117,715 invisible
letters. The rest lie over its logo and its charts, which are drawings, and are their only text, or
are letters the copy misread or that drifted off the drawn ones. On a scan it holds for none, near
a stamp or a footer or not.

The first version counted any drawn letter whose box overlapped. TC-060 found that it dropped a
scan's lines from ``extract_text`` and copy next to a stamp or a footer, and dropped invisible text
that says something else than the drawn text under it.
"""

from __future__ import annotations

import re
import unicodedata
import weakref
from bisect import bisect_left, bisect_right
from typing import TYPE_CHECKING, NamedTuple

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.tuples import Word

#: Read the letters the page draws, not their replacement text.
DRAWN_LETTERS = fitz.TEXT_IGNORE_ACTUALTEXT
#: Keeps a shape that joins two letters, such as ``ﬁ``, as one letter. Every reading leaves it off.
JOINED = fitz.TEXT_PRESERVE_LIGATURES
#: The bit that drops text outside the visible area and text cut off on the page (M200). MuPDF's
#: newer name for it is ``TEXT_CLIP``: the same bit.
DROPS_HIDDEN = fitz.TEXT_MEDIABOX_CLIP
#: A letter whose font does not say what it is, read from the shape's number instead.
_NO_TEXT = fitz.mupdf.FZ_STEXT_UNICODE_IS_CID | fitz.mupdf.FZ_STEXT_UNICODE_IS_GID
#: The letter MuPDF reads where it cannot tell what a shape is.
_UNKNOWN = "�"
#: A letter set to draw nothing has neither.
DRAWS = fitz.mupdf.FZ_STEXT_FILLED | fitz.mupdf.FZ_STEXT_STROKED
#: The height of each band of :func:`repeated`'s index, in points. It sets how the work is split,
#: not any answer.
_BAND = 16.0


def _everywhere() -> fitz.Rect:
    """A clip that leaves nothing out. A new one each time, because a ``Rect`` can be changed."""
    return fitz.INFINITE_RECT()


def _reading(page: fitz.Page, flags: int, everything: bool) -> fitz.TextPage:
    """One reading of ``page`` with exactly ``flags``, and with ``everything``, nothing left out."""
    if not everything:
        return page.get_textpage(flags=flags)
    return page.get_textpage(clip=_everywhere(), flags=flags & ~DROPS_HIDDEN)


class _Replacements(fitz.mupdf.FzDevice2):
    """Notes, while MuPDF runs a page, whether any replacement text holds more than spaces.

    Stops the run at the first one: the rest of the page cannot change the answer.
    """

    def __init__(self, cookie: fitz.mupdf.FzCookie) -> None:
        super().__init__()
        self.use_virtual_begin_metatext()
        self._cookie = cookie
        self.more = False

    def begin_metatext(self, _ctx: object, meta: int, text: str | None) -> None:
        if meta == fitz.mupdf.FZ_METATEXT_ACTUALTEXT and _says_more_text(text):
            self.more = True
            self._cookie.m_internal.abort = 1


class _Notes:
    """What is learnt about a page once, kept while the page object lives."""

    __slots__ = ("__weakref__", "content", "draws_nothing", "mends", "more", "readings")

    def __init__(self) -> None:
        #: The page's content and the content of the forms it draws, read once.
        self.content: list[bytes] | None = None
        #: Could the page hold text set to draw nothing? (:func:`_may_draw_nothing`)
        self.draws_nothing: bool | None = None
        #: Does any of the page's replacement text hold more than spaces?
        self.more: bool | None = None
        #: The page's readings with its replacement text, by their flags and ``everything``.
        self.readings: dict[tuple[int, bool], fitz.TextPage] = {}
        #: The letters to take from the replacement text, by the origin of the drawn letter.
        self.mends: dict[tuple[float, float], str] | None = None


# Kept for each page object, and gone with it. Nothing changes the text of an open page object:
# the app's edits are kept apart from the file until it is saved (M209).
_NOTES: weakref.WeakKeyDictionary[fitz.Page, _Notes] = weakref.WeakKeyDictionary()


def _notes(page: fitz.Page) -> _Notes:
    """What is known about ``page``. The first call runs the page once to find its replacement text.

    The run draws nothing: it hands MuPDF a device that only listens for replacement text. Measured
    on the pinned PyMuPDF, it costs 15% to 60% of one reading of the page.
    """
    notes = _NOTES.get(page)
    if notes is None:
        notes = _NOTES[page] = _Notes()
    if notes.more is None:
        notes.more = _says_more(page)
    return notes


#: ``/ActualText`` and the start of the string after it.
_ACTUAL_TEXT = re.compile(rb"/ActualText\s*([(<])")
#: Marked content whose properties are a named resource, such as ``/Span /MC0 BDC``: the tag, then
#: the name. Those properties can hold replacement text that the content does not show as text.
_NAMED_PROPERTIES = re.compile(rb"/([^\s/<>\[\](){}%]+)\s*/[^\s/<>\[\](){}%]+\s*BDC")
#: The escapes of a PDF literal string that stand for one character.
_ESCAPES = {ord("n"): b"\n", ord("r"): b"\r", ord("t"): b"\t", ord("b"): b"\b", ord("f"): b"\f"}


def _literal(data: bytes, start: int) -> bytes:
    """The bytes of the PDF literal string whose ``(`` is at ``start``."""
    out = bytearray()
    depth, i = 1, start + 1
    while i < len(data) and depth:
        c = data[i]
        if c == 0x5C and i + 1 < len(data):   # a backslash
            nxt = data[i + 1]
            if 0x30 <= nxt <= 0x37:   # up to three octal digits
                j = i + 1
                while j < min(i + 4, len(data)) and 0x30 <= data[j] <= 0x37:
                    j += 1
                out.append(int(data[i + 1:j], 8) & 0xFF)
                i = j
                continue
            if nxt in (0x0A, 0x0D):   # a line continued
                i += 2
                continue
            out += _ESCAPES.get(nxt, bytes([nxt]))
            i += 2
            continue
        if c == 0x28:
            depth += 1
        elif c == 0x29:
            depth -= 1
            if not depth:
                break
        out.append(c)
        i += 1
    return bytes(out)


def _hex(data: bytes, start: int) -> bytes:
    """The bytes of the PDF hex string whose ``<`` is at ``start``."""
    end = data.find(b">", start)
    digits = re.sub(rb"[^0-9A-Fa-f]", b"", data[start + 1:end if end >= 0 else len(data)])
    return bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode())


def _decoded(raw: bytes) -> str:
    """A PDF text string: UTF-16 with its byte order mark, UTF-8 with its mark, else one byte a
    letter. Only whether it holds more than spaces is asked of it."""
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", "replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    return raw.decode("latin-1")


def _says_more_text(text: str | None) -> bool:
    """Does ``text`` hold more than spaces?"""
    return text is not None and text != "" and not text.isspace()


def _tags_say_more(page: fitz.Page) -> bool | None:
    """Does a tag behind ``page``'s marked text hold replacement text of more than spaces? ``None``
    when the tags alone cannot say.

    MuPDF finds such a tag through the page's place in the file's tags (``/StructParents``), and the
    tags of the marked text it lists, and their parents. This looks at the same tags, through
    MuPDF's lower layer. On SpaceX's prospectus, which has tags and none with replacement text, it
    costs less than half a run of each page. A form the page draws with tags of its own is left to
    the run.
    """
    pdf = fitz.mupdf.pdf_document_from_fz_document(page.parent.this)
    tree = fitz.mupdf.pdf_dict_getp(fitz.mupdf.pdf_trailer(pdf), "Root/StructTreeRoot/ParentTree")
    for xref, *_rest in page.get_xobjects():
        if page.parent.xref_get_key(xref, "StructParents")[0] != "null":
            return None
    where = fitz.mupdf.pdf_dict_get(fitz.mupdf.pdf_load_object(pdf, page.xref), fitz.mupdf.PDF_ENUM_NAME_StructParents)
    if not fitz.mupdf.pdf_is_int(where):
        return False
    found = fitz.mupdf.pdf_lookup_number(tree, fitz.mupdf.pdf_to_int(where))
    if not fitz.mupdf.pdf_is_array(found):
        return False
    seen: set[int] = set()
    for i in range(fitz.mupdf.pdf_array_len(found)):
        tag = fitz.mupdf.pdf_array_get(found, i)
        while fitz.mupdf.pdf_is_dict(tag):
            number = fitz.mupdf.pdf_to_num(tag)
            if number in seen:
                break
            if number:
                seen.add(number)
            text = fitz.mupdf.pdf_dict_get(tag, fitz.mupdf.PDF_ENUM_NAME_ActualText)
            if fitz.mupdf.pdf_is_string(text) and _says_more_text(fitz.mupdf.pdf_to_text_string(text)):
                return True
            tag = fitz.mupdf.pdf_dict_get(tag, fitz.mupdf.PDF_ENUM_NAME_P)
    return False


def _content(page: fitz.Page) -> list[bytes]:
    """The content of ``page`` and of each form it draws, read once a page."""
    notes = _NOTES.get(page)
    if notes is None:
        notes = _NOTES[page] = _Notes()
    if notes.content is None:
        notes.content = [page.read_contents()]
        for xref, *_rest in page.get_xobjects():
            notes.content.append(page.parent.xref_stream(xref) or b"")
    return notes.content


#: The operator that sets text to draw nothing (render mode 3) or to clip only (7): the two ways a
#: page writes letters MuPDF marks as neither filled nor stroked.
_RENDER_MODE = re.compile(rb"Tr(?![\w])")
#: The operand of a render mode operator that sets text to draw nothing, before the ``Tr``.
_DRAWS_NOTHING = re.compile(rb"(?<![\w.])[37](?:\.0*)?\s*$")


def _may_draw_nothing(page: fitz.Page) -> bool:
    """Could ``page`` hold text set to draw nothing? Read once a page, from its content.

    Only a page whose content, or a form it draws, sets text to draw nothing can, and only such a
    page is read letter by letter to find an invisible copy of drawn text. Before, every page was,
    and ``extract_text`` was 1.8 to 3.2 times slower on large files (TC-060 P3). A page with a mark
    that has a drawing of its own is read letter by letter too: its drawing is part of the reading.
    """
    notes = _NOTES.get(page)
    if notes is None:
        notes = _NOTES[page] = _Notes()
    if notes.draws_nothing is None:
        doc = page.parent
        notes.draws_nothing = (
            any(doc.xref_get_key(xref, "AP")[0] != "null" for xref, *_rest in page.annot_xrefs())
            or any(_DRAWS_NOTHING.search(data, max(0, found.start() - 12), found.start())
                   for data in _content(page) for found in _RENDER_MODE.finditer(data))
        )
    return notes.draws_nothing


#: An entry of a resource dictionary that names another object: ``/MC0 82 0 R``.
_NAMED_OBJECT = re.compile(r"/[^\s/<>\[\]()]+\s*(\d+)\s+\d+\s+R")


def _named_say_more(page: fitz.Page) -> bool | None:
    """Does a named resource for marked content, of ``page`` or of a form it draws, hold replacement
    text of more than spaces? ``None`` when it cannot be read here.

    Such resources are usually something else: the Cisco annual report names 123 pieces of placed
    content, none with replacement text. They were run, and that made ``extract_text`` 31% slower on
    it. A page that takes its resources from the page above it in the file, or a resource written
    in place rather than named, is left to the run.
    """
    doc = page.parent
    holders = [page.xref] + [xref for xref, *_rest in page.get_xobjects()]
    for holder in holders:
        if doc.xref_get_key(holder, "Resources")[0] == "null":
            return None   # taken from the page above it in the file
        kind, value = doc.xref_get_key(holder, "Resources/Properties")
        if kind == "null":
            continue
        if kind == "xref":
            kind, value = "dict", doc.xref_object(int(value.split()[0]), compressed=True)
        if "<<" in value.strip()[2:]:
            return None   # a resource written in place
        for found in _NAMED_OBJECT.finditer(value):
            entry = doc.xref_get_key(int(found.group(1)), "ActualText")
            if entry[0] == "string" and _says_more_text(entry[1]):
                return True
    return False


def _written_says_more(page: fitz.Page) -> bool | None:
    """Does the replacement text written in ``page``'s content hold more than spaces? ``None`` when
    the content alone cannot say, and the page must be run.

    The file's tags can hold it too, for the page's marked text: :func:`_tags_say_more` asks them.
    Marked content whose properties are a named resource is read from the resource
    (:func:`_named_say_more`). It cannot say for a page with a mark that has a drawing of its own,
    which is run with the page. Otherwise the replacement text is written in the content of the
    page, or of a drawing the page places (a form), and is read from there. A link has no drawing:
    105 of the Cisco 10-K's pages carry links and nothing else.
    """
    doc = page.parent
    if doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] != "null":
        tags = _tags_say_more(page)
        if tags is not False:
            return tags
    if any(doc.xref_get_key(xref, "AP")[0] != "null" for xref, *_rest in page.annot_xrefs()):
        return None
    named = any(tag != b"OC" for data in _content(page) for tag in _NAMED_PROPERTIES.findall(data))
    if named:   # optional content is the one kind that never holds replacement text
        resources = _named_say_more(page)
        if resources is not False:
            return resources
    for data in _content(page):
        for found in _ACTUAL_TEXT.finditer(data):
            start = found.start(1)
            raw = _literal(data, start) if data[start] == 0x28 else _hex(data, start)
            if _says_more_text(_decoded(raw)):
                return True
    return False


def _says_more(page: fitz.Page) -> bool:
    """Does any replacement text MuPDF meets while it runs ``page`` hold more than spaces?

    Read from the page's content when that alone can say (:func:`_written_says_more`): reading the
    content costs less than half a run. Otherwise MuPDF runs the page.
    """
    written = _written_says_more(page)
    if written is not None:
        return written
    cookie = fitz.mupdf.FzCookie()
    device = _Replacements(cookie)
    try:
        fitz.mupdf.fz_run_page(page.this, device, fitz.mupdf.FzMatrix(), cookie)
        fitz.mupdf.fz_close_device(device)
    except Exception:  # noqa: BLE001 — a page MuPDF cannot run: what the run met is all that is known
        return device.more
    return device.more


def read_replacement(page: fitz.Page, flags: int, *, everything: bool = True) -> fitz.TextPage | None:
    """``page`` read with its replacement text, or ``None`` when that text holds only spaces.

    The reading MuPDF makes by default, with a joined shape read as its letters. Search reads it to
    find text that only the replacement text holds, such as the bank's ``United States``.
    """
    notes = _notes(page)
    if not notes.more:
        return None
    key = (flags & ~DRAWN_LETTERS & ~JOINED, everything)
    found = notes.readings.get(key)
    if found is None:
        found = notes.readings[key] = _reading(page, key[0], everything)
    return found


def read_page(page: fitz.Page, flags: int, *, everything: bool = True) -> fitz.TextPage:
    """One reading of the letters ``page`` shows, with ``flags``, and with ``everything``, nothing
    left out.

    ``flags`` is the reading's usual set, such as ``fitz.TEXTFLAGS_TEXT``. With ``everything`` the
    reading holds the text outside the visible area and the text cut off on the page too (M200), at
    the coordinates the ordinary reading gives. Without it, it is the ordinary reading. Pass it to
    ``page.get_text`` or ``page.search_for`` as ``textpage``.

    It reads the letters the page draws, with a shape that joins two letters read as its letters.
    Where the page's replacement text gives a letter with no text of its own, or the same letter in
    another form, the replacement letter is taken (the module's docstring).
    """
    textpage = _reading(page, (flags | DRAWN_LETTERS) & ~JOINED, everything)
    if _notes(page).more:
        mends = _mends(page, flags, textpage if everything else None)
        if mends:
            _mend(textpage, mends)
    return textpage


class _Letter(NamedTuple):
    """One letter of a reading, with what :func:`_mends` asks of it."""

    #: Where its shape starts on the line, to two decimals.
    origin: tuple[float, float]
    char: str
    #: MuPDF's flags for the letter's span.
    flags: int


def _letters(textpage: fitz.TextPage) -> list[_Letter]:
    raw = textpage.extractRAWDICT()
    return [
        _Letter((round(char["origin"][0], 2), round(char["origin"][1], 2)), char["c"], span.get("char_flags", 0))
        for block in raw["blocks"]
        if block.get("type") == 0
        for line in block["lines"]
        for span in line["spans"]
        for char in span["chars"]
    ]


def _needs_mending(char: str, flags: int) -> bool:
    """Could the replacement text read this drawn letter better? It has no text of its own, or it
    is a letter whose plain form is another."""
    if char == _UNKNOWN or flags & _NO_TEXT:
        return True
    return not char.isspace() and not unicodedata.is_normalized("NFKC", char)


def _mends(
    page: fitz.Page, flags: int, drawn: fitz.TextPage | None = None
) -> dict[tuple[float, float], str]:
    """The letters to take from the replacement text, by the origin of the drawn letter they read.

    Worked out once a page, from one reading of everything with ``flags``, ``drawn`` when the caller
    has it, and one with the replacement text. A letter keeps its origin whatever the flags, so the
    answer serves every reading of the page.

    When the two read the same but for spaces, the page is taken as having no replacement text from
    then on: no letter differs, and nothing is found only in the replacement text. The driver's
    handbook in the owner's test folder has tags with replacement text behind 182 of its 208 pages,
    and reads differently on two.
    """
    notes = _notes(page)
    if notes.mends is None:
        notes.mends = {}
        replaced = read_replacement(page, flags)
        if replaced is not None:
            if drawn is None:
                drawn = _reading(page, (flags | DRAWN_LETTERS) & ~JOINED, True)
            if drawn.extractText().split() == replaced.extractText().split():
                notes.more = False
                notes.readings.clear()
                return notes.mends
            candidates = [letter for letter in _letters(drawn) if _needs_mending(letter.char, letter.flags)]
            if candidates:
                at: dict[tuple[float, float], list[str]] = {}
                for letter in _letters(replaced):
                    at.setdefault(letter.origin, []).append(letter.char)
                for letter in candidates:
                    found = at.get(letter.origin)
                    if found is None or len(found) != 1 or found[0] in (letter.char, _UNKNOWN):
                        continue   # one letter for one, or the two cannot be paired
                    unknown = letter.char == _UNKNOWN or letter.flags & _NO_TEXT
                    plain = unicodedata.normalize("NFKC", letter.char) == unicodedata.normalize("NFKC", found[0])
                    if unknown or plain:
                        notes.mends[letter.origin] = found[0]
    return notes.mends


def _mend(textpage: fitz.TextPage, mends: dict[tuple[float, float], str]) -> None:
    """Change each letter of ``textpage`` that ``mends`` names to the letter it gives.

    In place, through PyMuPDF's lower layer, so every reading of ``textpage`` sees it: its text,
    its words and ``search_for``. One letter for one. It looks at each letter of the page, about
    1.6 microseconds a letter, so only a page with something to mend pays for it.
    """
    for block in textpage.this:
        if block.m_internal.type != fitz.mupdf.FZ_STEXT_BLOCK_TEXT:
            continue
        for line in block:
            for char in line:
                inner = char.m_internal
                origin = (round(inner.origin.x, 2), round(inner.origin.y, 2))
                found = mends.get(origin)
                if found is not None and _needs_mending(chr(inner.c), inner.flags):
                    inner.c = ord(found)


# ---- text set to draw nothing that repeats drawn text ---------------------------------------------

#: One letter for :func:`repeated`: its box, the letter, case folded, and whether the page draws it.
Placed = tuple[float, float, float, float, str, bool]
#: A letter of a reading: its box and the letter.
_Glyph = tuple[float, float, float, float, str]


def _same_letter(a: str, b: str) -> bool:
    """Do ``a`` and ``b``, case folded, say the same, as a copy repeats a letter? Two punctuation
    marks count as the same: SpaceX's copy writes ``"`` where the page draws ``“`` (TC-060)."""
    if a == b:
        return True
    return len(a) == len(b) == 1 and unicodedata.category(a)[0] == "P" and unicodedata.category(b)[0] == "P"


def placed(letters: list[tuple[_Glyph, bool]]) -> list[Placed]:
    """A line's letters, in order and less spaces, as :func:`repeated` takes them: each with whether
    the page draws it."""
    return [(x0, y0, x1, y1, char.casefold(), drawn) for (x0, y0, x1, y1, char), drawn in letters]


def repeated(lines: list[list[Placed]]) -> list[list[bool]]:
    """For each letter of ``lines``: is it set to draw nothing, and does it repeat a drawn letter?

    It repeats a drawn letter when one that is the same letter lies at the same place: each holds
    the other's centre (:func:`over_drawn`, the owner's choice after TC-060, 2026-12-12). A scan's
    recognised text over a picture does not, nor does it under a stamp, a watermark, or a footer just
    below it, whose letters are other letters at other places. The first version counted any drawn
    letter whose box overlapped, and dropped such lines from ``extract_text`` and copy (TC-060 P1).
    Nor does invisible text that says something else than the drawn text it lies on (TC-060 P2).
    Spaces are best left out of ``lines``: they have no ink.

    The drawn letters are indexed once, by the bands of the page they cross, so each invisible
    letter is compared only with the drawn letters of the band its centre is in.
    """
    answer = [[False] * len(line) for line in lines]
    bands: dict[int, list[Placed]] = {}
    for line in lines:
        for letter in line:
            if letter[5]:
                for band in range(int(letter[1] // _BAND), int(letter[3] // _BAND) + 1):
                    bands.setdefault(band, []).append(letter)
    if not bands:
        return answer   # nothing drawn: a scan, or a page with no text
    index = {band: _nearby(letters) for band, letters in bands.items()}
    for row, line in enumerate(lines):
        flags = answer[row]
        for i, letter in enumerate(line):
            if not letter[5]:
                near = index.get(int((letter[1] + letter[3]) / 2 // _BAND))
                flags[i] = near is not None and _over(letter, near)
    return answer


#: Drawn letters sorted by their left edge, those left edges, and the widest letter's width.
_Nearby = tuple[list[Placed], list[float], float]


def _nearby(letters: list[Placed]) -> _Nearby:
    ordered = sorted(letters, key=lambda letter: letter[0])
    return ordered, [letter[0] for letter in ordered], max(letter[2] - letter[0] for letter in ordered)


def _over(letter: Placed, near: _Nearby) -> bool:
    """Is one of ``near`` the same letter as ``letter``, at the same place: does each hold the
    other's centre?"""
    x0, y0, x1, y1, char, _drawn = letter
    ordered, lefts, widest = near
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    # Only a drawn letter that starts at most the widest drawn letter before the centre can hold it.
    # A plain loop: a page of SpaceX's prospectus asks this for thousands of letters (TC-060 P3).
    for k in range(bisect_left(lefts, cx - widest), bisect_right(lefts, cx)):
        a0, b0, a1, b1, other, _ = ordered[k]
        if (cx <= a1 and b0 <= cy <= b1 and x0 <= (a0 + a1) / 2 <= x1 and y0 <= (b0 + b1) / 2 <= y1
                and (char == other or _same_letter(char, other))):
            return True
    return False


def over_drawn(letters: list[Placed], near: list[Placed]) -> list[bool]:
    """For each of ``letters``: is one of ``near``, drawn letters, the same letter at the same
    place? (:func:`repeated`)"""
    if not near:
        return [False] * len(letters)
    nearby = _nearby(near)
    return [_over(letter, nearby) for letter in letters]


def _text_lines(textpage: fitz.TextPage) -> list[list[tuple[str, list[Placed]]]]:
    """Each line of ``textpage``'s text blocks, as its text and its letters less spaces
    (:func:`placed`), numbered as ``get_text("words")`` numbers them: block by block, then line by
    line. One pass over the letters: on SpaceX's prospectus, a million of them (TC-060 P3)."""
    raw = textpage.extractRAWDICT()
    blocks = []
    for block in raw["blocks"]:
        if block.get("type") != 0:
            continue
        lines = []
        for line in block["lines"]:
            text: list[str] = []
            letters: list[Placed] = []
            for span in line["spans"]:
                drawn = bool(span.get("char_flags", DRAWS) & DRAWS)
                for char in span["chars"]:
                    c = char["c"]
                    text.append(c)
                    if not c.isspace():
                        x0, y0, x1, y1 = char["bbox"]
                        letters.append((x0, y0, x1, y1, c.casefold(), drawn))
            lines.append(("".join(text), letters))
        blocks.append(lines)
    return blocks


def _copies(blocks: list[list[tuple[str, list[Placed]]]]) -> set[tuple[int, int]]:
    """The lines of ``blocks`` that repeat drawn text, as ``(block, line)`` numbers.

    ``blocks`` are a reading of a page, as :func:`_text_lines` gives them. A line repeats drawn
    text when it has letters, and each is set to draw nothing and repeats a drawn letter
    (:func:`repeated`).
    """
    keys: list[tuple[int, int]] = []
    lines: list[list[Placed]] = []
    for number, block in enumerate(blocks):
        for line_number, (_text, letters) in enumerate(block):
            keys.append((number, line_number))
            lines.append(letters)
    if all(letter[5] for line in lines for letter in line):
        return set()   # the page draws all its text
    return {key for key, line, flags in zip(keys, lines, repeated(lines), strict=True) if line and all(flags)}


def shown_words(page: fitz.Page) -> list[Word]:
    """The words of ``page`` as the reader sees them: what selecting them and copying gives (M209).

    The letters the page shows (:func:`read_page`), less any line that repeats drawn text. In reading
    order, as ``page.get_text("words")`` gives them.
    """
    textpage = read_page(page, fitz.TEXTFLAGS_WORDS, everything=False)
    words: list[Word] = page.get_text("words", textpage=textpage)
    if not _may_draw_nothing(page):
        return words
    copies = _copies(_text_lines(textpage))
    if not copies:
        return words
    return [word for word in words if (word[5], word[6]) not in copies]


def without_copies(page: fitz.Page, textpage: fitz.TextPage, text: str) -> str:
    """``text``, the text of ``textpage``, a reading of ``page``, less any line that repeats drawn
    text (M209).

    ``textpage`` is a reading of the letters the page shows, :func:`read_page`. A page with no such
    line gives ``text`` back as it is. Otherwise its text is written again from its lines, as
    PyMuPDF writes it: each line's letters, then a line break.
    """
    if not _may_draw_nothing(page):
        return text
    blocks = _text_lines(textpage)
    copies = _copies(blocks)
    if not copies:
        return text
    parts: list[str] = []
    for number, block in enumerate(blocks):
        for line_number, (letters, _placed) in enumerate(block):
            if (number, line_number) in copies:
                continue
            parts.append(letters)
            if letters and not letters.endswith("\n"):
                parts.append("\n")
    return "".join(parts)


def shown_text(page: fitz.Page) -> str:
    """The text of ``page`` as the reader sees it: ``page.get_text("text")`` of the letters the page
    shows, less any line that repeats drawn text (M209)."""
    textpage = read_page(page, fitz.TEXTFLAGS_TEXT, everything=False)
    return without_copies(page, textpage, str(page.get_text("text", textpage=textpage)))
