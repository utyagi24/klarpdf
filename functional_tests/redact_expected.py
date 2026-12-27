"""What each Redaction case should mark, report and leave out (M214).

Each entry is the table of the case with its name in ``cases/REDACT.md``. The app and the bridge should give the same.
Until they show reports and marks (M216 and M217), ``tests/test_reports.py`` and ``tests/test_redaction_marks.py`` check
the core against these.
"""

from __future__ import annotations

from dataclasses import dataclass

from functional_tests.find_expected import (
    COVERED,
    CUT_OFF,
    FORM_FIELD,
    MATCH_CASE,
    SCREEN_READER,
    STAMP,
    TEXT_BOX,
    WHOLE_WORDS,
)

#: The advice for each kind of report, from the table at the top of ``cases/REDACT.md``.
SANITIZE = "Run Sanitize"
ADVICE = {
    "Cut off": SANITIZE,
    "Outside the page": SANITIZE,
    "Hidden layer": SANITIZE,
    "Picture description": "Draw a region over the picture",
    "Deleted content": SANITIZE,
    "Comment": "Edit or delete the comment",
    "Hidden comment": SANITIZE,
    "Comment author": SANITIZE,
    "Form data": "Flatten the field",
    "Hidden form field": SANITIZE,
    "Old form data": SANITIZE,
    "Bookmark": SANITIZE,
    "Second check": "Draw a region over the word",
    "Document properties": SANITIZE,
}


@dataclass(frozen=True)
class Report:
    """One report."""

    kind: str
    #: Some of its text, with the words searched for.
    text: str
    #: Its page, counting from 1, or None for the whole file.
    page: int | None = None
    #: Whether it has a place on the page, to draw an outline at.
    placed: bool = True


@dataclass(frozen=True)
class Search:
    """One search, and what it should give."""

    pdf: str
    words: str
    #: How many marks each page gets, from page 1 on. Pages with none at the end can be left out. One number alone is
    #: for all the pages together.
    marks: tuple[int, ...] = ()
    #: The labels of the marks that have one, or None where the case does not say.
    labels: tuple[str, ...] | None = ()
    #: The reports in their order, or how many there are.
    reports: tuple[Report, ...] | int = ()
    ticked: tuple[str, ...] = ()
    #: How many places the options leave out, and the first ten of the words they are in, each once.
    left_out: int = 0
    names: tuple[str, ...] = ()

    def __str__(self) -> str:
        return " ".join([self.pdf, self.words, *self.ticked])


def _whole_file(kind: str, *texts: str) -> tuple[Report, ...]:
    return tuple(Report(kind, text, placed=False) for text in texts)


def _on_page(page: int, kind: str, *texts: str, placed: bool = True) -> tuple[Report, ...]:
    return tuple(Report(kind, text, page, placed) for text in texts)


