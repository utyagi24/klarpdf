"""What a flattened file shows and holds, for the Flatten cases of the app and of the bridge (M218).

The top of ``cases/FLATTEN.md`` says what to see after every case: each page looks as it did but for the icons of sticky
notes, the text of the fields and text boxes can be copied, and no field and no annotation is left. The file is read and
drawn with PyMuPDF, and not through KlarPDF's own code. ``other_readers.py`` reads its tags, its attached files and its
signatures with other programs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pymupdf as fitz

from functional_tests import other_readers, saved_file
from functional_tests.flatten_expected import FORM_FIELD, NOTE, TEXT_BOX, Flattening
from functional_tests.letters import letters_on, opened, plain
from functional_tests.redacted_file import black_all_over, changed_beside, every_part

_KIND = {fitz.PDF_ANNOT_WIDGET: FORM_FIELD, fitz.PDF_ANNOT_FREE_TEXT: TEXT_BOX, fitz.PDF_ANNOT_TEXT: NOTE}
#: The font draws a tick for the letter "3", and MuPDF reads the "3". KlarPDF reads the tick (FLATTEN-16).
_TICK = ("3", "\N{CHECK MARK}")


def wrong_in(one: Flattening, before: Path, after: Path) -> list[str]:
    """How the file ``after`` differs from what the case says, a line for each."""
    wrong = []
    with opened(before) as old, opened(after) as new:
        assert len(old) == len(new), f"the new file has {len(new)} pages, not {len(old)}"
        text = [plain(page.get_text()) for page in new.pages()]
        for number, (was, now) in enumerate(zip(old.pages(), new.pages(), strict=True), start=1):
            changed = changed_beside(was, now, [_corners(place) for place in _may_change(was)])
            if changed is not None:
                wrong.append(f"page {number} looks different at {changed}")
            wrong += [f"page {number} does not read {words!r} in the field or text box at {place}"
                      for place, words in _typed(was) if not _reads(now, place, words)]
        left = Counter(kind for page in new.pages() for kind in _kinds(page))
    stays = Counter(one.says.in_layers) if one.says else Counter()
    if left != stays:
        wrong.append(f"the new file has {dict(left)}, not {dict(stays)}")
    wrong += [f"page {number} does not read {words!r}" for number, words in one.reads
              if plain(words) not in text[number - 1]]
    return wrong + [f"the file still holds {words}" for words in one.gone if _holds(after, words)] + [
        f"the file does not hold {words}" for words in one.held if not _holds(after, words)]


def check_the_rest(name: str, one: Flattening, before: Path, after: Path) -> None:
    """What the case ``name`` says of the new file besides."""
    if name == "FLATTEN-04" and one.pdf == "inspection.pdf":
        with fitz.open(before) as doc:
            [box] = [field.rect for page in doc.pages() for field in page.widgets() if field.field_name == "signature"]
        assert _is_empty_box(after, 1, box), "beside the signature is no empty box"
    elif name == "FLATTEN-05":
        files = other_readers.attached_files(after)
        assert sorted(held for held, _what in files) == ["certificate.txt", "load-test.csv", "load-test.csv"]
        last = sorted((len(lines), lines[-1]) for held, what in files if held == "load-test.csv"
                      for lines in [what.decode().splitlines()])
        assert last == [(2, "5 t,held"), (3, "6 t,slipped")]
    elif name == "FLATTEN-06" and one.pdf == "inspection.pdf":
        engineer, office = "Remarks of the engineer", "For the office only"
        clear, told, price = map(plain, ("Keep ten metres clear here", "The insurer has not been told",
                                         "Repair: 9,400"))
        for on, off, shows in ((engineer, office, [clear]), (office, engineer, [told, price])):
            text = _with_layers(after, 3, on=on, off=off)
            assert [words for words in (clear, told, price) if words in text] == shows, f"with {on} on, and {off} off"
    elif name == "FLATTEN-07":
        _check_tags(before, after)
    elif name == "FLATTEN-08":
        with fitz.open(before) as doc:
            places = [mark.rect for page in doc.pages() for mark in page.annots() if mark.type[1] == "Redact"]
        assert len(places) == 2 and all(black_all_over(after, 1, place) for place in places)
    elif name == "FLATTEN-10":
        assert (other_readers.signatures(before), other_readers.signatures(after)) == (1, 0)
    elif name == "FLATTEN-11":
        with fitz.open(before) as old, fitz.open(after) as new:
            was, now = ([[link.get("uri") for link in page.get_links()] for page in doc.pages()] for doc in (old, new))
        assert was == now and any(was), f"the links go to {now}, not {was}"
        assert saved_file.bookmark_pages(after) == saved_file.bookmark_pages(before)
        assert other_readers.attached_files(after) == other_readers.attached_files(before) != []
    elif name == "FLATTEN-14":
        assert saved_file.labels(after) == saved_file.labels(before)
        assert saved_file.bookmarks(after) == saved_file.bookmarks(before) != []


def _corners(box: fitz.Rect) -> list[tuple[float, float]]:
    return [(box.x0, box.y0), (box.x1, box.y0), (box.x1, box.y1), (box.x0, box.y1)]


def _may_change(page: fitz.Page) -> Iterator[fitz.Rect]:
    """The places that may look different: the icon of a sticky note, a redaction mark, and the field for a signature
    that nobody has given, where KlarPDF shows a "SIGN" of its own."""
    yield from (mark.rect for mark in page.annots() if mark.type[1] in ("Text", "Redact"))
    yield from (field.rect for field in page.widgets() if _is_for_a_signature(field))


def _is_for_a_signature(field: fitz.Widget) -> bool:
    return bool(field.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE and not field.is_signed)


def _typed(page: fitz.Page) -> list[tuple[fitz.Rect, str]]:
    """The place and the text of each form field and text box that shows on the page."""
    marks = [*page.annots(types=[fitz.PDF_ANNOT_FREE_TEXT]), 
             *(field._annot for field in page.widgets() if not _is_for_a_signature(field))]
    shown = [mark for mark in marks if mark.rect in page.cropbox - (*page.cropbox.tl, *page.cropbox.tl)]
    return [(mark.rect, words) for mark in shown if (words := plain(page.get_text(clip=mark.rect)))]


def _reads(page: fitz.Page, place: fitz.Rect, words: str) -> bool:
    return Counter(plain(page.get_text(clip=place)).replace(*_TICK)) == Counter(words.replace(*_TICK))


def _kinds(page: fitz.Page) -> Iterator[str]:
    """The kind of each field and annotation on a page, whether it shows or not."""
    yield from (_KIND.get(kind, f"annotation {kind}") for _xref, kind, _name in page.annot_xrefs()
                if kind not in (fitz.PDF_ANNOT_LINK, fitz.PDF_ANNOT_POPUP))


def _holds(path: Path, words: str) -> bool:
    """Whether any part of the file holds ``words``, or a page draws them, also where they do not show."""
    with opened(path) as doc:
        pages = range(1, len(doc) + 1)
    held = (every_part(path) + path.read_bytes()).lower()
    written = (words.encode(), words.encode("utf-16-be"))
    return (any(one.lower() in held or one.hex().encode() in held for one in written)
            or any(plain(words) in letters_on(path, page) for page in pages))


def _is_empty_box(path: Path, page: int, box: fitz.Rect) -> bool:
    """Whether the page shows a line around ``box``, and nothing in it."""
    with fitz.open(path) as doc:
        picture = doc[page - 1].get_pixmap(clip=box, colorspace=fitz.csGRAY, dpi=144)
    rows = [picture.samples[y * picture.stride:][:picture.width] for y in range(picture.height)]
    lines = [rows[1], rows[-2], *(bytes(row[x] for row in rows) for x in (1, -2))]
    inside = b"".join(row[6:-6] for row in rows[6:-6])
    return min(inside) > 250 and all(max(line) < 200 for line in lines)


def _with_layers(path: Path, page: int, *, on: str, off: str) -> str:
    """What a page reads with one layer turned on, and one turned off."""
    with fitz.open(path) as doc:
        layers = {layer["name"]: xref for xref, layer in doc.get_ocgs().items()}
        doc.set_layer(-1, on=[layers[on]], off=[layers[off]])
        with fitz.open(stream=doc.tobytes()) as turned:   # PyMuPDF reads which layers are on when it opens a file
            return plain(turned[page - 1].get_text())


def _check_tags(before: Path, after: Path) -> None:
    """Each tag of a field, a text box or a paperclip leads to what the page draws in its place. The tag of the sticky
    note is gone, and the others are as they were."""
    was, now = other_readers.tags(before), other_readers.tags(after)
    right = [tag for tag in was if tag.item != "Text"]
    assert len(was) == 8 and len(right) == 7
    assert [(tag.kind, tag.says) for tag in now] == [(tag.kind, tag.says) for tag in right]
    for old, new in zip(right, now, strict=True):
        assert new.item is None, f"the tag {new} leads to an annotation"
        assert new.place is not None and fitz.Rect(new.place) in fitz.Rect(old.place) + (-2, -2, 2, 2), (
            f"the tag {old} now leads to {new.place}")
