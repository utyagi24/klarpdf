"""What a form field holds, shown or not (M214).

A field keeps more than its page shows: an answer too long for its box, the choices not made, the code a form stores
for a choice, and the default answer. Find and Redact reports a match in what does not show, and advises to flatten the
field (``docs/redaction-scope.md``, rows ``field-filled``, ``field-blank`` and ``field-hidden``).

The name of a field and its tip are left out. They say what the form asks for, and not what somebody entered.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple
from xml.etree import ElementTree

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

_mupdf = fitz.mupdf


class FieldTexts(NamedTuple):
    """The texts of one field, each once."""

    #: The field's full name: the names of the fields around it, and its own.
    name: str
    #: Its answer, as stored, and any copy of it with its formatting.
    answers: tuple[str, ...]
    #: Its choices, the codes stored for them, and its default answer.
    others: tuple[str, ...]


def field_texts(field: Any) -> FieldTexts:
    """The texts of ``field``, MuPDF's dictionary of a form field."""
    choices = [text for one in _items(_inherited(field, "Opt")) for text in _texts(one)]
    states = _mupdf.pdf_dict_getp(field, "AP/N")   # a tick box and a round button have a picture for each state
    if _mupdf.pdf_to_name(_inherited(field, "FT")) == "Btn" and _mupdf.pdf_is_dict(states):
        names = [_mupdf.pdf_to_name(_mupdf.pdf_dict_get_key(states, n)) for n in range(_mupdf.pdf_dict_len(states))]
        choices += [name for name in names if name != "Off"]
    others = _once([*choices, *_texts(_inherited(field, "DV"))])
    answers = _texts(_inherited(field, "V"))
    rich = [plain_text(text) for text in _texts(_inherited(field, "RV"))]
    return FieldTexts(_mupdf.pdf_load_field_name(field), _once([*answers, *rich]), others)


def plain_text(rich: str) -> str:
    """The text of a formatted copy, which is stored as XHTML. As it is, when it cannot be read as that.

    Of the elements it can have, only a paragraph ends a line (ISO 32000-1, table 225). The others can be inside a word.
    """
    try:
        body = ElementTree.fromstring(rich)
    except ElementTree.ParseError:
        return rich
    for one in body.iter("{http://www.w3.org/1999/xhtml}p"):
        one.tail = " " + (one.tail or "")
    return " ".join("".join(body.itertext()).split())


def _inherited(field: Any, key: str) -> Any:
    """What ``field`` has under ``key``, or the nearest field around it that has one."""
    return _mupdf.pdf_dict_get_inheritable(field, _mupdf.pdf_new_name(key))


def _items(value: Any) -> Iterator[Any]:
    if _mupdf.pdf_is_array(value):
        yield from (_mupdf.pdf_array_get(value, n) for n in range(_mupdf.pdf_array_len(value)))


def _texts(value: Any) -> list[str]:
    """The texts in ``value``: a string, a stream or a name, or a list of those."""
    if _mupdf.pdf_is_array(value):
        return [text for one in _items(value) for text in _texts(one)]
    if _mupdf.pdf_is_name(value):
        return [_mupdf.pdf_to_name(value)]
    if _mupdf.pdf_is_stream(value):
        return [_mupdf.pdf_load_stream_or_string_as_utf8(value)]
    return [_mupdf.pdf_to_text_string(value)] if _mupdf.pdf_is_string(value) else []


def _once(texts: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(text for text in texts if text.strip()))
