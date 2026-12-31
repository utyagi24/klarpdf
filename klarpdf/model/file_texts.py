"""The words a PDF holds that no page shows, apart from its comments and form fields (M214).

Find and Redact reports a match in these (``docs/redaction-scope.md``): the names of places in the file (row
``bookmarks``), the older copy of a form's answers (``xfa-data``), and the details of the file, its pages, its
fonts and its pictures (``metadata``). The words on tags are in :mod:`klarpdf.model.tag_tree`.

Reading them takes time in a large file, so :class:`FileTexts` reads each once.
"""

from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING, Any, NamedTuple
from xml.etree import ElementTree

import pymupdf as fitz

from klarpdf.model.metadata import PDF_KEYS
from klarpdf.model.picture_details import picture_details
from klarpdf.model.tag_tree import TagTree

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.virtual_document import VirtualDocument

_mupdf = fitz.mupdf
#: The parts of the older form format that set the form up: how it looks, what it asks, the names of the months. Its
#: other parts hold what somebody entered (XFA Specification, "XDP packets").
_SETS_UP = frozenset({"config", "template", "localeSet", "sourceSet", "connectionSet", "stylesheet", "PDFSecurity"})
#: In XMP, a small copy of the picture, written as letters.
_THUMBNAIL = "{http://ns.adobe.com/xap/1.0/g/img/}image"
#: Attributes that say how the packet is written, and by which program, and nothing about the file.
_NOT_WORDS = ("{http://www.w3.org/1999/02/22-rdf-syntax-ns#}", "{http://www.w3.org/XML/1998/namespace}",
              "{adobe:ns:meta/}")


class Detail(NamedTuple):
    """A text kept with a page, or with something on it."""

    text: str
    #: The number of the picture it is about. 0 for any other.
    picture: int


