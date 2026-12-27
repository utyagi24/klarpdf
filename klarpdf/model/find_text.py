"""Finding text on a page: the one search the find bar, the bridge's ``search`` and ``redact_text`` use
(M213).

MuPDF has a search of its own, ``page.search_for``. This replaces it, because it cannot find what the
reader sees in these cases, and a redaction that misses a word leaves it in the file:

* a word split over two lines: ``auto-`` and ``mobile``;
* a word whose letters the page joins in one shape: the ``fi`` of ``fire``;
* a word with a character inside it that takes no room and does not show;
* letters of size 0, or squeezed to no width;
* the drawn letters under a tag that gives screen readers other words (#579);
* a capital outside A to Z, as in ``ÉTÉ``;
* a heading with its letters spaced out, as in ``A N N U A L``;
* a word that starts with a letter several lines tall.

**How it works.** A page is read letter by letter. Its letters are spelled out as one line of plain text,
which remembers the letter each character came from. The query becomes a pattern for that text. So a
match is a run of the page's own letters, and its boxes, its line and its neighbours come from them.
Nothing is worked out from where a box happens to lie. Before M213, each of those was, and a word drawn at an
angle (#573), a change of letter size (#576) and white text beside a word (#571) each broke one.

**The words given to screen readers** (ActualText, and the full form of an abbreviation) are searched too.
The page is spelled out once more, with those words in place of the letters or the drawing they stand for
(:mod:`klarpdf.model.page_reading`). A match there covers all that its tag stands for. What the scope
table wants is in ``docs/redaction-scope.md``, rows ``actualtext`` and ``abbreviation``.

**Where a match is** (M213.3). :meth:`Search.among` reads the page itself, each mark and each form field apart
(:mod:`klarpdf.model.page_parts`), and the text of comments. Each match has the label the scope table gives it:
"Text box", "Comment", "Hidden text" and so on. :meth:`Search.on` still reads the page and all on it as one, and no
comments. ``redact_text`` uses that until M217.

**One reading, several searches** (M214). :class:`ReadPage` holds what a search reads of a page. Find and Redact
searches the same page again with Match case and Whole words off (:mod:`klarpdf.model.reports`), and reading takes far
longer than searching.
"""

from __future__ import annotations

import re
from functools import cached_property
from itertools import accumulate, zip_longest
from typing import TYPE_CHECKING, Literal, NamedTuple
from unicodedata import normalize

import pymupdf as fitz

from klarpdf.model.hidden_text import CLIPPED, COVERED, NO_INK, OUTSIDE
from klarpdf.model.letters_shown import Drawings, LettersShown
from klarpdf.model.page_letters import PageLetters, box_outline
from klarpdf.model.page_parts import PageParts
from klarpdf.model.page_reading import SPACE, in_lines, tag_entry
from klarpdf.model.page_text import shown_area
from klarpdf.model.redaction_marks import overlap
from klarpdf.model.set_apart import gaps_in_words, runs_on
from klarpdf.model.spelling import (
    LETTER_GAP,
    RUNS_ON,
    SOFT_HYPHEN,
    SPLIT,
    is_accent,
    is_word_char,
    letter_gaps,
    lower,
    spelled,
    squeezed,
    stands_alone,
    word_beside,
    written_out,
)
from klarpdf.model.tag_words import PageTags
from klarpdf.model.text_over_text import Prints, runs_through

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator

    from klarpdf.model.hidden_text import Hidden, MatchReason
    from klarpdf.model.page_parts import Comment, Part, PartKind
    from klarpdf.model.tag_words import TagWords
    from klarpdf.model.tuples import Box, Quad

_SNIPPET_WORDS = 4   # context words kept either side of a match in a snippet

#: Where a character of a spelled-out page comes from no letter: a space between two lines.
_NOWHERE = -1


