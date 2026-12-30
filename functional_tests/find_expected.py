"""What each Find case should find, for the app's tests and the bridge's (M213).

The two should give the same matches, so both check against these tables. Each is the table of the case
with its name in ``cases/FIND.md``. A row with nothing but its search word means: one match, with no
label, and the highlight covers that word.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

MATCH_CASE = "Match case"
WHOLE_WORDS = "Whole words"

HIDDEN = "Hidden text"
COVERED = "Covered text"
CUT_OFF = "Partly cut off"
SCREEN_READER = "Screen-reader text"
COMMENT = "Comment"
TEXT_BOX = "Text box"
STAMP = "Stamp"
FORM_FIELD = "Form field"

#: For ``Row.covers``: the page draws no letters there to compare with, such as in a comment.
NO_LETTERS = ""


@dataclass(frozen=True)
class Row:
    """One search, and what it should find."""

    search: str
    matches: int = 1
    #: The label of every match, or None for no label.
    label: str | None = None
    #: The options ticked.
    ticked: tuple[str, ...] = ()
    #: The letters under each match's highlight, if they are not the words searched for.
    covers: str | None = None
    #: The same in the app, where it differs: a highlight stops at the edge of the page.
    covers_in_app: str | None = None
    #: The text of each match, in List All and in the bridge's ``snippet``, where the case gives it.
    text: str | None = None

    def __str__(self) -> str:
        return f"{self.search!r}" + (f" with {' and '.join(self.ticked)}" if self.ticked else "")


#: The five matches of "fast car", by a piece of the text around each.
FAST_CARS = (
    "The fast car won the race.",
    "Two superfast cars came second.",
    "FAST CAR was painted on",  # List All ends a long line here, with "…"
    "such a fast car before that day.",
    "Was it the (fast car)? It was.",
)

#: What to search for, with which options, and which of ``FAST_CARS`` are found, counting from 1.
#: "car fast" is not one of them, so its row has none.
FIND_01 = (
    ("fast car", (), (1, 2, 3, 4, 5)),
    ("fast car", (WHOLE_WORDS,), (1, 3, 4, 5)),
    ("fast car", (MATCH_CASE,), (1, 2, 4, 5)),
    ("fast car", (MATCH_CASE, WHOLE_WORDS), (1, 4, 5)),
    ("FAST CAR", (MATCH_CASE,), (3,)),
)

FIND_02 = (
    Row("  fast   car  ", 5, covers="fast car"),
    Row("  fast   car  ", 4, covers="fast car", ticked=(WHOLE_WORDS,)),
)

#: ``covers`` is the split word as the page shows it, with its hyphen. The hyphen itself need not be
#: highlighted.
_SPLIT = (
    Row("automobile", covers="auto-mobile"),
    Row("auto-mobile"),
    Row("telephone", covers="tele-phone"),
    Row("tele-phone"),
    Row("Smith-Jones", 2),
    Row("SmithJones", covers="Smith-Jones"),
    Row("part-time"),
    Row("parttime", 0),
    Row("newspaper", 0),
)
FIND_03_WORDS = tuple(
    Row(r.search, r.matches, covers=r.covers, ticked=ticked) for ticked in ((), (WHOLE_WORDS,)) for r in _SPLIT
)
#: The words of ``FIND_03_WORDS`` that are split over two lines wherever they are found.
ON_TWO_LINES = ("automobile", "auto-mobile", "telephone", "tele-phone", "SmithJones")
FIND_03_PHRASES = (
    Row("fire", text="The fire door was shut."),
    Row("fire", text="The fire door was shut.", ticked=(WHOLE_WORDS,)),
)

FIND_04 = (Row("John SMITH", text="John SMITH said", ticked=(MATCH_CASE,)),)

FIND_05_PHRASES = (
    Row("ZX4471", 2, ticked=(WHOLE_WORDS,)),
    Row("ZX4471old", 1, HIDDEN, ticked=(WHOLE_WORDS,)),
    Row("old", 0, ticked=(WHOLE_WORDS,)),
    Row("old", 1, HIDDEN),
)
FIND_05_PAGE_CONTENT = (
    Row("HALF", ticked=(MATCH_CASE, WHOLE_WORDS)),
    Row("HALFWORD", 1, COVERED, ticked=(MATCH_CASE, WHOLE_WORDS)),
    Row("natural", ticked=(WHOLE_WORDS,)),
    Row("supernatural", 1, CUT_OFF, ticked=(WHOLE_WORDS,)),
    Row("super", 0, ticked=(WHOLE_WORDS,)),
    Row("220885-10", ticked=(WHOLE_WORDS,)),
    Row("220885-1063303", 1, CUT_OFF, ticked=(WHOLE_WORDS,), covers_in_app="220885-10"),
    Row("63303", 0, ticked=(WHOLE_WORDS,)),
)

FIND_15 = (
    Row("VISIBLEWORD"),
    Row("WHITEWORD", 1, HIDDEN),
    Row("BANNERWORD"),
    Row("DARKWORD", 1, HIDDEN),
    Row("CLEARWORD", 1, HIDDEN),
    Row("GHOSTWORD", 1, HIDDEN),
    Row("TINYWORD", 1, HIDDEN),
    Row("ZEROWORD", 1, HIDDEN, covers=NO_LETTERS),
    Row("NARROWWORD", 1, HIDDEN, covers=NO_LETTERS),
)
#: The two words with no size of their own, and the line of the page each is on.
FIND_15_NO_SIZE = (("ZEROWORD", "In letters of size 0"), ("NARROWWORD", "Squeezed to no width"))

FIND_16 = tuple(
    Row(word, ticked=ticked)
    for ticked in ((), (MATCH_CASE, WHOLE_WORDS))
    for word in ("SPACEWORD", "JOINERWORD", "UNJOINEDWORD", "GLUEDWORD")
)

FIND_17 = (
    Row("ROOMYWORD", 1, COVERED),
    Row("TIGHTWORD", 1, COVERED),
    Row("BLANKWORD", 1, COVERED),
    Row("PHOTOWORD", 1, COVERED),
    Row("HALFWORD", 1, COVERED),
    Row("FRAMEDWORD"),
)

FIND_18 = (
    Row("CUTWORD", 0),
    Row("SNIPWORD", 1, CUT_OFF),
    Row("supernatural", 1, CUT_OFF),
    Row("natural"),
    Row("super", 0),
    Row("OUTSIDEWORD", 0),
    Row("EDGEWORD", 1, CUT_OFF, covers_in_app="EDGE"),
    Row("220885-1063303", 1, CUT_OFF, covers_in_app="220885-10"),
    Row("220885-10"),
    Row("63303", 0),
)

FIND_20 = (
    Row("SCANWORD"),
    # The scan's text lies over the ordinary text, so each highlight covers both.
    Row("TWICEWORD", 2, covers="TWICEWORD TWICEWORD"),
    Row("PIXELWORD", 0),
    Row("SHAPEWORD", 0),
)

#: The five matches of "WORD" in layers.pdf, and the label of each.
FIND_21 = {"PLAINWORD": None, "ONWORD": None, "SCREENWORD": None, "SHADEDWORD": COVERED, "BAREWORD": None}

_PATENT = "Patent No. US 8,301"
FIND_22 = (
    Row("No. US", text=_PATENT),
    Row("Patent No. US 8,301", text=_PATENT),
    Row("United States", 1, SCREEN_READER, covers="No. US", text=_PATENT),
    Row("Patent Number", 1, SCREEN_READER, covers="Patent No. US", text=_PATENT),
    Row("DRAWNWORD", text="DRAWNWORD"),
    Row("SPOKENWORD", 1, SCREEN_READER, covers="DRAWNWORD", text="DRAWNWORD"),
    Row("123-45-6789", 1, SCREEN_READER, covers="see file", text="see file"),
    Row("see file", text="see file"),
    Row("Doctor", 1, SCREEN_READER, covers="Dr. Lee", text="Dr. Lee"),
    Row("firm", text="firmWORD"),
    Row("Smith", 1, SCREEN_READER, covers=NO_LETTERS, text="Signed: John Smith"),
    Row("INLINEWORD", 1, SCREEN_READER, covers="abbr.", text="abbr."),
)
#: The three matches of "WORD" in screen-reader.pdf: the letters each covers, and its label. They are in
#: DRAWNWORD, in "firmWORD" and in INLINEWORD.
FIND_22_WORD = [("WORD", None), ("WORD", None), ("abbr.", SCREEN_READER)]

FIND_23 = (
    Row("NOTEWORD", 1, COMMENT, covers=NO_LETTERS, text="Ask Priya about the NOTEWORD figure."),
    Row("REPLYWORD", 1, COMMENT, covers=NO_LETTERS, text="The REPLYWORD figure is right."),
    Row("MARKEDWORD"),
    Row("REMARKWORD", 1, COMMENT, covers="MARKEDWORD", text="Check the REMARKWORD here."),
)
#: In inspection.pdf: the note on a ring drawn by hand around some words.
FIND_23_RING = (
    Row("half the load", 1, COMMENT, covers="The crane may be used", text="Only with half the load."),
)
#: The labels of the two matches of "ECHOWORD". Both cover the underlined word.
FIND_23_ECHO = [None, COMMENT]

FIND_24 = (
    Row("TYPEDWORD", 1, TEXT_BOX, covers=NO_LETTERS),
    Row("SHOWNWORD", 1, TEXT_BOX, covers=NO_LETTERS),
    Row("STALEWORD", 0),
    Row("STAMPWORD", 1, STAMP, covers=NO_LETTERS),
    Row("COVEREDWORD", 1, COVERED),
    Row("OUTLINEDWORD"),
    Row("FILLEDWORD", 1, COVERED),
)

#: The six matches of "WORD" in form-fields.pdf: the page, and the word each shows. All have the label
#: "Form field".
FIND_25_WORD = [(1, "CHOSENWORD"), (1, "FIELDWORD"), (1, "LISTWORD"), (1, "ROWWORD"), (1, "SHOWNWORD"),
                (2, "FIELDWORD")]
FIND_25 = (
    Row("$1,000", 1, FORM_FIELD, covers=NO_LETTERS),
    Row("1000.4375", 0),
)

FIND_27 = {
    "annotations.pdf": (
        Row("noteword figure", 1, COMMENT, ticked=(WHOLE_WORDS,), covers=NO_LETTERS),
        Row("noteword figure", 0, ticked=(MATCH_CASE,)),
        Row("REMARK", 1, COMMENT, ticked=(MATCH_CASE,), covers="MARKEDWORD"),
        Row("REMARK", 0, ticked=(WHOLE_WORDS,)),
        Row("typedword", 1, TEXT_BOX, ticked=(WHOLE_WORDS,), covers=NO_LETTERS),
        Row("typedword", 0, ticked=(MATCH_CASE,)),
    ),
    "form-fields.pdf": (
        Row("CHOSEN", 1, FORM_FIELD, ticked=(MATCH_CASE,), covers=NO_LETTERS),
        Row("CHOSEN", 0, ticked=(WHOLE_WORDS,)),
    ),
    "screen-reader.pdf": (
        Row("united states", 1, SCREEN_READER, ticked=(WHOLE_WORDS,), covers="No. US"),
        Row("united states", 0, ticked=(MATCH_CASE,)),
        Row("United State", 0, ticked=(WHOLE_WORDS,)),
    ),
}

FIND_29_WHOLE_FILE = (Row("WORD", covers="WORD", text="PAGEWORD"),)
FIND_29_SCREEN_READER = (Row("ALTWORD", 0), Row("LOSTWORD", 0))

#: The ten forms of ZX4471, and which of them Whole words finds.
FIND_31 = {
    "ZX4471": True,
    "ZX4471.": True,
    "(ZX4471)": True,
    "ZX4471-old": True,
    "old-ZX4471": True,
    "ZX4471/old": True,
    "<Ref:ZX4471-9>": True,
    "a@ZX4471.com": True,
    "ZX4471_old": False,
    "ZX4471old": False,
}

_BAKERS = ("The baker’s van was late.", "The baker's shop was shut.")
_TENANTS = ("The “tenant” signed first.", 'The "tenant" signed last.')
_LESSORS = ("The ‘lessor’ was away.", "The 'lessor' came back.")
#: Each search on page 3 of ``words.pdf``, and the lines it finds, in order.
FIND_32 = {
    "baker's": _BAKERS,
    '"tenant"': _TENANTS,
    "'lessor'": _LESSORS,
    '"mieter"': ("The „mieter“ signed in Bonn.",),
    "'tenant'": (),
    "bakers": ("Two bakers left early.",),
}
#: The same words with the quotes copied from the page.
FIND_32_COPIED = {"baker’s": _BAKERS, "“tenant”": _TENANTS, "‘lessor’": _LESSORS}
#: Straight quotes for curly ones, to compare what a highlight covers with what was searched for.
STRAIGHT = str.maketrans("‘’“”„", "''\"\"\"")
#: The options ticked at each step of the case, and what is searched for.
FIND_32_STEPS = (
    ((), FIND_32),
    ((), FIND_32_COPIED),
    ((MATCH_CASE, WHOLE_WORDS), {**FIND_32, "baker": _BAKERS}),
)

FIND_33 = (
    Row("tidal barrier commission", 2),
    Row("Trade was better than anyone expected. The ferry carried more people than in any year since the "
        "bridge was built, and the fish market took on nine more stalls."),
    Row("The letter praised the survey and asked two questions about money."),
    Row("outer wall at dusk"),
    Row("the Trust owes nothing"),
)

FIND_34 = (
    Row("Pelican Dredging", label=COVERED),
    Row("Northgate Stone", label=COVERED),
    Row("Ashdown Marine"),
    Row("Quayside Electrical"),
    Row("Eleanor Whitcombe", label=COVERED),
    Row("treasurer"),
    Row("Saltmarsh"),
)

#: Two rows of the tables in ``tables.pdf``, line by line, as the reader copies them.
FIND_35_ROW = ("Repairs to the outer wall", "(2,340)", "(415)", "Paid to Northgate Stone,", "Pelican Dredging and",
               "Ashdown Marine")
FIND_35_HEADINGS = ("Quay", "Berths let", "Berths free", "Waiting list", "Tenant")
#: Which of the headings are turned on their side.
FIND_35_TURNED = [False, True, True, True, False]
FIND_35 = (
    Row("Deferred income released from the harbour school grant"),
    Row("Pelican Dredging and Ashdown Marine"),
    Row(" ".join(FIND_35_ROW)),
    Row("Year ended 31 March"),
    Row("Waiting list"),
    Row(" ".join(FIND_35_HEADINGS)),
    Row("(1,204)"),
    Row("Fish quay"),
    Row("Fish quay and icehouse", label=COVERED),
    Row("Ashdown Marine Engineering"),
    Row("Ashdown Marine Engineering Limited", label=CUT_OFF),
    Row("INV-4338"),
    Row("Harbour Lamps", 9),
    Row("Harbour Lamps and Signal Company", 0),
)
#: The rows of FIND-35 that are over several lines, and how many.
FIND_35_LINES = {"Deferred income released from the harbour school grant": 3, "Pelican Dredging and Ashdown Marine": 2}

#: What each search in ``scanned-letter.pdf`` finds: the page of each match, and its label.
FIND_36 = {
    "5520-7713-0846": {1: None, 2: COVERED, 4: None},
    "account number is 5520-7713-0846": {1: None, 2: COVERED, 4: None},
    "Penhaligon": {1: None, 2: COVERED, 4: None},
    "modern": {2: COVERED, 4: None},
    "modem": {1: None},
}

_ACCENT = "\N{COMBINING ACUTE ACCENT}"
FIND_37 = (
    Row("José Álvarez"),
    Row("Jose Alvarez", covers="José Álvarez"),
    Row("ZOË MÜLLER", covers="Zoë Müller"),
    Row("René Fauché", covers=f"Rene{_ACCENT} Fauche{_ACCENT}"),
    Row("Rene Fauche", covers=f"Rene{_ACCENT} Fauche{_ACCENT}"),
    Row("Strauß"),
    Row("2024-2029", covers="2024\N{EN DASH}2029"),
    Row("-5 degrees", covers="\N{MINUS SIGN}5 degrees"),
    Row("co-operative", covers="co\N{NON-BREAKING HYPHEN}operative"),
    Row("порт одесса", covers="Порт Одесса"),
    Row("Πειραιά"),
    Row("東京"),
    Row("חיפה"),
    Row("Strauss", 0),
)
#: The same with Match case ticked. Two of the rows are written in other capitals than the page.
FIND_37_MATCH_CASE = tuple(
    replace(row, ticked=(MATCH_CASE,), matches=0 if row.search in ("ZOË MÜLLER", "порт одесса") else row.matches)
    for row in FIND_37
)

FIND_38 = tuple(
    Row(search, matches, ticked=ticked)
    for ticked, part_of_a_word in (((MATCH_CASE,), 1), ((MATCH_CASE, WHOLE_WORDS), 0))
    for search, matches in (("STATEMENT OF ACCOUNTS", 1), ("ACCOUNTS", 1), ("S T A T E M E N T", 1),
                            ("STATE", part_of_a_word))
)

#: By file.
FIND_40 = {
    "settlement.pdf": (
        Row("Harkness was carrying", ticked=(MATCH_CASE,), text="Harkness was carrying a crate along the …"),
        Row("Harkness was carrying", ticked=(MATCH_CASE, WHOLE_WORDS)),
        Row("arkness was", ticked=(MATCH_CASE,)),
        Row("arkness was", 0, ticked=(MATCH_CASE, WHOLE_WORDS)),
    ),
    "annual-report.pdf": (
        Row("The auditors visited", ticked=(MATCH_CASE,)),
        Row("The auditors visited", ticked=(MATCH_CASE, WHOLE_WORDS)),
    ),
}
FIND_41 = tuple(
    Row(search, matches, ticked=ticked)
    for ticked, part_of_a_word in (((MATCH_CASE,), 1), ((MATCH_CASE, WHOLE_WORDS), 0))
    for search, matches in (("SCHEDULE OF PAYMENTS", 1), ("PAYMENTS", 1), ("SCHEDULE", 1), ("PAY", part_of_a_word))
)

#: What each search in ``lease.pdf`` covers in letters. The drawings it covers too are checked apart.
FIND_39 = (
    Row("Once a year", label=SCREEN_READER, covers="nce a year"),
    Row("nce a year"),
    Row("first year 1,250", label=SCREEN_READER, covers="first year" + "." * 40 + "1,250"),
    Row("landlord: John Smith", label=SCREEN_READER, covers="landlord:"),
    Row("let to Northgate Stone Ltd for ten years", label=SCREEN_READER,
        covers="let to the party named in the first schedule and its heirs for ten years"),
    Row("harbour office"),
    Row("Once", label=SCREEN_READER, ticked=(WHOLE_WORDS,), covers="nce"),
)

#: For the cases of ``overlaps.pdf``: each search, and the text and the label of each of its matches, in order.
Matches = dict[str, list[tuple[str, str | None]]]

_RENT = "The rent is {} a month"
FIND_42: Matches = {
    "1,101": [(_RENT.format("1,101"), COVERED)],
    "1,102": [(_RENT.format("1,102"), COVERED)],
    "1,103": [(_RENT.format("1,103"), COVERED)],
    "1,104": [(_RENT.format("1,104"), COVERED), ("1,104", TEXT_BOX)],
    "1,105": [(_RENT.format("1,105"), COVERED)],
    "1,106": [(_RENT.format("1,106"), None)],
    "1,107": [(_RENT.format("1,107"), None)],
    "1,108": [(_RENT.format("1,108"), None), ("1,108", TEXT_BOX)],
    "1,109": [(_RENT.format("1,109"), None), ("1,109", FORM_FIELD)],
    "8,201": [("8,201", TEXT_BOX)],
    "8,202": [("8,202", FORM_FIELD)],
    "8,203": [("8,203", None)],
    "8,206": [("8,206", TEXT_BOX)],
    "8,207": [("8,207", FORM_FIELD)],
}
FIND_43: Matches = {
    "Paid by Ashdown Marine": [("Paid by Ashdown Marine", None)],
    "FINAL": [("FINAL", TEXT_BOX)],
    "Paid by Pelican Dredging": [("Paid by Pelican Dredging", None)],
    "COPY": [("COPY", FORM_FIELD)],
    "INVOICE": [("INVOICE", None)],
    "see page nine": [("see page nine", TEXT_BOX)],
    "tide": [("tide", COVERED)],
    "next rent is due on Friday": [("The next rent is due on Friday", COVERED)],
    "Friday": [("… rent is due on Friday", COVERED)],
    "DRAFT": [("DRAFT", None)],
    "lease ends in October": [("The lease ends in October", None)],
    "October": [("The lease ends in October", None)],
    "VOID": [("VOID", None)],
}
FIND_44: Matches = {
    "Mary Jones, account": [(f"Mary Jones, account 7781-{n}", None) for n in (1, 2, 3)],
    "CHECKED": [("CHECKED", TEXT_BOX)],
    "Peter Brown, account": [(f"Peter Brown, account 6612-{n}", None) for n in (1, 2, 3)],
    "RECEIVED": [("RECEIVED", STAMP)],
    "Alice Green, account": [(f"Alice Green, account 5543-{n}", None) for n in (1, 2, 3)],
    "FLIPPED": [("FLIPPED", None)],
    "ACROSS": [("ACROSS", None)],
    "UPWARD": [("UPWARD", None)],
}
FIND_45: Matches = {
    search: [(line, None)]
    for line in ("My PHONE is lost", "My WALLET is lost", "My PASSPORT is lost")
    for search in (line.split()[1], line)
}
#: The same, for ``two-labels.pdf``. A match with two labels has them as List All writes them.
FIND_50: Matches = {"quay": [
    ("Notes on the quay", None),
    ("The owner of the quay has heard nothing yet", f"{TEXT_BOX}, {COVERED}"),
    ("The tenant of the quay", f"{TEXT_BOX}, {HIDDEN}"),
    ("QUAY CLOSED", f"{STAMP}, {COVERED}"),
    ("Mooring at the north quay", f"{FORM_FIELD}, {CUT_OFF}"),
    ("Q. 88", f"{SCREEN_READER}, {COVERED}"),
]}
#: The same, for ``pieces.pdf``.
FIND_46: Matches = {
    "policy number": [("Your policy number is on page one.", None)],
    "paid within ten": [("Claims are paid within ten days.", None)],
    "Chapter one": [(f"Chapter one {'.' * 30} 7", None)],
    "this page for your": [("Keep this page for your records.", None)],
    "ur": [],
}
FIND_47: Matches = {"(ii)": [("Clause (ii) applies.", None)]}
#: The same, for ``downwards.pdf``. A match in a column comes before the one in the line at the foot.
FIND_48: Matches = {
    "港区": [("東京都港区の魚市場", None), ("東京都港区の魚市場 ZX4471", None)],
    "4471": [("ZX4471", None), ("東京都港区の魚市場 ZX4471", None)],
    "場注東": [("魚市場注東京都", None)],
}
#: Where the match in the column is: the middle of the column, and from where to where it goes down the page. The file
#: puts the first letter 150 points from the top. A letter is 24 points tall, and the small one 12.
FIND_48_PLACES: dict[str, tuple[float, float, float]] = {
    "港区": (500, 222, 270), "4471": (440, 198, 294), "場注東": (380, 198, 258),
}
