"""What each Sanitize case should find, and what the new file should hold (M219).

Each entry of ``CASES`` is the case with its name in ``cases/SANITIZE.md``. The app and the bridge should give the same.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from functional_tests import redact_expected as redact
from functional_tests.find_expected import COVERED, FORM_FIELD, SCREEN_READER, WHOLE_WORDS
from functional_tests.find_expected import CUT_OFF as PARTLY_CUT_OFF
from functional_tests.redact_expected import Report, Search

COMMENTS, PROPERTIES, BOOKMARKS, FILES = "comments", "properties", "bookmarks", "attached_files"
HIDDEN, COVERS, CUT_OFF, LAYERS = "hidden_text", "covered", "cut_off", "hidden_layers"
FIELDS, OLD_FORM, MEDIA, SCRIPTS = "hidden_fields", "old_form_data", "media", "scripts"
FILE_LINKS, LEFTOVERS, WEB_LINKS, FORM_DATA = "file_links", "leftovers", "web_links", "form_data"
FIELD_SCRIPTS, SCAN, INVISIBLE = "field_scripts", "scan_text", "invisible_characters"

#: The kinds, by their name in the bridge: the name in the window. In the order of the tables in ``cases/SANITIZE.md``.
KINDS = {
    COMMENTS: "Comments and author names", PROPERTIES: "Document properties", BOOKMARKS: "Bookmarks",
    FILES: "Attached files", HIDDEN: "Hidden text", COVERS: "Covered text and pictures",
    CUT_OFF: "Cut-off text and pictures", LAYERS: "Hidden layers", FIELDS: "Hidden form fields",
    OLD_FORM: "Old copy of the form's answers", MEDIA: "Video, sound and 3D", SCRIPTS: "Scripts and actions",
    FILE_LINKS: "Links to files and programs", LEFTOVERS: "Leftovers", WEB_LINKS: "Web links",
    FORM_DATA: "Form data that never shows", FIELD_SCRIPTS: "Field checks and calculations",
    SCAN: "Searchable text over a scan", INVISIBLE: "Invisible characters",
}
#: Those that have no tick when the window opens.
NOT_TICKED = frozenset({WEB_LINKS, FORM_DATA, FIELD_SCRIPTS, SCAN, INVISIBLE})


# ---- what KlarPDF finds and says --------------------------------------------------------------------


@dataclass(frozen=True)
class Found:
    """One kind, as KlarPDF lists it before it removes anything."""

    kind: str
    count: int
    ticked: bool
    #: Each thing in it: its page, or None for the whole file, and its text.
    things: tuple[tuple[int | None, str], ...] = ()


@dataclass(frozen=True)
class Says:
    """What KlarPDF says after."""

    #: How many of each kind were removed, and how many of each are still there.
    removed: Mapping[str, int] = field(default_factory=dict)
    still: Mapping[str, int] = field(default_factory=dict)
    #: Who had signed.
    signed: tuple[str, ...] = ()
    #: What it says to use Flattened PDF for. None in the app, where that is in the text.
    to_flatten: tuple[str, ...] | None = None
    #: The pages on which it did not look for covered shapes.
    not_checked: tuple[int, ...] = ()
    #: All of it as text.
    text: str = ""


@dataclass(frozen=True)
class Sanitizing:
    """One file to sanitize, and what the new file should hold."""

    pdf: str
    #: What KlarPDF lists: how many of each kind, or None where the case does not say how many.
    finds: Mapping[str, int | None] = field(default_factory=dict)
    #: Whether it lists no other kinds.
    no_others: bool = False
    #: Some of what is in a kind: the kind, the page and a part of the text. A picture or a drawing has no text here.
    lists: tuple[tuple[str, int | None, str], ...] = ()
    #: The ticks to add, and those to take off.
    tick: tuple[str, ...] = ()
    untick: tuple[str, ...] = ()
    #: What KlarPDF says to use Flattened PDF for, by its name or its text.
    to_flatten: tuple[str, ...] = ()
    #: The pages on which KlarPDF does not look for covered shapes, as it says before and after.
    not_checked: tuple[int, ...] = ()
    #: The text boxes, stamps and fields that go, beside notes, paperclips and videos: how many of each, by the PDF's
    #: own name for the kind.
    items_gone: Mapping[str, int] = field(default_factory=dict)
    #: Searches in the file from before, and in the new one.
    before: tuple[Search, ...] = ()
    after: tuple[Search, ...] = ()
    #: Text on a page of the new file.
    reads: tuple[tuple[int, str], ...] = ()
    #: Words that no part of the new file holds, and words that a part of it does.
    gone: tuple[str, ...] = ()
    held: tuple[str, ...] = ()

    def __str__(self) -> str:
        return "+".join([self.pdf, *self.tick]) + "".join(f"-{kind}" for kind in self.untick)

    def goes(self, found: Sequence[Found]) -> set[str]:
        """The kinds to remove, of those that KlarPDF ``found``."""
        return {one.kind for one in found if one.ticked} - {*self.untick} | {*self.tick}


def wrong_list(found: Sequence[Found], one: Sanitizing) -> list[str]:
    """How the kinds that KlarPDF lists differ from what the case says, a line for each."""
    wrong = []
    kinds = {this.kind: this for this in found}
    if [*kinds] != [kind for kind in KINDS if kind in kinds] or len(kinds) != len(found):
        wrong.append(f"the kinds are in another order: {[this.kind for this in found]}")
    if one.no_others and kinds.keys() - one.finds.keys():
        wrong.append(f"it also lists {sorted(kinds.keys() - one.finds.keys())}")
    for this in found:
        if this.ticked == (this.kind in NOT_TICKED):
            wrong.append(f"{this.kind} {'has a' if this.ticked else 'has no'} tick")
        if this.count != len(this.things) or not this.count:
            wrong.append(f"{this.kind} says {this.count}, and lists {len(this.things)}")
    for kind, count in one.finds.items():
        if kind not in kinds:
            wrong.append(f"it does not list {kind}")
        elif count not in (None, kinds[kind].count):
            wrong.append(f"{kind} has {kinds[kind].count}, not {count}: {kinds[kind].things}")
    left = {kind: [*this.things] for kind, this in kinds.items()}
    for kind, page, text in sorted(one.lists, key=lambda this: -len(this[2])):   # one with no text fits everything
        right = [thing for thing in left.get(kind, []) if thing[0] == page and text in thing[1]]
        if right:
            left[kind].remove(right[0])
        else:
            wrong.append(f"{kind} does not list {text!r} on page {page}: {left.get(kind)}")
    return wrong


def wrong_words(says: Says, found: Sequence[Found], goes: Collection[str], one: Sanitizing) -> list[str]:
    """How what KlarPDF says after differs from what it listed before, and from the case."""
    wrong = []
    counts = {this.kind: this.count for this in found}
    removed, still = ({kind: n for kind, n in counts.items() if (kind in goes) == went} for went in (True, False))
    if says.removed != removed:
        wrong.append(f"it says that it removed {says.removed}, not {removed}")
    if says.still != still:
        wrong.append(f"it says that the file still has {says.still}, not {still}")
    if ("nothing was removed" in says.text.lower()) != (not removed):
        wrong.append(f"whether nothing was removed: {says.text!r}")
    if says.to_flatten not in (None, one.to_flatten) or ("Flatten" in says.text) != bool(one.to_flatten) or any(
            name not in says.text for name in one.to_flatten):
        wrong.append(f"what it says to flatten, {one.to_flatten}: {says.text!r}")
    return wrong + wrong_pages(says.not_checked, one)


def wrong_pages(not_checked: tuple[int, ...], one: Sanitizing) -> list[str]:
    """How the pages on which KlarPDF says that it did not look for covered shapes differ from the case."""
    return [] if not_checked == one.not_checked else [
        f"it says that it did not look for covered shapes on {not_checked}, not {one.not_checked}"]


def wrong_second_look(again: Sequence[Found], found: Sequence[Found], goes: Collection[str]) -> list[str]:
    """How the list for the new file differs from the first one without the kinds that went."""
    now, right = ({this.kind: this.count for this in these if this.kind not in left}
                  for these, left in ((again, ()), (found, goes)))
    return [] if now == right else [f"a second look finds {now}, not {right}: {again}"]


# ---- the cases --------------------------------------------------------------------------------------


def _none(*words: str) -> tuple[Search, ...]:
    """Searches that find nothing."""
    return tuple(Search("", one) for one in words)


def _once(*words: str, page: int = 1) -> tuple[Search, ...]:
    """Searches that find one match, on ``page``, with no label."""
    return tuple(Search("", one, (0,) * (page - 1) + (1,)) for one in words)


def _reports_left(name: str, *kinds: str, form_data: Collection[str] = ()) -> tuple[Report, ...]:
    """The reports of the first search of a Redaction case that are of these ``kinds``, and those on form data that have
    one of these texts."""
    reports = redact.CASES[name][0].reports
    assert not isinstance(reports, int)
    return tuple(one for one in reports if one.kind in kinds or one.kind == "Form data" and one.text in form_data)


HARKNESS = redact.CASES["REDACT-07"][0]
#: The matches that are left of "Harkness" in settlement.pdf: the one under the black box on page 2 is gone.
_HARKNESS_AFTER = replace(HARKNESS, marks=(5, 3, 1, 2), labels=(FORM_FIELD, SCREEN_READER))
_WHOLE_FILE = redact.CASES["REDACT-06"][0]
_LAYERS = redact.CASES["REDACT-02"][0]
_FORM_FIELDS = redact.CASES["REDACT-05"][0]
_WORD_IN_FIELDS = Search("", "WORD", (6,), (FORM_FIELD,) * 6)

SETTLEMENT = Sanitizing(
    "settlement.pdf",
    {COMMENTS: 5, PROPERTIES: 6, BOOKMARKS: 6, COVERS: 1, CUT_OFF: 4, LAYERS: 2, FIELDS: 1, OLD_FORM: 3, LEFTOVERS: 1,
     FORM_DATA: 2}, no_others=True,
    lists=((COMMENTS, 1, "J. Abara: Ask Harkness to sign both copies."),
           (COMMENTS, 1, "T. Harkness: Signed and returned on Monday."),
           (COVERS, 2, "I. Harkness, 5520-1187-0346"), (CUT_OFF, 2, "Harkness"),
           (CUT_OFF, 1, "harkness-settlement-v3.indd"), (CUT_OFF, 1, "14/03/2026"), (CUT_OFF, 1, "")),
    items_gone={"Widget": 1}, before=(HARKNESS,),
    after=(replace(_HARKNESS_AFTER, reports=_reports_left("REDACT-07", "Form data", "Picture description")),),
    reads=((1, "Copy for the file"),), gone=("harkness-settlement-v3", "14/03/2026", "J. Abara"))

_DEFAULTS = Sanitizing("offer.pdf")

CASES: dict[str, tuple[Sanitizing, ...]] = {
    "SANITIZE-01": (SETTLEMENT,),
    "SANITIZE-02": (
        Sanitizing("whole-file.pdf", {
            PROPERTIES: 6, BOOKMARKS: 4, FILES: 1, OLD_FORM: 1, MEDIA: 1, SCRIPTS: 1, LEFTOVERS: 2, WEB_LINKS: 1},
            no_others=True, lists=((WEB_LINKS, 1, "https://example.com/LINKWORD"), (FILES, None, "ATTACHEDWORD.txt")),
            before=(_WHOLE_FILE,), after=(Search("", "WORD", (1,)),), reads=((1, "PAGEWORD"), (1, "click here")),
            held=("PAGEWORD", "LINKWORD")),
        Sanitizing("offer.pdf", {PROPERTIES: 4}, lists=(
            (PROPERTIES, None, "Offer 25-031 to Pelican Dredging"), (PROPERTIES, None, "N. Lindqvist"),
            (PROPERTIES, None, "make_pdfs.py"), (PROPERTIES, None, "Harbour Office 4.1")),
            gone=("make_pdfs.py", "Harbour Office")),
    ),
    "SANITIZE-05": (
        Sanitizing("page-content.pdf", {PROPERTIES: None, HIDDEN: 7, COVERS: 5, CUT_OFF: 6, SCAN: 1, INVISIBLE: 4},
                   no_others=True, tick=(INVISIBLE,), lists=(
                       *((HIDDEN, 1, word) for word in ("WHITEWORD", "DARKWORD", "CLEARWORD", "GHOSTWORD", "TINYWORD",
                                                        "ZEROWORD", "NARROWWORD")),
                       *((COVERS, 2, word) for word in ("ROOMYWORD", "TIGHTWORD", "BLANKWORD", "PHOTOWORD", "WORD")),
                       *((CUT_OFF, 3, word) for word in ("CUTWORD", "OUTSIDEWORD", "SNIP", "WORD", "super", "63303")),
                       (SCAN, 4, "SCANWORD"), *((INVISIBLE, 1, ""),) * 4),
                   after=(Search("", "WORD", (6, 1, 1, 3)), *_none("HALFWORD", "supernatural", "220885-1063303"),
                          Search("", "natural", (0, 0, 1), ticked=(WHOLE_WORDS,)), *_once("220885-10", page=3),
                          *_once("SCANWORD", page=4)),
                   reads=((1, "SPACEWORD"), (2, "HALF"))),
    ),
    "SANITIZE-06": (
        Sanitizing("annual-report.pdf", after=(
            *_none("Pelican Dredging", "Whitcombe"),
            *(Search("", words, (1,), None) for words in ("Ashdown Marine", "Saltmarsh")))),
        Sanitizing("tables.pdf", after=(
            *_none("Engineering Limited"),
            *(Search("", words, (1,), None) for words in ("Ashdown Marine Engineering L", "Cooperative of Low")))),
        Sanitizing("overlaps.pdf", after=(
            *_none("1,101", "Friday"),
            *(Search("", words, (1,), None) for words in ("8,201", "1,106", "PASSPORT")))),
    ),
    "SANITIZE-07": (
        Sanitizing("offer.pdf", {COVERS: 6, CUT_OFF: 2}, lists=(
            (COVERS, 1, "39,500 crowns"), (COVERS, 2, "Ashdown Marine"), (COVERS, 3, "Profit: 31 percent"),
            *((COVERS, 3, ""),) * 3, (CUT_OFF, None, ""), (CUT_OFF, 2, "")),
            reads=((1, "48,200 crowns"), *((page, "Offer 26-118") for page in (1, 3, 4))),
            gone=("39,500", "31 percent")),
    ),
    "SANITIZE-08": (
        Sanitizing("offer.pdf", {FILE_LINKS: 3, WEB_LINKS: 2}, lists=(
            (FILE_LINKS, 1, "C:/Users/nora.lindqvist/Offers/Price list 2026.pdf"),
            (FILE_LINKS, 1, "C:/Users/nora.lindqvist/Drawings/quay wall.dwg"),
            (FILE_LINKS, 1, "C:/Users/nora.lindqvist/Offers/Pelican/report.docx"),
            (WEB_LINKS, 1, "https://ashdown.example/offers?customer=meridian&key=7f3a-9920"),
            (WEB_LINKS, 1, "mailto:offers@ashdown.example")),
            reads=tuple((1, words) for words in ("Our website", "Write to us", "The price list",
                                                 "The drawings of the quay", "The report on the wall")),
            gone=("nora.lindqvist", "pelican")),
        replace(_DEFAULTS, tick=(WEB_LINKS,), gone=("7f3a-9920", "mailto"), reads=((1, "Our website"),)),
    ),
    "SANITIZE-09": (
        Sanitizing("offer.pdf", {SCRIPTS: 4, FIELD_SCRIPTS: 2}, lists=(
            (SCRIPTS, 4, "Send the order"), (SCRIPTS, 4, "Print"), *((SCRIPTS, None, ""),) * 2,
            (FIELD_SCRIPTS, 4, "total"), (FIELD_SCRIPTS, 4, "start")),
            reads=((4, "Send the order"), (4, "Print")),
            gone=("app.alert", "this.zoom", "this.print", "ashdown.example/orders"),
            held=("return days * price", "event.value = orderTotal", "AFDate_KeystrokeEx", "AFDate_FormatEx")),
        replace(_DEFAULTS, tick=(FIELD_SCRIPTS,), gone=("orderTotal", "AFDate"), reads=((4, "48000"),)),
    ),
    "SANITIZE-10": (
        Sanitizing("form-fields.pdf", {FORM_DATA: 3, FIELDS: 1}, tick=(FORM_DATA,), to_flatten=("status", "amount"),
                   items_gone={"Widget": 1}, before=(replace(_WORD_IN_FIELDS, reports=9),),
                   after=(replace(_WORD_IN_FIELDS, reports=_reports_left("REDACT-05", form_data=(
                       "STOREDWORD", "OVERFLOWWORD", "OTHERWORD", "UNPICKEDWORD", "BELOWWORD"))),),
                   gone=("SECRETWORD", "EXPORTWORD", "DEFAULTWORD", "HIDDENWORD"), held=("NAMEWORD", "TIPWORD")),
    ),
    "SANITIZE-11": (
        Sanitizing("layers.pdf", {LAYERS: 5, COVERS: 1}, lists=(
            *((LAYERS, 1, word) for word in ("OFFWORD", "PAPERWORD", "BOXEDWORD", "MUTEDWORD", "")),
            (COVERS, 1, "SHADEDWORD")), items_gone={"FreeText": 1, "Text": 1}, before=(_LAYERS,),
            after=(Search("", "WORD", (4,)), *_once("PLAINWORD", "ONWORD", "SCREENWORD", "BAREWORD")),
            gone=("OFFWORD", "PAPERWORD", "BOXEDWORD", "MUTEDWORD", "SHADEDWORD")),
    ),
    "SANITIZE-12": (
        Sanitizing("inspection.pdf",
                   {PROPERTIES: None, COMMENTS: 4, FILES: 3, CUT_OFF: 1, LAYERS: 3, FIELDS: 2, SCRIPTS: 1},
                   no_others=True, lists=(
                       (COMMENTS, 1, "Does the insurer need a copy?"), (COMMENTS, 1, "Yes, by Friday."),
                       (COMMENTS, 1, "Worse than last year."), (COMMENTS, 1, "Only with half the load."),
                       (FILES, None, "certificate.txt"), (FILES, 1, "load-test.csv"), (FILES, 2, "load-test.csv"),
                       (CUT_OFF, 3, "Old plan"), (LAYERS, 3, "The insurer has not been told"),
                       (LAYERS, 3, "Tell them after the repair."), (LAYERS, 3, "price"), (FIELDS, 1, "case_id"),
                       (FIELDS, 1, "discount"), (SCRIPTS, 2, "Clear the form")),
                   to_flatten=("Turning circle, 14 metres",), items_gone={"FreeText": 2, "Widget": 3},
                   gone=("Does the insurer need a copy?", "CASE-0609-B", "The insurer has not been told",
                         "For the office only", "Old plan"),
                   held=("Turning circle, 14 metres",)),
        Sanitizing("screen-reader.pdf", {LEFTOVERS: 1}, lists=((LEFTOVERS, None, "Signed: LOSTWORD"),),
                   after=(*_none("LOSTWORD"),
                          *(Search("", words, (1,), None) for words in ("Doctor Lee", "John Smith", "123-45-6789")),
                          Search("", "ALTWORD", reports=1))),
    ),
    "SANITIZE-13": (
        Sanitizing("two-labels.pdf", {COVERS: 3, HIDDEN: 1}, lists=(
            (COVERS, 1, "The owner of the quay has heard nothing yet"), (COVERS, 1, "QUAY CLOSED"),
            (COVERS, 1, "Q. 88"), (HIDDEN, 1, "The tenant of the quay")), items_gone={"FreeText": 2, "Stamp": 1},
            before=(Search("", "quay", (6,), None),),
            after=(Search("", "quay", (2,), (f"{FORM_FIELD}, {PARTLY_CUT_OFF}",)), *_none("eighty-eight"))),
        Sanitizing("offer.pdf", {COMMENTS: 2}, lists=(
            (COMMENTS, 1, "N. Lindqvist: Eleven, if the weather holds."), (COMMENTS, 1, "N. Lindqvist")),
            after=_once("twelve"), reads=((1, "The work takes twelve days."),), gone=("Eleven, if", "D:20260903")),
    ),
    "SANITIZE-14": (
        Sanitizing("scanned-letter.pdf", {SCAN: 2, COVERS: None}, lists=((SCAN, 1, ""), (SCAN, 4, ""), (COVERS, 2, "")),
                   after=(Search("", "5520-7713-0846", (1, 0, 0, 1), None),)),
        Sanitizing("scanned-letter.pdf", untick=(COVERS,), tick=(SCAN,),
                   after=(Search("", "5520-7713-0846", (0, 1), (COVERED,)),)),
    ),
    "SANITIZE-23": (
        Sanitizing("offer.pdf", {HIDDEN: 1}, lists=((HIDDEN, 4, "We can go down to 44,000 crowns."),),
                   reads=((4, "48000"),), gone=("44,000",)),
    ),
    "SANITIZE-27": (
        Sanitizing("pump-manual.pdf", {COVERS: 2}, lists=((COVERS, 2, ""), (COVERS, 3, "Ines Moreau")),
                   reads=((2, "see the last page"), (3, "Signature")), gone=("Ines Moreau",)),
    ),
    "SANITIZE-28": (
        Sanitizing("sightings.pdf", {COVERS: 2}, lists=((COVERS, 1, "Petra Vondrak"), (COVERS, 2, "Drawn shapes")),
                   not_checked=(1,), reads=((1, "Counted by"),), gone=("Petra Vondrak",)),
    ),
}

#: SANITIZE-03: the words that go with each kind of whole-file.pdf.
WORDS_OF = {
    PROPERTIES: ("TITLEWORD", "AUTHORWORD", "KEYWORDWORD", "XMPWORD"),
    BOOKMARKS: ("BOOKMARKWORD", "DESTWORD", "LABELWORD"),
    FILES: ("ATTACHEDWORD", "LEAFWORD", "INSIDEWORD"),
    OLD_FORM: ("XFAWORD",),
    MEDIA: ("VIDEOWORD",),
    SCRIPTS: ("SCRIPTWORD",),
    LEFTOVERS: ("INDEXWORD", "PRIVATEWORD"),
    WEB_LINKS: ("LINKWORD",),
}
#: Words that no new file has: from an earlier version of a page, and from a part that nothing uses.
NEVER_KEPT = ("EARLIERWORD", "UNUSEDWORD")


def one_kind(kind: str) -> Sanitizing:
    """whole-file.pdf with only ``kind`` removed. The others are held, and the page's own word too."""
    others = tuple(word for this, words in WORDS_OF.items() if this != kind for word in words)
    return Sanitizing("whole-file.pdf", gone=(*WORDS_OF[kind], *NEVER_KEPT), held=(*others, "PAGEWORD"),
                      reads=((1, "click here"),))


