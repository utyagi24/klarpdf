"""What KlarPDF says before it applies the marks for redaction (M216.5).

Applying the marks can do more than remove the words they are for. A mark can lie over other words, a form field turns
into plain text, a signature breaks. The reader has to know that before anything is removed. ``docs/redaction-scope.md``
decides what is said, and ``functional_tests/cases/REDACT.md`` lists it ("What KlarPDF says before anything is
removed").

:func:`warnings` puts it in one list: what is said about single marks (:class:`Flags`), and what applying all of them
does (:class:`~klarpdf.model.apply_marks.Applied`). Where several marks have the same words, they are there once, with
the number of marks.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, Literal, NamedTuple, get_args

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator, Sequence

    from klarpdf.model.apply_marks import Applied, Item

Kind = Literal["Also covers", "Inside a longer word", "Its words are gone", "Will be flattened", "Will be removed",
               "Will be removed with its note", "Picture description", "Picture on other pages",
               "Second copy of the answers", "Signature", "Marks that were there before"]
_ORDER: tuple[Kind, ...] = get_args(Kind)
#: What each kind means for the reader.
MEANS: dict[Kind, str] = {
    "Also covers": "A mark lies over these words too. They go with it.",
    "Inside a longer word": "The match is only a part of this word. The rest of the word stays.",
    "Its words are gone": "You deleted what this mark was made for, such as a text box. The mark is still there, and "
                          "its place on the page goes black.",
    "Will be flattened": "What it shows becomes a part of the page. Nobody can edit it any more.",
    "Will be removed": "It goes as a whole.",
    "Will be removed with its note": "A mark touches highlighted, underlined or struck out words. The highlight goes "
                                     "as a whole, and so does its note.",
    "Picture description": "This says to screen readers what a picture shows, and a mark touches the picture. The new "
                           "description is “Picture, partly redacted”.",
    "Picture on other pages": "These pages show the same picture, and no mark is on it there.",
    "Second copy of the answers": "The form keeps its answers in an older format too, and they stay there. Run "
                                  "Sanitize to remove them.",
    "Signature": "Any change to the file breaks the signature, so it goes.",
    "Marks that were there before": "The file held these redaction marks already. They are applied too, each in its "
                                    "own colour and with the words that it asks for.",
}
#: What the reader calls the seal of the extensions for Adobe Reader.
ADOBES_SEAL = "Adobe’s, which lets Adobe Reader save the form"
#: What the reader calls each of the PDF's own kinds of item.
ITEMS = {
    "Caret": "insertion mark", "Circle": "oval", "FileAttachment": "attached file", "FreeText": "text box",
    "Highlight": "highlight", "Ink": "drawing", "Line": "line", "PolyLine": "line", "Polygon": "shape",
    "Square": "box", "Squiggly": "underline", "Stamp": "stamp", "StrikeOut": "line through words",
    "Text": "sticky note", "Underline": "underline", "Widget": "form field",
}
_ON_WORDS = ("Highlight", "Underline", "Squiggly", "StrikeOut")


class Flags(NamedTuple):
    """What is said about one mark."""

    #: Its page, counted from 0.
    page: int
    #: The longer word that its match is only a part of.
    inside: str | None = None
    #: The other words it covers, a phrase for each line.
    also_covers: tuple[str, ...] = ()
    #: What it was made for, when that is not on the page any more.
    gone: str | None = None


class Warned(NamedTuple):
    """One thing that is said."""

    kind: Kind
    #: The words or the things it is about. Empty when the kind says it all.
    about: str
    #: The numbers of its pages, as the reader knows them. Empty for the whole file.
    pages: tuple[int, ...] = ()
    #: How many marks it is about.
    marks: int = 1


def warnings(applied: Applied, flags: Iterable[Flags], numbers: Sequence[int]) -> list[Warned]:
    """All there is to say, kind by kind, and in each page by page. ``numbers`` are the numbers that the reader knows
    the pages by."""
    said = [*_about_marks(flags, numbers), *_about_all(applied, numbers)]
    return sorted(said, key=lambda one: (_ORDER.index(one.kind), one.pages[:1]))


def _about_marks(flags: Iterable[Flags], numbers: Sequence[int]) -> Iterator[Warned]:
    pages: dict[tuple[Kind, str], list[int]] = defaultdict(list)
    for flag in flags:
        if flag.also_covers:
            pages["Also covers", " / ".join(flag.also_covers)].append(numbers[flag.page])
        if flag.gone is not None:
            pages["Its words are gone", flag.gone].append(numbers[flag.page])
        elif flag.inside:
            pages["Inside a longer word", flag.inside].append(numbers[flag.page])
    for (kind, about), on in pages.items():
        yield Warned(kind, about, tuple(sorted(set(on))), len(on))


def _about_all(applied: Applied, numbers: Sequence[int]) -> Iterator[Warned]:
    def on(pages: Iterable[int]) -> tuple[int, ...]:
        return tuple(numbers[page] for page in pages)

    for item in applied.flattened:
        yield Warned("Will be flattened", _name_of(item), on(item.pages))
    for item in applied.removed:
        if item.kind in _ON_WORDS and item.text:
            yield Warned("Will be removed with its note", item.text, on(item.pages))
        else:
            yield Warned("Will be removed", _name_of(item), on(item.pages))
    for description, pages in applied.descriptions:
        yield Warned("Picture description", description, on(pages))
    for cut, others in applied.pictures:
        yield Warned("Picture on other pages", f"also on {_pages(on(others))}", on(cut))
    if applied.answers_kept:
        yield Warned("Second copy of the answers", "")
    for name in applied.signed_by:
        yield Warned("Signature", name)
    if applied.reader_extensions:
        yield Warned("Signature", ADOBES_SEAL)
    if applied.marks_in_file:
        yield Warned("Marks that were there before", f"{applied.marks_in_file} marks")


def _name_of(item: Item) -> str:
    name = ITEMS.get(item.kind, "comment")
    return f"{name} “{item.text}”" if item.text else name


def _pages(numbers: Sequence[int]) -> str:
    return f"page{'' if len(numbers) == 1 else 's'} {', '.join(map(str, numbers))}"
