"""Text fields that the forms of the functional tests do not have (M227.3).

The cases FORM-05 to FORM-11 and FORM-18 cover typing, leaving, and the bridge's answers.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest

from app import PdfApp
from klarpdf.model.form_fields import NewField, apply_new_fields
from klarpdf.model.page_edits import apply_form_values
from viewer.text_editors import LinesEditor

COMB, LINES, SECRET = (fitz.PDF_TX_FIELD_IS_COMB, fitz.PDF_TX_FIELD_IS_MULTILINE, fitz.PDF_TX_FIELD_IS_PASSWORD)


def filled(value: str, *, flags: int = 0, size: float = 11, height: float = 20, max_len: int = 0) -> fitz.Page:
    """The page of a saved and reopened form, whose field "x" got ``value``."""
    doc = fitz.open()
    page = doc.new_page()
    widget = fitz.Widget()
    widget.field_name, widget.field_type = "x", fitz.PDF_WIDGET_TYPE_TEXT
    widget.rect = fitz.Rect(60, 60, 260, 60 + height)
    widget.field_flags, widget.text_fontsize, widget.text_maxlen = flags, size, max_len
    page.add_widget(widget)
    apply_form_values(doc, {"x": value})
    return fitz.open("pdf", doc.tobytes(garbage=3))[0]


def letters(page: fitz.Page) -> list[tuple[str, float, float]]:
    """Each letter the page draws: where its middle is across the page, and how far down it stands."""
    return [(char["c"], (char["bbox"][0] + char["bbox"][2]) / 2, char["origin"][1])
            for block in page.get_text("rawdict")["blocks"] for line in block["lines"]
            for span in line["spans"] for char in span["chars"] if char["c"].strip()]


def test_a_password_is_stored_as_typed() -> None:
    assert filled("harbour7", flags=SECRET).first_widget.field_value == "harbour7"


@pytest.mark.parametrize("size", [11, 0])
def test_each_letter_is_in_its_own_box(size: float) -> None:
    """Many forms have a box for each letter of a name. MuPDF uses the boxes only for the letters it knows well."""
    known, other = (letters(filled(text, flags=COMB, size=size, max_len=8)) for text in ("LW1 4RY", "ŁW1 4RY"))
    assert [letter for letter, _, _ in other] == list("ŁW14RY")
    for (_, x, y), (letter, other_x, other_y) in zip(known, other, strict=True):
        assert (other_x, other_y) == pytest.approx((x, y), abs=0.6), letter


def test_several_lines_with_the_size_left_open() -> None:
    """MuPDF draws nothing at all. The form has to leave the size open after the fill too."""
    page = filled("Łódź\nDvořák", flags=LINES, size=0, height=60)
    assert page.get_textbox(page.first_widget.rect).split() == ["Łódź", "Dvořák"]
    assert page.first_widget.text_fontsize == 0


def test_a_line_end_of_two_characters_is_one_line_end() -> None:
    """Chrome stores such line ends. MuPDF draws an empty line for each."""
    page = filled("One\r\nTwo\r\nThree", flags=LINES, height=60)
    stands = sorted({y for _, _, y in letters(page)})
    assert len(stands) == 3 and stands[2] - stands[0] < 30


def test_a_field_shown_twice_is_emptied_where_its_answer_is() -> None:
    """The answer is in the field around the two. It stayed there, and other programs read it."""
    doc = filled("SECRETWORD").parent
    kid, parent = doc[0].first_widget.xref, doc.get_new_xref()
    doc.update_object(parent, f"<< /FT /Tx /T (x) /V (SECRETWORD) /Kids [{kid} 0 R] >>")
    for key, value in {"Parent": f"{parent} 0 R", "T": "null", "FT": "null", "V": "null"}.items():
        doc.xref_set_key(kid, key, value)
    doc = fitz.open("pdf", doc.tobytes())
    apply_form_values(doc, {"x": ""})
    assert b"SECRETWORD" not in doc.tobytes(garbage=3, expand=True)


def test_the_first_answer_of_a_new_field_is_in_its_box() -> None:
    """MuPDF draws the first of these not at all, and the second as high as the whole box."""
    with fitz.open() as doc:
        page = doc.new_page()
        apply_new_fields(page, (NewField(rect=(60, 60, 260, 80), name="town", value="Łódź"),
                                NewField(rect=(60, 100, 260, 120), name="old", value="Lodz")))
        drawn = letters(page)
    assert "".join(letter for letter, _, _ in drawn) == "ŁódźLodz"
    assert [y - 60 for _, _, y in drawn[:4]] == pytest.approx([y - 100 for _, _, y in drawn[4:]], abs=0.1)


@pytest.fixture
def lines_editor():
    """A field of several lines that takes 12 characters, with "One" and "Two" in it, and the answers it gave."""
    PdfApp.instance() or PdfApp([])
    given: list[object] = []
    editor = LinesEditor(None, "One\r\nTwo", 12, given.append, lambda: None)
    return editor, given


def test_a_field_of_several_lines_takes_no_more_than_it_may(lines_editor) -> None:
    """What is too much is taken from what was just typed, and not from the end of the answer."""
    editor, given = lines_editor
    editor.moveCursor(QTextCursor.MoveOperation.EndOfLine)
    editor.insertPlainText(" and a half")
    editor.commit()
    assert given == ["One and \nTwo"]


def test_esc_ends_a_field_of_several_lines_as_it_was(lines_editor) -> None:
    editor, given = lines_editor
    QTest.keyClicks(editor, "Zero ")
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    editor.commit()  # as the keyboard leaves it
    assert given == []