#: What a match is labelled, where it is not ordinary text the reader can see (scope table, "Values in the
#: cells"). The last two are for text with no letter in the part of the page a viewer shows. Find leaves that out, and
#: Find and Redact marks it until M216 reports it.
Label = Literal["Hidden text", "Covered text", "Partly cut off", "Screen-reader text", "Comment", "Text box", "Stamp",
                "Form field", "Cut off", "Outside the page"]
_LABEL_OF_PART: dict[PartKind, Label] = {"text box": "Text box", "stamp": "Stamp", "field": "Form field"}
_LABEL_OF_REASON: dict[MatchReason, Label] = {
    NO_INK: "Hidden text", COVERED: "Covered text", CLIPPED: "Partly cut off", OUTSIDE: "Partly cut off"}


class InComment(NamedTuple):
    """Where in a comment a match is."""

    #: The lasting ID of the mark the comment is on.
    mark_id: str
    text: str
    #: The match is ``text[start:end]``.
    start: int
    end: int


class Found(NamedTuple):
    """One match of a search on a page."""

    #: One box for each line the match is on, on the unturned page.
    boxes: tuple[Box, ...]
    #: The shape each box covers: four corners that tilt with a line drawn at an angle (M208.2).
    outlines: tuple[Quad, ...]
    #: The line the match is on, with a few words either side of it.
    snippet: str
    #: Why the reader cannot see it, or part of it. ``None`` when all of it shows.
    hidden: Hidden | None
    #: The words it lies in, as the page spells them: ``Female`` for a match of ``male``.
    words: str
    #: Neither end is inside a longer word, whether or not that word shows.
    whole: bool
    #: It is in the words a tag gives screen readers, and the page does not draw it.
    in_tag: bool = False
    #: ``None`` for ordinary text the reader can see.
    label: Label | None = None
    #: Some of it lies in the part of the page a viewer shows, and is not cut off.
    in_view: bool = True
    #: The comment it is in, whose text the page does not show. Its boxes are those of the mark.
    comment: InComment | None = None
    #: Its letters on the page, as :class:`~klarpdf.model.page_letters.PageLetters` numbers them.
    letters: tuple[int, ...] = ()
    #: The letters of each later print of it, where the page prints it again to look bold.
    prints: tuple[tuple[int, ...], ...] = ()


class InText(NamedTuple):
    """One match of a search in a text that is not a page's, such as a comment."""

    #: The match is ``text[start:end]``.
    text: str
    start: int
    end: int
    #: As in :class:`Found`.
    words: str
    whole: bool

    @property
    def snippet(self) -> str:
        """The match, with a few words either side of it."""
        return _windowed((written_out(ch), self.start <= i < self.end) for i, ch in enumerate(self.text))


class _ReadPart:
    """One part of a page, or all of it as one, as a search reads it."""

    def __init__(self, letters: PageLetters, drawings: Drawings, frame: Box | None) -> None:
        self.letters = letters
        self.shown = LettersShown(letters, frame, drawings)
        self._area = shown_area(letters.page) if frame is None else frame

    @cached_property
    def tags(self) -> PageTags:
        """The words its tags hold."""
        return PageTags(self.letters, self._area)

    @cached_property
    def squeezed(self) -> str | None:
        """Its text without spaces, to ask whether a match can be in it at all. ``None`` when only reading it letter by
        letter can say.

        Most pages hold no match. As one string, a text takes MuPDF a tenth of a millisecond. Letter by letter takes
        far longer.
        """
        return None if self.tags.in_place or self.letters.mended else squeezed(self.letters.text())

    @cached_property
    def spellings(self) -> list[_Spelling]:
        """Its letters as text to search, and that once more with the words its tags hold in their place."""
        return [_Spelling.of_page(self.letters),
                *(_Spelling.of_page(self.letters, tags) for tags in _apart(self.tags.in_place))]

    def words_around(self, letters: set[int], *, in_tag: bool) -> str | None:
        """The words that a match of these ``letters`` lies in, as :attr:`Found.words` has them. ``in_tag``: it is a
        match in the words of a tag."""
        for spelling in self.spellings[1:] if in_tag else self.spellings[:1]:
            at = sorted({n for i in letters for n in spelling.places.get(i, ())})
            if at:
                last = at[0]
                for n in at:   # the page can print the match again to look bold. The first print is enough
                    if all(letters.issuperset(spelling.letters_of(k, k + 1)) for k in range(last + 1, n)):
                        last = n
                return spelling.words(at[0], last + 1)
        return None


