"""What a page uses from elsewhere in the file: its pictures, its shared drawings and its soft masks (M215.3).

A page uses each of these by a name, and a list of names says what the name stands for. Pages can share such a list, and
a list can name things that no page draws. So taking a picture off a page takes more than the page's instructions:
:func:`forget_undrawn`.

A shared drawing starts with the settings that hold on the page where it is drawn, such as the font and the space
between letters. MuPDF's filter gives it none of them, so :func:`used_by` says which ones a drawing takes over.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterator

_mupdf = fitz.mupdf
#: The words that a piece of a page can hold: replacement text, a picture's description, and the full form of an
#: abbreviation.
WORDS = ("ActualText", "Alt", "E")


def mask_of(state: Any) -> Any:
    """The drawing of the soft mask that a graphics ``state`` sets, or null."""
    return _mupdf.pdf_dict_gets(_mupdf.pdf_dict_gets(state, "SMask"), "G")


class Use:
    """One time that a page or a drawing uses a picture, a shared drawing or a soft mask. The page itself is one too."""

    def __init__(self, named: Any, *, is_mask: bool = False, is_picture: bool = False) -> None:
        #: What its name stands for: the picture, the drawing, or the graphics state that sets the soft mask.
        self.named = named
        self.is_mask = is_mask
        self.is_picture = is_picture
        #: The picture, the drawing, or the drawing of the soft mask.
        self.object = mask_of(named) if is_mask else named
        #: Which list its name is in, and the name.
        self.place: tuple[int, str] = (0, "")
        #: What a drawing uses in turn: first its soft masks, and then its shared drawings and pictures.
        self.inner: list[Use] = []
        #: The settings that a drawing takes over from around it: the operator, and what stands before it.
        self.takes: dict[str, tuple[Any, ...]] = {}
        #: The lists of names that a drawing uses. One with none of its own uses those around it.
        self.resources: Any = None

    @property
    def xref(self) -> int:
        """The number of the picture or the drawing."""
        return int(_mupdf.pdf_to_num(self.object))

    def every(self) -> Iterator[Use]:
        """This one, and all that is used in it."""
        yield self
        for use in self.inner:
            yield from use.every()


class _Reader(_mupdf.PdfProcessor2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Notes the name of each thing that some instructions draw, and whether they write letters."""

    def __init__(self) -> None:
        super().__init__()
        #: Whether it is a picture, whether it is a soft mask, and its name.
        self.found: list[tuple[bool, bool, str]] = []
        self.writes = False
        self._state = ""
        self._hook("Do_form", "Do_image", "BI", "gs_begin", "gs_SMask", "Tj", "TJ", "squote", "dquote")

    def _hook(self, *names: str) -> None:
        for name in names:
            getattr(self, "use_virtual_op_" + name)()

    def op_Do_form(self, _ctx: Any, name: str, _drawing: Any) -> None:
        self.found.append((False, False, name))

    def op_Do_image(self, _ctx: Any, name: str, _picture: Any) -> None:
        self.found.append((True, False, name))

    def op_BI(self, _ctx: Any, _picture: Any, _colours: str) -> None:
        self.writes = True

    def op_gs_begin(self, _ctx: Any, name: str, _state: Any) -> None:
        self._state = name

    def op_gs_SMask(self, _ctx: Any, mask: Any, *_how: Any) -> None:
        if mask:
            self.found.append((False, True, self._state))

    def op_Tj(self, *_text: Any) -> None:
        self.writes = True

    op_TJ = op_squote = op_dquote = op_Tj


class _Names(_Reader):
    """Notes every name that matters here: those of patterns, of fonts, and of what a file says about a piece too."""

    def __init__(self) -> None:
        super().__init__()
        self._more: set[tuple[str, str]] = set()
        self._hook("SC_pattern", "sc_pattern", "Tf", "BDC")

    def op_SC_pattern(self, _ctx: Any, name: str, *_colour: Any) -> None:
        self._more.add(("Pattern", name))

    op_sc_pattern = op_SC_pattern

    def op_Tf(self, _ctx: Any, name: str, *_font: Any) -> None:
        self._more.add(("Font", name))

    def op_BDC(self, _ctx: Any, _tag: str, about: Any, _read: Any) -> None:
        if _mupdf.ll_pdf_is_name(about):   # or it is written there
            self._more.add(("Properties", _mupdf.ll_pdf_to_name(about)))

    def names(self) -> set[tuple[str, str]]:
        """Each name, after the list that it is in."""
        return self._more | {("ExtGState" if is_mask else "XObject", name) for _picture, is_mask, name in self.found}


