"""The test PDFs that look like real documents: a report, tables and scanned letters (M213).

The other PDFs hold one kind of content to a line, each with a label. These hold what people search in:
paragraphs in columns, tables, pictures pasted over text, and pages from a scanner. ``make_pdfs.py`` makes
the files, and `README.md` says what each one holds. Every word and picture here is made up.
"""

from __future__ import annotations

import math
import random

import pymupdf as fitz

#: US Letter, in points, upright.
WIDTH, HEIGHT = 612, 792

Color = tuple[float, float, float]
_BLACK: Color = (0.0, 0.0, 0.0)
_WHITE: Color = (1.0, 1.0, 1.0)
_GREY: Color = (0.55, 0.55, 0.55)
_NAVY: Color = (0.09, 0.2, 0.36)

#: PyMuPDF's names for the fonts every PDF reader has: Times, Helvetica and Courier.
_SERIF, _BOLD, _ITALIC, _SANS, _SANS_BOLD = "tiro", "tibo", "tiit", "helv", "hebo"
_TYPED, _TYPED_BOLD = "cour", "cobo"


# ---- text in paragraphs ----------------------------------------------------------------------------


def add_content(page: fitz.Page, content: str) -> None:
    """Add drawing instructions to the end of ``page``'s content. Its y grows upwards from the foot."""
    doc = page.parent
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, content.encode("latin-1"))
    page.wrap_contents()  # so nothing the content before it set up carries on
    first = page.get_contents()
    doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{n} 0 R" for n in [*first, xref]) + "]")


def add_tags(page: fitz.Page, tags: list[str], lost: str = "") -> None:
    """Give the file its tree of tags: one for each marked piece of ``page``, in order. ``lost`` is one more, which
    points at nothing."""
    doc = page.parent
    root, whole, tree = (doc.get_new_xref() for _ in range(3))
    children = []
    for tag in tags:
        xref = doc.get_new_xref()
        doc.update_object(xref, f"<< /Type /StructElem /P {whole} 0 R /Pg {page.xref} 0 R {tag} >>")
        children.append(xref)
    parents = " ".join(f"{xref} 0 R" for xref in children)
    last = ""
    if lost:
        xref = doc.get_new_xref()
        doc.update_object(xref, f"<< /Type /StructElem /P {whole} 0 R {lost} >>")
        last = f" {xref} 0 R"
    doc.update_object(whole, f"<< /Type /StructElem /S /Document /P {root} 0 R /K [{parents}{last}] >>")
    doc.update_object(tree, f"<< /Nums [0 [{parents}]] >>")
    doc.update_object(root, f"<< /Type /StructTreeRoot /K {whole} 0 R /ParentTree {tree} 0 R >>")
    doc.xref_set_key(page.xref, "StructParents", "0")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    doc.xref_set_key(doc.pdf_catalog(), "MarkInfo", "<< /Marked true >>")


def _long(text: str, font: str, size: float) -> float:
    return float(fitz.get_text_length(text, fontname=font, fontsize=size))


def wrap(text: str, width: float, font: str, size: float) -> list[str]:
    """Break ``text`` into lines as a word processor does. A "~" in a word is where it may be split."""
    lines, line = [], ""
    for word in text.split():
        longer = f"{line} {word.replace('~', '')}".strip()
        if _long(longer, font, size) <= width:
            line = longer
            continue
        head, split, tail = word.partition("~")
        if split and _long(f"{line} {head}-", font, size) <= width:
            lines.append(f"{line} {head}-")
            line = tail
            continue
        lines.append(line)
        line = head + tail
    return [*lines, line]


