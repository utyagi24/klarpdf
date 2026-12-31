"""What a redacted file shows and holds, for the Redaction cases of the app and of the bridge (M216).

The top of ``cases/REDACT.md`` says what to see after every case: each mark is a solid black shape, and everything
else on the page looks as it did. The file is read and drawn with PyMuPDF, and not through KlarPDF's own code.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import pymupdf as fitz

from functional_tests.letters import Shape, letters_on, opened, plain
from functional_tests.redact_expected import REMOVALS, Removal

#: How much a pixel may differ, of 255. The edge of a letter can come out a little lighter.
_A_LITTLE = 24

#: How far beside a mark a letter of ordinary text can reach that the mark takes away, in points.
_BESIDE = 6

#: The black shape in a case's text.
BAR = "\N{LOWER SEVEN EIGHTHS BLOCK}"


def wrong_in(removal: Removal, before: Path, after: Path, marks: Mapping[int, Sequence[Shape]]) -> list[str]:
    """How the file ``after`` differs from what the case says, a line for each. ``marks`` are the shapes of the marks
    on each page, counting from 1, in points on the unturned page."""
    wrong = []
    with fitz.open(before) as old, fitz.open(after) as new:
        text = [plain(page.get_text()) for page in new.pages()]
        for number, words in removal.reads:
            if plain(words.replace(BAR, "")) not in text[number - 1]:
                wrong.append(f"page {number} does not read {words!r}")
        wrong += [f"page {number} still reads {words!r}" for words in removal.gone
                  for number, on_page in enumerate(text, start=1) if plain(words) in on_page]
        for number in range(1, len(old) + 1) if removal.rest_looks_the_same else ():
            changed = changed_beside(old[number - 1], new[number - 1], marks.get(number, ()))
            if changed is not None:
                wrong.append(f"page {number} looks different beside the marks, at {_whole(changed)}")
        for number, shapes in marks.items():
            page = new[number - 1]
            if not all(_all_black(page, shape) for shape in shapes):
                wrong.append(f"a mark on page {number} is not all black")
    return wrong


def check_the_rest(name: str, removal: Removal, before: Path, after: Path) -> None:
    """What the case ``name`` says of the new file besides, such as a part of the file that has to be gone."""
    first = removal is REMOVALS[name][0]
    if name == "REDACT-13":
        with fitz.open(after) as doc:
            fields = {field.field_name for page in doc.pages() for field in page.widgets()}
        assert "claimant" not in fields and "address" in fields, "only the field under the mark is ordinary text now"
    elif name == "REDACT-19":
        for page in (1, 2, 3, 4) if first else (2,):
            picture_change(before, after, page)
    elif name in ("REDACT-18", "REDACT-21") and removal.regions:
        page, box = removal.regions[0]
        changed = picture_change(before, after, page)
        assert changed in fitz.Rect(box) + (-1, -1, 1, 1), f"the picture changed at {changed}"
    if name == "REDACT-20" and not first:
        assert drawings_stored(after) == 2, "the header, and the drawing it is in, are there once each"
    if name == "REDACT-21":
        with fitz.open(after) as doc:
            assert doc.xref_get_key(doc[1].xref, "Thumb")[0] == "null", "the small picture of page 2 is still there"
        assert b"Exif" not in every_part(after)
    if name == "REDACT-23":
        gone = (b"PAGEWORD", b"LINKWORD", b"VIDEOWORD", b"EARLIERWORD", b"UNUSEDWORD")
        assert not [word for word in gone if word in every_part(after) + after.read_bytes()]
        with fitz.open(after) as doc:
            assert not doc[0].get_links() and not list(doc[1].annots())
    if name == "REDACT-28":
        held = every_part(after).lower()
        assert b"edda.varn" not in held and b"edda.varn".hex().encode() not in held
        with fitz.open(after) as doc:
            assert doc.get_sigflags() == -1, "the file still says that it is signed"
    if name == "REDACT-30":
        assert set(colours_of(after, 1, "Ask Mr Holm")) == {0xFFFF00}
        assert set(colours_of(after, 1, "the advice of a lawyer")) == {0xFFFFFF}
        with fitz.open(after) as doc:
            assert doc[0].get_text().count("WITHHELD") == 32


def corners(box: fitz.Rect) -> list[tuple[float, float]]:
    return [(box.x0, box.y0), (box.x1, box.y0), (box.x1, box.y1), (box.x0, box.y1)]


def _all_black(page: fitz.Page, shape: Shape) -> bool:
    """Whether the page is black all over ``shape``, but for a thin edge."""
    picture = page.get_pixmap(matrix=fitz.Matrix(3, 3), colorspace=fitz.csGRAY)
    corners = [fitz.Point(corner) * page.rotation_matrix * 3 for corner in shape]
    assert len(corners) == 4, f"a mark has {len(corners)} corners"
    a, b, c, d = corners
    if min(abs(b - a), abs(d - a)) < 3:
        return True   # less than a point: for letters with no size
    for i in range(1, 20):
        for j in range(1, 6):
            along, down = i / 20, j / 6
            top, foot = a + (b - a) * along, d + (c - d) * along
            at = top + (foot - top) * down
            if (0 <= at.x < picture.width and 0 <= at.y < picture.height
                    and picture.pixel(int(at.x), int(at.y))[0] > _A_LITTLE):
                return False
    return True


def changed_beside(old: fitz.Page, new: fitz.Page, marks: Sequence[Shape]) -> fitz.Rect | None:
    """The box around all that looks different on the page now, leaving out the boxes around the marks and a few points
    beside them. A letter goes as a whole, also where a part of it is beside the mark."""
    pictures = []
    for page in (old, new):
        fitz.TOOLS.store_shrink(100)   # or MuPDF uses a picture again that it prepared for another size
        pictures.append(page.get_pixmap(colorspace=fitz.csGRAY))
    for shape in marks:
        around = fitz.Rect(min(x for x, _y in shape), min(y for _x, y in shape),
                           max(x for x, _y in shape), max(y for _x, y in shape))
        around = around * old.rotation_matrix + (-_BESIDE, -_BESIDE, _BESIDE, _BESIDE)
        for picture in pictures:
            picture.set_rect(around.irect & picture.irect, (0,))
    return _difference(*pictures)


def _difference(old: fitz.Pixmap, new: fitz.Pixmap) -> fitz.Rect | None:
    """The box around the pixels that differ, or None. Both pictures have one value for each pixel."""
    assert (old.width, old.height) == (new.width, new.height), "the two pictures have different sizes"
    one, other = old.samples, new.samples
    if one == other:
        return None
    changed = [n for n, (a, b) in enumerate(zip(one, other, strict=True)) if abs(a - b) > _A_LITTLE]
    if not changed:
        return None
    across, down = [n % old.stride for n in changed], [n // old.stride for n in changed]
    return fitz.Rect(min(across), min(down), max(across) + 1, max(down) + 1)


def picture_change(before: Path, after: Path, page: int) -> fitz.Rect:
    """Copy the largest picture of a page out of both files, and compare the two. Gives the box around what changed, in
    points on the page. All of that box has to be blank now."""
    pictures, place = [], fitz.Rect()
    for path in (before, after):
        with fitz.open(path) as doc:
            shown = max(doc[page - 1].get_image_info(xrefs=True), key=lambda one: abs(fitz.Rect(one["bbox"])))
            place = fitz.Rect(shown["bbox"])
            pictures.append(fitz.Pixmap(fitz.csGRAY, fitz.Pixmap(doc, shown["xref"])))
    changed = _difference(*pictures)
    assert changed is not None, f"the picture on page {page} is as it was"
    old, new = pictures
    inside = {new.pixel(x, y)[0] for x in range(int(changed.x0) + 2, int(changed.x1) - 2)
              for y in range(int(changed.y0) + 2, int(changed.y1) - 2)}
    assert len(inside) == 1, f"the picture on page {page} is not blank under the mark"
    return changed * fitz.Matrix(place.width / old.width, 0, 0, place.height / old.height, place.x0, place.y0)


def black_all_over(path: Path, page: int, box: Sequence[float]) -> bool:
    """Whether every point inside a box on the page is black, but for a thin edge."""
    with fitz.open(path) as doc:
        sheet = doc[page - 1]
        picture = sheet.get_pixmap(clip=fitz.Rect(box) * sheet.rotation_matrix + (1, 1, -1, -1), colorspace=fitz.csGRAY,
                                   dpi=144)
    return max(picture.samples) <= _A_LITTLE


def every_part(path: Path) -> bytes:
    """All that the file holds, as a program for repairing PDFs shows it: every object, and every stream unpacked."""
    with opened(path) as doc:
        return b"".join(doc.xref_object(n).encode() + (doc.xref_stream(n) or b"" if doc.xref_is_stream(n) else b"")
                        for n in range(1, doc.xref_length()))


def holds(path: Path, words: str) -> bool:
    """Whether any part of the file holds ``words``, or a page draws them, also where they do not show."""
    with opened(path) as doc:
        pages = range(1, len(doc) + 1)
    held = (every_part(path) + path.read_bytes()).lower()
    written = (words.encode(), words.encode("utf-16-be"))
    return (any(one.lower() in held or one.hex().encode() in held for one in written)
            or any(plain(words) in letters_on(path, page) for page in pages))


def with_layers(path: Path, page: int, *, off: str, on: str | None = None) -> str:
    """What a page reads with one layer turned off, and one turned on."""
    with fitz.open(path) as doc:
        layers = {layer["name"]: xref for xref, layer in doc.get_ocgs().items()}
        doc.set_layer(-1, on=[layers[on]] if on else [], off=[layers[off]])
        with fitz.open(stream=doc.tobytes()) as turned:   # PyMuPDF reads which layers are on when it opens a file
            return plain(turned[page - 1].get_text())


def drawings_stored(path: Path) -> int:
    """How many shared drawings the pages show, each counted once."""
    with fitz.open(path) as doc:
        return len({shared[0] for page in doc.pages() for shared in page.get_xobjects()})


def colours_of(path: Path, page: int, words: str) -> list[int]:
    """The colour of each piece of text on the page that holds ``words``, as one number, such as 0xFFFFFF for white."""
    with fitz.open(path) as doc:
        blocks = doc[page - 1].get_text("dict")["blocks"]
    return [span["color"] for block in blocks for line in block.get("lines", []) for span in line["spans"]
            if words in span["text"]]


def _whole(box: fitz.Rect) -> tuple[int, ...]:
    return tuple(round(edge) for edge in box)
