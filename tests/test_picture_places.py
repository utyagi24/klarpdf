"""Where the pictures on a page are: `klarpdf.model.picture_places`, and `get_pictures` of the bridge (M217.4).

REDACT-53 checks plain pictures, one on two pages, and one that is stored turned. No test PDF has those that are here.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge.redaction import get_pictures
from klarpdf.model.picture_places import picture_places


@pytest.fixture
def doc():
    """Two pages that both start with the same picture."""
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 20, 10))
    pix.clear_with(90)
    doc = fitz.open()
    for _ in range(2):
        doc.new_page(width=300, height=200).insert_image((10, 10, 50, 30), stream=pix.tobytes("png"))
    return doc


def _draw(doc, number, instructions, shared=""):
    """Add ``instructions`` to a page. When ``shared`` says something about them, they are in a shared drawing."""
    page, new = doc[number].xref, doc.get_new_xref()
    doc.update_object(new, f"<</Type/XObject/Subtype/Form/BBox[0 0 300 200]{shared}>>" if shared else "<<>>")
    doc.update_stream(new, instructions)
    if shared:
        resources = int(doc.xref_get_key(page, "Resources")[1].split()[0])
        doc.xref_set_key(resources, f"XObject/Shared{number}", f"{new} 0 R")
        _draw(doc, number, b"q 1 0 0 1 100 0 cm /Shared%d Do Q" % number)
    else:
        doc.xref_set_key(page, "Contents", f"[{doc[number].get_contents()[0]} 0 R {new} 0 R]")


def _boxes(page):
    return [(place.xref > 0, *(round(n) for n in fitz.Quad(place.outline).rect)) for place in picture_places(page)]


INLINE = b"q 10 0 0 10 %d 100 cm BI /W 1 /H 1 /BPC 8 /CS /G ID a EI Q "


def test_a_picture_is_where_all_that_is_around_it_puts_it(doc):
    first = (True, 10, 10, 50, 30)
    (image,) = doc[0].get_images()
    _draw(doc, 0, b"Q Q 40 0 0 20 0 0 cm /Im Do",
          f"/Matrix[2 0 0 2 5 10]/Resources<</XObject<</Im {image[0]} 0 R>>>>")
    # The shared drawing makes it twice as large, and the page moves that by 100 points.
    assert _boxes(doc[0]) == [first, (True, 105, 150, 185, 190)]
    # One that has no names of its own uses those of the page. It also draws itself, which no viewer follows.
    _draw(doc, 1, b"/Shared1 Do 40 0 0 20 0 0 cm /%s Do" % image[7].encode(), "/Group<<>>")
    assert _boxes(doc[1]) == [first, (True, 100, 180, 140, 200)]
    doc[0].set_cropbox(fitz.Rect(5, 5, 250, 195))
    doc[0].set_rotation(90)
    assert _boxes(doc[0]) == [(True, 5, 5, 45, 25), (True, 100, 145, 180, 185)]


def test_get_pictures_lists_what_a_region_can_take(doc, tmp_path):
    (image,) = doc[0].get_images()
    _draw(doc, 0, INLINE % 200 + INLINE % 220)   # written in the page, so nothing says that they are the same
    _draw(doc, 1, b"q 30 40 -40 30 200 20 cm /%s Do Q" % image[7].encode())
    doc[1].insert_image((280, 150, 340, 180), xref=image[0])   # over the edge of the page
    doc[1].insert_image((400, 150, 460, 180), xref=image[0])   # beyond it
    doc.save(path := str(tmp_path / "pictures.pdf"))
    reply = get_pictures(path, [2])
    assert (reply["total_pictures"], reply["outside_the_page"]) == (3, 1)
    assert [one.get("outlines") for one in reply["pictures"]] == [
        None, [[[160.0, 150.0], [190.0, 110.0], [230.0, 140.0], [200.0, 180.0]]], None]
    everything = get_pictures(path)["pictures"]
    assert [one["same_picture_on"] for one in everything] == [[2], [], [], [1, 2], [1, 2], [1, 2]]
    assert everything[3:] == reply["pictures"]
    parts = [get_pictures(path, offset=n, max_chars=1) for n in range(6)]
    assert [one for part in parts for one in part["pictures"]] == everything
    assert [part["more_available"] for part in parts] == [True] * 5 + [False]