class FileTexts:
    """The texts of one open file, each kind read when it is first asked for."""

    def __init__(self, doc: fitz.Document) -> None:
        self.doc = doc
        self.tags = TagTree(doc)
        self._pictures: dict[int, list[str]] = {}
        self._root = _mupdf.pdf_dict_gets(_mupdf.pdf_trailer(_mupdf.pdf_document_from_fz_document(doc.this)), "Root")

    @cached_property
    def places(self) -> list[str]:
        """The names of places in the file, which links and bookmarks can use. A file keeps them in a tree, or in an
        older one in a plain dictionary."""
        pdf = _mupdf.pdf_document_from_fz_document(self.doc.this)
        tree = _mupdf.pdf_load_name_tree(pdf, _mupdf.pdf_new_name("Dests"))
        found = (_mupdf.pdf_dict_gets(self._root, "Dests"), tree)
        return [_mupdf.pdf_to_name(_mupdf.pdf_dict_get_key(names, n))
                for names in found for n in range(_mupdf.pdf_dict_len(names))]

    @cached_property
    def older_form_data(self) -> list[str]:
        """The answers of a form in the older format, XFA. The file keeps it as one text, or as pieces of it."""
        kept = _mupdf.pdf_dict_getp(self._root, "AcroForm/XFA")
        pieces = [kept] if not _mupdf.pdf_is_array(kept) else [
            _mupdf.pdf_array_get(kept, n) for n in range(_mupdf.pdf_array_len(kept))]
        data = b"".join(self._stream(piece) for piece in pieces if _mupdf.pdf_is_stream(piece))
        if not data:
            return []
        try:
            whole = ElementTree.fromstring(data)
        except ElementTree.ParseError:
            return [data.decode("utf-8", "replace")]   # not read, and not passed over either
        parts = whole if _local(whole.tag) == "xdp" else [whole]
        return [text for part in parts if _local(part.tag) not in _SETS_UP
                for text in map(str.strip, part.itertext()) if text]

    @cached_property
    def has_layers(self) -> bool:
        """Whether the file has layers, which a viewer can show or hide."""
        return bool(_mupdf.pdf_is_dict(_mupdf.pdf_dict_gets(self._root, "OCProperties")))

    def details(self, vdoc: VirtualDocument) -> list[str]:
        """The details of the file, as a save of ``vdoc`` would write them: its title, its author and the others. A
        file can keep them in two places."""
        changed = vdoc.metadata_override
        if changed is None:
            return [*self.own_details.values(), *packet_texts(vdoc.origin_xmp)]
        added = [text for name, text in self.own_details.items() if name not in PDF_KEYS.values()]
        return [*changed.values(), *added] if changed else []

    @cached_property
    def own_details(self) -> dict[str, str]:
        """The file's own list of its details, by their names there: ``Title``, ``Author``, and any other."""
        info = _mupdf.pdf_dict_gets(_mupdf.pdf_trailer(_mupdf.pdf_document_from_fz_document(self.doc.this)), "Info")
        entries = ((_mupdf.pdf_dict_get_key(info, n), _mupdf.pdf_dict_get_val(info, n))
                   for n in range(_mupdf.pdf_dict_len(info)))
        return {_mupdf.pdf_to_name(key): _mupdf.pdf_to_text_string(value) for key, value in entries
                if _mupdf.pdf_is_string(value)}

    def details_on(self, page: fitz.Page) -> Iterator[Detail]:
        """The details of ``page``, of what a page-layout program placed on it, of its fonts and of its pictures."""
        own = _mupdf.pdf_page_from_fz_page(page.this).obj()
        resources = _mupdf.pdf_dict_get_inheritable(own, _mupdf.pdf_new_name("Resources"))
        placed = _values(_mupdf.pdf_dict_gets(resources, "Properties"))
        fonts = map(_font_file, _values(_mupdf.pdf_dict_gets(resources, "Font")))
        for holder in [own, *placed, *fonts]:
            yield from (Detail(text, 0) for text in self.packet_of(holder))
        for picture in {image[0]: None for image in self.doc.get_page_images(page.number, full=True)}:
            if picture not in self._pictures:
                self._pictures[picture] = self._picture_texts(picture)
            yield from (Detail(text, picture) for text in self._pictures[picture])

    def has_picture_details(self, xref: int) -> bool:
        """Whether the stored picture ``xref`` has details of its own."""
        return bool(self._picture_texts(xref))

    def _picture_texts(self, xref: int) -> list[str]:
        picture = _mupdf.pdf_load_object(_mupdf.pdf_document_from_fz_document(self.doc.this), xref)
        texts = self.packet_of(picture)
        if "DCTDecode" in self.doc.xref_get_key(xref, "Filter")[1]:
            written, packets = picture_details(self.doc.extract_image(xref)["image"])
            texts += written + [text for packet in packets for text in packet_texts(packet)]
        return texts

    def packet_of(self, holder: Any) -> list[str]:
        packet = _mupdf.pdf_dict_gets(holder, "Metadata")
        return packet_texts(self._stream(packet)) if _mupdf.pdf_is_stream(packet) else []

    @staticmethod
    def _stream(obj: Any) -> bytes:
        return bytes(_mupdf.pdf_load_stream(obj).fz_buffer_extract())


def _values(dictionary: Any) -> list[Any]:
    return [_mupdf.pdf_dict_get_val(dictionary, n) for n in range(_mupdf.pdf_dict_len(dictionary))]


def _font_file(font: Any) -> Any:
    """The file of ``font`` that the PDF holds, if it holds one."""
    inner = _mupdf.pdf_array_get(_mupdf.pdf_dict_gets(font, "DescendantFonts"), 0)
    described = _mupdf.pdf_dict_gets(inner if _mupdf.pdf_is_dict(inner) else font, "FontDescriptor")
    files = [_mupdf.pdf_dict_gets(described, key) for key in ("FontFile", "FontFile2", "FontFile3")]
    return next((file for file in files if _mupdf.pdf_is_stream(file)), _mupdf.PdfObj())


def packet_texts(packet: str | bytes) -> list[str]:
    """The texts in a packet of XMP, the newer way to keep a file's details. All of it as one, when it cannot be
    read."""
    if not packet.strip():
        return []
    try:
        root = ElementTree.fromstring(packet)
    except ElementTree.ParseError:
        return [packet if isinstance(packet, str) else packet.decode("utf-8", "replace")]
    texts: list[str] = []
    for one in root.iter():
        if one.tag != _THUMBNAIL:
            texts += [one.text or "", *(value for name, value in one.attrib.items() if not name.startswith(_NOT_WORDS))]
    return [text for text in map(str.strip, texts) if text]


def _local(tag: str) -> str:
    """The name of an XML element, without the format it belongs to."""
    return tag.rpartition("}")[2]
