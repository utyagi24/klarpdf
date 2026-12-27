"""What KlarPDF says before it applies marks (M216.5, ``klarpdf/model/redaction_warnings.py``)."""

from klarpdf.model.apply_marks import Applied, Item
from klarpdf.model.redaction_warnings import Flags, warnings


def test_what_the_approved_cases_do_not_reach():
    """The pages have the numbers that the reader knows, also in an export of pages 3, 5 and 9. A highlight with no
    note, a seal of Adobe's and an unknown item are named too."""
    applied = Applied(
        flattened=(Item("Widget", "name", (0, 2)), Item("Projection", "", (1,))),
        removed=(Item("Highlight", "", (1,)), Item("FileAttachment", "costs.xls", (0,))),
        reader_extensions=True, pictures=(((0,), (1, 2)),))
    flags = [Flags(2, "Harknesses", ("COPY", "DRAFT")), Flags(0, "Harknesses"), Flags(0),
             Flags(1, "Harknesses", gone="Harkness")]
    assert [tuple(one) for one in warnings(applied, flags, [3, 5, 9])] == [
        ("Also covers", "COPY / DRAFT", (9,), 1),
        ("Inside a longer word", "Harknesses", (3, 9), 2),
        ("Its words are gone", "Harkness", (5,), 1),
        ("Will be flattened", "form field “name”", (3, 9), 1),
        ("Will be flattened", "comment", (5,), 1),
        ("Will be removed", "attached file “costs.xls”", (3,), 1),
        ("Will be removed", "highlight", (5,), 1),
        ("Picture on other pages", "also on pages 5, 9", (3,), 1),
        ("Signature", "Adobe’s, which lets Adobe Reader save the form", (), 1),
    ]
