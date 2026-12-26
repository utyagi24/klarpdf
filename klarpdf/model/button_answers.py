"""Radio buttons and tick boxes: what each stands for, and choosing one (M227.4).

Several buttons can be one field with one answer: a group of radio buttons, or the tick boxes Yes and No of one
question. Each has a **state**, the answer it stands for when it is chosen. PyMuPDF is not used to fill them in. It
chose the last button of a group whichever was asked for, and it drew each button again in a look of its own. It also
fails on a button the form has no drawing for.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pymupdf as fitz

from klarpdf.model.field_drawing import field_dictionary, named_dictionary
from klarpdf.model.pymupdf_constants import PDF_WIDGET_TYPE_CHECKBOX, PDF_WIDGET_TYPE_RADIOBUTTON

if TYPE_CHECKING:  # named in annotations only
    from typing import Any

_mupdf = fitz.mupdf

#: What a button shows when it is not chosen, in every form.
OFF = "Off"


def is_button(widget: fitz.Widget) -> bool:
    """Whether ``widget`` is a radio button or a tick box."""
    return widget.field_type in (PDF_WIDGET_TYPE_CHECKBOX, PDF_WIDGET_TYPE_RADIOBUTTON)


def states_of(widget: fitz.Widget) -> tuple[str, ...]:
    """What a button can show: first the answer it stands for, then the rest. Empty for a field of another kind.

    A form draws a button for each state, and again for each while it is pressed. The two lists disagree in practice:
    the SSA-3's tick boxes have "1" in the first and "1" and "Off" in the second. So both are read. A save changes their
    order in the file, so they are sorted here (TC-002).
    """
    if not is_button(widget):
        return ()
    names, stands_for = {_text(key) for key in _drawn(widget)}, on_state(widget)
    first = [] if stands_for is None else [stands_for]
    return tuple(first + sorted(names - set(first)))


def on_state(widget: fitz.Widget) -> str | None:
    """The answer a button stands for, or None where the form does not say it."""
    key = _on_key(widget) if is_button(widget) else None
    return None if key is None else _text(key)


def shown_state(widget: fitz.Widget) -> str:
    """The state a button shows now."""
    shown = _mupdf.pdf_dict_gets(field_dictionary(widget), "AS")
    return _text(shown) if _mupdf.pdf_is_name(shown) else OFF


def fill_button(widget: fitz.Widget, value: object) -> None:
    """Choose ``widget`` when ``value`` is the answer it stands for, or True. Any other value empties it.

    The form's own drawings stay. A form without any gets PyMuPDF's.
    """
    key, empty = _on_key(widget), value in (None, "", OFF, False)
    if key is None:
        widget.field_value = not empty
        widget.update()
        return
    own, named, off = field_dictionary(widget), named_dictionary(widget), _mupdf.pdf_new_name(OFF)
    chosen = value is True or value == _text(key)
    _mupdf.pdf_dict_puts(own, "AS", key if chosen else off)
    if chosen:
        _mupdf.pdf_dict_puts(named, "V", key)
    elif empty:  # and with another answer, its own button writes it
        _mupdf.pdf_dict_puts(named, "V", off)
    if _mupdf.pdf_to_num(own) != _mupdf.pdf_to_num(named):
        _mupdf.pdf_dict_dels(own, "V")


def _drawn(widget: fitz.Widget) -> list[Any]:
    """The names under which the form draws a button, as MuPDF's objects."""
    keys = []
    for looks in ("AP/N", "AP/D"):
        drawings = _mupdf.pdf_dict_getp(field_dictionary(widget), looks)
        if _mupdf.pdf_is_dict(drawings) and not _mupdf.pdf_is_stream(drawings):
            keys += [_mupdf.pdf_dict_get_key(drawings, n) for n in range(_mupdf.pdf_dict_len(drawings))]
    return keys


def _on_key(widget: fitz.Widget) -> Any:
    return next((key for key in _drawn(widget) if _text(key) != OFF), None)


def _text(name: Any) -> str:
    """A name as text. A file can write it in UTF-8 or in one byte for each letter."""
    raw = _mupdf.pdf_to_name(name).encode("utf-8", "surrogateescape")
    try:
        return str(raw.decode("utf-8"))
    except UnicodeDecodeError:
        return str(raw.decode("latin-1"))