def draw_lines(page: fitz.Page, at: tuple[float, float], lines: list[str], width: float, pitch: float,
               font: str = _SERIF, size: float = 11, *, ends: bool = True, word_by_word: bool = False,
               color: Color = _BLACK) -> float:
    """Draw ``lines`` with both edges straight, ``pitch`` points apart. Gives where the next line goes.

    The last line keeps its own length if the paragraph ``ends`` there. Each line is one piece of text whose
    spaces are stretched, as Word does it. ``word_by_word`` puts down each word on its own, with no space in
    the file between them, as LaTeX does.
    """
    x, y = at
    page.insert_font(fontname=font)
    pieces = []
    for number, line in enumerate(lines, 1):
        words = line.split()
        stretch = 0.0 if ends and number == len(lines) else (width - _long(line, font, size)) / max(1, len(words) - 1)
        if word_by_word:
            along = x
            for word in words:
                page.insert_text((along, y), word, fontname=font, fontsize=size, color=color)
                along += _long(word + " ", font, size) + stretch
        else:
            text = line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
            pieces.append(f"1 0 0 1 {x} {page.rect.height - y:.2f} Tm {stretch:.3f} Tw ({text}) Tj")
        y += pitch
    if pieces:
        add_content(page, f"q BT {' '.join(map(str, color))} rg /{font} {size} Tf {' '.join(pieces)} ET Q")
    return y


def _paragraph(page: fitz.Page, at: tuple[float, float], width: float, text: str, *, font: str = _SERIF,
               size: float = 11, pitch: float = 14.6, room: int | None = None, word_by_word: bool = False,
               color: Color = _BLACK) -> tuple[float, str]:
    """Draw a paragraph, or its first ``room`` lines. Gives where the next line goes, and the text left over."""
    lines = wrap(text, width, font, size)
    here = lines[:room]
    y = draw_lines(page, at, here, width, pitch, font, size, ends=here == lines, word_by_word=word_by_word, color=color)
    return y, " ".join(lines[len(here):])


# ---- pictures --------------------------------------------------------------------------------------


def photograph(width: int = 260, height: int = 170, seed: int = 1) -> bytes:
    """A harbour at sunset, made up: sky, sun, hills and water, in a photograph's many colours."""
    pick = random.Random(seed)
    horizon = height * 0.55
    hills = [horizon - 18 - 14 * math.sin(x / 31 + seed) - 7 * math.sin(x / 11) for x in range(width)]
    sun = (width * 0.7, horizon - 34)
    out = bytearray()
    for y in range(height):
        for x in range(width):
            if y < hills[x]:
                t = y / horizon
                in_sun = math.hypot(x - sun[0], y - sun[1]) < 13
                rgb = (250.0, 236.0, 190.0) if in_sun else (90 + 150 * t, 110 + 60 * t, 170 - 60 * t)
            elif y < horizon:
                rgb = (46.0, 58.0, 66.0)
            else:
                t = (y - horizon) / (height - horizon)
                glint = 70 if abs(x - sun[0]) < 10 + 25 * t and pick.random() < 0.5 else 0
                rgb = (70 + glint - 30 * t, 95 + glint - 40 * t, 130 - 40 * t)
            grain = pick.randint(-7, 7)
            out += bytes(max(0, min(255, int(value + grain))) for value in rgb)
    return bytes(fitz.Pixmap(fitz.csRGB, width, height, bytes(out), False).tobytes("jpeg", jpg_quality=70))


def _seal(size: int = 90) -> fitz.Pixmap:
    """A red ring, see-through inside and outside, as a rubber stamp leaves on a letter."""
    out = bytearray()
    for y in range(size):
        for x in range(size):
            far = math.hypot(x - size / 2, y - size / 2) / (size / 2)
            out += bytes((178, 34, 34, 255) if 0.72 < far < 0.98 else (0, 0, 0, 0))
    return fitz.Pixmap(fitz.csRGB, size, size, bytes(out), True)