CASES: dict[str, tuple[Search, ...]] = {
    "REDACT-01": (
        Search("page-content.pdf", "CUTWORD", reports=_on_page(3, "Cut off", "CUTWORD")),
        Search("page-content.pdf", "super", reports=_on_page(3, "Cut off", "supernatural")),
        Search("page-content.pdf", "supernatural", (0, 0, 1), (CUT_OFF,)),
        Search("page-content.pdf", "OUTSIDEWORD", reports=_on_page(3, "Outside the page", "OUTSIDEWORD", placed=False)),
        Search("page-content.pdf", "63303", reports=_on_page(3, "Outside the page", "1063303", placed=False)),
        Search("page-content.pdf", "220885-1063303", (0, 0, 1), (CUT_OFF,)),
    ),
    "REDACT-02": (
        Search("layers.pdf", "WORD", (5,), (COVERED,),
               _on_page(1, "Hidden layer", "OFFWORD", "PAPERWORD", "BOXEDWORD", "MUTEDWORD")),
    ),
    "REDACT-03": (
        Search("screen-reader.pdf", "WORD", (3,), (SCREEN_READER,),
               (*_on_page(1, "Picture description", "Photo of the ALTWORD bridge"),
                *_whole_file("Deleted content", "Signed: LOSTWORD"))),
        Search("screen-reader.pdf", "John Smith", (1,), (SCREEN_READER,)),
    ),
    "REDACT-04": (
        Search("annotations.pdf", "WORD", (8,), (TEXT_BOX, TEXT_BOX, STAMP, COVERED, COVERED),
               (*_on_page(1, "Comment", "NOTEWORD", "REPLYWORD", "REMARKWORD", "ECHOWORD"),
                *_on_page(1, "Hidden comment", "STALEWORD"))),
        Search("annotations.pdf", "Priya",
               reports=(*_on_page(1, "Comment", "Ask Priya about the NOTEWORD figure."),
                        *_on_page(1, "Comment author", "Priya", placed=False))),
        Search("annotations.pdf", "Sam", reports=_on_page(1, "Comment author", "Sam", placed=False)),
    ),
    "REDACT-05": (
        Search("form-fields.pdf", "WORD", (6,), (FORM_FIELD,) * 6,
               (*_on_page(1, "Form data", "STOREDWORD", "OVERFLOWWORD", "SECRETWORD", "EXPORTWORD", "OTHERWORD",
                          "UNPICKEDWORD", "BELOWWORD", "DEFAULTWORD"),
                *_on_page(1, "Hidden form field", "HIDDENWORD"))),
        Search("form-fields.pdf", "1000", reports=_on_page(1, "Form data", "1000.4375")),
        Search("form-fields.pdf", "FIELDWORD", (2,), (FORM_FIELD,) * 2),
        Search("form-fields.pdf", "long answer", (1,), (FORM_FIELD,)),
    ),
    "REDACT-06": (
        Search("whole-file.pdf", "WORD", (1,), reports=(
            *_whole_file("Bookmark", "About the BOOKMARKWORD", "DESTWORD"),
            *_whole_file("Old form data", "XFAWORD"),
            *_whole_file("Document properties", "TITLEWORD", "AUTHORWORD", "KEYWORDWORD", "XMPWORD"))),
    ),
    "REDACT-07": (
        Search("settlement.pdf", "Harkness", (5, 4, 1, 2), (COVERED, FORM_FIELD, SCREEN_READER), (
            *_on_page(1, "Hidden layer", "Harkness will take 18,000 if"),
            *_on_page(1, "Outside the page", "harkness-settlement-v3.indd", placed=False),
            *_on_page(1, "Comment", "Ask Harkness to sign both copies.", "Harkness has asked for earlier"),
            *_on_page(1, "Hidden comment", "Do not tell Harkness that the limit is", "Copy for Ms Harkness"),
            *_on_page(1, "Comment author", "T. Harkness", placed=False),
            *_on_page(2, "Cut off", "Finch Solicitors, for Imogen Harkness"),
            *_on_page(3, "Form data", "care of Tobias Harkness", "Tobias Harkness", "harkness-i", "HARKNESS-014",
                      "T. Harkness, on 16 March"),
            *_on_page(3, "Hidden form field", "Harkness file: hold until paid"),
            *_on_page(4, "Picture description", "Imogen Harkness on the fish quay,"),
            *_on_page(4, "Deleted content", "Witness: Tobias Harkness", placed=False),
            *_on_page(4, "Document properties", "Tobias Harkness"),
            *_whole_file("Bookmark", "Payments to Imogen Harkness", "harkness-photo"),
            *_whole_file("Old form data", "Imogen Harkness", "care of Tobias Harkness"),
            *_whole_file("Document properties", "Settlement agreement: Harkness", "settlement, harkness, confidential",
                         "Send to Harkness on Friday"))),
    ),
    "REDACT-08": (
        Search("settlement.pdf", "Tobias Harkness", reports=(
            *_on_page(3, "Form data", "care of Tobias Harkness", "Tobias Harkness"),
            *_on_page(4, "Deleted content", "Witness: Tobias Harkness", placed=False),
            *_on_page(4, "Document properties", "Tobias Harkness"),
            *_whole_file("Old form data", "care of Tobias Harkness"))),
        Search("settlement.pdf", "Rosalind"),
    ),
    "REDACT-09": (
        Search("settlement.pdf", "Harkness", (4, 4, 1, 2), (COVERED, FORM_FIELD, SCREEN_READER), 24, (WHOLE_WORDS,),
               1, ("Harknesses",)),
        Search("settlement.pdf", "Harkness", (4, 4, 1, 2), (COVERED, FORM_FIELD, SCREEN_READER), 19, (MATCH_CASE,),
               6, ("HARKNESS", "harkness-settlement-v3.indd", "harkness-i", "HARKNESS-014", "harkness-photo",
                   "harkness")),
        Search("words.pdf", "ZX4471", (8,), ticked=(WHOLE_WORDS,), left_out=2, names=("ZX4471_old", "ZX4471old")),
        Search("words.pdf", "smith", ticked=(MATCH_CASE,), left_out=2, names=("Smith-Jones",)),
        Search("phrases.pdf", "fast car", (3,), ticked=(MATCH_CASE, WHOLE_WORDS), left_out=2,
               names=("superfast cars", "FAST CAR")),
        Search("annual-report.pdf", "revenue", ticked=(WHOLE_WORDS,), left_out=1, names=("revenue2",)),
        Search("page-content.pdf", "super", ticked=(WHOLE_WORDS,), left_out=1, names=("supernatural",)),
        Search("long-report.pdf", "the", (4017,), ticked=(WHOLE_WORDS,), left_out=147, names=("weather",)),
    ),
    "REDACT-10": (
        Search("annual-report.pdf", "in", (31,), None, ticked=(WHOLE_WORDS,), left_out=59,
               names=("meeting", "spring", "begin", "winter", "Corvina", "inner", "basin", "findings", "footing",
                      "engineers")),
    ),
    "REDACT-11": (
        Search("settlement.pdf", "44179902", reports=_on_page(3, "Second check", "44179902")),
        Search("settlement.pdf", "4 4 1 7 9 9 0 2", (0, 0, 1)),
    ),
    "REDACT-30": (
        Search("released.pdf", "Holm", (1,), reports=_on_page(1, "Comment", "Ask Mr Holm")),
        Search("released.pdf", "Records Office", reports=_on_page(1, "Comment", "Removed by the Records Office")),
    ),
}


