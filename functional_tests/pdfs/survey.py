"""survey.pdf: a surveyor's report, signed, with a photograph, a chart and a table (M215).

It holds what the other PDFs do not, for the cases about regions: one photograph on two pages, with details of its own,
a preview and a second version for printing; drawn shapes; a stored picture of a page; and a digital signature.
``make_pdfs.py`` makes it, and `README.md` says what each page holds. Every person and boat in it is made up.
"""

from __future__ import annotations

import datetime
import struct
from pathlib import Path

import pymupdf as fitz
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs7
from cryptography.x509.oid import NameOID
from documents import HEIGHT, WIDTH, add_content, add_tags, photograph, wrap

Color = tuple[float, float, float]
_WHITE: Color = (1.0, 1.0, 1.0)
_GREY: Color = (0.55, 0.55, 0.55)
_NAVY: Color = (0.09, 0.2, 0.36)
_PALE: Color = (0.92, 0.95, 0.99)
_RED: Color = (0.75, 0.1, 0.1)
_SERIF, _BOLD, _SANS, _SANS_BOLD = "tiro", "tibo", "helv", "hebo"
_LEFT, _RIGHT = 72.0, 540.0

_SUMMARY = (
    "Edda Varn surveyed the fish quay on 14 April 2026, at the request of the harbour master. A trawler had struck the "
    "wall four days before. The wall is sound, but one stretch of it is cracked, and the crane must not be used until "
    "that stretch is mended.")
_LIMITS = (
    ("Part of the quay", "Built", "Limit in tonnes"), ("North steps", "1931", "2"), ("Crane track", "1964", "none"),
    ("Ice house", "1978", "12"), ("Fuel berth", "2003", "20"))
_BOAT = (
    "The trawler was the Corvina, of Lower Meridian. Her number is on her bow. Her skipper says that the engine "
    "stopped as she came in to land her catch.")
_CRACKS = (("Jan", 2), ("Feb", 3), ("Mar", 5), ("Apr", 9), ("May", 4), ("Jun", 1))

#: Where the photograph is on page 2, and the small copy of it on page 3.
_PHOTO, _SMALL = fitz.Rect(72, 150, 462, 405), fitz.Rect(410, 130, 540, 215)
#: The chart's panel, and the foot of its bars.
_CHART, _FOOT = fitz.Rect(72, 130, 390, 340), 312.0


def survey(path: Path) -> None:
    """Three pages: the report with its table and signature, the photograph, and the chart."""
    doc = fitz.open()
    for number in range(1, 4):
        page = doc.new_page(width=WIDTH, height=HEIGHT)
        page.insert_text((_LEFT, 40), "Meridian Harbour Trust  |  Survey 26-04", fontname=_SANS, fontsize=8,
                         color=_GREY)
        page.insert_text((_RIGHT - 30, 765), f"{number} of 3", fontname=_SANS, fontsize=8, color=_GREY)
    _report(doc[0])
    _trawler(doc[1])
    _chart(doc[2])
    _stored_picture(doc[1])
    doc.set_metadata({"title": "Survey of the fish quay", "creator": "make_pdfs.py"})
    doc.save(path, garbage=3, deflate=True)
    _sign(path)


def _write(page: fitz.Page, y: float, text: str) -> float:
    for line in wrap(text, _RIGHT - _LEFT, _SERIF, 11):
        page.insert_text((_LEFT, y), line, fontname=_SERIF, fontsize=11)
        y += 15
    return y


def _report(page: fitz.Page) -> None:
    """Page 1. Every second row of the table is on pale blue, and its heading on dark blue."""
    page.insert_text((_LEFT, 90), "Survey of the fish quay", fontname=_BOLD, fontsize=24, color=_NAVY)
    y = _write(page, 120, _SUMMARY) + 20
    page.insert_text((_LEFT, y), "How much each part can carry", fontname=_BOLD, fontsize=14, color=_NAVY)
    y += 12
    columns = (_LEFT, 252.0, 342.0, 462.0)
    for number, row in enumerate(_LIMITS):
        fill = _NAVY if not number else _PALE if number % 2 == 0 else _WHITE
        page.draw_rect(fitz.Rect(_LEFT, y, columns[-1], y + 20), color=None, fill=fill)
        for text, x0, x1 in zip(row, columns, columns[1:], strict=False):
            page.draw_rect(fitz.Rect(x0, y, x1, y + 20), color=_GREY, width=0.5)
            page.insert_text((x0 + 6, y + 14), text, fontname=_SANS if number else _SANS_BOLD, fontsize=10,
                             color=(0, 0, 0) if number else _WHITE)
        y += 20
    page.insert_text((_LEFT, 640), "Signed by the surveyor:", fontname=_SERIF, fontsize=11)


