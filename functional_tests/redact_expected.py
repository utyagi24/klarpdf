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
    #: How many marks each page gets, from page 1 on. Pages with none at the end can be left out.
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