class ReadPage:
    """The ``parts`` of a page as a search reads them. Each is read when it is first needed, and once.

    ``frame`` is the part of the page the reader sees, when that is smaller than the page's visible area: the app's
    crop that is not saved yet (M48).
    """

    def __init__(self, parts: PageParts, frame: Box | None = None) -> None:
        self.parts = parts
        self.shown = shown_area(parts.page) if frame is None else frame
        self._frame = frame
        self._drawings = Drawings(parts)
        self._read: dict[int, _ReadPart] = {}

    def of(self, part: Part) -> _ReadPart:
        """The reading of one of the parts."""
        if id(part) not in self._read:
            self._read[id(part)] = _ReadPart(PageLetters(part.page, part), self._drawings, self._frame)
        return self._read[id(part)]

    @cached_property
    def page_itself(self) -> list[Part]:
        """What is in the page itself."""
        return [part for part in self.parts.parts if part.kind == "page"]

    @cached_property
    def over(self) -> list[Part]:
        """The marks and form fields."""
        return [part for part in self.parts.parts if part.kind != "page"]

    @cached_property
    def squeezed_over(self) -> str:
        """The text of all of :attr:`over`, without spaces. Few pages have a match in it."""
        return squeezed("".join(self.of(part).letters.text() for part in self.over))


