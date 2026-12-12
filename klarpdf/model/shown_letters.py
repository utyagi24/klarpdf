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
to draw nothing counts as hidden only when it repeats drawn text: when its box overlaps a drawn
letter's (:func:`repeated`, the owner, 2026-12-12). On SpaceX's prospectus that holds for 99.7% of
its 1,117,715 invisible letters; the rest lie over its logo and its charts, which are drawings, and
are their only text. On a scan it holds for none.
"""

from __future__ import annotations

import re
import unicodedata
import weakref
from bisect import bisect_left
from typing import TYPE_CHECKING, NamedTuple

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.tuples import Box, Word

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

    __slots__ = ("__weakref__", "mends", "more", "readings")

    def __init__(self) -> None:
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


def _written_says_more(page: fitz.Page) -> bool | None:
    """Does the replacement text written in ``page``'s content hold more than spaces? ``None`` when
    the content alone cannot say, and the page must be run.

    The file's tags can hold it too, for the page's marked text: :func:`_tags_say_more` asks them.
    It cannot say for a page with a mark that has a drawing of its own, which is run with the page,
    or for marked content whose properties are a named resource. Otherwise the replacement text is
    written in the content of the page, or of a drawing the page places (a form), and is read from
    there. A link has no drawing: 105 of the Cisco 10-K's pages carry links and nothing else.
    """
    doc = page.parent
    if doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] != "null":
        tags = _tags_say_more(page)
        if tags is not False:
            return tags
    if any(doc.xref_get_key(xref, "AP")[0] != "null" for xref, *_rest in page.annot_xrefs()):
        return None
    streams = [page.read_contents()]
    for xref, *_rest in page.get_xobjects():
        streams.append(doc.xref_stream(xref) or b"")
    for data in streams:
        if any(tag != b"OC" for tag in _NAMED_PROPERTIES.findall(data)):
            return None   # optional content is the one kind that never holds replacement text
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

#: One letter for :func:`repeated`: its box, and whether the page draws it.
Placed = tuple[float, float, float, float, bool]


def _meets(a: Box | Placed, b: Box | Placed) -> bool:
    """Do ``a`` and ``b`` overlap? A box with no width or height meets one that holds it."""
    if a[0] < a[2] and a[1] < a[3]:
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
    return b[0] <= a[0] <= b[2] and b[1] <= a[1] <= b[3]


def repeated(lines: list[list[Placed]]) -> list[list[bool]]:
    """For each letter of ``lines``: is it set to draw nothing, over a letter the page draws?

    Such a letter repeats drawn text: SpaceX's invisible copy of each line (the module's
    docstring). A letter set to draw nothing over no drawn letter, as on a scan, does not. Spaces
    are best left out of ``lines``: they have no ink, and their boxes span the gaps between words.

    Each line set to draw nothing is compared with the drawn letters near it, sorted by their left
    edge, so a page of many lines costs little more than a page of one.
    """
    answer = [[False] * len(line) for line in lines]
    drawn: dict[int, list[Placed]] = {}
    for line in lines:
        for letter in line:
            if letter[4]:
                for band in range(int(letter[1] // _BAND), int(letter[3] // _BAND) + 1):
                    drawn.setdefault(band, []).append(letter)
    if not drawn:
        return answer   # nothing drawn: a scan, or a page with no text
    for index, line in enumerate(lines):
        invisible = [i for i, letter in enumerate(line) if not letter[4]]
        if not invisible:
            continue
        top = min(line[i][1] for i in invisible)
        bottom = max(line[i][3] for i in invisible)
        near = sorted(
            {id(letter): letter for band in range(int(top // _BAND), int(bottom // _BAND) + 1)
             for letter in drawn.get(band, ()) if letter[1] <= bottom and top <= letter[3]}.values(),
            key=lambda letter: letter[0],
        )
        for i, again in zip(invisible, over_drawn([line[i] for i in invisible], near), strict=True):
            answer[index][i] = again
    return answer


def over_drawn(letters: list[Placed], near: list[Placed]) -> list[bool]:
    """For each of ``letters``: does its box overlap one of ``near``, drawn letters sorted by their
    left edge? (:func:`repeated`)"""
    if not near:
        return [False] * len(letters)
    lefts = [letter[0] for letter in near]
    widest = max(letter[2] - letter[0] for letter in near)
    answer = []
    for letter in letters:
        # Only a drawn letter that starts less than the widest drawn letter before this one ends
        # can reach it.
        start, end = bisect_left(lefts, letter[0] - widest), bisect_left(lefts, letter[2])
        again = any(_meets(letter, near[k]) for k in range(start, max(end, start)))
        if not again and letter[0] == letter[2]:
            again = any(_meets(letter, other) for other in near)
        answer.append(again)
    return answer


def _copies(textpage: fitz.TextPage) -> set[tuple[int, int]]:
    """The lines of ``textpage`` that repeat drawn text, as ``(block, line)`` numbers.

    A line repeats drawn text when it has letters, and each is set to draw nothing over a letter
    the page draws (:func:`repeated`). Numbered as ``get_text("words")`` numbers them: text blocks
    only.
    """
    raw = textpage.extractRAWDICT()
    keys: list[tuple[int, int]] = []
    lines: list[list[Placed]] = []
    blocks = [block for block in raw["blocks"] if block.get("type") == 0]
    for number, block in enumerate(blocks):
        for line_number, line in enumerate(block["lines"]):
            placed: list[Placed] = [
                (*char["bbox"], bool(span.get("char_flags", DRAWS) & DRAWS))
                for span in line["spans"]
                for char in span["chars"]
                if not char["c"].isspace()
            ]
            keys.append((number, line_number))
            lines.append(placed)
    if all(letter[4] for line in lines for letter in line):
        return set()   # the page draws all its text
    return {key for key, line, flags in zip(keys, lines, repeated(lines), strict=True) if line and all(flags)}


def shown_words(page: fitz.Page) -> list[Word]:
    """The words of ``page`` as the reader sees them: what selecting them and copying gives (M209).

    The letters the page shows (:func:`read_page`), less any line that repeats drawn text. In reading
    order, as ``page.get_text("words")`` gives them.
    """
    textpage = read_page(page, fitz.TEXTFLAGS_WORDS, everything=False)
    words: list[Word] = page.get_text("words", textpage=textpage)
    copies = _copies(textpage)
    if not copies:
        return words
    return [word for word in words if (word[5], word[6]) not in copies]


def without_copies(textpage: fitz.TextPage, text: str) -> str:
    """``text``, the text of ``textpage``, less any line that repeats drawn text (M209).

    ``textpage`` is a reading of the letters the page shows, :func:`read_page`. A page with no such
    line gives ``text`` back as it is. Otherwise its text is written again from its lines, as
    PyMuPDF writes it: each line's letters, then a line break.
    """
    copies = _copies(textpage)
    if not copies:
        return text
    raw = textpage.extractRAWDICT()
    parts: list[str] = []
    blocks = [block for block in raw["blocks"] if block.get("type") == 0]
    for number, block in enumerate(blocks):
        for line_number, line in enumerate(block["lines"]):
            if (number, line_number) in copies:
                continue
            letters = "".join(char["c"] for span in line["spans"] for char in span["chars"])
            parts.append(letters)
            if letters and not letters.endswith("\n"):
                parts.append("\n")
    return "".join(parts)


def shown_text(page: fitz.Page) -> str:
    """The text of ``page`` as the reader sees it: ``page.get_text("text")`` of the letters the page
    shows, less any line that repeats drawn text (M209)."""
    textpage = read_page(page, fitz.TEXTFLAGS_TEXT, everything=False)
    return without_copies(textpage, str(page.get_text("text", textpage=textpage)))