def _see_through(width: int, height: int, rgb: tuple[int, int, int], solid: int) -> fitz.Pixmap:
    """A flat colour that lets what is under it show. ``solid`` goes from 0 to 255."""
    pixel = bytes((*(value * solid // 255 for value in rgb), solid))
    return fitz.Pixmap(fitz.csRGB, width, height, pixel * (width * height), True)


# ---- annual-report.pdf -----------------------------------------------------------------------------

_INTRO = (
    "In a year of storms and repairs, the harbour stayed open on all but four days. This report says what was done, "
    "what it cost, and what the members of the Trust are asked to decide at their meeting in the spring.")

#: The article on page 1. Its lines break where they do on purpose: see README.md before changing a word.
_FIRST_COLUMN = (
    "The Trust opened the year with one large task. The tidal barrier commission had asked for a full survey of "
    "the outer wall, and the work could not begin until the winter storms had passed. In March the survey vessel "
    "Corvina left the inner basin, and for eleven weeks her crew measured the seabed, metre by metre, from the "
    "old lighthouse to the mouth of the river. Their find~ings changed the plan for the whole of the decade.",
    "Most of the wall is sound. Its northern end is not, and there the sea has worn away the footing to a depth of "
    "almost two metres. The engineers advised the Trust to rebuild that part in stone rather than in concrete, "
    "because stone can be mended a block at a time. Members were told in June, and they agreed the extra cost "
    "without a vote. Work on the approach road, the drains and the other infra~structure around the quay will "
    "wait until the wall is finished.",
    "Trade was better than anyone expected. The ferry carried more people than in any year since the bridge was "
    "built, and the fish market took on nine more stalls. Harbour dues rose by a tenth. Against that, the price "
    "of dredging went up twice, and the Trust paid for a new pilot boat out of its savings. The accounts on the "
    "following pages show how each of these sums was spent, and what is left for the year to come.",
    "Nobody has yet found a way to make dredging cheap, and the channel fills with silt every spring. The Trust "
    "tried a smaller machine for a month. It worked well in the marina, where the mud is soft, and badly in the "
    "channel, where it is not. The machine went back to its maker in August, and the old dredger went back to work.")
_OVER_THE_COLUMN = (
    "The board met nine times. It also received a letter, late in the autumn, on paper and by hand, from the tidal "
    "barrier commission. The letter praised the survey and asked two questions about money. The board answered both "
    "of them within the week, and it published the answers so that every member could read them.")
_SECOND_COLUMN = (
    "Safety was the second large task. Two people fell from the fish quay in the first half of the year, and both "
    "were pulled out unhurt. The Trust put up a rail, moved the lamps closer together, and painted the edge "
    "white. Nobody has fallen since. The harbour school taught four hundred children to swim, which is more than "
    "in the three years before it put together.",
    "The old customs house was sold in September. It had stood empty for eleven years, and its roof let in the "
    "rain. The buyer will turn it into workshops for boat builders, and the Trust kept the clock. It now hangs "
    "above the ticket office, where it runs four minutes fast.",
    "Work on the drains begins in February. It will close the lower road for six weeks, and lorries will come in "
    "by the north gate. The Trust has written to every tenant, and it will open the gate from five in the morning. "
    "Anyone who needs to bring in a large load should ring the harbour office a day before.",
    "Eleven volunteers count the birds on the mud flats each month. They saw more terns than last year and fewer "
    "geese. The Trust has moved the summer moorings a little further out, so that the birds can feed in peace, and "
    "no boat owner has complained. A hide with a bench and a small stove will be built beside the marina.")
_OVER_THE_PAGE = (
    "Next year the Trust will do three things. It will finish the northern end of the wall, it will buy a second "
    "pilot boat for the winter, and it will ask the coastal pilots association to train its crews. None of this "
    "needs new borrowing. The money comes from the sale of the customs house, and from a grant that the county "
    "promised in the spring and paid in the autumn.")
_BESIDE_THE_PHOTOGRAPH = (
    "The photograph shows the outer wall from the west. The pale stone at its northern end is the part that will be "
    "rebuilt, and the crane beside it was hired for the survey. At low water the footing can be seen from the "
    "lighthouse, and visitors often ask what the iron rings are for. They held the chains that closed the harbour "
    "in wartime.")
_PANEL = (
    "In short: the wall will be mended in stone, the ferry had its best year, and the Trust owes nothing. Members "
    "who want the full accounts can ask for them at the harbour office, or read them on the pages that follow.")
_UNDER_THE_PHOTOGRAPH = (
    "Somebody pasted a photograph over part of this paragraph. The names of the four contractors stood here before it "
    "was added, and the file still holds them: Ashdown Marine, Pelican Dredging, Northgate Stone and Quayside "
    "Electrical were paid in full. A reader sees the start of each line and the end of it, and in between only the "
    "picture. The last line of the paragraph is below the picture, so all of it can be read.")
_AUDITORS = (
    "he auditors visited the Trust in October and read the books from the first page to the last. They found no "
    "fault, and they said so in a short letter that hangs in the office. They asked for one change: from next year, "
    "every payment above two hundred pounds will need two signatures.")
_NAMES = (
    "<p>The new members are José Álvarez, Zoë Müller, Jürgen Strauß and Łucja Żak. Rene\u0301 Fauche\u0301 left in "
    "May. The lease runs for 2024\u20132029, and the board\u2014after a long talk\u2014renewed it. Room\u00a014 is "
    "free. The temperature fell to \u22125 degrees. A co\u2011operative runs the café.</p>"
    "<p>Partners abroad: Порт Одесса, Λιμάνι Πειραιά, 東京港湾局 and נמל חיפה.</p>")
_DECISIONS = (
    "Whether to spend the money left from the sale of the customs house on the northern end of the wall, or to keep "
    "half of it as savings against another hard winter.",
    "Whether the marina should stay open at night. The board thinks that it should, with a watchman from May to "
    "September and a locked gate for the rest of the year.",
    "Who should stand for the two empty seats on the board. Names can be sent to the harbour office until the last "
    "day of January.")


def _report_page(doc: fitz.Document, number: int) -> fitz.Page:
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text((54, 40), "Meridian Harbour Trust  |  Annual Report", fontname=_SANS, fontsize=8, color=_GREY)
    page.insert_text((WIDTH - 60, 765), str(number), fontname=_SANS, fontsize=8, color=_GREY)
    page.draw_line((54, 46), (WIDTH - 54, 46), color=_GREY, width=0.5)
    return page


def annual_report() -> fitz.Document:
    """Three pages: an article in two columns, a page of pictures, and a page of small print."""
    doc = fitz.open()
    page = _report_page(doc, 1)
    rest = _article(page)
    page = _report_page(doc, 2)
    _picture_page(page, rest)
    page = _report_page(doc, 3)
    _small_print(page)
    for page in doc:
        page.clean_contents()
    doc.subset_fonts()  # only the letters used: 0.2 MB in place of 2
    return doc


def _article(page: fitz.Page) -> str:
    """Page 1. Gives the text that goes on over the page."""
    left, right, width, top = 54.0, 318.0, 240.0, 172.0
    page.insert_text((left, 86), "The year on the water", fontname=_BOLD, fontsize=24, color=_NAVY)
    _paragraph(page, (left, 110), 504, _INTRO, font=_ITALIC, size=12, pitch=16)
    page.draw_line((306, top - 12), (306, 720), color=_GREY, width=0.5)
    y = top
    for text in _FIRST_COLUMN:
        y = _paragraph(page, (left, y), width, text)[0] + 6
    _, rest = _paragraph(page, (left, y), width, _OVER_THE_COLUMN, room=2)
    y = _paragraph(page, (right, top), width, rest, word_by_word=True)[0] + 6
    for text in _SECOND_COLUMN:
        y = _paragraph(page, (right, y), width, text, word_by_word=True)[0] + 6
    return _paragraph(page, (right, y), width, _OVER_THE_PAGE, room=3, word_by_word=True)[1]


def _picture_page(page: fitz.Page, rest: str) -> None:
    """Page 2: text beside a photograph and on it, on a dark panel, and under pictures."""
    y = _paragraph(page, (54, 80), 504, rest)[0]
    page.insert_image(fitz.Rect(318, y + 8, 558, y + 165), stream=photograph())
    page.insert_text((326, y + 158), "Photograph: the outer wall at dusk", fontname=_SANS, fontsize=9, color=_WHITE)
    page.insert_text((318, y + 178), "Figure 1. The harbour from the old lighthouse.", fontname=_ITALIC, fontsize=9)
    _paragraph(page, (54, y + 18), 250, _BESIDE_THE_PHOTOGRAPH)

    y += 200
    page.draw_rect(fitz.Rect(54, y, 558, y + 50), color=_NAVY, fill=_NAVY)
    _paragraph(page, (68, y + 22), 476, _PANEL, font=_SANS, size=10, pitch=14, color=_WHITE)

    y += 78
    page.insert_text((54, y), "Pictures over the words", fontname=_BOLD, fontsize=14, color=_NAVY)
    y = _paragraph(page, (54, y + 20), 504, _UNDER_THE_PHOTOGRAPH)[0]
    # over the middle of the second and third of its four lines
    page.insert_image(fitz.Rect(330, y - 54.3, 470, y - 25.6), stream=photograph(seed=4), keep_proportion=False)

    y += 16
    before = "Signed for the Trust by "
    page.insert_text((54, y), before + "Eleanor Whitcombe, treasurer.", fontname=_SERIF, fontsize=11)
    x = 54 + _long(before, _SERIF, 11)
    page.insert_image(fitz.Rect(x + 8.8, y - 26.5, x + 59.8, y + 24.5), pixmap=_seal())  # over the "e" and the "it"
    y += 46
    before = "A pale strip lies over the word "
    page.insert_text((54, y), before + "Saltmarsh, and it can still be read.", fontname=_SERIF, fontsize=11)
    x = 54 + _long(before, _SERIF, 11)
    page.insert_image(fitz.Rect(x - 2, y - 12, x + _long("Saltmarsh", _SERIF, 11) + 2, y + 4),
                      pixmap=_see_through(40, 10, (250, 220, 60), 90))


def _small_print(page: fitz.Page) -> None:
    """Page 3: a spaced-out heading, a large first letter, notes, names, other alphabets and a list."""
    page.insert_font(fontname=_SANS)
    add_content(page, f"q BT /{_SANS} 18 Tf 9 Tc 54 {HEIGHT - 90} Td (STATEMENT OF) Tj 0 -26 Td (ACCOUNTS) Tj ET Q")
    page.insert_text((54, 176), "T", fontname=_BOLD, fontsize=42, color=_NAVY)
    lines = wrap(_AUDITORS, 470, _SERIF, 11)
    y = draw_lines(page, (54 + _long("T", _BOLD, 42), 148), lines, 474, 14.6) + 18

    x = 54.0
    for text, font, size, up in (
        ("Total revenue", _SERIF, 11, 0), ("2", _SERIF, 7, 4), (" rose, and the ferry ", _SERIF, 11, 0),
        ("Meridian", _ITALIC, 11, 0), (" Star", _BOLD, 11, 0), (" earned most of it.", _SERIF, 11, 0),
    ):
        page.insert_text((x, y - up), text, fontname=font, fontsize=size)
        x += _long(text, font, size)
    page.insert_htmlbox(fitz.Rect(54, y + 10, 558, y + 120), _NAMES,
                        css="* {font-family: serif; font-size: 11pt} p {margin: 0 0 6pt 0; text-align: justify}")
    y += 138
    page.insert_text((54, y), "What the members are asked to decide", fontname=_BOLD, fontsize=14, color=_NAVY)
    y += 20
    for number, text in enumerate(_DECISIONS, 1):
        page.insert_text((54, y), f"{number}.", fontname=_SERIF, fontsize=11)
        y = _paragraph(page, (72, y), 486, text)[0] + 4
    page.draw_line((54, 700), (160, 700), color=_GREY, width=0.5)
    page.insert_text((54, 714), "2", fontname=_SERIF, fontsize=6)
    page.insert_text((59, 717), "Before the sale of the old customs house.", fontname=_SERIF, fontsize=8.5)


# ---- tables.pdf ------------------------------------------------------------------------------------

_INCOME = (
    ("Harbour dues", "4,512", "4,102", "Up by a tenth"),
    ("Ferry tickets", "2,870", "2,433", "The best year since the\nbridge was built"),
    ("Rent from the fish market\nand the workshops", "1,204", "1,150", "Nine more stalls"),
    ("Deferred income released\nfrom the harbour school\ngrant", "310", "295", "See note 7"),
    ("Dredging", "(1,966)", "(1,204)", "The price rose twice"),
    ("Repairs to the outer wall", "(2,340)", "(415)", "Paid to Northgate Stone,\nPelican Dredging and\nAshdown Marine"),
    ("Pilot boat", "(780)", "nil", ""),
    ("Net result for the year", "3,810", "6,361", "12.5% of income"),
)
_BERTHS = (
    ("North quay", "42", "3", "11", "Ashdown Marine Engineering Limited"),
    ("Fish quay and icehouse", "18", "0", "26", "Fishermen's Cooperative of Lower Meridian"),
    ("Marina", "120", "14", "5", "Private owners"),
)
_SUPPLIERS = (
    "Pelican Dredging", "Northgate Stone", "Quayside Electrical", "Brightwater Paints", "Castle Rope Works",
    "Harbour Lamps and\nSignal Company", "Whitcombe and Daughters", "Tern Printing", "Lock Street Garage")


def _cell(page: fitz.Page, box: fitz.Rect, text: str, align: str = "left", font: str = _SANS,
          color: Color = _BLACK) -> None:
    """Write the lines of ``text`` in a cell, one under another."""
    for number, line in enumerate(text.split("\n")):
        room = box.width - 8 - _long(line, font, 9)
        x = box.x0 + 4 + {"left": 0.0, "centre": room / 2, "right": room}[align]
        page.insert_text((x, box.y0 + 12 + number * 11), line, fontname=font, fontsize=9, color=color)


def tables() -> fitz.Document:
    """Three pages: two tables with lines, and one with none that goes on over the page."""
    doc = fitz.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    y = _income_table(page)
    _berths_table(page, y + 40)
    pick = random.Random(7)
    payments = [(pick.choice(_SUPPLIERS), f"INV-{4100 + number * 7}",
                 f"{pick.randint(1, 28):02d}/{pick.randint(1, 12):02d}/2026",
                 f"{pick.randint(1, 48)},{pick.randint(0, 999):03d}.{pick.randint(0, 99):02d}") for number in range(58)]
    for title, rows in (("Payments to suppliers", payments[:34]), ("Payments to suppliers, continued", payments[34:])):
        _payments_page(doc.new_page(width=WIDTH, height=HEIGHT), title, rows)
    for page in doc:
        page.clean_contents()
    return doc


def _income_table(page: fitz.Page) -> float:
    """Each cell is drawn whole before the next, so an item's second line follows its first. Gives the foot."""
    page.insert_text((54, 60), "Income and spending", fontname=_SANS_BOLD, fontsize=16)
    page.insert_text((54, 78), "Amounts in thousands of pounds", fontname=_SANS, fontsize=9, color=_GREY)
    edges, y = (54, 184, 274, 364, 494), 96.0
    page.draw_rect(fitz.Rect(edges[0], y, edges[-1], y + 34), color=_NAVY, fill=_NAVY)
    _cell(page, fitz.Rect(edges[1], y, edges[3], y + 17), "Year ended 31 March", "centre", _SANS_BOLD, _WHITE)
    aligns = ("left", "right", "right", "left")
    for n, head in enumerate(("Item", "2026", "2025", "Remarks")):
        _cell(page, fitz.Rect(edges[n], y + 17, edges[n + 1], y + 34), head, aligns[n], _SANS_BOLD, _WHITE)
    y += 34
    for row in _INCOME:
        height = 8 + 11 * max(text.count("\n") + 1 for text in row)
        for n, text in enumerate(row):
            box = fitz.Rect(edges[n], y, edges[n + 1], y + height)
            page.draw_rect(box, color=_GREY, width=0.5)
            _cell(page, box, text, aligns[n])
        y += height
    return y


def _berths_table(page: fitz.Page, y: float) -> None:
    """Three headings turned on their side. A long first entry runs under the next cell, which is filled. A long
    last entry is cut off at the edge of its cell. A spreadsheet saved as a PDF does both."""
    page.insert_text((54, y), "Berths, by quay", fontname=_SANS_BOLD, fontsize=13)
    edges = (54, 134, 174, 214, 254, 384)
    y += 14
    for n, head in enumerate(("Quay", "Berths let", "Berths free", "Waiting list", "Tenant")):
        box = fitz.Rect(edges[n], y, edges[n + 1], y + 70)
        page.draw_rect(box, color=_GREY, width=0.5, fill=(0.93, 0.95, 0.98))
        turned = 1 <= n <= 3
        page.insert_text((box.x0 + (24 if turned else 4), box.y1 - 5), head, fontname=_SANS_BOLD, fontsize=9,
                         rotate=90 if turned else 0)
    y += 70
    page.insert_font(fontname=_SANS)
    for row in _BERTHS:
        for n, text in enumerate(row):
            box = fitz.Rect(edges[n], y, edges[n + 1], y + 17)
            page.draw_rect(box, color=_GREY, width=0.5, fill=_WHITE)
            if n < 4:
                _cell(page, box, text, "right" if n else "left")
                continue
            foot = HEIGHT - box.y1
            add_content(page, f"q {box.x0 + 1} {foot} {box.width - 2} {box.height} re W n "
                              f"BT /{_SANS} 9 Tf {box.x0 + 4} {foot + 5} Td ({text}) Tj ET Q")
        y += 17


def _payments_page(page: fitz.Page, title: str, rows: list[tuple[str, str, str, str]]) -> None:
    """No lines between the cells, and dots from each name to its invoice. Each printed line is drawn from left to
    right, so the second line of a name comes after the amount."""
    page.insert_text((54, 60), title, fontname=_SANS_BOLD, fontsize=16)
    y = 90.0
    for x, head in ((54.0, "Supplier"), (300.0, "Invoice"), (380.0, "Paid"),
                    (558 - _long("Amount", _SANS_BOLD, 9), "Amount")):
        page.insert_text((x, y), head, fontname=_SANS_BOLD, fontsize=9)
    page.draw_line((54, y + 5), (558, y + 5), width=0.7)
    y += 19
    for number, (name, invoice, paid, amount) in enumerate(rows):
        first, _, second = name.partition("\n")
        height = 28 if second else 17
        if number % 2:
            page.draw_rect(fitz.Rect(54, y - 11, 558, y - 11 + height), color=None, fill=(0.95, 0.95, 0.95))
        dots = "." * int((240 - _long(first, _SANS, 9)) / _long(".", _SANS, 9) - 2)
        for x, text in ((54.0, f"{first} {dots}"), (300.0, invoice), (380.0, paid), (470.0, "£"),
                        (558 - _long(amount, _SANS, 9), amount)):
            page.insert_text((x, y), text, fontname=_SANS, fontsize=9)
        if second:
            page.insert_text((62, y + 11), second, fontname=_SANS, fontsize=9)
        y += height


# ---- scanned-letter.pdf ----------------------------------------------------------------------------

#: Each paragraph of the letter. An empty one is a blank line.
_LETTER = (
    "Lower Meridian, 14 October 2026", "", "Dear Mrs Whitcombe,", "",
    "Thank you for your letter of the second. The Trust has read it with care, and I can now give you a full "
    "answer. Your late father rented berth 27 on the north quay from 1988 until his death, and the rent was paid "
    "in full each quarter. The account number is 5520-7713-0846. No money is owed on it, and a deposit of three "
    "hundred pounds is still held in your family's name.", "",
    "The deposit can be sent to you by cheque or paid into a bank. Please write to Mr Abernathy at the harbour "
    "office, and give him the account number above. He will also want to see a copy of the will. If you would "
    "rather keep the berth, tell him before the end of November, because there is a waiting list of eleven boats "
    "for the north quay.", "",
    "The modern form of the lease is shorter than the one your father signed. It has the same rent for the first "
    "three years. I have put a copy of it in with this letter so that you can compare the two.", "",
    "Yours sincerely,", "", "", "Thomas Penhaligon", "Harbour master")


def scanned_letter() -> fitz.Document:
    """One letter, scanned four times. The scans differ in where the file keeps the text."""
    typed = fitz.open()
    letter = typed.new_page(width=WIDTH, height=HEIGHT)
    letter.insert_text((90, 80), "MERIDIAN HARBOUR TRUST", fontname=_TYPED_BOLD, fontsize=15)
    y = 130.0
    for text in _LETTER:
        for line in wrap(text, 432, _TYPED, 11):
            letter.insert_text((90, y), line, fontname=_TYPED, fontsize=11)
            y += 15

    doc = fitz.open()
    sheet = fitz.Rect(0, 0, WIDTH, HEIGHT)
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_image(sheet, stream=_scan(letter, 0.7, 1))
    _write_what_was_read(page, letter, 0.7, painted=False, wrong={"modern": "modem", "eleven": "e1even"})
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    _write_what_was_read(page, letter, -0.5, painted=True)
    page.insert_image(sheet, stream=_scan(letter, -0.5, 2))
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_image(sheet, stream=_scan(letter, 0.4, 3))
    page = doc.new_page(width=HEIGHT, height=WIDTH)
    page.set_rotation(90)
    page.insert_image(sheet * page.derotation_matrix, stream=_scan(letter, 0.0, 4), rotate=90)
    _write_what_was_read(page, letter, 0.0, painted=False)
    return doc


def _scan(page: fitz.Page, askew: float, seed: int, dpi: int = 110) -> bytes:
    """A picture of ``page`` as a scanner takes it: ``askew`` degrees off, on grey paper, with specks, and a shadow
    at the edge of the glass."""
    pick = random.Random(seed)
    zoom = dpi / 72
    whole = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom).prerotate(askew), colorspace=fitz.csGRAY)
    width, height = int(WIDTH * zoom), int(HEIGHT * zoom)
    left, top = (whole.width - width) // 2, (whole.height - height) // 2
    out = bytearray()
    for y in range(top, top + height):
        row = whole.samples_mv[y * whole.stride + left:y * whole.stride + left + width]
        out += bytes(120 + x * 14 if x < 7 else min(238, 40 + value * 198 // 255) for x, value in enumerate(row))
    for _ in range(260):
        at = pick.randrange(width * height - 2)
        out[at] = out[at + 1] = pick.randint(60, 150)
    return bytes(fitz.Pixmap(fitz.csGRAY, width, height, bytes(out), False).tobytes("jpeg", jpg_quality=45))


def _write_what_was_read(page: fitz.Page, letter: fitz.Page, askew: float, *, painted: bool,
                         wrong: dict[str, str] | None = None) -> None:
    """Write each word of ``letter`` where the scan shows it, as a program that reads scans does. ``wrong`` holds the
    words it misreads. It writes in a font of its own, so each word is made as wide as the scan shows it."""
    middle = fitz.Point(WIDTH / 2, HEIGHT / 2)
    turned = fitz.Matrix(1, 1).prerotate(askew)
    for x0, _y0, x1, y1, word, *_ in letter.get_text("words"):
        read = (wrong or {}).get(word, word)
        at = (fitz.Point(x0, y1 - 3.2) - middle) * turned + middle
        page.insert_text(at * page.derotation_matrix, read + " ", fontname=_SANS, rotate=page.rotation,
                         fontsize=min(14, 11 * (x1 - x0) / _long(read, _SANS, 11)), render_mode=0 if painted else 3)
