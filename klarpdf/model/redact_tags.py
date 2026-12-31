"""What a redaction does to a file's tree of tags (M215.3).

A tag can hold words for screen readers, and those words say what is on the page. So when a mark touches anything that a
tag stands for, the tag's replacement text and the full form of an abbreviation go, and the description of a picture
becomes "Picture, partly redacted". A tag with nothing left on the page goes as a whole (``docs/redaction-scope.md``,
rows ``actualtext``, ``abbreviation``, ``alt-text`` and ``tags-to-nothing``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.tag_tree import Tag, TagTree, is_tag

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Mapping

_mupdf = fitz.mupdf
PARTLY_REDACTED = "Picture, partly redacted"


def settle_tags(doc: fitz.Document, touched: Mapping[tuple[int, int], set[int]], copy_of: Mapping[tuple[int, int], int],
                gone: set[int]) -> list[tuple[str, tuple[int, ...]]]:
    """Bring the tags of ``doc`` in line with its pages after a redaction.

    ``touched`` has the numbers of the pieces that a mark touches, by the page and the drawing they are in. ``copy_of``
    says which copy of a shared drawing a page has now. ``gone`` are the comments, fields, links and videos that are not
    there any more. Gives the descriptions of pictures that were replaced, each with the pages that show the picture.
    """
    tree = TagTree(doc)
    if _mupdf.pdf_is_null(tree.root):
        return []
    page_of = {doc.page_xref(number): number for number in range(doc.page_count)}
    marked: dict[int, Tag] = {}
    in_order: list[Tag] = []
    for tag in tree.every():
        in_order.append(tag)
        if _settle_parts(tag, touched, copy_of, gone):
            inside: Tag | None = tag
            while inside is not None and id(inside) not in marked:
                marked[id(inside)] = inside
                inside = inside.inside
    removed: set[int] = set()
    replaced: list[tuple[str, tuple[int, ...]]] = []
    for tag in reversed(in_order):   # the tags in a tag before the tag itself
        if id(tag) not in marked:
            continue
        _clear_words(tag)
        if tag.inside is not None and not _stands_for_something(tree, tag):
            removed |= numbers_in(tree, tag)
            take_out(tag.inside.object, tag.object)
        elif tag.description not in ("", PARTLY_REDACTED):
            replaced.insert(0, (tag.description, tuple(sorted(page_of[xref] for xref in tag.drawn_on))))
    forget_tags(doc, tree, removed)
    return replaced


def forget_tags(doc: fitz.Document, tree: TagTree, removed: set[int]) -> None:
    """Take the tags with the numbers ``removed`` out of the lists that the file finds tags by, and out of the file."""
    if removed:
        for key in ("ParentTree", "IDTree"):
            _forget(_mupdf.pdf_dict_gets(tree.root, key), removed)
        for xref in removed:
            doc.update_object(xref, "<<>>")


def _settle_parts(tag: Tag, touched: Mapping[tuple[int, int], set[int]], copy_of: Mapping[tuple[int, int], int],
                  gone: set[int]) -> bool:
    """Point ``tag`` at the copies its page has now, and take off what is gone. Says whether a mark touches it."""
    was_touched = False
    for part in list(tag.parts()):
        if is_tag(part):
            continue
        if _mupdf.pdf_to_num(_mupdf.pdf_dict_gets(part, "Obj")) in gone:
            was_touched = True
            take_out(tag.object, part)
            continue
        page, holder, piece = tag.piece(part)
        was_touched = was_touched or piece in touched.get((page, holder), ())
        if copy := copy_of.get((page, holder)):
            _mupdf.pdf_dict_puts(part, "Stm", _mupdf.pdf_new_indirect(_mupdf.pdf_get_bound_document(part), copy, 0))
    return was_touched


def _clear_words(tag: Tag) -> None:
    for key in ("ActualText", "E"):
        _mupdf.pdf_dict_dels(tag.object, key)
    if tag.description:
        _mupdf.pdf_dict_puts(tag.object, "Alt", _mupdf.pdf_new_text_string(PARTLY_REDACTED))


def _stands_for_something(tree: TagTree, tag: Tag) -> bool:
    """Does a page draw anything in ``tag``, or is an object of its own in the file? It stops at the first it finds."""
    waiting = [tag]
    while waiting:
        one = waiting.pop()
        for part in one.parts():
            if is_tag(part):
                waiting.append(Tag(tree, part))
            elif _mupdf.pdf_is_dict(_mupdf.pdf_dict_gets(part, "Obj")) or tree.draws(*one.piece(part)[1:]):
                return True
    return False


def numbers_in(tree: TagTree, tag: Tag) -> set[int]:
    """The numbers of ``tag`` and of all the tags in it."""
    found, waiting = set(), [tag]
    while waiting:
        one = waiting.pop()
        found.add(int(_mupdf.pdf_to_num(one.object)))
        waiting += [Tag(tree, part) for part in one.parts() if is_tag(part)]
    return found - {0}


def take_out(holder: Any, part: Any) -> None:
    """Take ``part`` out of the tag ``holder``."""
    parts = _mupdf.pdf_dict_gets(holder, "K")
    if _mupdf.pdf_is_array(parts):
        for n in reversed(range(_mupdf.pdf_array_len(parts))):
            if _mupdf.pdf_objcmp(_mupdf.pdf_array_get(parts, n), part) == 0:
                _mupdf.pdf_array_delete(parts, n)
        if _mupdf.pdf_array_len(parts):
            return
    _mupdf.pdf_dict_dels(holder, "K")


def _forget(tree: Any, removed: set[int]) -> None:
    """Take the tags ``removed`` off a list the file finds tags by: ``tree`` is the list, or a part of it."""
    parts = _mupdf.pdf_dict_gets(tree, "Kids")
    for n in range(_mupdf.pdf_array_len(parts)):
        _forget(_mupdf.pdf_array_get(parts, n), removed)
    for key in ("Nums", "Names"):
        pairs = _mupdf.pdf_dict_gets(tree, key)
        for n in reversed(range(1, _mupdf.pdf_array_len(pairs), 2)):
            value = _mupdf.pdf_array_get(pairs, n)
            if _mupdf.pdf_to_num(value) in removed:
                _mupdf.pdf_array_delete(pairs, n)
                _mupdf.pdf_array_delete(pairs, n - 1)
                continue
            for place in range(_mupdf.pdf_array_len(value)):   # one tag for each piece of a page
                if _mupdf.pdf_to_num(_mupdf.pdf_array_get(value, place)) in removed:
                    _mupdf.pdf_array_put(value, place, _mupdf.PdfObj())