@dataclass(frozen=True)
class Marked:
    """What KlarPDF says about the marks of one search, before anything is removed."""

    pdf: str
    words: str
    #: How many marks there are.
    marks: int
    #: The longer words that a mark is only a part of.
    inside: tuple[str, ...] = ()
    #: For each mark that covers other text, the words, a phrase for each line.
    covers: tuple[tuple[str, ...], ...] = ()

    def __str__(self) -> str:
        return f"{self.pdf} {self.words}"


MARKED: dict[str, tuple[Marked, ...]] = {
    "REDACT-13": (Marked("settlement.pdf", "Harkness", 12, ("Harknesses",)),),
    "REDACT-14": (
        Marked("annual-report.pdf", "J\u00fcrgen Strau\u00df", 1),
        Marked("annual-report.pdf", "Zo\u00eb M\u00fcller, J\u00fcrgen", 1),
        Marked("annual-report.pdf", "M\u00fcll", 1, ("M\u00fcller",)),
        Marked("settlement.pdf", "Harkness was", 1),
    ),
    "REDACT-15": (
        Marked("phrases.pdf", "SAMPLE", 1,
               covers=(("4417-9902-5531", "account 4417-9902-5531", "Smith account 4417-9902-5531"),)),
        Marked("phrases.pdf", "4417-9902-5531", 3, covers=(("SAMPLE",),) * 3),
    ),
    "REDACT-16": (
        Marked("overlaps.pdf", "1,101", 1, covers=(("8,201",),)),
        Marked("overlaps.pdf", "1,103", 1, covers=(("8,203",),)),
        Marked("overlaps.pdf", "1,105", 1),
        Marked("overlaps.pdf", "COPY", 1, covers=(("Paid by Pelican Dredging",),)),
        Marked("overlaps.pdf", "Friday", 1, covers=(("DRAFT",),)),
        Marked("overlaps.pdf", "My PASSPORT is lost", 1),
    ),
    "REDACT-17": (
        Marked("page-content.pdf", "220885-1063303", 1),
        Marked("page-content.pdf", "natural", 1, ("supernatural",)),
        Marked("settlement.pdf", "Abara & Finch Solicitors, for Imogen Harkness", 1, covers=(("Legal costs",),)),
    ),
    "REDACT-22": (Marked("survey.pdf", "Crane track", 1),),
}