class Search:
    """One query, ready to look for on any page: :meth:`on` gives the page's matches.

    The query is one phrase: its words together, in order (M211). The spaces around it and the number of
    spaces between its words make no difference. ``match_case`` keeps the matches with the same capitals.
    ``whole_words`` keeps those that do not start or end inside a longer word (:meth:`_ends_a_word`).

    A query with no letter in it to look for, empty or spaces alone, finds nothing (#537), and is false.
    """

    def __init__(self, query: str, *, match_case: bool = False, whole_words: bool = False) -> None:
        self._match_case = match_case
        self._whole_words = whole_words
        wanted = " ".join("".join(spelled(ch) for ch in query if ch != SOFT_HYPHEN).split())
        self._pattern = re.compile(_pattern(wanted if match_case else lower(wanted)))
        self._spaces = wanted.count(" ")
        self._needle = squeezed(wanted)
        self._empty = not wanted

    def __bool__(self) -> bool:
        return not self._empty

    def on(self, page: fitz.Page, frame: Box | None = None) -> list[Found]:
        """Every match on ``page``, in reading order, whether the reader can see it or not. Its marks and form
        fields are read with it, as one, and its comments are not.

        ``frame`` is the part of the page the reader sees, when that is smaller than the page's visible
        area: the app's crop that is not saved yet (M48).
        """
        if self._empty:
            return []
        return self._in_letters(_ReadPart(PageLetters(page), Drawings(PageParts(page)), frame))

    def among(self, parts: PageParts, frame: Box | None = None) -> list[Found]:
        """Every match in the ``parts`` of a page, each read apart, and in its comments. ``frame`` is as in :meth:`on`.

        The matches in the page itself are in reading order. Each other one comes before the first of those that is
        lower on the page.
        """
        if self._empty:
            return []
        read = ReadPage(parts, frame)
        found = self.by_part(read)
        comments = [match for part, comment in parts.comments() if touches(comment.shapes, read.shown)
                    for match in self._in_comment(part, comment)]
        return in_place(found, comments, parts.page)

    def _can_be_in(self, squeezed_text: str) -> bool:
        """Can a page with this text, without spaces, hold a match? A word printed twice is in it twice."""
        return self._needle in squeezed_text or runs_through(self._needle, squeezed_text)

    def by_part(self, read: ReadPage) -> list[tuple[Part, list[Found]]]:
        """The matches in what the page draws, for each of its parts that has any. The page itself is first."""
        over = read.over if read.over and self._can_be_in(read.squeezed_over) else []
        found = ((part, self._in_letters(read.of(part))) for part in [*read.page_itself, *over])
        return [(part, matches) for part, matches in found if matches]

    def _in_letters(self, read: _ReadPart) -> list[Found]:
        if read.squeezed is not None and not self._can_be_in(read.squeezed):
            return []
        finds = _Finds(read.letters, read.shown)
        for spelling in read.spellings:
            self._search(spelling, finds, read.shown)
        return finds.in_order()

    def _in_comment(self, part: Part, comment: Comment) -> Iterator[Found]:
        """The matches in the text of a comment."""
        for match in self.within(comment.text):
            yield Found(
                boxes=tuple(box for box, _outline in comment.shapes),
                outlines=tuple(outline for _box, outline in comment.shapes),
                snippet=match.snippet,
                hidden=None,
                words=match.words,
                whole=match.whole,
                label="Comment",
                comment=InComment(part.mark_id(), comment.text, match.start, match.end),
            )

    def within(self, text: str) -> list[InText]:
        """The matches in ``text``, read as a page is: line by line, with the same rules."""
        if self._empty or self._needle not in squeezed(text):
            return []
        spelling = _Spelling.of_text(text)
        found: list[InText] = []
        for start, end, spaced_out in self._matches(spelling):
            found.append(InText(
                text=text,
                start=spelling.at[start],
                end=spelling.at[end - 1] + 1,
                words=spelling.words(start, end),
                whole=stands_alone(spelling.exact, start, end, spaced_out=spaced_out),
            ))
        return found

    def _candidates(self, spelling: _Spelling) -> Iterator[tuple[int, int, bool]]:
        """Where ``spelling`` holds the query, whatever is beside it. Each says whether the page spaces out the letters
        of a word there: it has more letter gaps than the query has spaces."""
        for match in self._pattern.finditer(spelling.exact if self._match_case else spelling.lower):
            yield *match.span(), match.group().count(LETTER_GAP) > self._spaces

    def _matches(self, spelling: _Spelling) -> list[tuple[int, int, bool]]:
        """The matches ``spelling`` holds, by its own text alone: with ``whole_words``, every letter beside a match
        counts."""
        return [(start, end, spaced_out) for start, end, spaced_out in self._candidates(spelling)
                if not self._whole_words or stands_alone(spelling.exact, start, end, spaced_out=spaced_out)]

    def in_text(self, text: str) -> int:
        """How many matches ``text`` holds, read as a page is: line by line, with the same rules.

        For a check on text another program read from a page. It does not say which letters show, so with
        ``whole_words`` every letter beside a match counts.
        """
        return 0 if self._empty else len(self._matches(_Spelling.of_text(text)))

    def _search(self, spelling: _Spelling, finds: _Finds, shown: LettersShown) -> None:
        """Add to ``finds`` each match in ``spelling`` that the options keep."""
        for start, end, spaced_out in self._candidates(spelling):
            if self._whole_words and not (_ends_a_word(spelling, start, -1, shown, spaced_out)
                                          and _ends_a_word(spelling, end - 1, 1, shown, spaced_out)):
                continue
            finds.add(spelling, start, end, spaced_out)


