"""Make the functional tests' PDFs (M212).

Run it from the repository's root to make them again: ``python functional_tests/pdfs/make_pdfs.py``. Name
one or more files after it to make only those. It writes each PDF beside this file. `README.md`, beside
it too, says what each one holds.

The PDFs are kept in the repository, so a case can name a file a person opens by hand. Making one
again gives the same pages, but not the same bytes: the file's ID and dates change.
"""

from __future__ import annotations

import random
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pymupdf as fitz
from berth_form import berth_form
from documents import HEIGHT as _HEIGHT
from documents import WIDTH as _WIDTH
from documents import add_content as _add_content
from documents import add_tags as _tag
from documents import annual_report, draw_lines, scanned_letter, tables, wrap
from dot_charts import sea_map, sightings
from downwards import downwards
from edge_marks import edge_marks
from harbour_bill import harbour_bill
from inspection import inspection
from mooring_permit import mooring_permit
from offer import offer
from overlaps import overlaps, two_labels
from pieces import pieces
from pump_manual import pump_manual
from references import references
from released import released
from settlement import settlement
from survey import survey

HERE = Path(__file__).resolve().parent


def _label(page: fitz.Page, lines: list[tuple[str, float]], turn: int) -> None:
    """Write ``lines`` at the top of ``page`` as it is shown, each with its font size.

    ``turn`` is the turn the file stores for the page. The text is drawn against it, so that it reads
    upright on screen.
    """
    y = 120.0
    for text, size in lines:
        point = fitz.Point(72, y) * page.derotation_matrix
        page.insert_text(point, text, fontsize=size, rotate=turn)
        y += size * 1.6


def six_pages(path: Path) -> None:
    """Six pages, each showing "Page N" in large letters at the top, and a bookmark each.

    Page 4 is wider than it is tall. Page 6 looks upright, but the file stores it turned a quarter
    turn: its paper is wide, its turn is 90, and its text is drawn turned the other way, as a scanner
    stores a page it turned upright.
    """
    doc = fitz.open()
    notes = {
        4: "This page is wider than it is tall.",
        6: "The file stores this page turned a quarter turn. It looks upright.",
    }
    for number in range(1, 7):
        wide = number in (4, 6)
        page = doc.new_page(width=_HEIGHT if wide else _WIDTH, height=_WIDTH if wide else _HEIGHT)
        turn = 90 if number == 6 else 0
        page.set_rotation(turn)
        lines = [(f"Page {number}", 48.0), (notes.get(number, "An ordinary page."), 14.0)]
        lines.append(("six-pages.pdf, made for KlarPDF's functional tests.", 10.0))
        _label(page, lines, turn)
    doc.set_toc([[1, f"Page {number}", number] for number in range(1, 7)])
    doc.set_metadata({"title": "six-pages.pdf", "subject": "KlarPDF functional tests", "creator": "make_pdfs.py"})
    doc.save(path, garbage=3, deflate=True)


# ---- the pieces the later files share -------------------------------------------------------------

#: Where a sample starts on its line, right of what describes it.
_SAMPLE_X = 330.0

_GREY = (0.35, 0.35, 0.35)
_WHITE = (1.0, 1.0, 1.0)
_BLACK = (0.0, 0.0, 0.0)


class _Sheet:
    """A page written down line by line: on the left what each line holds, on the right the sample."""

    def __init__(self, page: fitz.Page, title: str) -> None:
        self.page = page
        self.y = 72.0
        page.insert_text((72, self.y), title, fontsize=16)
        self.y += 40

    def describe(self, text: str) -> tuple[float, float]:
        """Write ``text`` on the left of the next line. Gives where the line's sample starts."""
        self.page.insert_text((72, self.y), text, fontsize=10, color=_GREY)
        at = (_SAMPLE_X, self.y)
        self.y += 34
        return at

    def sample(self, text: str, content: str, **how: Any) -> tuple[float, float]:
        """A line with ``content`` drawn as PyMuPDF's ``insert_text`` draws it. Gives where."""
        at = self.describe(text)
        self.page.insert_text(at, content, fontsize=how.pop("fontsize", 14), **how)
        return at


def _around(at: tuple[float, float], width: float, above: float = 19, below: float = 8) -> fitz.Rect:
    """A box over ``width`` points of a sample drawn at ``at``, with room above and below its letters."""
    return fitz.Rect(at[0] - 4, at[1] - above, at[0] + width, at[1] + below)


def _long(text: str, size: float = 14) -> float:
    return float(fitz.get_text_length(text, fontsize=size))


def _resource(page: fitz.Page, kind: str, name: str, value: str) -> None:
    """Give ``page`` the resource ``name`` of ``kind``, such as a font, for its content to use."""
    doc, holder, key = page.parent, page.xref, "Resources"
    for step in (kind, name):
        how, what = doc.xref_get_key(holder, key)
        if how == "xref":  # the resources, or the fonts among them, are an object of their own
            holder, key = int(what.split()[0]), step
        else:
            key = f"{key}/{step}"
    doc.xref_set_key(holder, key, value)


