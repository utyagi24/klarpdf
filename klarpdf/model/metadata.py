"""Document metadata — the Info dict **and** the XMP packet, kept honest (PLAN.md, M53).

A PDF carries document metadata in **two stores**: the classic Info dictionary and the XMP
packet (`/Metadata` in the catalog) — and Acrobat-class viewers prefer XMP when both exist. Any
verb that touches one store must touch the other: an *edit* that only wrote the Info dict would
show the old values in viewers that read XMP; a *remove* that left the XMP packet behind would be
a false promise of a strip. This module owns that both-stores rule.

It also owns **carry-through**: ``insert_pdf`` copies pages, never the Info dict or the XMP
packet, so before M53 every materialised save silently stripped the document's metadata.
:func:`apply_metadata` runs in the materialise build and writes the origin's stores through
unchanged when the user touched nothing.

Model-layer (PyMuPDF only, no GUI) and headless-testable.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

if TYPE_CHECKING:  # named in annotations only, so nothing more is imported when the code runs
    import pymupdf as fitz

    from klarpdf.model.virtual_document import VirtualDocument

# The Info-dict keys ``set_metadata`` writes ('format' / 'encryption' in ``doc.metadata`` are
# read-only pseudo-fields and must not be passed back in).
INFO_KEYS = (
    "title",
    "author",
    "subject",
    "keywords",
    "creator",
    "producer",
    "creationDate",
    "modDate",
    "trapped",
)

# What the Properties dialog lets the user change; the rest is view-only provenance.
EDITABLE_KEYS = ("title", "author", "subject", "keywords")

# How the Info dict spells each of ``INFO_KEYS``.
_PDF_KEYS = {
    "title": "Title",
    "author": "Author",
    "subject": "Subject",
    "keywords": "Keywords",
    "creator": "Creator",
    "producer": "Producer",
    "creationDate": "CreationDate",
    "modDate": "ModDate",
    "trapped": "Trapped",
}


def read_info(doc: fitz.Document) -> dict[str, str]:
    """The writable Info-dict fields of ``doc`` as a plain ``{key: str}`` (blanks as ``""``)."""
    metadata = doc.metadata or {}
    return {key: (metadata.get(key) or "") for key in INFO_KEYS}


def write_info(doc: fitz.Document, values: dict[str, str]) -> None:
    """Write ``values`` into ``doc``'s Info dict. A blank value takes its key out.

    ``Document.set_metadata`` cannot be used for this. It writes every blank value as ``null``, so
    a page move of a file with no details wrote all nine as ``null``, and pypdf then gave the title
    as a null object instead of ``None`` (#516). It also turns a title that is the word ``none`` or
    ``null`` into ``null``. Keys other than the nine stay as the file has them. No Info dict is
    made when there is nothing to put in one.
    """
    from pymupdf import get_pdf_str

    from klarpdf.model.pdf_keys import delete_key

    kept = {_PDF_KEYS[key]: value for key, value in values.items() if key in _PDF_KEYS and value}
    kind, ref = doc.xref_get_key(-1, "Info")
    if kind == "xref":
        info = int(ref.split()[0])
    elif not kept:
        return
    else:
        info = doc.get_new_xref()
        doc.update_object(info, "<<>>")
        doc.xref_set_key(-1, "Info", f"{info} 0 R")
    for pdf_key in _PDF_KEYS.values():
        if pdf_key in kept:
            doc.xref_set_key(info, pdf_key, get_pdf_str(kept[pdf_key]))
        else:
            delete_key(doc, info, pdf_key)
    doc.init_doc()  # `doc.metadata` is read once and kept: refresh it, as `set_metadata` does


def build_xmp(values: dict[str, str]) -> str:
    """A minimal, standard XMP packet holding ``values``' user-facing fields.

    Emitted whenever the user *edits* metadata, so the two stores agree: Dublin Core for
    title / author / subject, ``pdf:Keywords``, plus CreatorTool / Producer when present.
    Dates are left to the Info dict (XMP wants ISO-8601, PDF dates are ``D:…`` — a lossy
    conversion this packet doesn't need, since every viewer falls back to Info for dates).
    """
    title = escape(values.get("title", ""))
    author = escape(values.get("author", ""))
    subject = escape(values.get("subject", ""))
    keywords = escape(values.get("keywords", ""))
    creator_tool = escape(values.get("creator", ""))
    producer = escape(values.get("producer", ""))
    return (
        '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">\n'
        ' <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
        '  <rdf:Description rdf:about=""\n'
        '    xmlns:dc="http://purl.org/dc/elements/1.1/"\n'
        '    xmlns:xmp="http://ns.adobe.com/xap/1.0/"\n'
        '    xmlns:pdf="http://ns.adobe.com/pdf/1.3/">\n'
        f'   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">{title}</rdf:li></rdf:Alt></dc:title>\n'
        f"   <dc:creator><rdf:Seq><rdf:li>{author}</rdf:li></rdf:Seq></dc:creator>\n"
        "   <dc:description><rdf:Alt>"
        f'<rdf:li xml:lang="x-default">{subject}</rdf:li></rdf:Alt></dc:description>\n'
        f"   <pdf:Keywords>{keywords}</pdf:Keywords>\n"
        f"   <xmp:CreatorTool>{creator_tool}</xmp:CreatorTool>\n"
        f"   <pdf:Producer>{producer}</pdf:Producer>\n"
        "  </rdf:Description>\n"
        " </rdf:RDF>\n"
        "</x:xmpmeta>\n"
        '<?xpacket end="w"?>'
    )


def apply_metadata(out: fitz.Document, vdoc: VirtualDocument) -> None:
    """Write the document metadata onto the materialised output (the M53 verbs).

    * untouched → **carry through** the origin's Info dict and XMP packet byte-for-byte
      (``insert_pdf`` copies neither);
    * edited → write **both stores** from the effective values, so viewers that prefer either
      one agree;
    * removed (override ``{}``) → clear **both stores** — an Info-only strip would leave the
      XMP packet still telling viewers everything.
    """
    override = vdoc.metadata_override
    if override == {}:
        # `set_metadata({})` puts `/Info null` in the trailer it holds in memory, but MuPDF leaves a
        # null out when it writes the trailer: the saved file has no `/Info` at all (measured, #516).
        out.set_metadata({})
        out.del_xml_metadata()
    elif override is not None:
        write_info(out, override)
        out.set_xml_metadata(build_xmp(override))
    else:
        write_info(out, vdoc.origin_metadata)
        if vdoc.origin_xmp:
            out.set_xml_metadata(vdoc.origin_xmp)