class _Spelling:
    """A page's letters as one line of text to search, and the letter each character came from.

    With ``tags``, the words of each tag stand in place of the letters it covers.
    """

    def __init__(self, tags: tuple[TagWords, ...] = ()) -> None:
        self.tags = tags
        self._chars: list[str] = []
        #: What each character came from: a letter, or :data:`_NOWHERE`, or a tag
        #: (:func:`~klarpdf.model.page_reading.tag_entry`). In a plain text, a letter is known by its place there.
        self.at: list[int] = []
        #: The accents stored as characters of their own, by the letter each is on. A match has its accents too, so
        #: a redaction leaves none behind.
        self._accents: dict[int, list[int]] = {}
        #: The characters that the page writes in another way than a search reads them, by their place: ``ü`` for ``u``.
        self._written: dict[int, str] = {}

    @classmethod
    def of_page(cls, letters: PageLetters, tags: tuple[TagWords, ...] = ()) -> _Spelling:
        spelling = cls(tags)
        spelling._write_page(letters)
        return spelling

    @classmethod
    def of_text(cls, text: str) -> _Spelling:
        spelling = cls()
        lines = text.splitlines(keepends=True)
        for start, line in zip(accumulate(map(len, lines), initial=0), lines, strict=False):
            text = line.splitlines()[0]
            gaps = letter_gaps(text)
            for i, ch in enumerate(text):
                spelling._write_letter(ch, start + i, in_gap=i in gaps)
            spelling._end_line()
        return spelling

    @cached_property
    def exact(self) -> str:
        """The text, with the page's own capitals."""
        return "".join(self._chars)

    @cached_property
    def lower(self) -> str:
        """The text in small letters."""
        return lower(self.exact)

    def _write_page(self, letters: PageLetters) -> None:
        chars, gaps = letters.chars, gaps_in_words(letters)
        # Each large first letter whose word goes on in the next line, and the letter it goes on with.
        goes_on = {letters.lines[n][-1]: letters.lines[n + 1][0] for n in runs_on(letters)}
        lines = in_lines(letters, self.tags)
        for line, following in zip_longest(lines, lines[1:], fillvalue=()):
            for entry in line:
                if entry >= 0:
                    self._write_letter(chars[entry], entry, in_gap=entry in gaps)
                elif entry == SPACE:
                    self._write(" ", _NOWHERE)
                else:
                    self._write_tag(self.tags[tag_entry(entry)].words, entry)
            if line and following and goes_on.get(line[-1]) == following[0]:
                self._chars.append(RUNS_ON)
                self.at.append(_NOWHERE)
            else:
                self._end_line()

    def _write_tag(self, words: str, entry: int) -> None:
        """Write a tag's words. Words that are only a space can come after one. Then that space is the tag's, so a match
        over it covers what the tag stands for."""
        self._write(words, entry)
        if words.isspace() and self.at:
            self.at[-1] = entry

    def _write_letter(self, ch: str, source: int, *, in_gap: bool) -> None:
        if in_gap:
            self._chars.append(LETTER_GAP)
            self.at.append(source)
        elif self.at and is_accent(ch):
            self._accents.setdefault(self.at[-1], []).append(source)
            last = len(self._chars) - 1
            self._written[last] = normalize("NFC", self._written.get(last, self._chars[last]) + ch)
        else:
            self._write(ch, source)

    def _write(self, text: str, source: int) -> None:
        for ch in text:
            for one in spelled(ch):
                if one == " " and (not self._chars or self._chars[-1] in " \n"):
                    continue
                if one != ch and written_out(ch) == ch:   # not a joined shape, a wide space or a hyphen
                    self._written[len(self._chars)] = ch
                self._chars.append(one)
                self.at.append(source)

    def words(self, start: int, end: int) -> str:
        """The words the characters ``start`` to ``end`` lie in, up to the spaces around them, as the page writes them.

        A word split at the end of a line is one word. The page does not say whether the hyphen is part of it. It is
        left out before a small letter, as in ``findings``, and kept in ``Smith-Jones``. Only the name shown depends on
        that.
        """
        left, right = self.exact.rfind(" ", 0, start) + 1, self.exact.find(" ", end)
        written = "".join(self._written.get(i, self.exact[i])
                          for i in range(left, right if right >= 0 else len(self.exact)))
        first, *rest = written.replace(RUNS_ON, "").split(SPLIT)
        for piece in rest:
            first = (first[:-1] if piece[:1].islower() or first.endswith(SOFT_HYPHEN) else first) + piece
        return " ".join(first.split())

    def _end_line(self) -> None:
        """End a line: with :data:`SPLIT` after a word's hyphen, or with a space."""
        chars = self._chars
        while chars and chars[-1] == " ":
            chars.pop()
            self.at.pop()
        if not chars or chars[-1] == SPLIT:
            return
        split = len(chars) > 1 and chars[-1] in ("-", SOFT_HYPHEN) and is_word_char(chars[-2])
        chars.append(SPLIT if split else " ")
        self.at.append(_NOWHERE)

    def letters_of(self, start: int, end: int) -> list[int]:
        """The letters the characters ``start`` to ``end`` came from. A character of a tag's words stands
        for all the letters the tag covers."""
        found: set[int] = set()
        for source in self.at[start:end]:
            if source >= 0:
                found.add(source)
                found.update(self._accents.get(source, ()))
            elif source != _NOWHERE:
                found.update(self.tags[tag_entry(source)].letters)
        return sorted(found)

    @cached_property
    def places(self) -> dict[int, list[int]]:
        """The characters that came from each letter."""
        places: dict[int, list[int]] = {}
        for n in range(len(self.at)):
            for letter in self.letters_of(n, n + 1):
                places.setdefault(letter, []).append(n)
        return places

    def tags_in(self, start: int, end: int) -> list[TagWords]:
        """The tags whose words the characters ``start`` to ``end`` hold."""
        return [self.tags[n] for n in sorted({tag_entry(source) for source in self.at[start:end] if source < _NOWHERE})]


