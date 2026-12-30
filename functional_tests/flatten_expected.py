"""What each Flatten case should say, and what the new file should hold (M218).

Each entry of ``CASES`` is the case with its name in ``cases/FLATTEN.md``. The app and the bridge should give the same.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from functional_tests import redact_expected as redact
from functional_tests.find_expected import COVERED, SCREEN_READER
from functional_tests.redact_expected import Report, Search

FORM_FIELD, TEXT_BOX, NOTE = "form field", "text box", "note"
HIGHLIGHT, UNDERLINE, STAMP = "highlight", "underline", "stamp"
DRAWN_SHAPE, PAPERCLIP, VIDEO = "drawn shape", "paperclip", "video"

#: The names of the kinds that KlarPDF counts, each with its plural.
KINDS = {FORM_FIELD: "form fields", TEXT_BOX: "text boxes", NOTE: "notes", HIGHLIGHT: "highlights",
         UNDERLINE: "underlines", "strikeout": "strikeouts", STAMP: "stamps", DRAWN_SHAPE: "drawn shapes",
         PAPERCLIP: "paperclips", VIDEO: "videos"}


@dataclass(frozen=True)
class Summary:
    """What KlarPDF says that Flatten changed. The table "What KlarPDF says after" is at the top of
    ``cases/FLATTEN.md``. What is empty here has no line there."""

    #: Part of the pages now: how many of each kind.
    parts: Mapping[str, int] = field(default_factory=dict)
    #: Removed, because no page showed them.
    unseen: Mapping[str, int] = field(default_factory=dict)
    #: Still in a layer that is off.
    in_layers: Mapping[str, int] = field(default_factory=dict)
    marks: int = 0
    notes: int = 0
    files: int = 0
    scripts: int = 0
    #: Whether the second copy of the form's answers was removed.
    answers: bool = False
    #: Who had signed.
    signed: tuple[str, ...] = ()

    def nothing(self) -> bool:
        """Whether nothing in the file had to be flattened."""
        return replace(self, in_layers={}) == Summary()


def wrong_words(says: str, right: Summary) -> list[str]:
    """Whether KlarPDF says that nothing had to be flattened, advises Sanitize, and speaks of marks, where it should."""
    wrong = []
    if ("nothing in the file had to be flattened" in says.lower()) != right.nothing():
        wrong.append(f"whether nothing had to be flattened: {says!r}")
    if ("Sanitize" in says) != bool(right.in_layers):
        wrong.append(f"whether it advises Sanitize: {says!r}")
    if not right.marks and "marks" in says:
        wrong.append(f"it speaks of marks: {says!r}")
    return wrong


@dataclass(frozen=True)
class Flattening:
    """One file to flatten, and what the new file should hold."""

    pdf: str
    #: What KlarPDF says after, or None where the case does not say.
    says: Summary | None = None
    #: Searches in the file from before, and in the new one.
    before: tuple[Search, ...] = ()
    after: tuple[Search, ...] = ()
    #: Text on a page of the new file.
    reads: tuple[tuple[int, str], ...] = ()
    #: Words that no part of the new file holds, and words that a part of it does.
    gone: tuple[str, ...] = ()
    held: tuple[str, ...] = ()

    def __str__(self) -> str:
        return self.pdf


def _none(*words: str) -> tuple[Search, ...]:
    """Searches that find nothing."""
    return tuple(Search("", one) for one in words)


def _form_data(words: str, page: int) -> Search:
    return Search("", words, reports=(Report("Form data", words, page),))


def _reports_left(name: str, *kinds: str) -> tuple[Report, ...]:
    """The reports of the first search of a Redaction case, but for these kinds."""
    reports = redact.CASES[name][0].reports
    assert not isinstance(reports, int)
    return tuple(one for one in reports if one.kind not in kinds)


#: What Flatten leaves of the 24 reports on "Harkness" in settlement.pdf.
HARKNESS_REPORTS = _reports_left("REDACT-07", "Comment", "Hidden comment", "Comment author", "Form data",
                                 "Hidden form field", "Old form data")
_HARKNESS = redact.CASES["REDACT-07"][0]
_ANNOTATIONS = Search("", "WORD", (6,), (COVERED,))
_LAYERS = redact.CASES["REDACT-02"][0]
_WHOLE_FILE = redact.CASES["REDACT-06"][0]

SETTLEMENT = Summary({FORM_FIELD: 7, HIGHLIGHT: 1, TEXT_BOX: 1}, {FORM_FIELD: 1}, notes=4, answers=True)
INSPECTION = Summary({FORM_FIELD: 6, HIGHLIGHT: 2, TEXT_BOX: 4, DRAWN_SHAPE: 2, PAPERCLIP: 2},
                     {FORM_FIELD: 2, TEXT_BOX: 1}, {FORM_FIELD: 1, TEXT_BOX: 1, NOTE: 1}, notes=4, files=2, scripts=1)

#: The notes in settlement.pdf that Flatten removes. All are on page 1.
SETTLEMENT_NOTES = ("Ask Harkness to sign both copies.", "Do not tell Harkness that the limit is 22,000.",
                    "Harkness has asked for earlier dates.", "Signed and returned on Monday.")

CASES: dict[str, tuple[Flattening, ...]] = {
    "FLATTEN-01": (
        Flattening("berth-form.pdf", Summary({FORM_FIELD: 17}),
                   before=(_form_data("Belgium", 2), _form_data("Sailing", 1), _form_data("1200", 1)),
                   after=_none("Belgium", "Sailing", "1200"),
                   reads=((1, "Eleanor Whitcombe"), (1, "$1,200.00"), (1, "Power"))),
    ),
    "FLATTEN-02": (
        Flattening("form-fields.pdf", Summary({FORM_FIELD: 9}, {FORM_FIELD: 1}),
                   before=(Search("", "WORD", (6,), None, 9),),
                   after=(Search("", "WORD", (6,)), *_none("1000")),
                   reads=((1, "A long answer that runs on past the e"),),
                   gone=("NAMEWORD", "TIPWORD", "SECRETWORD", "OVERFLOWWORD")),
    ),
    "FLATTEN-03": (
        Flattening("settlement.pdf", SETTLEMENT, before=(_HARKNESS,),
                   after=(replace(_HARKNESS, labels=(COVERED, SCREEN_READER), reports=HARKNESS_REPORTS),),
                   reads=((1, "Copy for the file"),)),
    ),
    "FLATTEN-04": (
        Flattening("inspection.pdf", INSPECTION, reads=((2, "Ashdown Marine"), (2, "Clear the form")),
                   gone=("CASE-0609-B", "Ask for ten percent off", "Old plan", "14 metres", "resetForm")),
        Flattening("overlaps.pdf", after=(Search("", "The rent is", (9,), None),)),
    ),
    "FLATTEN-05": (Flattening("inspection.pdf", INSPECTION),),
    "FLATTEN-06": (
        Flattening("inspection.pdf", INSPECTION, reads=((3, "Keep ten metres clear here"),),
                   after=(Search("", "insurer", (1,), reports=(
                       Report("Hidden layer", "The insurer has not been told", 3),)),)),
        Flattening("layers.pdf", Summary(in_layers={TEXT_BOX: 1, NOTE: 1}), before=(_LAYERS,), after=(_LAYERS,)),
    ),
    "FLATTEN-07": (Flattening("inspection.pdf", INSPECTION),),
    "FLATTEN-11": (
        Flattening("whole-file.pdf", Summary({VIDEO: 1}, answers=True), before=(_WHOLE_FILE,),
                   after=(replace(_WHOLE_FILE, reports=_reports_left("REDACT-06", "Old form data")),),
                   gone=("EARLIERWORD", "UNUSEDWORD", "XFAWORD", "VIDEOWORD"),
                   held=("SCRIPTWORD", "LINKWORD", "INSIDEWORD", "INDEXWORD", "PRIVATEWORD", "ATTACHEDWORD")),
    ),
    "FLATTEN-14": (Flattening("six-pages.pdf", Summary()),),
}

#: The cases where KlarPDF asks first, or where a test does more than flatten one file.
ANOTHER_PROGRAMS_MARKS = Flattening(
    "annotations.pdf", Summary({HIGHLIGHT: 1, UNDERLINE: 1, TEXT_BOX: 2, STAMP: 1, DRAWN_SHAPE: 1}, marks=2, notes=5),
    after=(_ANNOTATIONS,), gone=("OUTLINEDWORD", "FILLEDWORD"))
OWN_MARKS = Flattening("settlement.pdf", replace(SETTLEMENT, marks=12),
                       after=(Search("", "Harkness", reports=HARKNESS_REPORTS),))
SIGNED = Flattening("survey.pdf", Summary({FORM_FIELD: 1}, signed=("Edda Varn",)),
                    reads=((1, "Signed by Edda Varn, 17 April 2026"),), gone=("edda.varn@harbour.example",))
CHANGED = Flattening(
    "berth-form.pdf", Summary({FORM_FIELD: 11, TEXT_BOX: 1}, {FORM_FIELD: 6}),
    after=(Search("", "Paid at the counter", (1,)), *_none("NW1"),
           Search("", "Postcode", reports=(Report("Outside the page", "Postcode", 2, placed=False),))),
    reads=((1, "Paid at the counter"), (2, "Northern Light"), (2, "One month")))
LOCKED = CASES["FLATTEN-03"][0]
