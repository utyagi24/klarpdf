"""The one search, in the core (M213): ``klarpdf/model/find_text.py`` and the modules it reads a page through.

What the find bar and the bridge show of it is in ``functional_tests/cases/FIND.md``. These are the details those
cases do not reach. Where a word ends is in ``test_word_boundary.py``, why a match cannot be seen in
``test_hidden_text.py``, and text drawn at an angle in ``test_mcp_angled_text.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model.find_text import Search
from klarpdf.model.hidden_text import NO_INK
from klarpdf.model.page_letters import PageLetters
from klarpdf.model.page_parts import PageParts
from tests.built_pdf import written_down
from tests.conftest import drawn_doc, respelled_doc, spoken_doc


@pytest.mark.parametrize(("query", "text", "times"), [
    ("telephone", "tele\u00adphone", 1),       # a hyphen that is there only because a line once ended
    ("tele-phone", "tele\u00adphone", 1),      # some files store every hyphen as one
    ("vote FOR", "vote\u202fFOR", 1),          # a narrow no-break space
    ("-5", "minus -\n5", 0),                   # a dash with no word before it splits none
    ("3.5", "315", 0),
    ("\"don't\"", "\u201edon\u2019t\u201f", 1),   # a straight quote finds a curly one, whatever its shape (#601)
    ("5'", "5\u2032", 0),                    # a prime is not a quote
    ("\u304b", "\u304c", 0),                 # the two dots of a Japanese letter make another letter
    ("ya", "ir y a la", 0),                  # two letters alone are words
    ("44", "4 4 4", 0),                      # digits alone are often the cells of a table
])
def test_how_characters_are_read(query, text, times):
    assert len(Search(query).within(text)) == times


@pytest.mark.parametrize(("query", "text", "times"), [
    ("tele", "tele\u00ad\nphone", 0),
    ("cafe", "cafe\u0301s", 0),                # an accent stored as a character of its own
    ("B", "plans A B C", 1),
])
def test_what_does_not_end_a_word(query, text, times):
    assert len(Search(query, whole_words=True).within(text)) == times


@pytest.mark.parametrize(("query", "text", "words"), [
    ("mull", "Frau M\u00fcller, 14", "M\u00fcller,"),
    ("caf", "two cafe\u0301s", "caf\u00e9s"),   # an accent stored as a character of its own
    ("baker", "the baker\u2019s", "baker\u2019s"),
    ("ire", "a \ufb01re", "fire"),
])
def test_the_words_around_a_match_are_as_the_page_writes_them(query, text, words):
    """The bridge says which word a redaction cuts. It said "Muller" for a page that shows "M\u00fcller"."""
    assert [match.words for match in Search(query).within(text)] == [words]


def test_a_query_with_nothing_to_look_for_finds_nothing():
    """``page.search_for("")`` returns ``None``, so an empty phrase made every search fail (#537), and a phrase
    of spaces found the gaps between words."""
    assert [bool(Search(query)) for query in ("", "   ", "\u200b", "a")] == [False, False, False, True]


def test_a_match_stays_in_place_after_a_letter_whose_small_form_is_two_characters():
    """"\u0130" in small letters is an "i" and a dot. Every match after it would be one letter too far along."""
    (found,) = Search("fast").among(PageParts(respelled_doc("Q fast cars", {"Q": "\u0130"})[0]))
    assert (found.words, found.whole) == ("fast", True)


_LARGE = "/F1 40 Tf 100 660 Td ({}) Tj /F1 10 Tf"   # Helvetica's "H" is 28.88 wide at this size


@pytest.mark.parametrize(("drawn", "found"), [
    (_LARGE.format('"H') + " 43.08 19 Td (arkness was) Tj",   # after a quotation mark
     {"harkness": (1, 1), "arkness": (1, 0), "h arkness": (1, 1)}),
    ("0 1 -1 0 0 0 Tm " + _LARGE.replace("660", "-300").format("H") + " 28.88 19 Td (arkness was) Tj",
     {"harkness": (1, 1)}),
    (_LARGE.format("A ") + " 26.68 19 Td (slice of) Tj",   # the file has a space after the letter
     {"aslice": (0, 0), "slice": (1, 1), "a slice": (1, 1)}),
    (_LARGE.format("H") + " 32 19 Td (arkness was) Tj", {"harkness": (0, 0)}),   # room for a space between them
    (_LARGE.format("H") + " 28.88 -20 Td (arkness was) Tj", {"harkness": (0, 0)}),   # below the letter
    ("/F1 10 Tf 0.3 Tc 100 660 Td (plans a b now here) Tj", {"nowhere": (0, 0)}),   # ordinary text, a little loose
    ("/F1 10 Tf 2 Tc 100 660 Td [(SALE) -400 (PRICE)] TJ", {"sale": (1, 1), "saleprice": (0, 0)}),   # two words
], ids=["quote", "turned", "space", "room", "below", "loose", "two words"])
def test_which_letters_set_apart_are_one_word(drawn, found):
    """How often each search matches, and how often with Whole words."""
    page = drawn_doc(f"BT {drawn} ET")[0]
    assert {query: tuple(len(Search(query, whole_words=whole).among(PageParts(page))) for whole in (False, True))
            for query in found} == found


_RED, _UNPAINTED = {"color": (0.8, 0.1, 0.1)}, {"render_mode": 3}


@pytest.mark.parametrize(("drawn", "query", "found"), [
    # A narrow word printed twice goes on in its line, and not in one of its own.
    ([(72, 100, 12, "My is"), (91.7, 100, 12, "is lost")], "My is lost", [("My is lost", None)]),
    # A whole paragraph, and then all of it again.
    ([(72, 100, 12, "one"), (72, 120, 12, "two"), (72.3, 100, 12, "one"), (72.3, 120, 12, "two")],
     "one two", [("one two", None)]),
    # Hidden notes on one spot, as on a chart. They share a word, and each is still read whole.
    ([(72, 100, 1, word) for word in ("rent", "of", "May", "rent", "of", "June")], "rent of June",
     [("rent of June", None)]),
    # A new amount typed over the old one, with some of its letters in the same places.
    ([(72, 100, 12, "Rent 1,103"), (100.7, 100, 12, "1,203 now")], "1,203 now", [("1,203 now", None)]),
    # The same amount typed again on a white box over it. The reader sees it.
    ([(72, 100, 12, "Rent 1,103 a month"), None, (100.7, 100, 12, "1,103")], "1,103", [("Rent 1,103 a month", None)]),
    # In another colour in the same place it is one word. A scan's text over the word is another (`ocr-text`).
    ([(72, 100, 12, "WORD"), (72, 100, 12, "WORD", _RED)], "WORD", [("WORD", None)]),
    ([(72, 100, 12, "WORD"), (72.3, 100, 12, "WORD", _UNPAINTED)], "WORD", [("WORD", None)] * 2),
    # A larger word far back over the end of its line, though both stand at one height.
    ([(72, 100, 12, "a"), (66, 100, 24, "b")], "a", [("a", None)]),
    # A small raised number is on the line of the larger letters it touches, or that a space in the file joins it to.
    # So is a larger price at the height of its line.
    ([(72, 94, 7, "4"), (75.9, 100, 12, "Grants")], "4Grants", [("4Grants", None)]),
    ([(72, 94, 7, "4"), (75.9, 100, 12, " Grants")], "Grants", [("4 Grants", None)]),
    ([(96, 94, 7, "4"), (99.9, 100, 12, "Grants"), (72, 100, 12, "The")], "The", [("The 4Grants", None)]),
    ([(72, 100, 12, "Total"), (103, 100, 24, "100")], "Total", [("Total 100", None)]),
    # A large word that starts right where a line's last space ends, and one a little away from the line.
    ([(72, 100, 12, "Friday "), (108.7, 112, 48, "DRAFT")], "Friday", [("Friday", None)]),
    ([(72, 100, 12, "October"), (126, 115, 48, "VOID")], "October", [("October", None)]),
])
def test_text_over_text_reads_as_the_reader_sees_it(drawn, query, found):
    """M224. ``None`` is a white box over the amount."""
    page = fitz.open().new_page()
    for piece in drawn:
        if piece is None:
            page.draw_rect((100, 88, 131.5, 104), color=None, fill=(1, 1, 1))
        else:
            x, y, size, text, *how = piece
            page.insert_text((x, y), text, fontsize=size, **(how[0] if how else {}))
    assert [(match.snippet, *(match.labels or [None])) for match in Search(query).among(PageParts(page))] == found


@pytest.mark.parametrize(("words", "angle"), [(["bold"], 0), (["bold"], 30), (["bold", "lines"], 0)],
                         ids=["level", "tilted", "all again"])
def test_a_match_covers_each_print_of_it(words, angle):
    """M224: a highlight shows the word as wide as the reader sees it, and a redaction leaves neither print."""
    page = fitz.open().new_page()
    turn = (fitz.Point(72, 200), fitz.Matrix(angle))
    for x in (72, 73):
        for n, word in enumerate(words):
            page.insert_text((x, 200 + n * 20), word, fontsize=12, morph=turn)
    [match] = Search("bold").among(PageParts(page))
    [(ul, ur, _ll, _lr)] = match.outlines
    assert fitz.Point(ul).distance_to(ur) == pytest.approx(fitz.get_text_length("bold", fontsize=12) + 1, abs=0.1)


def test_a_word_printed_twice_in_a_text_box_is_found():
    """M224: a search asks of all the text boxes and form fields together whether a match can be in them. The second
    WALLET is on a white box over the first. The reader sees it, so it has the label of its box only (M233)."""
    doc = fitz.open()
    page = doc.new_page()
    box = page.add_freetext_annot((72, 72, 300, 100), "in its place")
    drawing = int(doc.xref_get_key(box.xref, "AP/N")[1].split()[0])
    doc.update_stream(drawing, b"BT /Helv 12 Tf 80 752 Td (My PHONE) Tj 20.5 0 Td (PHONE is lost) Tj ET "
                      b"BT /Helv 12 Tf 80 736 Td (WALLET) Tj ET 1 g 78 733 60 13 re f 0 g "
                      b"BT /Helv 12 Tf 80 736 Td (WALLET) Tj ET")
    page = doc.reload_page(page)
    for words in ("My PHONE is lost", "WALLET"):
        assert [match.labels for match in Search(words).among(PageParts(page))] == [("Text box",)], words


def test_each_letter_of_a_joined_shape_is_where_the_shape_is():
    """MuPDF gives "f" the whole shape, and puts "i" at its right edge with no width. A match for "i" had no box to
    highlight, and a redaction of it would remove nothing."""
    page = respelled_doc("Qrst", {"Q": "fi"})[0]
    ((shape,), (alone,)) = (Search(query).among(PageParts(page))[0].boxes for query in ("fi", "i"))
    assert alone == shape
    assert shape[2] - shape[0] == pytest.approx(fitz.get_text_length("Q", fontsize=12), abs=0.01)


@pytest.mark.parametrize("turn", [(1, 0, 0, 1.5), (1.2, 0.9, -0.6, 0.8)], ids=["tall", "at an angle"])
def test_where_letters_written_from_top_to_bottom_are(turn):
    """MuPDF gives each of them the place of the one below it (#642). Each place here is the middle of the column, how
    wide the letter is, and from where to where it goes down."""
    page = written_down(f"{' '.join(map(str, turn))} 200 500 Tm /Down 24 Tf (東京) Tj 80 0 Td (都) Tj "
                        "0 -14 Td /Down 6 Tf (注) Tj 80 0 Td (場) Tj 0 4 Td /Down 24 Tf (港) Tj "
                        "80 10 Td (魚) Tj -30 -14 Td (区) Tj 110 14 Td (市) Tj 0 -21 Td /Down 8 Tf (の) Tj "
                        "/Down 0 Tf (Z) Tj")[0]
    places = {"東": (0, 24, 0, 24), "京": (0, 24, 24, 48),
              "都": (80, 24, 0, 24), "注": (80, 6, 14, 20),   # a small letter over the foot of a large one
              "場": (160, 6, 14, 20), "港": (160, 24, 10, 34),   # and under a large one
              "魚": (240, 24, 0, 24), "区": (210, 24, 14, 38),   # the next column starts beside the foot of this one
              "市": (320, 24, 0, 22.5), "の": (320, 8, 22.5, 29)}   # these reach into each other by 3 points
    letters = PageLetters(page)
    assert sorted(letters.chars) == sorted([*places, "Z"])
    place = fitz.Matrix(*turn, 200, 500) * page.transformation_matrix
    for letter, (middle, width, top, foot) in places.items():
        corners = [fitz.Point(middle + side * width / 2, -y) * place for y in (top, foot) for side in (-1, 1)]
        ((_box, outline),) = letters.shapes([letters.chars.index(letter)])
        assert max(min(abs(corner - at) for at in map(fitz.Point, outline)) for corner in corners) < 1, letter


def test_text_of_size_0_is_found():
    """PyMuPDF's readings leave such letters out. Other programs read them."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Plain words", fontsize=12)
    for y, word in ((140, "ZERO"), (160, "NEXT")):
        page.insert_text((72, y), word, fontsize=12)
        content = page.get_contents()[-1]
        doc.update_stream(content, doc.xref_stream(content).replace(b" 12 Tf", b" 0 Tf"))
    page = fitz.open("pdf", doc.tobytes())[0]
    (found,) = Search("ZERO", whole_words=True).among(PageParts(page))
    assert found.boxes == ((72, 140, 72, 140),)
    assert (found.snippet, found.hidden) == ("ZERO", NO_INK)


def test_a_letter_the_reader_cannot_see_does_not_make_a_word_longer():
    """#571: the page shows "ZX4471", and a white "old" follows it at once. "old" lies inside the longer word: the
    letters before it show. On the next line neither half shows, so what the file holds decides."""
    doc = fitz.open()
    page = doc.new_page()
    for y, start, color in ((100, "ZX4471", 0), (140, "AB3322", 1)):
        page.insert_text((72, y), start, fontsize=12, color=(color, color, color))
        page.insert_text((72 + fitz.get_text_length(start, fontsize=12), y), "old", fontsize=12, color=(1, 1, 1))
    page = fitz.open("pdf", doc.tobytes())[0]
    counts = {query: len(Search(query, whole_words=True).among(PageParts(page)))
              for query in ("ZX4471", "ZX4471old", "old", "AB3322", "AB3322old")}
    assert counts == {"ZX4471": 1, "ZX4471old": 1, "old": 0, "AB3322": 0, "AB3322old": 1}


# ---- the words tags give screen readers (#579) --------------------------------------------------


def test_the_words_of_a_tag_that_holds_other_tags_are_found():
    """The match covers all the tag stands for, and not "today" after it. "Smith" is drawn too, so its place has one
    match, an ordinary one."""
    page = spoken_doc()[0]
    (doctor,) = Search("Doctor").among(PageParts(page))
    (name,) = Search("Dr. Smith").among(PageParts(page))
    assert (doctor.boxes, doctor.snippet, doctor.in_tag) == (name.boxes, "Dr. Smith today", True)
    (smith,) = Search("Smith").among(PageParts(page))
    assert (smith.words, smith.in_tag) == ("Smith", False)


def test_the_words_of_a_tag_over_a_drawing_are_found():
    """Its box is the line as it runs, and half its width on each side: a box any taller reached the text above a
    signature, and its redaction would take that too. Nor does it hold "Page 1", drawn after it in no tag."""
    (jones,) = Search("Jones").among(PageParts(spoken_doc()[0]))
    assert jones.boxes == (pytest.approx((70, 178, 174, 202), abs=0.01),)
    assert (jones.snippet, jones.in_tag) == ("Signed: Jones", True)


def test_a_space_that_stands_for_dots_is_the_tags():
    """The page draws a space, and then dots whose tag says they are one. The match is not what the page shows, so it
    is one in a tag's words."""
    page = drawn_doc("BT /F1 12 Tf 72 700 Td (year ) Tj /Span << /ActualText ( ) >> BDC (.....) Tj EMC (7) Tj ET")[0]
    assert [found.in_tag for found in Search("year 7").among(PageParts(page))] == [True]


@pytest.mark.parametrize(("line", "font_says", "in_tag"), [
    ("pages 3-) Tj /Span << /ActualText (4) >> BDC (Q) Tj EMC (", "\uff14", False),
    ("pages 3) Tj /Span << /ActualText (-) >> BDC (Q) Tj EMC (4", "\u055e", True),
])
def test_a_letter_its_font_names_wrongly_reads_as_its_tag_says(line, font_says, in_tag):
    """The font of the first page calls its "4" a wide "4", which is the same letter to a reader, so the match is an
    ordinary one. Two invoices in the test corpus draw a dash that its font calls an Armenian question mark. The
    match is found through the tag, and its line reads as the page shows it. The line of text outside the page is
    there because the letters are then compared with those a viewer shows."""
    doc = respelled_doc(line, {"Q": font_says})
    doc[0].insert_text((72, -40), "outside")
    (found,) = Search("pages 3-4").among(PageParts(doc[0]))
    assert (found.snippet, found.in_tag, found.hidden) == ("pages 3-4", in_tag, None)
