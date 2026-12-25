"""What the cases in functional_tests/cases/TEXT.md expect of both the app and the bridge."""

from __future__ import annotations

#: The lines of ``lease.pdf`` that hold ActualText, in the order of the page.
LEASE = (
    "Once a year the tenant pays the rent, in cash or by cheque,",
    "at the harbour office on the quay.",
    "Rent for the first year 1,250",
    "The quay is let to Northgate Stone Ltd for ten years.",
    "The first payment was paid in full on 3 May.",
    "Seen by Dr. Lee, harbour master.",
    "For the landlord: John Smith",
)
PATENT = "Patent Number United States 8,301"

#: Lines of ``overlaps.pdf`` that lie under or beside other text, in the order of the file.
OVERLAPPING = (
    "tide",
    "The next rent is due on Friday",
    "DRAFT",
    "The lease ends in October",
    "VOID",
    "My PHONE is lost",
    "My WALLET is lost",
    "My PASSPORT is lost",
)
#: Words of ``overlaps.pdf`` that the page itself does not print, by the bridge's tool that reads them.
IN_FIELDS = ("8,202", "8,207", "COPY")
IN_MARKS = ("8,201", "8,206", "FINAL", "see page nine", "CHECKED", "RECEIVED")
#: Amounts of ``overlaps.pdf`` that the page prints, and a text box or a form field over it repeats.
PRINTED_TOO = ("1,104", "1,108", "1,109")
#: Lines of ``pieces.pdf`` that the file draws in pieces.
IN_PIECES = (
    "Your policy number is on page one.",
    "Claims are paid within ten days.",
    f"Chapter one {'.' * 30} 7",
    "Keep this page for your records.",
)
#: The cells of a row of ``pieces.pdf``, in the order of the page.
ROW = ("Rent", "March", "950.00")


def not_whole_lines(text: str, wanted: tuple[str, ...] = OVERLAPPING) -> list[str]:
    """What is wrong with ``text``, which should hold each line of ``wanted`` once, in this order."""
    lines = [line for line in text.splitlines() if line in wanted]
    return [] if lines == list(wanted) else [f"the lines are {lines}"]


def not_the_pages_own_words(text: str) -> list[str]:
    """What is wrong with ``text``, which should hold the words ``overlaps.pdf`` prints on its pages, and no others."""
    return ([f"{words!r} is there" for words in (*IN_FIELDS, *IN_MARKS) if words in text]
            + [f"{amount} is there {text.count(amount)} times" for amount in PRINTED_TOO if text.count(amount) != 1])


def not_there_once_in_order(text: str, wanted: tuple[str, ...]) -> list[str]:
    """What is wrong with ``text``, which should hold each of ``wanted`` once, in this order."""
    wrong = [f"{piece!r} is there {text.count(piece)} times" for piece in wanted if text.count(piece) != 1]
    places = [text.find(piece) for piece in wanted]
    if not wrong and places != sorted(places):
        wrong.append("the order is wrong")
    return wrong