# ---- what KlarPDF says before anything is removed ------------------------------------------------------

#: The kinds of warning, from the two tables at the top of ``cases/REDACT.md``.
INSIDE = "Inside a longer word"
COVERS = "Also covers"
FLATTENED = "Will be flattened"
REMOVED = "Will be removed"
WITH_ITS_NOTE = "Will be removed with its note"
DESCRIPTION = "Picture description"
OTHER_PAGES = "Picture on other pages"
ANSWERS = "Second copy of the answers"
SIGNATURE = "Signature"
BEFORE = "Marks that were there before"


@dataclass(frozen=True)
class Warned:
    """One thing that KlarPDF says before it removes anything."""

    kind: str
    #: Words that it names, each of them.
    names: tuple[str, ...] = ()
    #: The pages, counting from 1. Empty for the whole file.
    pages: tuple[int, ...] = ()
    #: How many marks it is about, where KlarPDF gives the same words for several.
    marks: int = 1


Region = tuple[int, tuple[float, float, float, float]]


@dataclass(frozen=True)
class Removal:
    """Marks on a fresh copy of a file, and the file after they are applied."""

    pdf: str
    #: The words to search for, one search after another. All their matches are marked.
    finds: tuple[str, ...] = ()
    #: The regions to draw: the page, counting from 1, and the box.
    regions: tuple[Region, ...] = ()
    #: All that KlarPDF says before, or None where the case does not say. ``INSIDE`` is apart, in ``inside``.
    warns: tuple[Warned, ...] | None = ()
    #: The longer words that marks are inside of, or None where the case does not say.
    inside: tuple[str, ...] | None = ()
    #: How many drawn shapes KlarPDF says that it left whole, or None where the case does not say.
    left_whole: int | None = 0
    #: What a page reads afterwards. The black shape is "\u2587".
    reads: tuple[tuple[int, str], ...] = ()
    #: Words that no page reads any more.
    gone: tuple[str, ...] = ()
    #: Searches in the new file, and what each gives. Their ``pdf`` is empty.
    again: tuple[Search, ...] = ()
    #: Whether everything beside the marks looks as it did. Not where a video, a highlight, a large letter or another
    #: program's mark goes.
    rest_looks_the_same: bool = True

    def __str__(self) -> str:
        return " ".join([self.pdf, *self.finds, *(f"region on page {page}" for page, _box in self.regions)])


def _again(words: str, marks: tuple[int, ...] = (), labels: tuple[str, ...] | None = (),
           reports: tuple[Report, ...] | int = (), ticked: tuple[str, ...] = (), left_out: int = 0,
           names: tuple[str, ...] = ()) -> Search:
    return Search("", words, marks, labels, reports, ticked, left_out, names)


_NEW_MEMBERS = "The new members are Jos\u00e9 \u00c1lvarez, "
_SAMPLE_COVERS = Warned(COVERS, ("4417-9902-5531", "account 4417-9902-5531", "Smith"), (3,))
_LAST_LINE = "For the landlord: \u2587 24 March 2026"