class _Finds:
    """The matches found on a page, one for each place."""

    def __init__(self, letters: PageLetters, shown: LettersShown) -> None:
        self._letters = letters
        self._shown = shown
        self._found: list[tuple[tuple[int, int], Found]] = []
        #: The number of the match at each place, and the letters of each match by line, of all its prints.
        self._places: dict[tuple[tuple[float, ...], ...], int] = {}
        self._runs: dict[int, list[list[int]]] = {}
        self._prints = Prints(letters)
        self._taken: set[int] = set()

    def add(self, spelling: _Spelling, start: int, end: int, spaced_out: bool) -> None:
        """Add the match from ``start`` to ``end``, unless its place has one already.

        The same text drawn twice in one place is one match, and so is a word printed again a little to the side to look
        bold (scope table, "Decisions"). Such a match covers both prints. And a match in a tag's words is left out where
        the letters that tag covers already have one: a place gives one match (scope table, ``actualtext``).
        """
        page = self._letters
        letters = spelling.letters_of(start, end)
        tags = spelling.tags_in(start, end)
        if spelling.tags and (not tags or not self._taken.isdisjoint(letters)):
            return
        shapes = [shape for run in page.runs(letters) for shape in page.shapes(run)]
        shapes += [(tag.drawing, box_outline(tag.drawing)) for tag in tags if not tag.letters and tag.drawing]
        place = tuple(tuple(round(v, 2) for v in box) for box, _outline in shapes)
        if not shapes:
            return
        first = self._places.get(place)
        if first is None and letters:
            first = self._prints.first_of(letters)
        if first is not None:
            if letters:
                self._add_print(first, letters)
            return
        number = self._places[place] = len(self._found)
        self._taken.update(letters)
        if letters:
            self._runs[number] = page.runs(letters)
            self._prints.add(letters, number)
        # A label for the part a match is in stands, whether it shows or not, so those letters need no drawing.
        label = _LABEL_OF_PART.get(page.part.kind) if page.part else None
        hidden = self._shown.hidden(letters) if letters and not label else None
        in_view = not letters or self._shown.in_view(letters)
        if not label and tags:
            label = "Screen-reader text"
        elif hidden:
            label = _LABEL_OF_REASON[hidden.reason]
        if not in_view and hidden:
            label = "Outside the page" if hidden.reason == OUTSIDE else "Cut off"
        found = Found(
            boxes=tuple(box for box, _outline in shapes),
            outlines=tuple(outline for _box, outline in shapes),
            snippet=self._snippet(letters) or tags[0].words,
            hidden=hidden,
            words=spelling.words(start, end),
            whole=stands_alone(spelling.exact, start, end, spaced_out=spaced_out),
            in_tag=bool(tags),
            label=label,
            in_view=in_view,
            letters=tuple(letters),
        )
        order = (0, letters[0]) if letters else (1, len(self._found))
        self._found.append((order, found))

    def _add_print(self, number: int, letters: list[int]) -> None:
        """Have the match ``number`` cover ``letters`` too, which print it again. The reader sees it when either
        shows."""
        order, found = self._found[number]
        runs, more = self._runs[number], self._letters.runs(letters)
        if len(runs) == len(more):
            runs = self._runs[number] = [run + again for run, again in zip(runs, more, strict=True)]
        shapes = [shape for run in runs for shape in self._letters.shapes(run)]
        found = found._replace(boxes=tuple(box for box, _outline in shapes),
                               outlines=tuple(outline for _box, outline in shapes),
                               prints=(*found.prints, tuple(letters)))
        if found.hidden and not self._shown.hidden(letters):
            found = found._replace(hidden=None, label=None, in_view=True)
        self._found[number] = (order, found)

    def _snippet(self, found: list[int]) -> str:
        """The lines the letters ``found`` are on, with a few words either side of them. Joined letters read as the
        letters they join, and quotes stay as the page has them. A large first letter is on the line its word goes on
        in."""
        page = self._letters
        lines: list[list[int]] = []   # for each: its first letter, the first and last one found, and where it ends
        for run in page.runs(found):
            n = page.number_of_line(run[0])
            if lines and n - 1 in self._runs_on:
                lines[-1][2:] = [run[-1], page.lines[n].stop]
            else:
                first = page.lines[n - 1 if n - 1 in self._runs_on else n]
                lines.append([first.start, run[0], run[-1], page.lines[n].stop])
        return " ".join(_windowed((written_out(page.read_as.get(i, page.chars[i])), first <= i <= last)
                                  for i in range(start, stop)) for start, first, last, stop in lines)

    @cached_property
    def _runs_on(self) -> set[int]:
        return runs_on(self._letters)

    def in_order(self) -> list[Found]:
        """The matches in reading order. One that stands for a drawing comes last: it has no letters."""
        return [found for _order, found in sorted(self._found, key=lambda entry: entry[0])]


