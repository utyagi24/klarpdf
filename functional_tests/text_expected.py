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


def not_there_once_in_order(text: str, wanted: tuple[str, ...]) -> list[str]:
    """What is wrong with ``text``, which should hold each of ``wanted`` once, in this order."""
    wrong = [f"{piece!r} is there {text.count(piece)} times" for piece in wanted if text.count(piece) != 1]
    places = [text.find(piece) for piece in wanted]
    if not wrong and places != sorted(places):
        wrong.append("the order is wrong")
    return wrong