def _trawler(page: fitz.Page) -> None:
    """Page 2. The photograph's tag describes it for screen readers."""
    page.insert_text((_LEFT, 90), "The boat that struck the wall", fontname=_BOLD, fontsize=18, color=_NAVY)
    _write(page, 114, _BOAT)
    doc = page.parent
    large = _with_a_boat(780, 510)
    photo = page.insert_image(_PHOTO, stream=_with_details(large, _with_a_boat(156, 102)), keep_proportion=False)
    printed = doc.get_new_xref()   # the second version, larger and in grey, for printing
    grey = fitz.Pixmap(fitz.csGRAY, fitz.Pixmap(_with_a_boat(1170, 765)))
    doc.update_object(printed, f"<< /Type /XObject /Subtype /Image /Width {grey.width} /Height {grey.height} "
                               "/ColorSpace /DeviceGray /BitsPerComponent 8 >>")
    doc.update_stream(printed, grey.samples)
    doc.xref_set_key(photo, "Alternates", f"[<< /Image {printed} 0 R /DefaultForPrinting true >>]")
    page.insert_text((_LEFT, 421), "The Corvina beside the fish quay, 10 April 2026.", fontname=_SERIF, fontsize=10)
    name = next(image[7] for image in page.get_images())
    for xref in page.get_contents():
        content = doc.xref_stream(xref)
        drawn = f"/{name} Do".encode()
        doc.update_stream(xref, content.replace(drawn, b"/Figure << /MCID 0 >> BDC " + drawn + b" EMC"))
    add_tags(page, ["/S /Figure /K 0 /Alt (The trawler Corvina, LM 417, beside the fish quay)"])
    doc[2].insert_image(_SMALL, xref=photo, keep_proportion=False)


def _with_a_boat(width: int, height: int) -> bytes:
    """The harbour, with a trawler in front that has its number on its bow, as a photograph."""
    paper = fitz.open().new_page(width=390, height=255)
    paper.insert_image(paper.rect, stream=photograph(390, 255, seed=4), keep_proportion=False)
    shape = paper.new_shape()
    shape.draw_polyline([(70, 160), (285, 160), (262, 205), (92, 205), (70, 160)])
    shape.finish(color=None, fill=(0.45, 0.1, 0.12))
    shape.draw_rect(fitz.Rect(185, 118, 240, 160))
    shape.finish(color=None, fill=(0.93, 0.93, 0.9))
    for x in (194, 216):
        shape.draw_rect(fitz.Rect(x, 127, x + 14, 140))
        shape.finish(color=None, fill=(0.2, 0.27, 0.33))
    shape.draw_line((130, 160), (130, 70))
    shape.draw_line((130, 75), (185, 118))
    shape.finish(color=(0.15, 0.15, 0.15), width=2)
    shape.commit()
    paper.insert_text((98, 187), "LM 417", fontname=_SANS_BOLD, fontsize=18, color=_WHITE)
    picture = paper.get_pixmap(matrix=fitz.Matrix(width / 390, height / 255))
    return bytes(picture.tobytes("jpeg", jpg_quality=72))


def _with_details(jpeg: bytes, preview: bytes) -> bytes:
    """``jpeg`` with what a camera writes into a photograph (Exif): who took it, where it was taken, and a small
    preview."""
    artist = b"Edda Varn\0"

    def entry(tag: int, kind: int, count: int, value: bytes) -> bytes:
        return struct.pack("<HHI", tag, kind, count) + value.ljust(4, b"\0")

    def at(offset: int) -> bytes:
        return struct.pack("<I", offset)

    def degrees(d: int, m: int, s: int) -> bytes:
        return struct.pack("<6I", d, 1, m, 1, s, 1)

    first = 8
    gps = first + 2 + 2 * 12 + 4
    second = gps + 2 + 4 * 12 + 4
    data = second + 2 + 3 * 12 + 4
    north, west, photo = data + len(artist), data + len(artist) + 24, data + len(artist) + 48
    exif = b"II*\0" + at(first)
    exif += struct.pack("<H", 2) + entry(0x013B, 2, len(artist), at(data)) + entry(0x8825, 4, 1, at(gps)) + at(second)
    exif += (struct.pack("<H", 4) + entry(1, 2, 2, b"N\0") + entry(2, 5, 3, at(north)) + entry(3, 2, 2, b"W\0")
             + entry(4, 5, 3, at(west)) + at(0))
    exif += (struct.pack("<H", 3) + entry(0x0103, 3, 1, struct.pack("<H", 6)) + entry(0x0201, 4, 1, at(photo))
             + entry(0x0202, 4, 1, at(len(preview))) + at(0))
    exif += artist + degrees(54, 1, 15) + degrees(1, 13, 37) + preview
    held = b"Exif\0\0" + exif
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(held) + 2) + held + jpeg[2:]