def _windowed(letters: Iterable[tuple[str, bool]]) -> str:
    """The words of ``letters``, windowed to ±``_SNIPPET_WORDS`` around those that hold a letter of the match, with an
    ellipsis on each side that was cut. Each letter says whether it is the match's."""
    words: list[str] = []
    matched: list[int] = []
    word = ""
    for text, in_match in [*letters, (" ", False)]:
        if not text.isspace():
            word += text
        elif word:
            words.append(word)
            word = ""
        if in_match and not text.isspace():
            matched.append(len(words))
    lo, hi = max(0, matched[0] - _SNIPPET_WORDS), min(len(words), matched[-1] + 1 + _SNIPPET_WORDS)
    return ("… " if lo else "") + " ".join(words[lo:hi]) + (" …" if hi < len(words) else "")


def in_place(by_part: Iterable[tuple[Part, list[Found]]], beside: list[Found], page: fitz.Page) -> list[Found]:
    """The matches of the page itself, in their order, with each other one before the first of them that starts
    below its middle. ``beside`` is more matches with a place beside the page's. So Next goes down the page, and a word
    comes before a note on it."""
    turn = page.rotation_matrix
    on_page: list[Found] = []
    others: list[Found] = []
    for part, matches in by_part:
        (on_page if part.kind == "page" else others).extend(matches)

    def place(found: Found) -> tuple[float, float, float]:
        box = fitz.Rect(found.boxes[0]) * turn
        return ((box.y0 + box.y1) / 2, box.x0, box.y0)

    beside = sorted([*others, *beside], key=place)
    placed: list[Found] = []
    for found in on_page:
        while beside and place(beside[0])[0] < place(found)[2]:
            placed.append(beside.pop(0))
        placed.append(found)
    return placed + beside