class _Settings(_Reader):
    """Notes the settings that hold at each drawing too, and which of those that held at the start are used."""

    _TEXT = ("Tf", "Tc", "Tw", "Tz", "Ts", "Tr")
    _LINE = ("w", "J", "j", "M")

    def __init__(self, held: dict[str, tuple[Any, ...]], resources: Any) -> None:
        super().__init__()
        self._now, self._own = dict(held), frozenset[str]()
        self._saved: list[tuple[dict[str, tuple[Any, ...]], frozenset[str]]] = []
        self._held, self._resources = held, resources
        self.takes: dict[str, tuple[Any, ...]] = {}
        #: The settings that hold at each of the things found, and which of them were set here.
        self.at: list[tuple[dict[str, tuple[Any, ...]], frozenset[str]]] = []
        self._fonts = _mupdf.pdf_dict_gets(resources, "Font")
        self._hook("q", "Q", "Tf", "Tc", "Tw", "Tz", "TL", "Ts", "Tr", "TD", "Tstar", "w", "J", "j", "M", "S", "s", "B",
                   "Bstar", "b", "bstar", "gs_end")

    def _set(self, key: str, *values: Any) -> None:
        self._now = {**self._now, key: values}
        self._own |= {key}

    def _uses(self, *keys: str) -> None:
        for key in keys:
            if key in self._held and key not in self._own:
                self.takes[key] = self._held[key]

    def op_Do_form(self, ctx: Any, name: str, drawing: Any) -> None:
        super().op_Do_form(ctx, name, drawing)
        self.at.append((self._now, self._own))

    def op_Do_image(self, ctx: Any, name: str, picture: Any) -> None:
        super().op_Do_image(ctx, name, picture)
        self.at.append((self._now, self._own))

    def op_gs_SMask(self, ctx: Any, mask: Any, *how: Any) -> None:
        super().op_gs_SMask(ctx, mask, *how)
        self.at += [(self._now, self._own)] * (len(self.found) - len(self.at))

    def op_gs_begin(self, ctx: Any, name: str, state: Any) -> None:
        super().op_gs_begin(ctx, name, state)
        lists = _mupdf.pdf_dict_gets(self._resources, "ExtGState")
        self._font_here = _mupdf.pdf_array_get(_mupdf.pdf_dict_gets(_mupdf.pdf_dict_gets(lists, name), "Font"), 0)

    def op_gs_end(self, _ctx: Any) -> None:
        self._font_here = None

    _font_here: Any = None

    def op_q(self, _ctx: Any) -> None:
        self._saved.append((self._now, self._own))

    def op_Q(self, _ctx: Any) -> None:
        if self._saved:
            self._now, self._own = self._saved.pop()

    def op_Tf(self, _ctx: Any, name: str, _font: Any, size: float) -> None:
        self._set("Tf", self._font_here or _mupdf.pdf_dict_gets(self._fonts, name), size)

    def op_TD(self, _ctx: Any, _across: float, down: float) -> None:
        self._set("TL", -down)

    def op_Tstar(self, _ctx: Any) -> None:
        self._uses("TL")

    def op_Tj(self, *text: Any) -> None:
        super().op_Tj(*text)
        self._uses(*self._TEXT)
        if self._now.get("Tr", (0,))[0] % 4 in (1, 2):   # the letters have an outline
            self._uses(*self._LINE)

    op_TJ = op_Tj

    def op_squote(self, *text: Any) -> None:
        self._uses("TL")
        self.op_Tj(*text)

    def op_dquote(self, _ctx: Any, words: float, letters: float, *text: Any) -> None:
        self._set("Tw", words)
        self._set("Tc", letters)
        self.op_squote(*text)

    def op_S(self, _ctx: Any) -> None:
        self._uses(*self._LINE)

    op_s = op_B = op_Bstar = op_b = op_bstar = op_S


def _setter(key: str) -> Callable[..., None]:
    """What to do for the instruction ``key``, which sets one number."""
    return lambda reader, _ctx, value: reader._set(key, value)


for _key in ("Tc", "Tw", "Tz", "TL", "Ts", "Tr", *_Settings._LINE):
    setattr(_Settings, f"op_{_key}", _setter(_key))