REMOVALS: dict[str, tuple[Removal, ...]] = {
    "REDACT-13": (
        Removal("settlement.pdf", ("Harkness",), warns=(Warned(FLATTENED, ("claimant",), (3,)), Warned(ANSWERS)),
                inside=("Harknesses",),
                reads=((1, "\u2587 v MERIDIAN HARBOUR TRUST"), (1, "Harbour Trust and Imogen \u2587, of 14 Quay"),
                       (1, "every claim that Ms \u2587 has made"), (1, "The Trust will pay Ms \u2587 the sums"),
                       (1, "Neither the Trust nor the \u2587es will speak"),
                       (2, "Payments to Ms \u2587 are made by bank transfer"), (4, "What happened"),
                       (4, "\u2587 was carrying a crate")),
                again=(_again("Harkness", reports=24), _again("5520-1187-0346", (0, 1), (COVERED,)))),
    ),
    "REDACT-14": (
        Removal("annual-report.pdf", ("J\u00fcrgen Strau\u00df",), reads=(
            (3, "Zo\u00eb M\u00fcller, \u2587 and \u0141ucja \u017bak."),
            (3, "May. The lease runs for 2024\u20132029, and the board\u2014after a long talk\u2014renewed it. "
                "Room 14 is free."))),
        Removal("annual-report.pdf", ("Zo\u00eb M\u00fcller, J\u00fcrgen", "J\u00fcrgen Strau\u00df"),
                reads=((3, _NEW_MEMBERS + "\u2587 and \u0141ucja \u017bak."),)),
        Removal("annual-report.pdf", ("M\u00fcll",), inside=("M\u00fcller",),
                reads=((3, "Zo\u00eb \u2587er, J\u00fcrgen Strau\u00df"),)),
        Removal("settlement.pdf", ("Harkness was",), reads=((4, "\u2587 carrying a crate"), (4, "What happened"))),
    ),
    "REDACT-15": (
        Removal("phrases.pdf", ("SAMPLE",), warns=(_SAMPLE_COVERS,), gone=("SAMPLE",), reads=(
            (3, "John Smith, account 4417-990\u2587"), (3, "John Smith, accoun\u2587"),
            (3, "John Sm\u2587-9902-5531"))),
        Removal("phrases.pdf", ("4417-9902-5531",), warns=(Warned(COVERS, ("SAMPLE",), (3,), 3),),
                gone=("4417", "9902", "5531", "SAMPLE", "SAM"), reads=((3, "John Smith, account \u2587"), (3, "SA")),
                rest_looks_the_same=False),
    ),
    "REDACT-16": (
        Removal("overlaps.pdf", ("1,101",), left_whole=1, reads=((1, "The rent is \u2587 a month"),),
                warns=(Warned(COVERS, ("8,201",), (1,)), Warned(FLATTENED, ("text box",), (1,))),
                again=(_again("8,201"),)),
        Removal("overlaps.pdf", ("1,103",), left_whole=1, reads=((1, "The rent is \u2587 a month"),),
                warns=(Warned(COVERS, ("8,203",), (1,)),), again=(_again("8,203"),)),
        Removal("overlaps.pdf", ("1,105",), left_whole=1, reads=((1, "The rent is \u2587 a month"),),
                warns=(Warned(FLATTENED, ("form field",), (1,)),)),
        Removal("overlaps.pdf", ("COPY",), reads=((2, "P\u2587ing"),), gone=("Pelican",),
                warns=(Warned(COVERS, ("Paid by Pelican Dredging",), (2,)), Warned(FLATTENED, ("form field",), (2,)))),
        Removal("overlaps.pdf", ("Friday",), reads=((2, "The next rent is due on \u2587RAFT"),), gone=("DRAFT",),
                warns=(Warned(COVERS, ("DRAFT",), (2,)),), rest_looks_the_same=False),
        Removal("overlaps.pdf", ("My PASSPORT is lost",), gone=("PASSPORT",), again=(_again("PASSPORT"),)),
    ),
    "REDACT-17": (
        Removal("page-content.pdf", ("220885-1063303",), reads=((3, "Account \u2587"),), gone=("220885",),
                again=(_again("63303"),)),
        Removal("page-content.pdf", ("natural",), inside=("supernatural",), gone=("natural",),
                again=(_again("super", reports=_on_page(3, "Cut off", "super")),)),
        Removal("page-content.pdf", regions=((3, (328, 95, 405, 118)),), again=(_again("CUTWORD"),)),
        Removal("settlement.pdf", ("Abara & Finch Solicitors, for Imogen Harkness",), left_whole=2,
                warns=(Warned(COVERS, ("Legal costs",), (2,)),), reads=((2, "2,450"),), gone=("Abara", "Legal costs")),
    ),
    "REDACT-18": (
        Removal("page-content.pdf", ("WORD",), warns=None, inside=None, left_whole=1,
                gone=("ZERO", "NARROW", "VISIBLEWORD"),
                reads=((1, "VISIBLE"), (1, "WHITE"), (1, "TINY"), (2, "PHOTO"), (4, "SCAN")), again=(
                    _again("WORD", reports=(*_on_page(3, "Cut off", "CUTWORD"),
                                            *_on_page(3, "Outside the page", "OUTSIDEWORD", "EDGEWORD", placed=False))),
                    _again("WHITE", (1,), None, ticked=(MATCH_CASE,)), _again("TINY", (1,), None, ticked=(MATCH_CASE,)),
                    _again("PHOTO", (0, 1), None, ticked=(MATCH_CASE,)), _again("ZERO", ticked=(MATCH_CASE,)),
                    _again("NARROW", ticked=(MATCH_CASE,)))),
        Removal("page-content.pdf", regions=((4, (369.6, 163, 425, 189)), (4, (377.2, 200, 425, 218)))),
    ),
    "REDACT-19": (
        Removal("scanned-letter.pdf", ("5520-7713-0846",), ((3, (85, 239, 192, 253)),), gone=("5520",),
                reads=tuple((page, "The account number is") for page in (1, 2, 4))),
        Removal("annual-report.pdf", ("the outer wall at dusk",), reads=((2, "Photograph:"),), gone=("at dusk",)),
    ),
    "REDACT-20": (
        Removal("long-report.pdf", regions=((3, (60, 25, 200, 45)),),
                again=(_again("Meridian Quarterly Review", (1, 1, 0, *(1,) * 27), None),)),
        Removal("long-report.pdf", ("Meridian Quarterly Review",), gone=("Meridian Quarterly Review",)),
    ),
    "REDACT-21": (
        Removal("survey.pdf", regions=((2, (165, 318, 240, 342)),), again=(_again("LM 417"),), warns=(
            Warned(DESCRIPTION, ("The trawler Corvina, LM 417, beside the fish quay",), (2,)),
            Warned(OTHER_PAGES, ("3",), (2,)), Warned(SIGNATURE, ("Edda Varn",)))),
        Removal("survey.pdf", regions=((2, (165, 318, 240, 342)), (3, (405, 125, 545, 220))), warns=None,
                reads=((3, "The boat, as on page 2"),), again=(_again("LM 417"), _again("Varn", (2,), None))),
    ),
    "REDACT-22": (
        Removal("survey.pdf", regions=((3, (145, 150, 249, 335)),), warns=None, left_whole=4,
                reads=tuple((3, month) for month in ("Jan", "Apr", "May", "Jun"))),
        Removal("survey.pdf", ("Crane track",), warns=None, reads=((1, "1964"),), gone=("Crane track",)),
    ),
    "REDACT-23": (
        Removal("whole-file.pdf", ("PAGEWORD",), ((1, (360, 130, 391, 151)), (2, (320, 162, 350, 190))), warns=None,
                reads=((1, "click \u2587"),), gone=("PAGEWORD",), again=(_again("WORD", reports=7),),
                rest_looks_the_same=False),
    ),
    "REDACT-24": (
        Removal("annotations.pdf", ("WORD",), inside=None, warns=(
            Warned(FLATTENED, ("text box",), (1,)), Warned(FLATTENED, ("text box",), (1,)),
            Warned(FLATTENED, ("stamp",), (1,)), Warned(FLATTENED, ("filled box",), (1,)),
            Warned(WITH_ITS_NOTE, ("Check the REMARKWORD here.",), (1,)), Warned(WITH_ITS_NOTE, ("ECHOWORD",), (1,)),
            Warned(BEFORE, ("2",))),
                reads=tuple((1, word) for word in ("MARKED", "ECHO", "TYPED", "SHOWN", "STAMP", "COVERED")),
                gone=("OUTLINED", "FILLED", "TYPEDWORD"),
                again=(_again("WORD", reports=_on_page(1, "Comment", "NOTEWORD", "REPLYWORD")),),
                rest_looks_the_same=False),
        Removal("annotations.pdf", regions=((1, (325, 93, 351, 119)), (1, (68, 134, 200, 150))), warns=(
            Warned(REMOVED, ("NOTEWORD",), (1,)), Warned(REMOVED, ("REPLYWORD",), (1,)), Warned(BEFORE, ("2",))),
                again=(_again("WORD", (6,), None, (*_on_page(1, "Comment", "REMARKWORD", "ECHOWORD"),
                                                   *_on_page(1, "Hidden comment", "STALEWORD"))),),
                rest_looks_the_same=False),
    ),
    "REDACT-25": (
        Removal("form-fields.pdf", ("WORD",), inside=None, left_whole=None, warns=(
            Warned(FLATTENED, ("client",), (1, 2)),
            *(Warned(FLATTENED, (field,), (1,)) for field in ("status", "illness", "team"))),
                reads=tuple((1, word) for word in ("FIELD", "SHOWN", "CHOSEN", "LIST", "ROW")), gone=("FIELDWORD",),
                again=(_again("WORD", reports=(
                    *_on_page(1, "Form data", "OVERFLOWWORD", "SECRETWORD", "UNPICKEDWORD", "DEFAULTWORD"),
                    *_on_page(1, "Hidden form field", "HIDDENWORD"))),)),
        Removal("form-fields.pdf", regions=((1, (430, 198, 530, 222)), (1, (324, 300, 528, 324))), warns=None,
                left_whole=1, reads=((1, "A long answer that \u2587"),),
                again=(_again("OVERFLOWWORD"), _again("UNPICKEDWORD"))),
        Removal("form-fields.pdf", regions=((2, (324, 96, 528, 120)),), warns=None, reads=((1, "FIELDWORD"),)),
        Removal("settlement.pdf", regions=((3, (228, 210, 452, 234)),), again=(_again("Priya Nair"),),
                warns=(Warned(FLATTENED, ("witness",), (3,)), Warned(ANSWERS))),
    ),
    "REDACT-26": (
        Removal("lease.pdf", ("Once", "Northgate", "3 May", "Doctor", "John"), ((1, (470, 385, 505, 445)),),
                warns=(Warned(DESCRIPTION, ("Seal of the ALTWORD Trust",), (1,)),), inside=None, left_whole=2,
                reads=((1, "\u2587 a year the tenant pays the rent"), (1, "The quay is let to \u2587 for ten years."),
                       (1, "The first payment was paid in full on \u2587."), (1, "Seen by \u2587, harbour master."),
                       (1, _LAST_LINE)),
                gone=("Northgate", "3 May", "Doctor", "Lee", "John Smith"), again=(_again("ALTWORD"),)),
    ),
    "REDACT-27": (
        Removal("layers.pdf", regions=((1, (320, 90, 480, 400)),), warns=None, again=(_again("WORD"),)),
    ),
    "REDACT-28": (
        Removal("survey.pdf", ("Varn",), warns=None, reads=((1, "Edda \u2587 surveyed the fish quay"),),
                gone=("Varn",)),
        Removal("survey.pdf", ("Ice house",), warns=None, gone=("Ice house",)),
    ),
    "REDACT-29": (
        Removal("downwards.pdf", ("\u6e2f\u533a", "\u6ce8"), inside=None, gone=("\u6e2f\u533a", "\u6ce8"),
                reads=tuple((1, words) for words in ("\u6771\u4eac\u90fd", "\u306e\u9b5a\u5e02\u5834"))),
    ),
    "REDACT-30": (
        Removal("released.pdf", ("Holm",), warns=(Warned(BEFORE, ("9",)),), again=(
            _again("Exemption", (3, 1)), _again("Varn"), _again("Quay"), _again("Brandt"), _again("Holm", (1,))),
                rest_looks_the_same=False,
                reads=((1, "(b)(6)"), (1, "Exemption 6"), (1, "Ask Mr Holm"),
                       (1, "Exemption 5, the advice of a lawyer"), (1, "Exemption 4"), (1, "WITHHELD"),
                       (1, "Removed by the Records Office"), (2, "Exemption 4"), (2, "\u975e\u516c\u958b"))),
    ),
}
