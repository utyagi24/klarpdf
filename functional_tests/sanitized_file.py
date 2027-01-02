"""What a sanitized file shows and holds, for the Sanitize cases of the app and of the bridge (M219).

The top of ``cases/SANITIZE.md`` says what to see after every case: each page looks as it did but for the icons of
sticky notes, the paperclips and the still pictures of videos, and what the case does not name is still there. The file
is read and drawn with PyMuPDF, and not through KlarPDF's own code. ``other_readers.py`` reads its pictures, its links,
its layers, its tags and its signatures with other programs.
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from collections.abc import Collection, Iterator
from pathlib import Path

import pymupdf as fitz

from functional_tests import other_readers, saved_file
from functional_tests.letters import opened, plain
from functional_tests.redacted_file import changed_beside, corners, holds, with_layers
from functional_tests.sanitize_expected import (
    BOOKMARKS,
    COMMENTS,
    FIELD_SCRIPTS,
    FILE_LINKS,
    FILES,
    FORM_DATA,
    MEDIA,
    PROPERTIES,
    WEB_LINKS,
    Sanitizing,
)

#: The kinds of item that go as a whole, with what they show, by the PDF's own names.
_ICONS = {COMMENTS: ("Text",), FILES: ("FileAttachment",), MEDIA: ("Screen", "Movie", "RichMedia", "Sound", "3D")}
#: How much a picture may differ, of 255, where it is as it was.
_A_LITTLE = 24


def wrong_in(one: Sanitizing, before: Path, after: Path, goes: Collection[str]) -> list[str]:
    """How the file ``after`` differs from what the case says, a line for each. ``goes`` are the kinds removed."""
    wrong = []
    icons = {name for kind, names in _ICONS.items() if kind in goes for name in names}
    with opened(before) as old, opened(after) as new:
        assert len(old) == len(new), f"the new file has {len(new)} pages, not {len(old)}"
        text = [plain(page.get_text()) for page in new.pages()]
        for number, (was, now) in enumerate(zip(old.pages(), new.pages(), strict=True), start=1):
            changed = changed_beside(was, now, [corners(mark.rect) for mark in was.annots() if mark.type[1] in icons])
            if changed is not None:
                wrong.append(f"page {number} looks different at {changed}")
        right = Counter(kind for kind in _items(old) if kind not in icons)
        right.subtract(one.items_gone)
        if (left := Counter(_items(new))) != +right:
            wrong.append(f"the new file has {dict(left)}, not {dict(+right)}")
        if COMMENTS in goes:
            wrong += [f"page {page.number + 1}: {said}" for page in new.pages() for said in _said(page)]
        has_bookmarks = [bool(doc.get_toc()) for doc in (old, new)]
        if PROPERTIES in goes and (details := {key: new.metadata[key] for key in _DETAILS if new.metadata[key]}):
            wrong.append(f"the file's details say {details}")
    if has_bookmarks[1] != (has_bookmarks[0] and BOOKMARKS not in goes):
        wrong.append(f"whether the file has bookmarks: {has_bookmarks[1]}")
    wrong += _wrong_links(before, after, goes)
    if other_readers.attached_files(after) != ([] if FILES in goes else other_readers.attached_files(before)):
        wrong.append(f"the attached files are {other_readers.attached_files(after)}")
    wrong += [f"page {number} does not read {words!r}" for number, words in one.reads
              if plain(words) not in text[number - 1]]
    return wrong + [f"the file still holds {words}" for words in one.gone if holds(after, words)] + [
        f"the file does not hold {words}" for words in one.held if not holds(after, words)]


_DETAILS = ("title", "author", "subject", "keywords", "creator", "producer")


def _items(doc: fitz.Document) -> Iterator[str]:
    """The kind of each field and annotation, whether it shows or not."""
    for page in doc.pages():
        for xref, _kind, _name in page.annot_xrefs():
            name = doc.xref_get_key(xref, "Subtype")[1][1:]
            if name not in ("Link", "Popup"):
                yield name


def _said(page: fitz.Page) -> Iterator[str]:
    """What the annotations on a page say that nobody sees: a note, an author or a date. A text box keeps a copy of its
    text, and the page draws the same text."""
    doc, drawn = page.parent, plain(page.get_text(clip=fitz.INFINITE_RECT(), flags=0))
    for xref, _kind, _name in page.annot_xrefs():
        kind = doc.xref_get_key(xref, "Subtype")[1][1:]
        if kind in ("Link", "Popup", "Widget", *(name for names in _ICONS.values() for name in names)):
            continue
        for key in ("Contents", "T", "CreationDate", "M"):
            said = doc.xref_get_key(xref, key)[1]
            if said not in ("null", "") and not (key == "Contents" and kind == "FreeText" and plain(said) in drawn):
                yield f"a {kind} has {key} {said!r}"


def _wrong_links(before: Path, after: Path, goes: Collection[str]) -> list[str]:
    def stays(goes_to: str) -> bool:
        if goes_to.startswith("page "):
            return True
        return (FILE_LINKS if goes_to.startswith("file") else WEB_LINKS) not in goes

    was, now = other_readers.links(before), other_readers.links(after)
    right = [[one for one in page if stays(one)] for page in was]
    return [] if now == right else [f"the links go to {now}, not {right}"]


# ---- what one case says besides ---------------------------------------------------------------------


def check_the_rest(name: str, one: Sanitizing, before: Path, after: Path, goes: Collection[str]) -> None:
    """What the case ``name`` says of the new file besides."""
    if name == "SANITIZE-01":
        assert _is_bare_outside(after, 1), "something is drawn outside the part of page 1 that shows"
    elif name == "SANITIZE-02" and one.pdf == "whole-file.pdf":
        with fitz.open(before) as doc:
            [video] = [mark.rect for mark in doc[1].annots()]
        with fitz.open(after) as doc:
            assert set(doc[1].get_pixmap(clip=video).samples) == {255}, "the place of the video is not empty"
    elif name == "SANITIZE-05":
        with fitz.open(after) as doc:
            text = doc[0].get_text()
        assert "SPACEWORD" in text, "SPACEWORD does not read as 9 letters"
        assert not [c for c in text if unicodedata.category(c) == "Cf"], "page 1 still has an invisible character"
    elif name == "SANITIZE-07":
        _check_pictures(before, after)
    elif name == "SANITIZE-09":
        runs = {field: "AA" for field in ("total", "start") if FIELD_SCRIPTS not in goes}
        assert _what_fields_run(after) == runs, "the wrong fields run something"
    elif name == "SANITIZE-10":
        assert FORM_DATA in goes and _choices(after, "illness") == ["CHOSENWORD", "OTHERWORD"]
    elif name == "SANITIZE-11":
        assert other_readers.layers(after) == ["Street names", "Screen only"]
        assert "ONWORD" not in with_layers(after, 1, off="Street names")
    elif name == "SANITIZE-12" and one.pdf == "inspection.pdf":
        _check_tags(before, after)
    elif name == "SANITIZE-15":
        assert (other_readers.signatures(before), other_readers.signatures(after)) == (1, 0)
        for words in (b"Exif", b"/Thumb", b"/Alternates"):
            assert (words in _all_of(before), words in _all_of(after)) == (True, False), words
        [was], [now] = other_readers.pictures(before, 2), other_readers.pictures(after, 2)
        assert not _differs(was, now, was.place), "the photograph looks different"
        assert holds(after, "The trawler Corvina, LM 417, beside the fish quay")
    elif name == "SANITIZE-18":
        assert saved_file.labels(after) == saved_file.labels(before)
    elif name == "SANITIZE-27":
        # The pump on pages 1 and 2, and on page 3 the two thick lines. In blue, the signatures.
        assert (_lines(before), _lines(after)) == ([(2008, 0), (2008, 49), (2, 49)], [(2008, 0), (2008, 0), (2, 49)])
    elif name == "SANITIZE-28":
        # On page 1 the two axes of the chart, and its dots with the black and the white box. In blue, the signatures.
        assert (_lines(before), _lines(after)) == ([(2, 49), (0, 49)], [(2, 49), (0, 0)])
        assert (_areas(before), _areas(after)) == ([2002, 1], [2002, 1])


def _lines(path: Path) -> list[tuple[int, int]]:
    """How many black and how many blue lines each page draws, also those that do not show."""
    with fitz.open(path) as doc:
        drawn = [Counter(one["color"][2] > 0 for one in page.get_cdrawings() if one["type"] == "s") for page in doc]
    return [(one[False], one[True]) for one in drawn]


def _areas(path: Path) -> list[int]:
    """How many filled areas each page draws, also those that do not show."""
    with fitz.open(path) as doc:
        return [sum(one["type"] == "f" for one in page.get_cdrawings()) for page in doc]


def _all_of(path: Path) -> bytes:
    """The bytes of the file, and each of its parts as text. A photograph is stored as the camera made it."""
    with fitz.open(path) as doc:
        return path.read_bytes() + b"".join(doc.xref_object(n).encode() for n in range(1, doc.xref_length()))


def _is_bare_outside(path: Path, page: int) -> bool:
    """Whether the paper is empty outside the part of the page that shows."""
    with fitz.open(path) as doc:
        sheet = doc[page - 1]
        shown = sheet.cropbox
        assert shown != sheet.mediabox, "all of the paper shows"
        sheet.set_cropbox(sheet.mediabox)
        picture = sheet.get_pixmap(colorspace=fitz.csGRAY)
        # A crop is measured from the top of the paper here, as the picture is.
        picture.set_rect((shown + (-1, -1, 1, 1)).irect & picture.irect, (255,))
        return set(picture.samples) == {255} and not plain(sheet.get_text(clip=fitz.Rect(
            0, shown.y1, sheet.rect.width, sheet.rect.height)))


def _what_fields_run(path: Path) -> dict[str, str]:
    """The fields that do something when they are pressed or filled in, each with where the file keeps that."""
    with fitz.open(path) as doc:
        return {field.field_name: key for page in doc.pages() for field in page.widgets() for key in ("A", "AA")
                if doc.xref_get_key(field.xref, key)[0] != "null"}


def _choices(path: Path, name: str) -> list[str]:
    """What the file keeps for each choice of a dropdown on page 1: what it shows, or the code when it has one."""
    with fitz.open(path) as doc:
        [values] = [field.choice_values for field in doc[0].widgets() if field.field_name == name]
    return [one if isinstance(one, str) else one[0] for one in values]


def _check_tags(before: Path, after: Path) -> None:
    """The tags of the sticky note and of the paperclip are gone. The others lead to what they led to."""
    was, now = other_readers.tags(before), other_readers.tags(after)
    right = [tag for tag in was if tag.item not in ("Text", "FileAttachment")]
    assert len(was) == 8 and len(right) == 6
    assert [(tag.kind, tag.says, tag.item) for tag in now] == [(tag.kind, tag.says, tag.item) for tag in right]
    for old, new in zip(right, now, strict=True):
        assert old.place is not None and new.place is not None, f"the tag {new} leads to nothing"
        assert all(abs(a - b) < 2 for a, b in zip(old.place, new.place, strict=True)), f"{old} now leads to {new.place}"


# ---- the pictures of offer.pdf ----------------------------------------------------------------------

_Box = tuple[float, float, float, float]


def _check_pictures(before: Path, after: Path) -> None:
    """The pictures on pages 2 and 3 hold what shows of them, and no more. The places are those of
    ``pdfs/offer.py``."""
    photo, yard, edge = other_readers.pictures(before, 2)
    new_photo, new_yard, new_edge = other_readers.pictures(after, 2)
    old_third, third = other_readers.pictures(before, 3), other_readers.pictures(after, 3)
    assert (len(old_third), len(third)) == (4, 3), "the old signature is a picture, and it is the only one that goes"
    assert not _differs(photo, new_photo, (0, 0, 612, 190)) and not _differs(old_third[1], third[1], old_third[1].place)

    # The yard is on both pages. Page 2 shows its left half, and page 3 a part from its middle.
    assert not _differs(yard, new_yard, (72, 330, 292, 480)), "page 2 shows another part of the yard"
    assert not _differs(old_third[0], third[0], (72, 110, 292, 260)), "page 3 shows another part of the yard"
    assert _is_blank(new_yard, (406, 330, 512, 480)), "page 2 has the board on the right of the yard"
    assert _is_blank(third[0], (296, 110, 402, 260)), "page 3 has the board on the right of the yard"

    assert not _differs(edge, new_edge, (452, 540, 611, 700)), "the picture at the edge of page 2 is another"
    assert _is_blank(new_edge, (614, 540, 772, 700)), "the picture on page 2 goes past the edge of the page"

    bar = (155, 410, 260, 426)   # inside the black box on the note
    assert _is_blank(third[2], bar), "the name on the note is still in the picture"
    for rest in ((72, 330, 372, 406), (72, 430, 372, 450), (72, 330, 151, 450), (264, 330, 372, 450)):
        assert not _differs(old_third[2], third[2], rest), f"the note is different at {rest}"


def _points(box: _Box) -> Iterator[tuple[float, float]]:
    """Points all over a box, half a point apart."""
    left, top, right, bottom = box
    for down in range(1, int(2 * (bottom - top))):
        for across in range(1, int(2 * (right - left))):
            yield left + across / 2, top + down / 2


def _differs(old: other_readers.Picture, new: other_readers.Picture, box: _Box) -> bool:
    """Whether the two pictures show something different anywhere in a part of the page."""
    for x, y in _points(box):
        was, now = old.at(x, y), new.at(x, y)
        if was is None or now is None or abs(was - now) > _A_LITTLE:
            return True
    return False


def _is_blank(picture: other_readers.Picture, box: _Box) -> bool:
    """Whether the picture has one flat colour in this part of the page, or does not reach there."""
    return len({picture.at(x, y) for x, y in _points(box)}) == 1
