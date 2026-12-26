"""Dropdowns and lists in a form: what they offer, and what is chosen (M227.2, #636).

A choice can have two texts: the words the reader sees, and a code for the program that receives the form (ISO 32000-1,
12.7.4.4). The page shows the words. The file stores the code, as Chrome does. Some programs, and KlarPDF until M227,
stored the words, so an answer is looked up among the codes first and among the words after that.

**The answer** to such a field is a :class:`Chosen`, or a text when it is not one of the choices. A dropdown can allow
that (:attr:`Choices.other_allowed`), and a list never does.

**A list is drawn here**, row by row, because MuPDF does not mark the rows chosen and breaks a long row in two.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.field_drawing import document_of, field_box, field_dictionary, frame, line, mend_line, show
from klarpdf.model.pdf_keys import delete_key
from klarpdf.model.pymupdf_constants import (
    PDF_CH_FIELD_IS_EDIT,
    PDF_CH_FIELD_IS_MULTI_SELECT,
    PDF_WIDGET_TYPE_COMBOBOX,
    PDF_WIDGET_TYPE_LISTBOX,
)

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator

_mupdf = fitz.mupdf

CHOICE_TYPES = frozenset({PDF_WIDGET_TYPE_COMBOBOX, PDF_WIDGET_TYPE_LISTBOX})

#: The size of a list's letters when the form leaves it open, in points, as MuPDF and Chrome have it.
_OPEN_SIZE = 12.0
#: The height of a row, for letters of size 1. Chrome's is the same.
ROW_HEIGHT = 1.15
#: The rows chosen are white on this blue, as in Chrome.
_BLUE, _WHITE = "0 0.2 0.44", (1.0, 1.0, 1.0)


@dataclass(frozen=True)
class Chosen:
    """The rows chosen in a dropdown or a list, in the order of its rows. Empty when nothing is chosen."""

    rows: tuple[int, ...] = ()
    #: The code of each. A row alone would not do: another field of the same name can have other choices.
    codes: tuple[str, ...] = ()
    #: The first row a list shows, when the reader scrolled it. It is not part of the answer.
    top: int | None = field(default=None, compare=False)


@dataclass(frozen=True)
class Choices:
    """What a dropdown or a list offers, row by row."""

    #: What the reader sees.
    words: tuple[str, ...]
    #: What the file stores: the words again, for a choice with no code.
    codes: tuple[str, ...]
    #: Whether it takes several answers.
    several: bool = False
    #: Whether it takes an answer that is not among its choices.
    other_allowed: bool = False
    #: The first row a list shows.
    top: int = 0
    #: The size of a list's letters, in points.
    size: float = _OPEN_SIZE

    @property
    def coded(self) -> bool:
        """Whether any choice has a code of its own."""
        return self.codes != self.words

    def pick(self, rows: Iterable[int], top: int | None = None) -> Chosen:
        """The answer that ``rows`` make."""
        ordered = tuple(sorted(set(rows)))
        return Chosen(ordered, tuple(self.codes[row] for row in ordered), top)

    def find(self, text: str) -> int | None:
        """The row ``text`` stands for: the one with that code, or else with those words."""
        for texts in (self.codes, self.words):
            if text in texts:
                return texts.index(text)
        return None

    def answer(self, value: object) -> Chosen | str:
        """``value`` as an answer to this field: the rows it stands for here, or a text of its own."""
        if isinstance(value, Chosen):
            rows = [row if row < len(self.codes) and self.codes[row] == code else self.find(code)
                    for row, code in zip(value.rows, value.codes, strict=True)]
            return self.pick((row for row in rows if row is not None), value.top)
        text = "" if value is None else str(value)
        row = self.find(text)
        if row is None:
            return text or Chosen()
        return self.pick([row])

    def shown(self, answer: Chosen | str) -> tuple[str, ...]:
        """The words the page shows for ``answer``."""
        return (answer,) if isinstance(answer, str) else tuple(self.words[row] for row in answer.rows)


def choices_of(widget: fitz.Widget) -> Choices | None:
    """What ``widget`` offers, or None when it is not a dropdown or a list."""
    if widget.field_type not in CHOICE_TYPES:
        return None
    flags, own = widget.field_flags or 0, field_dictionary(widget)
    # PyMuPDF does not find the choices of a field shown in several places, which has them in the field around it.
    pairs = [(_text(_mupdf.pdf_array_get(one, 0)), _text(_mupdf.pdf_array_get(one, 1))) if _mupdf.pdf_is_array(one)
             else (_text(one), _text(one)) for one in _items(_inherited(own, "Opt"))]
    is_list = widget.field_type == PDF_WIDGET_TYPE_LISTBOX
    return Choices(
        words=tuple(words for _, words in pairs),
        codes=tuple(code for code, _ in pairs),
        several=is_list and bool(flags & PDF_CH_FIELD_IS_MULTI_SELECT),
        other_allowed=not is_list and bool(flags & PDF_CH_FIELD_IS_EDIT),
        top=max(0, _mupdf.pdf_to_int(_inherited(own, "TI"))),
        size=widget.text_fontsize or _OPEN_SIZE,
    )


def stored_answer(widget: fitz.Widget, choices: Choices) -> Chosen | str:
    """The answer the file has for ``widget``."""
    own = field_dictionary(widget)
    value = _inherited(own, "V")
    texts = [_text(one) for one in (_items(value) if _mupdf.pdf_is_array(value) else [value])
             if _mupdf.pdf_is_string(one)]
    # Two choices can have one code. The file then also says which rows are chosen.
    rows = [_mupdf.pdf_to_int(one) for one in _items(_inherited(own, "I"))]
    if rows and all(0 <= row < len(choices.codes) for row in rows) and [choices.codes[row] for row in rows] == texts:
        return choices.pick(rows)
    if len(texts) == 1:
        return choices.answer(texts[0])
    return choices.pick(row for row in map(choices.find, texts) if row is not None)


def fill_choice(widget: fitz.Widget, choices: Choices, value: object) -> None:
    """Make ``value`` the answer of ``widget``, a dropdown or a list, and draw it."""
    answer = choices.answer(value)
    if widget.field_type == PDF_WIDGET_TYPE_LISTBOX:
        chosen = answer if isinstance(answer, Chosen) else Chosen()
        _store(widget, chosen, several=choices.several)
        _draw_list(widget, choices, chosen)
    elif answer == Chosen():
        _store(widget, answer)
        delete_key(document_of(widget), widget.xref, "AP")  # so the box is drawn empty
    else:
        # MuPDF draws what the field holds. So it holds the words until they are drawn, and the code after that.
        words = choices.shown(answer)[0]
        widget.field_value = words
        widget.choice_values = None  # leave them as they are. PyMuPDF cannot write one with an empty code
        widget.update()
        mend_line(widget, words)
        _store(widget, answer)


def _store(widget: fitz.Widget, answer: Chosen | str, *, several: bool = False) -> None:
    """Write what the file stores for ``answer``: the codes, and the numbers of their rows."""
    # A field shown in several places keeps its answer in one: the dictionary with its name.
    own = field_dictionary(widget)
    while _mupdf.pdf_is_dict(_mupdf.pdf_dict_gets(own, "Parent")) and not _mupdf.pdf_is_string(
            _mupdf.pdf_dict_gets(own, "T")):
        own = _mupdf.pdf_dict_gets(own, "Parent")
    codes = (answer,) if isinstance(answer, str) else answer.codes
    rows = () if isinstance(answer, str) else answer.rows
    _put(own, "V", _array(own, map(_mupdf.pdf_new_text_string, codes)) if several and codes else
         _mupdf.pdf_new_text_string(codes[0]) if codes else None)
    _put(own, "I", _array(own, map(_mupdf.pdf_new_int, rows)) if rows else None)


# ---- drawing a list ----------------------------------------------------------------------------


def _first_row(choices: Choices, chosen: Chosen, shown: int) -> int:
    """The first row to draw, so that the answer shows. The list does not scroll when it shows already."""
    top = max(0, min(choices.top if chosen.top is None else chosen.top, len(choices.words) - shown))
    if chosen.rows and not any(top <= row < top + shown for row in chosen.rows):
        first = chosen.rows[0]
        top = first if first < top else first - shown + 1
    return top


def _draw_list(widget: fitz.Widget, choices: Choices, chosen: Chosen) -> None:
    """Draw the box of a list and its rows, those chosen in white on blue."""
    box, size, high = field_box(widget), choices.size, choices.size * ROW_HEIGHT
    shown = max(1.0, (box.height - 2 * box.edge) / high)  # the last row can show in part
    top = _first_row(choices, chosen, int(shown))
    pieces = [frame(widget, box)]
    for row in range(top, min(len(choices.words), top + math.ceil(shown))):
        bottom, marked = box.height - box.edge - (row - top + 1) * high, row in chosen.rows
        piece = line(widget, choices.words[row], box, bottom + high / 2, size, _WHITE if marked else None)
        band = f"{_BLUE} rg {box.edge:g} {bottom:.3f} {box.width - 2 * box.edge:g} {high:.3f} re f"
        pieces.append(replace(piece, under=band) if marked else piece)
    show(widget, box, pieces)
    document_of(widget).xref_set_key(widget.xref, "TI", str(top))


# ---- reading and writing a field's dictionary --------------------------------------------------


def _inherited(own: Any, key: str) -> Any:
    """What a field has under ``key``, or the nearest field around it that has one."""
    return _mupdf.pdf_dict_get_inheritable(own, _mupdf.pdf_new_name(key))


def _items(value: Any) -> Iterator[Any]:
    yield from (_mupdf.pdf_array_get(value, n) for n in range(_mupdf.pdf_array_len(value)))


def _text(value: Any) -> str:
    return str(_mupdf.pdf_to_text_string(value))


def _array(own: Any, items: Iterable[Any]) -> Any:
    made = _mupdf.pdf_new_array(_mupdf.pdf_get_bound_document(own), 1)
    for one in items:
        _mupdf.pdf_array_push(made, one)
    return made


def _put(own: Any, key: str, value: Any | None) -> None:
    if value is None:
        _mupdf.pdf_dict_dels(own, key)
    else:
        _mupdf.pdf_dict_puts(own, key, value)