CASES["SANITIZE-02"] = (replace(CASES["SANITIZE-02"][0], gone=(
    *(word for kind, words in WORDS_OF.items() if kind != WEB_LINKS for word in words), *NEVER_KEPT)),
    *CASES["SANITIZE-02"][1:])

OTHER_TICKS = replace(
    SETTLEMENT, tick=(FORM_DATA,), untick=(COMMENTS, BOOKMARKS), to_flatten=("received",),
    gone=("HARKNESS-014", "harkness-i"), before=(), after=(replace(_HARKNESS_AFTER, reports=_reports_left(
        "REDACT-07", "Comment", "Hidden comment", "Comment author", "Picture description", "Bookmark",
        form_data=("care of Tobias Harkness", "Tobias Harkness", "T. Harkness, on 16 March"))),))
SIGNED = Sanitizing(
    "survey.pdf", {PROPERTIES: 3, LEFTOVERS: 2},
    lists=((PROPERTIES, None, "Survey of the fish quay"), (PROPERTIES, None, "make_pdfs.py"), (LEFTOVERS, 2, "")),
    items_gone={"Widget": 1}, reads=((1, "Signed by Edda Varn, 17 April 2026"),),
    gone=("edda.varn@harbour.example",))
WITH_MARKS = Sanitizing(
    "annotations.pdf", after=(Search("", "WORD", (5,), None),),
    reads=tuple((1, word) for word in ("MARKEDWORD", "ECHOWORD", "TYPEDWORD", "SHOWNWORD", "STAMPWORD")))
NOTHING_LEFT = Sanitizing("six-pages.pdf", {PROPERTIES: 3, BOOKMARKS: 6}, no_others=True)
CHANGED = Sanitizing(
    "berth-form.pdf", {COMMENTS: 1, FIELDS: 6, CUT_OFF: None},
    lists=((COMMENTS, 2, "Ask for the papers"), (CUT_OFF, 2, "Postcode")), items_gone={"Widget": 6},
    after=_none("Postcode", "NW1"), reads=((2, "Northern Light"),), gone=("Ask for the papers", "NW1 4RY"))
#: SANITIZE-21: what is left of "Tobias Harkness" in the new file.
TOBIAS_BEFORE = redact.CASES["REDACT-08"][0]
TOBIAS_AFTER = Search("", "Tobias Harkness", reports=_reports_left("REDACT-08", "Form data"))