def _run(reader: _Reader, holder: Any, resources: Any) -> None:
    """Have ``reader`` read the instructions of ``holder``, a page or a drawing."""
    instructions = holder if _mupdf.pdf_is_stream(holder) else _mupdf.pdf_dict_gets(holder, "Contents")
    if not _mupdf.pdf_is_null(instructions):
        document = _mupdf.pdf_get_bound_document(holder)
        _mupdf.pdf_process_contents(reader, document, resources, instructions, _mupdf.FzCookie())
        _mupdf.pdf_close_processor(reader)


def used_by(holder: Any, *, settings: bool = False) -> Use:
    """What ``holder`` uses from elsewhere in the file, a page or a drawing: first its soft masks, and then its shared
    drawings and pictures. ``settings`` asks for the settings that each one takes over, which is slower."""
    top = Use(holder)
    top.resources = _mupdf.pdf_dict_get_inheritable(holder, _mupdf.pdf_new_name("Resources"))
    _look_in(top, (), {} if settings else None)
    return top


def _look_in(drawing: Use, inside: tuple[int, ...], held: dict[str, tuple[Any, ...]] | None) -> None:
    """Note what ``drawing`` uses. ``held`` are the settings around it, or ``None`` when nobody asks for them."""
    reader = _Reader() if held is None else _Settings(held, drawing.resources)
    _run(reader, drawing.object, drawing.resources)
    if isinstance(reader, _Settings):
        drawing.takes = reader.takes
    for n, (is_picture, is_mask, name) in enumerate(reader.found):
        names = _mupdf.pdf_dict_gets(drawing.resources, "ExtGState" if is_mask else "XObject")
        use = Use(_mupdf.pdf_dict_gets(names, name), is_mask=is_mask, is_picture=is_picture)
        use.place = place_of(names), name
        drawing.inner.append(use)
        if is_picture or use.xref in inside:
            continue
        own = _mupdf.pdf_dict_gets(use.object, "Resources")
        use.resources = drawing.resources if _mupdf.pdf_is_null(own) else own
        if not isinstance(reader, _Settings):
            _look_in(use, (*inside, use.xref), None)
            continue
        here, set_here = reader.at[n]
        _look_in(use, (*inside, use.xref), here)
        drawing.takes.update((key, value) for key, value in use.takes.items() if key not in set_here and key in here)
    drawing.inner.sort(key=lambda use: not use.is_mask)


def paints_things(pattern: Any) -> bool:
    """Does ``pattern`` draw letters or pictures? A gradient and a pattern of lines do not."""
    if _mupdf.pdf_to_int(_mupdf.pdf_dict_gets(pattern, "PatternType")) != 1:
        return False
    uses = list(used_by(pattern).every())
    return any(use.is_picture for use in uses) or any(_writes(use.object) for use in uses)


def _writes(drawing: Any) -> bool:
    """Do the instructions of ``drawing`` write letters, or hold a picture?"""
    reader = _Reader()
    _run(reader, drawing, _mupdf.pdf_dict_gets(drawing, "Resources"))
    return reader.writes


def forget_undrawn(doc: fitz.Document, xrefs: set[int]) -> dict[int, set[int]]:
    """Take each of ``xrefs``, pictures, drawings and patterns, off the lists of names of pages that do not draw it, and
    words that no piece of a page has any more. The file would keep them for the sake of those lists. Gives the pages
    that still draw each, counted from 0."""
    pdf = _mupdf.pdf_document_from_fz_document(doc.this)
    pages = [_mupdf.pdf_new_indirect(pdf, doc.page_xref(number), 0) for number in range(doc.page_count)]
    holders = [(number, holder) for number, page in enumerate(pages) for holder in (page, *_appearances(page))]
    lists: dict[int, Any] = {}
    seen: set[int] = set()
    for _number, holder in holders:
        _find_lists(_mupdf.pdf_dict_get_inheritable(holder, _mupdf.pdf_new_name("Resources")), xrefs, lists, seen)
    if not lists:
        return {}
    drawn: set[tuple[int, str]] = set()
    known: dict[tuple[int, int], set[_Drawn]] = {}
    pages_with: dict[int, set[int]] = {}
    for number, holder in holders:
        resources = _mupdf.pdf_dict_get_inheritable(holder, _mupdf.pdf_new_name("Resources"))
        for place, name, what in _drawn_in(holder, resources, known):
            drawn.add((place, name))
            if what in xrefs:
                pages_with.setdefault(what, set()).add(number)
    for place, names in lists.items():
        for name, what in list(entries(names)):
            if (xrefs & _numbers(what) or _has_words(what)) and (place, name) not in drawn:
                _mupdf.pdf_dict_dels(names, name)
    return pages_with