def _chart(page: fitz.Page) -> None:
    """Page 3. The bars are one shape each. The grid is one shape, and so is the red line."""
    page.insert_text((_LEFT, 90), "The cracks, month by month", fontname=_BOLD, fontsize=18, color=_NAVY)
    page.insert_text((_LEFT, 114), "New cracks found in the wall in the first half of 2026.", fontname=_SERIF,
                     fontsize=11)
    page.draw_rect(_CHART, color=None, fill=_PALE)
    grid = " ".join(f"{_CHART.x0 + 24} {HEIGHT - _FOOT + 32 * n} m {_CHART.x1 - 12} {HEIGHT - _FOOT + 32 * n} l"
                    for n in range(1, 6))
    add_content(page, f"q 0.75 0.78 0.82 RG 0.6 w {grid} S Q")
    tops = []
    for number, (month, found) in enumerate(_CRACKS):
        x, top = _CHART.x0 + 36 + 46 * number, _FOOT - 16 * found
        page.draw_rect(fitz.Rect(x, top, x + 28, _FOOT), color=None, fill=_NAVY)
        page.insert_text((x + 6, _FOOT + 14), month, fontname=_SANS, fontsize=8)
        page.insert_text((x + 11, top - 4), str(found), fontname=_SANS_BOLD, fontsize=8)
        tops.append((x + 14, top - 18))
    page.draw_line((_CHART.x0 + 24, _FOOT), (_CHART.x1 - 12, _FOOT), color=_GREY, width=1)
    page.draw_polyline(tops, color=_RED, width=1.5)
    page.insert_text((_SMALL.x0, _SMALL.y1 + 13), "The boat, as on page 2", fontname=_SERIF, fontsize=9)


def _stored_picture(page: fitz.Page) -> None:
    """Keep a small picture of ``page`` in the file, as some programs do for their sidebar."""
    doc = page.parent
    small = page.get_pixmap(matrix=fitz.Matrix(0.2, 0.2))
    stored = doc.get_new_xref()
    doc.update_object(stored, f"<< /Width {small.width} /Height {small.height} /ColorSpace /DeviceRGB "
                              "/BitsPerComponent 8 >>")
    doc.update_stream(stored, small.samples)
    doc.xref_set_key(page.xref, "Thumb", f"{stored} 0 R")


# ---- the signature ---------------------------------------------------------------------------------

_ROOM = 4096   # for the signature, in bytes
_ANY = 1111111111   # stands for a number that is known only when the file is written


def _sign(path: Path) -> None:
    """Sign the file, as a signing program does: at the end of it, over all of its bytes but the signature's own.
    The key is made for this, and thrown away. A viewer finds the signature whole, and does not know the signer."""
    doc = fitz.open(path)
    page = doc[0]
    picture, field, sealed = (doc.get_new_xref() for _ in range(3))
    area = fitz.Rect(200, 612, 380, 662)
    doc.update_object(picture, f"<< /Type /XObject /Subtype /Form /BBox [0 0 {area.width} {area.height}] /Resources "
                               "<< /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>")
    doc.update_stream(picture, (
        b"q 0.95 0.97 1 rg 0 0 180 50 re f 0.09 0.2 0.36 RG 0.8 w 0.4 0.4 179.2 49.2 re S 1.3 w "
        b"14 22 m 22 48 28 46 26 24 c 32 40 38 42 42 24 c 60 40 82 38 104 28 c S "
        b"BT /F1 7 Tf 0 g 10 9 Td (Signed by Edda Varn, 17 April 2026) Tj ET Q"))
    doc.update_object(sealed, (
        f"<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /adbe.pkcs7.detached /Name (Edda Varn) "
        f"/M (D:20260417101500+00'00') /Reason (I made this survey) /ByteRange [0 {_ANY} {_ANY} {_ANY}] "
        f"/Contents <{'00' * _ROOM}> >>"))
    doc.update_object(field, (
        f"<< /Type /Annot /Subtype /Widget /FT /Sig /T (surveyor) /F 132 /P {page.xref} 0 R /V {sealed} 0 R "
        f"/Rect [{area.x0} {HEIGHT - area.y1} {area.x1} {HEIGHT - area.y0}] /AP << /N {picture} 0 R >> >>"))
    doc.xref_set_key(page.xref, "Annots", f"[{field} 0 R]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<< /Fields [{field} 0 R] /SigFlags 3 >>")
    doc.saveIncr()
    doc.close()

    data = path.read_bytes()
    start = data.index(b"<" + b"00" * _ROOM + b">")
    end = start + 2 * _ROOM + 2
    where = f"0 {_ANY} {_ANY} {_ANY}".encode()
    data = data.replace(where, f"0 {start} {end} {len(data) - end}".encode().ljust(len(where)))
    signature = _signature_of(data[:start] + data[end:])
    path.write_bytes(data[:start + 1] + signature.hex().encode().ljust(2 * _ROOM, b"0") + data[end - 1:])


def _signature_of(data: bytes) -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Edda Varn"),
                      x509.NameAttribute(NameOID.EMAIL_ADDRESS, "edda.varn@harbour.example")])
    made = datetime.datetime(2026, 1, 5, tzinfo=datetime.UTC)
    signer = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
              .serial_number(x509.random_serial_number()).not_valid_before(made)
              .not_valid_after(made + datetime.timedelta(days=3650)).sign(key, hashes.SHA256()))
    return (pkcs7.PKCS7SignatureBuilder().set_data(data).add_signer(signer, key, hashes.SHA256())
            .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary]))
