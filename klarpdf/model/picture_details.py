"""The words a photograph carries besides the picture: who took it, a caption, a comment (M214).

A camera or an editor writes them into a JPEG file, and a PDF keeps them with the picture. No page shows them. Find and
Redact reports a match in them (``docs/redaction-scope.md``, row ``metadata``). There are four places: Exif, the
fields of the press agencies (IPTC), a packet of XMP, and a plain comment. PyMuPDF reads none of them.
"""

from __future__ import annotations

import struct
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

_EXIF, _XMP, _PHOTOSHOP = b"Exif\0\0", b"http://ns.adobe.com/xap/1.0/\0", b"Photoshop 3.0\0"
_TEXT, _MORE_EXIF, _USER_COMMENT = 2, 0x8769, 0x9286
#: The title, comment, author, keywords and subject that Windows writes, in UTF-16.
_WINDOWS = range(0x9C9B, 0x9CA0)
_IPTC = 0x0404


def picture_details(jpeg: bytes) -> tuple[list[str], list[bytes]]:
    """The texts in the head of ``jpeg``, and its packets of XMP."""
    texts: list[str] = []
    packets: list[bytes] = []
    for kind, piece in _pieces(jpeg):
        if kind == 0xFE:
            texts.append(_decoded(piece))
        elif kind == 0xE1 and piece.startswith(_EXIF):
            texts += _exif(piece[len(_EXIF):])
        elif kind == 0xE1 and piece.startswith(_XMP):
            packets.append(piece[len(_XMP):])
        elif kind == 0xED and piece.startswith(_PHOTOSHOP):
            texts += _iptc(piece[len(_PHOTOSHOP):])
    return [text for text in texts if text.strip()], packets


def _pieces(jpeg: bytes) -> Iterator[tuple[int, bytes]]:
    """The pieces of a JPEG file before its picture, each with its kind."""
    at = 2
    while at + 4 <= len(jpeg) and jpeg[at] == 0xFF and jpeg[at + 1] != 0xDA:   # DA: the picture itself starts
        size = int.from_bytes(jpeg[at + 2:at + 4], "big")
        yield jpeg[at + 1], jpeg[at + 4:at + 2 + size]
        at += 2 + size


def _exif(tiff: bytes) -> list[str]:
    """The texts in Exif data, which is laid out like a TIFF file: tables of entries, some leading to more."""
    order = "<" if tiff[:2] == b"II" else ">"
    texts: list[str] = []

    def read_table(at: int) -> None:
        (count,) = struct.unpack_from(order + "H", tiff, at)
        for n in range(count):
            entry = at + 2 + 12 * n
            tag, kind, size, value = struct.unpack_from(order + "HHII", tiff, entry)
            start = entry + 8 if size <= 4 else value   # a short text is in the entry itself
            data = tiff[start:start + size]
            if tag == _MORE_EXIF:
                read_table(value)
            elif tag in _WINDOWS:
                texts.append(data.decode("utf-16-le", "replace").rstrip("\0"))
            elif tag == _USER_COMMENT:
                coding = f"utf-16-{'le' if order == '<' else 'be'}" if data.startswith(b"UNICODE\0") else ""
                texts.append(data[8:].decode(coding, "replace").rstrip("\0") if coding else _decoded(data[8:]))
            elif kind == _TEXT:
                texts.append(_decoded(data))

    try:
        read_table(struct.unpack_from(order + "I", tiff, 4)[0])
    except (struct.error, RecursionError):
        pass   # cut short, or a table that leads to itself: what was read so far stands
    return texts


def _iptc(blocks: bytes) -> list[str]:
    """The texts of the press fields, in the block that Photoshop keeps them in."""
    texts: list[str] = []
    at = 0
    while blocks[at:at + 4] == b"8BIM" and at + 12 <= len(blocks):
        name = 1 + blocks[at + 6]
        start = at + 6 + name + name % 2
        size = int.from_bytes(blocks[start:start + 4], "big")
        data = blocks[start + 4:start + 4 + size]
        if int.from_bytes(blocks[at + 4:at + 6], "big") == _IPTC:
            field = 0
            while data[field:field + 1] == b"\x1c" and field + 5 <= len(data):
                length = int.from_bytes(data[field + 3:field + 5], "big")
                if data[field + 1] == 2 and data[field + 2]:   # part 2 holds the texts, and its field 0 a number
                    texts.append(_decoded(data[field + 5:field + 5 + length]))
                field += 5 + length
        at = start + 4 + size + size % 2
    return texts


def _decoded(data: bytes) -> str:
    try:
        return data.rstrip(b"\0").decode("utf-8")
    except UnicodeDecodeError:
        return data.rstrip(b"\0").decode("latin-1")