def place_of(thing: Any) -> int:
    """Which object of the file ``thing`` is, one without a number too. 0 for null."""
    return int(_mupdf.pdf_resolve_indirect(thing).m_internal or 0)


def _numbers(what: Any) -> set[int]:
    """The numbers of what a name stands for: a picture or a drawing, or the drawing of a soft mask."""
    return {int(_mupdf.pdf_to_num(what)), int(_mupdf.pdf_to_num(mask_of(what)))}


def _has_words(about: Any) -> bool:
    """Does ``about``, what a name in a list stands for, hold the words of a piece of a page?"""
    return any(_mupdf.pdf_is_string(_mupdf.pdf_dict_gets(about, key)) for key in WORDS)


def entries(names: Any) -> Iterator[tuple[str, Any]]:
    """Each name in a list of names, and what it stands for."""
    for n in range(_mupdf.pdf_dict_len(names)):
        yield _mupdf.pdf_to_name(_mupdf.pdf_dict_get_key(names, n)), _mupdf.pdf_dict_get_val(names, n)


def items_on_pages(doc: fitz.Document) -> set[int]:
    """The numbers of the comments, the form fields and the links that a page has."""
    pdf = _mupdf.pdf_document_from_fz_document(doc.this)
    lists = [_mupdf.pdf_dict_gets(_mupdf.pdf_new_indirect(pdf, doc.page_xref(number), 0), "Annots")
             for number in range(doc.page_count)]
    return {int(_mupdf.pdf_to_num(_mupdf.pdf_array_get(items, n)))
            for items in lists for n in range(_mupdf.pdf_array_len(items))}


def _appearances(page: Any) -> Iterator[Any]:
    """The drawings of the comments and the form fields on ``page``."""
    annotations = _mupdf.pdf_dict_gets(page, "Annots")
    for n in range(_mupdf.pdf_array_len(annotations)):
        for _how, drawing in entries(_mupdf.pdf_dict_gets(_mupdf.pdf_array_get(annotations, n), "AP")):
            states = [drawing] if _mupdf.pdf_is_stream(drawing) else [one for _name, one in entries(drawing)]
            yield from filter(_mupdf.pdf_is_stream, states)


#: Something that is drawn: the list its name is in, the name, and the number of what that stands for.
_Drawn = tuple[int, str, int]


def _drawn_in(holder: Any, resources: Any, known: dict[tuple[int, int], set[_Drawn]]) -> set[_Drawn]:
    """What the instructions of ``holder`` draw, and what is drawn in that. ``known`` has the instructions that have
    been read, each with its lists of names."""
    if (key := (place_of(holder), place_of(resources))) in known:
        return known[key]
    found = known[key] = set()   # noted first, because a broken file can have a drawing that draws itself
    reader = _Names()
    _run(reader, holder, resources)
    for which, name in reader.names():
        names = _mupdf.pdf_dict_gets(resources, which)
        if _mupdf.pdf_is_null(names):
            continue
        what = _drawing_of(which, _mupdf.pdf_dict_gets(names, name))
        found.add((place_of(names), name, int(_mupdf.pdf_to_num(what))))
        own = _mupdf.pdf_dict_gets(what, "Resources")
        lists = resources if _mupdf.pdf_is_null(own) else own
        if which == "Font":
            for _letter, drawing in entries(_mupdf.pdf_dict_gets(what, "CharProcs")):
                found |= _drawn_in(drawing, lists, known)
        elif _mupdf.pdf_is_stream(what) and _mupdf.pdf_to_name(_mupdf.pdf_dict_gets(what, "Subtype")) != "Image":
            found |= _drawn_in(what, lists, known)
    return found


def _drawing_of(which: str, what: Any) -> Any:
    """What a name draws that is in the list ``which`` and stands for ``what``."""
    return mask_of(what) if which == "ExtGState" else what


def _find_lists(resources: Any, xrefs: set[int], lists: dict[int, Any], seen: set[int]) -> None:
    """Add each list of names that has one of ``xrefs`` in it to ``lists``, from ``resources`` down."""
    for key in ("XObject", "ExtGState", "Pattern", "Font", "Properties"):
        names = _mupdf.pdf_dict_gets(resources, key)
        if not _mupdf.pdf_is_dict(names) or place_of(names) in seen:
            continue
        seen.add(place_of(names))
        for _name, what in entries(names):
            if xrefs & _numbers(what) or (key == "Properties" and _has_words(what)):
                lists[place_of(names)] = names
            _find_lists(_mupdf.pdf_dict_gets(_drawing_of(key, what), "Resources"), xrefs, lists, seen)