def _plain_font(doc: fitz.Document) -> str:
    """Helvetica, as a reference for a page's resources."""
    xref = doc.get_new_xref()
    doc.update_object(xref, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    return f"{xref} 0 R"


def _font_with_invisible_characters(doc: fitz.Document) -> str:
    """Helvetica, with four codes that draw nothing, take no room, and read as invisible characters:
    \\001 zero-width space, \\002 zero-width non-joiner, \\003 zero-width joiner, \\004 word joiner."""
    cmap = doc.get_new_xref()
    doc.update_object(cmap, "<<>>")
    doc.update_stream(cmap, b"""/CIDInit /ProcSet findresource begin 12 dict begin begincmap
/CMapName /Invisible def /CMapType 2 def
1 begincodespacerange <00> <FF> endcodespacerange
4 beginbfchar <01> <200B> <02> <200C> <03> <200D> <04> <2060> endbfchar
1 beginbfrange <20> <7E> <0020> endbfrange
endcmap end end""")
    widths = [0, 0, 0, 0] + [0] * 27 + [round(_long(chr(c), 1000)) for c in range(32, 127)]
    font = doc.get_new_xref()
    doc.update_object(font, f"""<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica
/Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [1 /space /space /space /space] >>
/FirstChar 1 /LastChar 126 /Widths [{" ".join(map(str, widths))}] /ToUnicode {cmap} 0 R >>""")
    return f"{font} 0 R"


def _picture_of(text: str, size: float = 14) -> fitz.Pixmap:
    """A picture of ``text``, black on white, with no text in it that a program can read."""
    doc = fitz.open()
    page = doc.new_page(width=_long(text, size) + 8, height=size + 8)
    page.insert_text((4, size + 1), text, fontsize=size)
    return page.get_pixmap(dpi=200)


def _colourful_picture(width: int = 120, height: int = 24) -> fitz.Pixmap:
    """A picture of many colours, as a photograph is."""
    samples = bytes(
        value for y in range(height) for x in range(width)
        for value in (255 * x // width, 255 * y // height, 255 * ((x // 6 + y // 6) % 2))
    )
    return fitz.Pixmap(fitz.csRGB, width, height, samples, False)


def _as_shapes(text: str, size: float = 14) -> fitz.Document:
    """``text`` as drawn shapes: it looks like text, and a program finds no letters in it."""
    doc = fitz.open()
    page = doc.new_page(width=_long(text, size) + 8, height=size + 8)
    page.insert_text((4, size + 1), text, fontsize=size)
    svg = page.get_svg_image(text_as_path=True)
    return fitz.open("pdf", fitz.open("svg", svg.encode()).convert_to_pdf())


def _save(doc: fitz.Document, path: Path, **metadata: str) -> None:
    doc.set_metadata({"title": path.name, "subject": "KlarPDF functional tests", "creator": "make_pdfs.py",
                      **metadata})
    doc.save(path, garbage=3, deflate=True)


# ---- Find's files (M213) --------------------------------------------------------------------------


def phrases(path: Path) -> None:
    """Three pages of phrases to search for: "fast car" in every shape, words that are hard to read as
    one word, and a page stored turned, with a word drawn at an angle over other lines."""
    doc = fitz.open()

    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    y = 90.0
    for line in ("The fast car won the race.", "Two superfast cars came second.",
                 "A car fast enough to win was late.", "FAST CAR was painted on the door.",
                 "Nobody had ever seen such a fast", "car before that day.",
                 "The fast red car did not finish.", "A fast-car club met at noon.",
                 "Was it the (fast car)? It was."):
        page.insert_text((72, y), line, fontsize=14)
        y += 17 if line.endswith("such a fast") else 40  # the phrase runs on to the next line
    page.insert_text((72, 750), "The last word on this page is fast", fontsize=14)

    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    page.insert_text((72, 60), "car is the first word on this page.", fontsize=14)
    _resource(page, "Font", "Lig", _font_with_joined_letters(doc))
    _add_content(page, f"BT /Lig 14 Tf 72 {_HEIGHT - 190} Td (The \001re door was shut.) Tj ET")
    page.insert_text((72, 240), "John ", fontsize=12)
    page.insert_text((72 + _long("John ", 12), 240), "SMITH said", fontsize=16)
    page.insert_text((72, 300), "Reference ZX4471 applies.", fontsize=14)
    page.insert_text((72, 340), "ZX4471", fontsize=14)
    page.insert_text((72 + _long("ZX4471"), 340), "old", fontsize=14, color=_WHITE)

    page = doc.new_page(width=_HEIGHT, height=_WIDTH)
    page.set_rotation(90)
    for y in (300, 340, 380):
        page.insert_text(fitz.Point(72, y) * page.derotation_matrix, "John Smith, account 4417-9902-5531",
                         fontsize=14, rotate=90)
    start = fitz.Point(130, 430) * page.derotation_matrix
    page.insert_text(start, "SAMPLE", fontsize=60, rotate=90, color=(0.8, 0.8, 0.8), overlay=False,
                     morph=(start, fitz.Matrix(30)))
    _save(doc, path)


def _font_with_joined_letters(doc: fitz.Document) -> str:
    """Helvetica, with the code \\001 for the single shape that joins "f" and "i"."""
    xref = doc.get_new_xref()
    doc.update_object(xref, """<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica
/Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [1 /fi] >> >>""")
    return f"{xref} 0 R"


def words(path: Path) -> None:
    """Three pages on how characters are read. Words split at the end of a line; one value, ZX4471, with other
    characters around it; and words with curly and straight quotes."""
    doc = fitz.open()

    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    page.insert_text((72, 72), "Words split at the end of a line", fontsize=16)
    _resource(page, "Font", "Soft", _font_with_a_soft_hyphen(doc))
    y = 120
    for line in ("The driver of the new auto-", "mobile was late again.",
                 "Nobody answered the tele\001", "phone that morning.", "The speaker was a well-",
                 "known writer.", "The claim was signed by Mary Smith-",
                 "Jones on Monday.", "Mary Smith-Jones paid the fee.", "She found a part-time job in the spring."):
        if "\001" in line:
            _add_content(page, f"BT /Soft 14 Tf 72 {_HEIGHT - y} Td ({line}) Tj ET")
        else:
            page.insert_text((72, y), line, fontsize=14)
        y += 40 if line.endswith(".") else 17
    page.insert_text((72, 750), "He was still reading the news-", fontsize=14)

    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    page.insert_text((72, 60), "paper when the train came in.", fontsize=14)
    for row, text in enumerate(("ZX4471", "ZX4471.", "(ZX4471)", "ZX4471-old", "old-ZX4471", "ZX4471/old",
                                "<Ref:ZX4471-9>", "a@ZX4471.com", "ZX4471_old", "ZX4471old")):
        page.insert_text((72, 120 + 34 * row), text, fontsize=14)

    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    page.insert_text((72, 72), "Curly quotes and straight ones", fontsize=16)
    _resource(page, "Font", "Curly", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                                     "/Encoding /WinAnsiEncoding >>")
    # In this encoding, 0x91 and 0x92 are the single curly quotes, 0x93 and 0x94 the double ones, and 0x84 the
    # low one that opens a quote in German.
    for row, text in enumerate(("The baker\x92s van was late.", "The baker's shop was shut.", "Two bakers left early.",
                                "The \x93tenant\x94 signed first.", 'The "tenant" signed last.',
                                "The \x91lessor\x92 was away.", "The 'lessor' came back.",
                                "The \x84mieter\x93 signed in Bonn.")):
        _add_content(page, f"BT /Curly 14 Tf 72 {_HEIGHT - 120 - 34 * row} Td ({text}) Tj ET")
    _save(doc, path)


def _font_with_a_soft_hyphen(doc: fitz.Document) -> str:
    """Helvetica, with the code \\001 for a hyphen that reads as a soft hyphen: one that is there only
    because the line ended."""
    cmap = doc.get_new_xref()
    doc.update_object(cmap, "<<>>")
    doc.update_stream(cmap, b"""/CIDInit /ProcSet findresource begin 12 dict begin begincmap
/CMapName /Soft def /CMapType 2 def
1 begincodespacerange <00> <FF> endcodespacerange
1 beginbfchar <01> <00AD> endbfchar
1 beginbfrange <20> <7E> <0020> endbfrange
endcmap end end""")
    font = doc.get_new_xref()
    doc.update_object(font, f"""<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica
/Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [1 /hyphen] >>
/ToUnicode {cmap} 0 R >>""")
    return f"{font} 0 R"


#: The long report's ordinary sentences. None holds a word a case searches for.
_SUBJECTS = ("The survey team", "Each crew", "The harbourmaster", "A small working group", "The council",
             "The night shift", "One contractor", "The records office", "Every volunteer", "The new pilot scheme")
_VERBS = ("measured", "reviewed", "recorded", "compared", "repaired", "inspected", "described", "approved",
          "delayed", "completed")
_OBJECTS = ("the depth of the channel", "the state of the quay", "the tide tables", "the cost of the works",
            "the lights along the pier", "the list of moorings", "the drainage plan", "the older charts",
            "the ferry timetable", "the sea wall")
_ENDS = ("during the spring", "before the weather changed", "with the help of local people", "at no extra cost",
         "in less than a week", "after a long delay", "as the plan required", "twice in the same month",
         "without closing the port", "and published the results")

#: What the long report's cases search for: the page, the line of its text, and the sentence.
_PLANTED = {
    (2, 12): "A brass lantern hung by the gate.",
    (4, 9): "A heron stood on the slipway.",
    (5, 20): "The lantern was lit at dusk.",
    (8, 30): "Someone had moved the lantern.",
    (9, 6): "Two boats passed the heron.",
    (9, 33): "By noon the heron had gone.",
    (11, 5): "The otters came back in March.",
    (13, 18): "One otter was seen near the lock.",
    (14, 25): "Otter tracks were found in the mud.",
    (15, 2): "A kestrel circled above the crane.",
    (15, 40): "The kestrel nested in the tower.",
    (16, 10): "Nobody disturbed the kestrel.",
    (17, 22): "The heron returned to the lagoon.",
    (19, 14): "An otter slept under the jetty.",
    (21, 16): "A second heron joined the first.",
    (28, 11): "The last heron left in autumn.",
}


def long_report(path: Path) -> None:
    """Thirty pages of paragraphs, for where a search starts and how it moves. A paragraph can go on over the
    page. The header is one drawing that every page shares."""
    pick = random.Random(213)
    header = fitz.open()
    header.new_page(width=_WIDTH, height=60).insert_text((72, 40), "Meridian Quarterly Review", fontsize=10,
                                                         color=_GREY)
    doc = fitz.open()
    width = _WIDTH - 144
    planted = dict(_PLANTED)
    rest: list[str] = []  # the lines of a paragraph that found no room on the page before
    for number in range(1, 31):
        page = doc.new_page(width=_WIDTH, height=_HEIGHT)
        page.insert_text((72, 84), f"Page {number}", fontsize=20)
        page.show_pdf_page(fitz.Rect(0, 0, _WIDTH, 60), header, 0, overlay=False)  # one copy for all pages
        line = 1
        while line <= 45:
            lines = rest or wrap(_sentences(pick, planted, number, line, width), width, "helv", 10)
            here, rest = lines[:46 - line], lines[46 - line:]
            draw_lines(page, (72, 100 + line * 14.5), here, width, 14.5, "helv", 10, ends=not rest)
            line += len(here) + (0 if rest else 1)
        page.clean_contents()  # one part in place of a dozen
    assert not planted, f"no room for {planted}"
    doc.set_toc([[1, f"Page {number}", number] for number in range(1, 31)])
    _save(doc, path)


def _sentences(pick: random.Random, planted: dict[tuple[int, int], str], page: int, line: int, width: float) -> str:
    """A paragraph that starts at ``line``. A planted sentence goes in where the text reaches its line."""
    text = ""
    for _ in range(pick.randint(4, 9)):
        reached = line + len(wrap(text, width, "helv", 10)) - 1
        due = next((at for at in planted if at[0] == page and at[1] <= reached), None)
        text += " " + (planted.pop(due) if due else
                       f"{pick.choice(_SUBJECTS)} {pick.choice(_VERBS)} {pick.choice(_OBJECTS)} {pick.choice(_ENDS)}.")
    return text


def page_content(path: Path) -> None:
    """The scope table's section *Page content*: four pages, each kind of text with a word of its own."""
    doc = fitz.open()

    # 1. Text that is hard to see, or cannot be seen, because of how it is drawn.
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    sheet = _Sheet(page, "Page 1: how text is drawn")
    plain = _plain_font(doc)
    _resource(page, "Font", "F1", plain)
    _resource(page, "Font", "Inv", _font_with_invisible_characters(doc))
    _resource(page, "ExtGState", "Clear", "<< /Type /ExtGState /ca 0 /CA 0 >>")
    special: list[str] = []
    sheet.sample("Ordinary text", "VISIBLEWORD")
    sheet.sample("White on the white page", "WHITEWORD", color=_WHITE)
    at = sheet.describe("White on a dark banner")
    page.draw_rect(_around(at, 130), color=_BLACK, fill=_BLACK)
    page.insert_text(at, "BANNERWORD", fontsize=14, color=_WHITE)
    at = sheet.describe("Black on a black box")
    page.draw_rect(_around(at, 130), color=_BLACK, fill=_BLACK)
    page.insert_text(at, "DARKWORD", fontsize=14)
    for text, sample in (
        ("Fully see-through", "/Clear gs BT /F1 14 Tf {x} {y} Td (CLEARWORD) Tj ET"),
        ("Set not to be painted, with no scan behind it", "BT /F1 14 Tf 3 Tr {x} {y} Td (GHOSTWORD) Tj ET"),
        ("In 0.1 point letters", "BT /F1 0.1 Tf {x} {y} Td (TINYWORD) Tj ET"),
        ("In letters of size 0", "BT /F1 0 Tf {x} {y} Td (ZEROWORD) Tj ET"),
        ("Squeezed to no width", "BT /F1 14 Tf 0 Tz {x} {y} Td (NARROWWORD) Tj ET"),
        ("With a zero-width space inside", "BT /Inv 14 Tf {x} {y} Td (SPA\001CEWORD) Tj ET"),
        ("With a zero-width joiner inside", "BT /Inv 14 Tf {x} {y} Td (JOIN\003ERWORD) Tj ET"),
        ("With a zero-width non-joiner inside", "BT /Inv 14 Tf {x} {y} Td (UNJO\002INEDWORD) Tj ET"),
        ("With an invisible joining character inside", "BT /Inv 14 Tf {x} {y} Td (GLU\004EDWORD) Tj ET"),
    ):
        x, y = sheet.describe(text)
        special.append(f"q {sample.format(x=x, y=_HEIGHT - y)} Q")
    _add_content(page, "\n".join(special))

    # 2. Text with something drawn on top of it.
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    sheet = _Sheet(page, "Page 2: text under something else")
    at = sheet.sample("Under a black box", "ROOMYWORD")
    page.draw_rect(_around(at, 130), color=_BLACK, fill=_BLACK)
    at = sheet.sample("Under a black box just as tall as the letters", "TIGHTWORD")
    page.draw_rect(_around(at, 130, 11, 1), color=_BLACK, fill=_BLACK)
    at = sheet.sample("Under a white box", "BLANKWORD")
    page.draw_rect(_around(at, 130), color=_WHITE, fill=_WHITE)
    at = sheet.sample("Under a picture of many colours", "PHOTOWORD")
    page.insert_image(_around(at, 130), pixmap=_colourful_picture(), keep_proportion=False)
    at = sheet.sample("Its second half under a white box", "HALFWORD")
    half = _long("HALF")
    page.draw_rect(_around((at[0] + half + 4, at[1]), 130 - half), color=_WHITE, fill=_WHITE)
    at = sheet.sample("Under a frame, which covers nothing", "FRAMEDWORD")
    page.draw_rect(_around(at, 130), color=_BLACK)

    # 3. Text cut off, and text outside the part of the page that shows. The paper is 792 wide, and the
    # page shows its left 612.
    page = doc.new_page(width=_HEIGHT, height=_HEIGHT)
    sheet = _Sheet(page, "Page 3: text cut off, and text outside the page")
    _resource(page, "Font", "F1", plain)
    special = []
    for text, sample, hidden, shown in (
        ("Cut off, all of it", "CUTWORD", _long("CUTWORD") + 4, 0.0),
        ("Its first half cut off", "SNIPWORD", _long("SNIP"), _long("WORD")),
        ("Only the end shows", "supernatural", _long("super") + 0.7, _long("natural")),
    ):
        x, y = sheet.describe(text)
        y = _HEIGHT - y
        special.append(f"q {x + hidden} {y - 6} {max(shown, 30) + 4} 24 re W n BT /F1 14 Tf {x} {y} Td "
                       f"({sample}) Tj ET Q")
    _add_content(page, "\n".join(special))
    at = sheet.describe("Outside the page, all of it")
    page.insert_text((_WIDTH + 30, at[1]), "OUTSIDEWORD", fontsize=14)
    at = sheet.describe("Its second half outside the page")
    page.insert_text((_WIDTH - _long("EDGE"), at[1]), "EDGEWORD", fontsize=14)
    at = sheet.describe("An account number that runs off the page")
    page.insert_text((_WIDTH - _long("Account 220885-10"), at[1]), "Account 220885-1063303", fontsize=14)
    page.set_cropbox(fitz.Rect(0, 0, _WIDTH, _HEIGHT))

    # 4. Scans, and words that are pictures or shapes.
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    sheet = _Sheet(page, "Page 4: scans, pictures and shapes")
    at = sheet.describe("A scan, with the text a program read from it")
    page.insert_image(fitz.Rect(at[0] - 4, at[1] - 15, at[0] + _long("SCANWORD") + 4, at[1] + 7),
                      pixmap=_picture_of("SCANWORD"))
    page.insert_text(at, "SCANWORD", fontsize=14, render_mode=3)
    at = sheet.sample("Ordinary text, with a scan's text over it", "TWICEWORD")
    page.insert_text((at[0] + 0.6, at[1] + 0.4), "TWICEWORD", fontsize=14.2, render_mode=3)
    at = sheet.describe("A picture, with no text a program can read")
    page.insert_image(fitz.Rect(at[0] - 4, at[1] - 15, at[0] + _long("PIXELWORD") + 4, at[1] + 7),
                      pixmap=_picture_of("PIXELWORD"))
    at = sheet.describe("Drawn shapes that look like letters")
    page.show_pdf_page(fitz.Rect(at[0] - 4, at[1] - 15, at[0] + _long("SHAPEWORD") + 4, at[1] + 7),
                       _as_shapes("SHAPEWORD"), 0)
    _save(doc, path)


def layers(path: Path) -> None:
    """The scope table's section *Layers*: text in layers that are on and off, and boxes in them."""
    doc = fitz.open()
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    on = doc.add_ocg("Street names", on=True)
    off = doc.add_ocg("Internal notes", on=False)
    screen = doc.add_ocg("Screen only", on=True)
    paper = doc.add_ocg("Paper only", on=False)
    doc.xref_set_key(screen, "Usage", "<< /View << /ViewState /ON >> /Print << /PrintState /OFF >> >>")
    doc.xref_set_key(paper, "Usage", "<< /View << /ViewState /OFF >> /Print << /PrintState /ON >> >>")
    sheet = _Sheet(page, "Layers: groups of content that can be shown or hidden")
    sheet.sample("In no layer", "PLAINWORD")
    sheet.sample("In a layer that is on", "ONWORD", oc=on)
    sheet.sample("In a layer that is off", "OFFWORD", oc=off)
    sheet.sample("In a layer for the screen only", "SCREENWORD", oc=screen)
    sheet.sample("In a layer for paper only", "PAPERWORD", oc=paper)
    at = sheet.sample("Under a box in the layer that is on", "SHADEDWORD")
    page.draw_rect(_around(at, 130), color=_BLACK, fill=_BLACK, oc=on)
    at = sheet.sample("Under a box in the layer that is off", "BAREWORD")
    page.draw_rect(_around(at, 130), color=_BLACK, fill=_BLACK, oc=off)
    at = sheet.describe("A text box in the layer that is off")
    box = page.add_freetext_annot(_around(at, 150, 14, 6), "BOXEDWORD", fontsize=12, text_color=_BLACK)
    box.set_oc(off)
    at = sheet.describe("A sticky note in the layer that is off")
    note = page.add_text_annot((at[0], at[1] - 14), "MUTEDWORD")
    note.set_oc(off)
    _save(doc, path)


def screen_reader(path: Path) -> None:
    """The scope table's section *Screen-reader layer*: a page tagged for screen readers. Some of its
    tags say something else than the letters on the page."""
    doc = fitz.open()
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    sheet = _Sheet(page, "Text given to screen readers")
    _resource(page, "Font", "F1", _plain_font(doc))
    _resource(page, "Font", "Lig", _font_with_joined_letters(doc))
    parts: list[str] = []
    tags: list[str] = []

    def tagged(text: str, drawing: str, kind: str = "Span", *, after: float | None = None, **says: str) -> None:
        """A line whose drawing a tag points at. ``says`` is what the tag says, such as ActualText.
        ``after`` puts it on the line before instead, that many points along."""
        x, y = sheet.describe(text) if after is None else (_SAMPLE_X + after, sheet.y - 34)
        number = len(tags)
        parts.append(f"/{kind} << /MCID {number} >> BDC {drawing.format(x=x, y=_HEIGHT - y)} EMC")
        tags.append(f"/S /{kind} /K {number} " + " ".join(f"/{key} ({value})" for key, value in says.items()))

    tagged("The tag spells out what the page shortens", "BT /F1 14 Tf {x} {y} Td (Patent ) Tj ET")
    tagged("", "BT /F1 14 Tf {x} {y} Td (No. US) Tj ET", after=_long("Patent "), ActualText="Number United States")
    tagged("", "BT /F1 14 Tf {x} {y} Td ( 8,301) Tj ET", after=_long("Patent No. US"))
    tagged("The tag says something else", "BT /F1 14 Tf {x} {y} Td (DRAWNWORD) Tj ET", ActualText="SPOKENWORD")
    tagged("The tag says more than the page", "BT /F1 14 Tf {x} {y} Td (see file) Tj ET", ActualText="123-45-6789")
    tagged("The tag gives an abbreviation in full", "BT /F1 14 Tf {x} {y} Td (Dr. Lee) Tj ET", E="Doctor Lee")
    tagged("The page joins two letters in one shape", "BT /Lig 14 Tf {x} {y} Td (\001rmWORD) Tj ET",
           ActualText="firmWORD")
    tagged("A signature drawn as lines",
           "q 1.5 w 1 0 0 1 {x} {y} cm 0 0 m 10 22 14 22 16 2 c 22 18 28 18 30 2 c 40 14 60 14 90 6 c S Q",
           ActualText="Signed: John Smith")
    x, y = sheet.describe("Written in the page itself, not in the tags")
    parts.append(f"/Span << /ActualText (INLINEWORD) >> BDC BT /F1 14 Tf {x} {_HEIGHT - y} Td (abbr.) Tj ET EMC")
    tagged("A picture with a description", "q 0.6 0.8 1 rg {x} {y} 60 20 re f Q", "Figure",
           Alt="Photo of the ALTWORD bridge")
    _add_content(page, "\n".join(parts))

    # A tag left behind by an editor: it points at nothing on the page, and still holds its words.
    _tag(page, tags, lost="/S /Span /ActualText (Signed: LOSTWORD)")
    _save(doc, path)


def lease(path: Path) -> None:
    """A short lease, tagged. Some of its tags say what a drawing or a joined letter reads as, and some say something
    else than the page shows: a drawn capital, dots that lead to a number, a name over two lines, a signature."""
    doc = fitz.open()
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    _resource(page, "Font", "F1", _plain_font(doc))
    _resource(page, "Font", "Lig", _font_with_joined_letters(doc))
    parts: list[str] = []
    tags: list[str] = []

    def piece(drawing: str, kind: str = "Span", **says: str) -> None:
        parts.append(f"/{kind} << /MCID {len(tags)} >> BDC {drawing} EMC")
        tags.append(f"/S /{kind} /K {len(tags)} " + " ".join(f"/{key} ({value})" for key, value in says.items()))

    def write(x: float, y: float, text: str, *, size: float = 14, font: str = "F1", **says: str) -> float:
        """A piece of a line. Gives where the next one starts."""
        piece(f"BT /{font} {size} Tf {x} {_HEIGHT - y} Td ({text}) Tj ET", **says)
        return x + _long(text.replace("\\001", "fi"), size)

    write(72, 90, "Deed of Lease", size=24)

    # A capital O, drawn as shapes in a blue square two lines high. The text goes on right beside it.
    ring = " ".join(f"{r} 0 m {r} {k} {k} {r} 0 {r} c -{k} {r} -{r} {k} -{r} 0 c -{r} -{k} -{k} -{r} 0 -{r} c "
                    f"{k} -{r} {r} -{k} {r} 0 c" for r, k in ((15, 8.3), (9, 5)))
    piece(f"q 1 0 0 1 72 {_HEIGHT - 164} cm 0.09 0.2 0.36 rg 0 0 40 40 re f 1 0 0 1 20 20 cm 1 0.85 0.4 rg {ring} f* Q",
          ActualText="O")
    write(114, 138, "nce a year the tenant pays the rent, in cash or by cheque,")
    x = write(114, 160, "at the harbour of")
    x = write(x, 160, "\\001", font="Lig", ActualText="fi")
    write(x, 160, "ce on the quay.")

    x = write(72, 210, "Rent for the first year")
    x = write(x, 210, " " + "." * 40 + " ", ActualText=" ")
    write(x, 210, "1,250")

    x = write(72, 250, "The quay is let to ")
    piece(f"BT /F1 14 Tf {x} {_HEIGHT - 250} Td (the party named in the first) Tj "
          f"{72 - x} -20 Td (schedule and its heirs) Tj ET", ActualText="Northgate Stone Ltd")
    write(72 + _long("schedule and its heirs"), 270, " for ten years.")

    x = write(72, 310, "The first payment was ")
    x = write(x, 310, "paid in full on 3 May", ActualText="paid in full on 3 May")
    write(x, 310, ".")

    x = write(72, 350, "Seen by ")
    x = write(x, 350, "Dr. Lee", E="Doctor Lee")
    write(x, 350, ", harbour master.")

    x = write(72, 420, "For the landlord: ")
    piece(f"q 1.5 w 1 0 0 1 {x} {_HEIGHT - 422} cm 0 0 m 12 30 18 30 20 2 c 28 24 36 24 40 2 c 54 18 82 18 124 8 c S Q",
          ActualText="John Smith")
    write(360, 420, "24 March 2026")

    # The seal: a picture. Its tag describes it.
    piece(f"q 1 0 0 1 480 {_HEIGHT - 440} cm 0.6 0.1 0.1 rg 0 0 50 50 re f 1 1 1 RG 2 w 8 8 34 34 re S Q", "Figure",
          Alt="Seal of the ALTWORD Trust")
    _add_content(page, "\n".join(parts))
    _tag(page, tags)
    _save(doc, path)


def annotations(path: Path) -> None:
    """The scope table's section *Annotations*: comments, text boxes, stamps, marks and media."""
    doc = fitz.open()
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    sheet = _Sheet(page, "Comments, marks, text boxes and stamps")

    at = sheet.describe("A sticky note")
    note = page.add_text_annot((at[0], at[1] - 14), "Ask Priya about the NOTEWORD figure.")
    note.set_info(title="Priya")
    reply = page.add_text_annot((at[0], at[1] - 14), "The REPLYWORD figure is right.")
    reply.set_info(title="Sam")
    reply.set_irt_xref(note.xref)

    for text, content, comment, add in (
        ("A highlight with a note", "MARKEDWORD", "Check the REMARKWORD here.", page.add_highlight_annot),
        ("An underline whose note repeats the text", "ECHOWORD", "ECHOWORD", page.add_underline_annot),
    ):
        at = sheet.sample(text, content)
        mark = add(_around((at[0] + 4, at[1]), _long(content) - 4, 13, 3))
        mark.set_info(content=comment)

    at = sheet.describe("A text box")
    page.add_freetext_annot(_around(at, 170, 14, 6), "TYPEDWORD", fontsize=12, text_color=_BLACK)
    at = sheet.describe("A text box whose plain copy differs from what shows")
    box = page.add_freetext_annot(_around(at, 170, 14, 6), "SHOWNWORD", fontsize=12, text_color=_BLACK)
    doc.xref_set_key(box.xref, "Contents", "(STALEWORD)")

    at = sheet.describe("A stamp")
    stamp = page.add_stamp_annot(_around(at, 150, 16, 8))
    _draw_annotation(doc, stamp.xref, 150 + 4, 24,
                     "0.8 0 0 RG 0.8 0 0 rg 1 1 152 22 re S BT /F1 14 Tf 10 6 Td (STAMPWORD) Tj ET")

    at = sheet.sample("Under a filled box drawn as a comment", "COVEREDWORD")
    square = page.add_rect_annot(_around(at, 130))
    square.set_colors(stroke=_BLACK, fill=_BLACK)
    square.update()

    at = sheet.sample("Under a redaction mark shown as an outline", "OUTLINEDWORD")
    page.add_redact_annot(_around(at, 130))
    at = sheet.sample("Under a redaction mark shown filled", "FILLEDWORD")
    mark = page.add_redact_annot(_around(at, 130))
    rect = _around(at, 130)
    _draw_annotation(doc, mark.xref, rect.width, rect.height, f"0 g 0 0 {rect.width} {rect.height} re f")
    _save(doc, path)


def _draw_annotation(doc: fitz.Document, xref: int, width: float, height: float, content: str) -> None:
    """Replace how the annotation or field ``xref`` looks with ``content``."""
    form = doc.get_new_xref()
    doc.update_object(form, f"<< /Type /XObject /Subtype /Form /BBox [0 0 {width} {height}] "
                            f"/Resources << /Font << /F1 {_plain_font(doc)} >> >> >>")
    doc.update_stream(form, content.encode("latin-1"))
    doc.xref_set_key(xref, "AP", f"<< /N {form} 0 R >>")


def form_fields(path: Path) -> None:
    """The scope table's section *Form fields*: what each field shows, and what it only stores."""
    doc = fitz.open()
    for _ in range(2):
        doc.new_page(width=_WIDTH, height=_HEIGHT)
    page, second = doc[0], doc[1]
    sheet = _Sheet(page, "Form fields")

    def field(text: str, name: str, value: str, on: fitz.Page = page, *, kind: int = fitz.PDF_WIDGET_TYPE_TEXT,
              height: float = 20, **how: Any) -> int:
        at = sheet.describe(text) if on is page else (_SAMPLE_X, 112.0)
        widget = fitz.Widget()
        widget.field_name, widget.field_type, widget.field_value = name, kind, value
        widget.rect = fitz.Rect(at[0] - 4, at[1] - 14, at[0] + 196, at[1] - 14 + height)
        widget.text_fontsize, widget.border_width, widget.border_color = 12, 1, _GREY
        for key, what in how.items():
            setattr(widget, key, what)
        on.add_widget(widget)
        return next(int(w.xref) for w in on.widgets() if w.field_name == name)

    field("A text field, also on page 2", "client", "FIELDWORD")
    second.insert_text((72, 72), "The same field again", fontsize=16)
    second.insert_text((72, 112), "A text field, also on page 1", fontsize=10, color=_GREY)
    field("", "client", "FIELDWORD", second)
    stale = field("A field that shows an old answer", "status", "SHOWNWORD")
    doc.xref_set_key(stale, "V", "(STOREDWORD)")
    amount = field("A field that formats its value", "amount", "$1,000")
    doc.xref_set_key(amount, "V", "(1000.4375)")
    field("A field too short for its value", "address", "A long answer that runs on past the edge OVERFLOWWORD")
    code = field("A field that shows stars", "code", "SECRETWORD", field_flags=fitz.PDF_TX_FIELD_IS_PASSWORD)
    _draw_annotation(doc, code, 200, 20, "0.35 G 0.5 0.5 199 19 re S BT /F1 12 Tf 2 6 Td (**********) Tj ET")
    field("A dropdown with a choice made", "illness", "CHOSENWORD", kind=fitz.PDF_WIDGET_TYPE_COMBOBOX,
          choice_values=[("EXPORTWORD", "CHOSENWORD"), ("D-08", "OTHERWORD")])
    field("A dropdown with no choice made", "ward", "", kind=fitz.PDF_WIDGET_TYPE_COMBOBOX,
          choice_values=["UNPICKEDWORD", "North"])
    field("A list that shows its first rows", "team", "LISTWORD", kind=fitz.PDF_WIDGET_TYPE_LISTBOX, height=34,
          choice_values=["LISTWORD", "ROWWORD", "Red", "Green", "Blue", "BELOWWORD"])
    sheet.y += 16
    blank = field("A blank field with a default, a tip and a name", "NAMEWORD", "", field_label="TIPWORD")
    doc.xref_set_key(blank, "DV", "(DEFAULTWORD)")
    hidden = field("A hidden field", "hidden", "HIDDENWORD")
    doc.xref_set_key(hidden, "F", "2")
    _save(doc, path)


def whole_file(path: Path) -> None:
    """The scope table's sections *Navigation* and *File level*: words everywhere but on the page."""
    doc = fitz.open()
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    _Sheet(page, "The first version").sample("Text a later version removed", "EARLIERWORD")
    doc.save(path)

    doc = fitz.open(path)
    page = doc[0]
    page.clean_contents()
    doc.update_stream(page.get_contents()[0], b" ")
    sheet = _Sheet(page, "In the file, but not on the page")
    sheet.sample("Ordinary text, on page 1", "PAGEWORD")
    at = sheet.sample("A web link", "click here")
    page.insert_link({"kind": fitz.LINK_URI, "from": _around(at, 70), "uri": "https://example.com/LINKWORD"})
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    _Sheet(page, "Page 2").sample("Where a bookmark goes", "Appendix")

    doc.set_toc([[1, "Contents", 1], [2, "About the BOOKMARKWORD", 2]])
    doc.set_xml_metadata('<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/">'
                         "<rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\"><rdf:Description "
                         "xmlns:dc=\"http://purl.org/dc/elements/1.1/\"><dc:source>XMPWORD</dc:source>"
                         "</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end=\"w\"?>")
    doc.embfile_add("ATTACHEDWORD.txt", b"INSIDEWORD", filename="ATTACHEDWORD.txt", desc="LEAFWORD")
    script = doc.get_new_xref()
    doc.update_object(script, "<< /S /JavaScript /JS (var note = 'SCRIPTWORD';) >>")
    doc.xref_set_key(doc.pdf_catalog(), "Names/JavaScript", f"<< /Names [(start) {script} 0 R] >>")
    doc.xref_set_key(doc.pdf_catalog(), "Names/Dests", f"<< /Names [(DESTWORD) [{page.xref} 0 R /Fit]] >>")
    doc.xref_set_key(doc.pdf_catalog(), "PageLabels", "<< /Nums [0 << /P (LABELWORD-) /S /D >>] >>")
    doc.xref_set_key(page.xref, "PieceInfo", "<< /OtherApp << /Private (PRIVATEWORD) >> >>")
    doc.xref_set_key(doc.pdf_catalog(), "PieceInfo", "<< /SearchIndex << /Private (INDEXWORD) >> >>")
    answers = doc.get_new_xref()
    doc.update_object(answers, "<<>>")
    doc.update_stream(answers, b"<xdp:xdp xmlns:xdp='http://ns.adobe.com/xdp/'><answer>XFAWORD</answer></xdp:xdp>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<< /Fields [] /XFA {answers} 0 R >>")
    video = doc.get_new_xref()
    doc.update_object(video, "<< /Type /Annot /Subtype /Screen /Rect [330 560 430 620] /T (VIDEOWORD) "
                             f"/P {page.xref} 0 R >>")
    doc.xref_set_key(page.xref, "Annots", f"[{video} 0 R]")
    _draw_annotation(doc, video, 100, 60, "0.2 0.2 0.5 rg 0 0 100 60 re f")
    doc.set_metadata({"title": "TITLEWORD", "author": "AUTHORWORD", "subject": "KlarPDF functional tests",
                      "keywords": "KEYWORDWORD", "creator": "make_pdfs.py"})
    unused = doc.get_new_xref()
    doc.update_object(unused, "<< /Note (UNUSEDWORD) >>")
    doc.saveIncr()  # so the first version stays in the file, and so does the unused note


#: Each file, and what makes it.
def harbour_chart(path: Path) -> None:
    """A cover, and a chart 200 inches wide and 200 inches high. That is the largest page that PDF 1.3 allows."""
    doc = fitz.open()
    _label(doc.new_page(width=_WIDTH, height=_HEIGHT), [("Harbour chart", 28), ("The chart is on page 2.", 14)], 0)
    side = 200 * 72
    chart = doc.new_page(width=side, height=side)
    for at in range(720, side, 720):   # a line for each 10 inches
        chart.draw_line((at, 0), (at, side), color=(0.7, 0.8, 0.9), width=4)
        chart.draw_line((0, at), (side, at), color=(0.7, 0.8, 0.9), width=4)
    coast = [(0, 9000), (4000, 8200), (7000, 9600), (10500, 8800), (side, 9900)]
    chart.draw_polyline(coast, color=(0.1, 0.3, 0.5), width=60)
    chart.insert_text((900, 2400), "Harbour chart", fontsize=1200)
    chart.insert_text((7230, 7260), "Berth 4", fontsize=10)
    doc.save(path, garbage=4, deflate=True)


def odd_link(path: Path) -> None:
    """One page with a web link. Its address, and the name of the program that made the file, hold what looks like the
    code of a web page."""
    doc = fitz.open()
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    at = _Sheet(page, "A link with an odd address").sample("A web link", "Search for a quay")
    page.insert_link({"kind": fitz.LINK_URI, "from": _around(at, 120),
                      "uri": "https://ashdown.example/search?for=<b>quay</b>&amp;page=2"})
    _save(doc, path, creator="Offer <b>maker</b> 2")


def named_place(path: Path) -> None:
    """Four pages. A link on page 1 names a place on page 3, and the file's list of such places is written inside its
    top-level object."""
    doc = fitz.open()
    for title in ("Visiting the harbour", "Opening hours", "Tides", "How to find us"):
        doc.new_page().insert_text((72, 90), title, fontsize=20)
    first, third = doc[0], doc[2]
    first.insert_text((72, 140), "To the tide table", fontsize=12, color=(0.1, 0.3, 0.8))
    third.insert_text((72, 550), "Tide table", fontsize=14)
    link = doc.get_new_xref()
    box = fitz.Rect(70, 126, 170, 146) * ~first.transformation_matrix
    doc.update_object(link, f"<</Type/Annot/Subtype/Link/Rect[{box.x0} {box.y0} {box.x1} {box.y1}]/Border[0 0 0]"
                            "/Dest(tide-table)>>")
    doc.xref_set_key(first.xref, "Annots", f"[{link} 0 R]")
    place = f"[{third.xref} 0 R/XYZ 72 307 0]"   # 535 points down a page of 842
    doc.xref_set_key(doc.pdf_catalog(), "Names", f"<</Dests<</Names[(tide-table){place}]>>>>")
    _save(doc, path)


def shared_mark(path: Path) -> None:
    """Two pages that list the same highlight, by another program."""
    doc = fitz.open()
    for number in (1, 2):
        page = doc.new_page(width=_WIDTH, height=_HEIGHT)
        page.insert_text((72, 90), f"Notice to skippers, sheet {number}", fontsize=16)
    first, second = doc[0], doc[1]
    mark = first.add_highlight_annot(fitz.Rect(72, 74, 196, 96))
    mark.set_info(title="N. Lindqvist")
    mark.update()
    doc.xref_set_key(mark.xref, "NM", "(shared-by-both)")
    doc.xref_set_key(second.xref, "Annots", f"[{mark.xref} 0 R]")
    _save(doc, path)


def marks_in_page(path: Path) -> None:
    """One page with a sticky note and a redaction mark. Both are written inside the page, and have no number."""
    doc = fitz.open()
    page = doc.new_page(width=_WIDTH, height=_HEIGHT)
    page.insert_text((72, 90), "Notice to skippers", fontsize=16)
    page.insert_text((72, 130), "The cutter Ashdown Rose leaves from berth 12.", fontsize=12)
    [words] = page.search_for("berth 12")
    icon, words = (fitz.Rect(box) * ~page.transformation_matrix for box in ((400, 114, 420, 134), words))
    about = "/Type/Annot/F 4/T(Priya)/Rect[{0.x0:.1f} {0.y0:.1f} {0.x1:.1f} {0.y1:.1f}]".format
    note = f"<<{about(icon)}/Subtype/Text/Name/Note/Contents(Ask which cutter is meant.)>>"
    doc.xref_set_key(page.xref, "Annots", f"[{note}<<{about(words)}/Subtype/Redact/IC[0 0 0]>>]")
    _save(doc, path)


_FILES: dict[str, Callable[[Path], None]] = {
    "harbour-chart.pdf": harbour_chart,
    "six-pages.pdf": six_pages,
    "phrases.pdf": phrases,
    "words.pdf": words,
    "long-report.pdf": long_report,
    "page-content.pdf": page_content,
    "layers.pdf": layers,
    "screen-reader.pdf": screen_reader,
    "lease.pdf": lease,
    "annotations.pdf": annotations,
    "form-fields.pdf": form_fields,
    "whole-file.pdf": whole_file,
    "berth-form.pdf": lambda path: _save(berth_form(), path),
    "annual-report.pdf": lambda path: _save(annual_report(), path),
    "tables.pdf": lambda path: _save(tables(), path),
    "scanned-letter.pdf": lambda path: _save(scanned_letter(), path),
    "references.pdf": lambda path: _save(references(), path),
    "pump-manual.pdf": lambda path: _save(pump_manual(), path),
    "sightings.pdf": lambda path: _save(sightings(), path),
    "sea-map.pdf": lambda path: _save(sea_map(), path),
    "edge-marks.pdf": lambda path: _save(edge_marks(), path),
    "settlement.pdf": lambda path: settlement().save(path, garbage=3, deflate=True),
    "overlaps.pdf": lambda path: _save(overlaps(), path),
    "two-labels.pdf": lambda path: _save(two_labels(), path),
    "pieces.pdf": lambda path: _save(pieces(), path),
    "survey.pdf": survey,
    "downwards.pdf": lambda path: _save(downwards(), path),
    "released.pdf": lambda path: _save(released(), path),
    "inspection.pdf": lambda path: _save(inspection(), path),
    "mooring-permit.pdf": lambda path: _save(mooring_permit(), path),
    "offer.pdf": lambda path: offer().save(path, garbage=3, deflate=True),
    "harbour-bill.pdf": lambda path: _save(harbour_bill(), path),
    "odd-link.pdf": odd_link,
    "named-place.pdf": named_place,
    "shared-mark.pdf": shared_mark,
    "marks-in-page.pdf": marks_in_page,
}


def main() -> None:
    """Make the files named on the command line, or all of them."""
    for name in sys.argv[1:] or _FILES:
        _FILES[name](HERE / name)


if __name__ == "__main__":
    main()
