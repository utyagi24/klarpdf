"""Blanks areas of a picture that a file stores, in a copy of it (M215.3).

A redaction clears the picture's own data under a mark, and not only the page above it. The rest of the picture stays
as it was: the samples are changed where they are, and nothing is drawn again (``docs/redaction-scope.md``, row
``images``). The copy has the same area blank in its mask and in every other version of the picture, such as one for
printing. It leaves out what the file says about the picture, such as where a photograph was taken. A photograph's own
file keeps that inside the picture, with a small preview, so a photograph is stored as plain samples.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterator, Sequence

    from klarpdf.model.tuples import Point, Quad

    #: The points of a picture that go, for some areas, a width and a height.
    _Going = Callable[[Sequence[Quad], int, int], Iterator[tuple[int, int]]]

_mupdf = fitz.mupdf
#: What a copy keeps of the picture's dictionary: how to read its samples, how to draw them, and in which layer.
_KEPT = ("ColorSpace", "BitsPerComponent", "ImageMask", "Decode", "Interpolate", "Intent", "Matte", "OC",
         "StructParent")
#: An area that ends this close to the edge of a sample does not reach into the next one.
_EDGE = 1e-3


def blanked(doc: fitz.Document, xref: int, areas: Sequence[Quad], *, outside: bool = False) -> int:
    """The number of a copy of the picture ``xref`` that is blank in ``areas``.

    The areas are on the picture's own square, from (0, 0) at its bottom left to (1, 1), as a file places pictures. With
    ``outside``, the picture stays in the areas, and is blank everywhere else (M219.2)."""
    return _copy(doc, xref, _outside if outside else _under, areas, set())


def holds_something(doc: fitz.Document, xref: int, areas: Sequence[Quad]) -> bool:
    """Has the picture ``xref``, or its mask, more than one flat colour outside ``areas``? One that is blank there has
    not (M219.2)."""
    picture = _picture(doc, xref)
    width, height, bits, samples = _samples(doc, xref, picture, _kept(doc, xref))
    row, colours = (width * bits + 7) // 8, set()
    for start, end in _outside(areas, width, height):
        number, first = divmod(start, width)
        points = end - start
        whole = int.from_bytes(samples[number * row:(number + 1) * row], "big")
        here = whole >> 8 * row - (first + points) * bits & (1 << points * bits) - 1
        colour = here >> (points - 1) * bits
        colours.add(colour)
        if len(colours) > 1 or here != colour * (((1 << points * bits) - 1) // ((1 << bits) - 1)):
            return True
    masks = [int(_mupdf.pdf_to_num(_mupdf.pdf_dict_gets(picture, key))) for key in ("SMask", "Mask")]
    return any(holds_something(doc, mask, areas) for mask in masks if mask and mask != xref)


def _picture(doc: fitz.Document, xref: int) -> Any:
    return _mupdf.pdf_new_indirect(_mupdf.pdf_document_from_fz_document(doc.this), xref, 0)


def _kept(doc: fitz.Document, xref: int) -> dict[str, str]:
    return {key: value for key in _KEPT if (value := doc.xref_get_key(xref, key)[1]) != "null"}


def _copy(doc: fitz.Document, xref: int, going: _Going, areas: Sequence[Quad], seen: set[int]) -> int:
    seen.add(xref)
    picture, kept = _picture(doc, xref), _kept(doc, xref)
    width, height, bits, samples = _samples(doc, xref, picture, kept)
    for start, end in going(areas, width, height):
        _clear(samples, start * bits, end * bits, width * bits)
    for key in ("SMask", "Mask"):
        mask = _mupdf.pdf_dict_gets(picture, key)
        if _mupdf.pdf_is_array(mask):   # the colours that are not drawn
            kept[key] = doc.xref_get_key(xref, key)[1]
        elif (number := _mupdf.pdf_to_num(mask)) and number not in seen:
            kept[key] = f"{_copy(doc, number, going, areas, seen)} 0 R"
    others = _mupdf.pdf_dict_gets(picture, "Alternates")
    versions = []
    for n in range(_mupdf.pdf_array_len(others)):
        other = _mupdf.pdf_array_get(others, n)
        number = _mupdf.pdf_to_num(_mupdf.pdf_dict_gets(other, "Image"))
        if number and number not in seen:
            printed = "true" if _mupdf.pdf_to_bool(_mupdf.pdf_dict_gets(other, "DefaultForPrinting")) else "false"
            copy = _copy(doc, number, going, areas, seen)
            versions.append(f"<</Image {copy} 0 R/DefaultForPrinting {printed}>>")
    if versions:
        kept["Alternates"] = f"[{''.join(versions)}]"
    new = int(doc.get_new_xref())
    entries = "".join(f"/{key} {value}" for key, value in kept.items())
    doc.update_object(new, f"<</Type/XObject/Subtype/Image/Width {width}/Height {height}{entries}>>")
    doc.update_stream(new, bytes(samples))
    return new


def _samples(doc: fitz.Document, xref: int, picture: Any, kept: dict[str, str]) -> tuple[int, int, int, bytearray]:
    """The width and height of a picture, the bits each of its points takes, and its samples row by row. ``kept`` gets
    the new way to read them, where that changes."""
    width, height = (_mupdf.pdf_to_int(_mupdf.pdf_dict_gets(picture, key)) for key in ("Width", "Height"))
    packed = doc.xref_get_key(xref, "Filter")[1]
    if "JPXDecode" not in packed:
        samples = bytearray(doc.xref_stream(xref) or b"")
        bits = 1 if kept.get("ImageMask") == "true" else int(kept["BitsPerComponent"]) * _colours(picture)
        needed = (width * bits + 7) // 8 * height
        samples.extend(bytes(max(0, needed - len(samples))))   # a file can store fewer rows than it says
        return width, height, bits, samples[:needed]
    drawn = fitz.Pixmap(doc, xref)
    if drawn.alpha:
        drawn = fitz.Pixmap(drawn, 0)
    if "ColorSpace" not in kept or _colours(picture) != drawn.n:   # the samples are in colours of their own
        if drawn.n not in (1, 3, 4):
            drawn = fitz.Pixmap(fitz.csRGB, drawn)
        kept["ColorSpace"] = {1: "/DeviceGray", 3: "/DeviceRGB", 4: "/DeviceCMYK"}[drawn.n]
    kept.pop("Decode", None)
    kept["BitsPerComponent"] = "8"
    return drawn.width, drawn.height, 8 * drawn.n, bytearray(drawn.samples)


def _colours(picture: Any) -> int:
    """How many samples each point of a picture has."""
    colours = _mupdf.pdf_dict_gets(picture, "ColorSpace")
    if _mupdf.pdf_is_null(colours):   # a mask
        return 1
    return int(_mupdf.fz_colorspace_n(_mupdf.pdf_load_colorspace(colours)))


def _under(areas: Sequence[Quad], width: int, height: int) -> Iterator[tuple[int, int]]:
    """The points of a picture that any part of ``areas`` lies on: the first and the end of each run of them, counted
    row by row from the top."""
    for area in areas:
        ul, ur, ll, lr = ((x * width, (1 - y) * height) for x, y in area)
        corners = (ul, ur, lr, ll)
        rows = [y for _x, y in corners]
        for row in range(max(0, math.floor(min(rows) + _EDGE)), min(height, math.ceil(max(rows) - _EDGE))):
            across = list(_across(corners, row, row + 1))
            first = max(0, math.floor(min(across) + _EDGE))
            end = min(width, math.ceil(max(across) - _EDGE))
            if first < end:
                yield row * width + first, row * width + end


def _outside(areas: Sequence[Quad], width: int, height: int) -> Iterator[tuple[int, int]]:
    """The points of a picture that no part of ``areas`` lies on, as :func:`_under` gives the others."""
    under: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for start, end in _under(areas, width, height):
        under[start // width].append((start, end))
    for row in range(height):
        at = row * width
        for start, end in sorted(under[row]):
            if at < start:
                yield at, start
            at = max(at, end)
        if at < (row + 1) * width:
            yield at, (row + 1) * width


def _across(corners: Sequence[Point], top: float, bottom: float) -> Iterator[float]:
    """Where the shape with these ``corners`` is, from left to right, between two heights."""
    for (x0, y0), (x1, y1) in zip(corners, (*corners[1:], corners[0]), strict=True):
        for x, y in ((x0, y0), (x1, y1)):
            if top <= y <= bottom:
                yield x
        for height in (top, bottom):
            if min(y0, y1) < height < max(y0, y1):
                yield x0 + (x1 - x0) * (height - y0) / (y1 - y0)


def _clear(samples: bytearray, start: int, end: int, row: int) -> None:
    """Set the bits from ``start`` to ``end`` to zero. Each row has ``row`` bits, and starts on a new byte."""
    number, start = divmod(start, row)
    end -= number * row
    begins = number * ((row + 7) // 8)
    first, last = begins + start // 8, begins + (end - 1) // 8
    head, tail = 0xFF00 >> start % 8 & 0xFF, 0xFF >> (end - 1) % 8 + 1
    if first == last:
        samples[first] &= head | tail
        return
    samples[first] &= head
    samples[last] &= tail
    samples[first + 1:last] = bytes(last - first - 1)