def touches(shapes: Iterable[tuple[Box, Quad]], area: Box) -> bool:
    """Does any of ``shapes`` lie over ``area``? One that starts where the area ends does not: nothing of it shows. A
    mark can have a box with no size, at the page's very corner, and that counts."""
    return any(overlap(outline, box_outline(area)) for _box, outline in shapes)


def _apart(tags: tuple[TagWords, ...]) -> list[tuple[TagWords, ...]]:
    """``tags`` in groups that cover no letter twice. A tag inside another one, and the two kinds of
    words one tag can give, go in groups of their own, so each is searched."""
    groups: list[tuple[list[TagWords], set[int]]] = []
    for tag in tags:
        for group, covered in groups:
            if covered.isdisjoint(tag.letters):
                group.append(tag)
                covered.update(tag.letters)
                break
        else:
            groups.append(([tag], set(tag.letters)))
    return [tuple(group) for group, _covered in groups]


def _pattern(query: str) -> str:
    """The pattern that finds ``query`` in a :class:`_Spelling`.

    Between two letters, a word may be split by a hyphen at the end of a line, or hold a soft hyphen. A
    hyphen in the query matches either, with or without the end of a line after it. So a split
    ``auto-mobile`` is found by ``automobile`` and by ``auto-mobile`` (scope table, "A word split at the end
    of a line"). A hyphen inside a line must be in the query. A gap between spaced-out letters is a space or
    nothing: ``A N N U A L`` is found by ``annual``. So is the end of a large first letter.
    """
    parts: list[str] = []
    before = " "
    for ch in query:
        if ch == " ":
            parts.append(f"[ \n{LETTER_GAP}{RUNS_ON}]")
        elif ch == "-":
            parts.append(f"[-{SOFT_HYPHEN}]\n?")
        else:
            if before not in " -":
                parts.append(f"(?:-\n|{SOFT_HYPHEN}\n?|[{LETTER_GAP}{RUNS_ON}])?")
            parts.append(re.escape(ch))
        before = ch
    return "".join(parts).removesuffix("\n?")


def _ends_a_word(spelling: _Spelling, edge: int, step: int, shown: LettersShown, spaced_out: bool) -> bool:
    """Does the match end at the end of a word, at its character ``edge``? ``step`` is -1 for its start and
    1 for its end. ``spaced_out`` is as in :func:`~klarpdf.model.spelling.word_beside`.

    **A letter the reader cannot see does not count** (the owner, 2026-12-23). The page shows ``ZX4471``, and
    a white ``old`` follows it at once: to the reader, ``ZX4471`` stands alone (#571). But where the match's
    own letter beside it does not show either, it counts. The reader sees neither, so what the file
    holds decides. Without that, a scan with its text under the picture would have no longer words at all.
    """
    beside = word_beside(spelling.exact, edge, step, spaced_out=spaced_out)
    if beside is None:
        return True
    other, own = spelling.at[beside], spelling.at[edge]
    return other >= 0 and shown.reason(other) is not None and (own < 0 or shown.reason(own) is None)
