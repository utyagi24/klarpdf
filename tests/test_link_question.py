"""The question before a web link opens, and the address in the menu of a right-click (M236): how they show an unusual
address. The rest is in ``functional_tests/cases/LINK.md``."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

import pymupdf as fitz
from PySide6.QtGui import QFont, QFontDatabase, QFontMetrics
from PySide6.QtWidgets import QPushButton, QTextEdit

from app import PdfApp
from ui.link_question import LinkQuestion, in_one_line


@pytest.fixture(scope="module")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def helvetica(qapp):
    """Letters for the windows. GitHub's Windows computer has none, and draws each as a wide, empty box."""
    before, number = qapp.font(), QFontDatabase.addApplicationFontFromData(fitz.Font("helv").buffer)
    qapp.setFont(QFont(QFontDatabase.applicationFontFamilies(number), 9))
    yield
    qapp.setFont(before)
    QFontDatabase.removeApplicationFont(number)


def _shown(qapp, uri: str) -> LinkQuestion:
    question = LinkQuestion(None, uri)
    question.show()
    qapp.processEvents()
    return question


def _address(question: LinkQuestion) -> QTextEdit:
    [box] = question.findChildren(QTextEdit)
    return box


def test_it_shows_the_address_that_the_browser_gets(qapp):
    """One letter of the name only looks like an "a", and a sign after it makes the rest read backwards."""
    question = _shown(qapp, "https://www.p\N{CYRILLIC SMALL LETTER A}ypal.com/\N{RIGHT-TO-LEFT OVERRIDE}moc")
    assert _address(question).toPlainText() == "https://www.xn--pypal-4ve.com/%E2%80%AEmoc"


def test_all_of_a_long_address_shows(qapp, helvetica):
    """The name of the website can come last, after a long part that means nothing."""
    question = _shown(qapp, f"https://bank.example{'-login' * 100}@evil.example/")
    assert question.width() == _shown(qapp, "https://evil.example/").width()
    assert _address(question).verticalScrollBar().maximum() == 0
    assert _address(question).horizontalScrollBar().maximum() == 0

    question = _shown(qapp, f"https://evil.example/{'x' * 20_000}")
    assert question.height() < 400, "the buttons have to be on the screen"
    assert _address(question).verticalScrollBar().isVisible()


def test_an_address_with_a_mistake_cannot_be_opened(qapp):
    """Qt opens nothing for it, and says so only on a console."""
    question = _shown(qapp, "https://ex ample.org/<b>x</b>")
    assert _address(question).toPlainText() == "https://ex ample.org/<b>x</b>"
    assert [button.text().replace("&", "") for button in question.findChildren(QPushButton)] == ["Close"]


def test_the_address_in_a_menu(qapp, helvetica):
    """It is what the browser gets. If it is too long, it is cut, but never at the end of the website's name."""
    letters = QFontMetrics(qapp.font())
    for address, begins, ends in (
        ("https://p\N{CYRILLIC SMALL LETTER A}ypal.com/", "https://xn--pypal-4ve.com/", "https://xn--pypal-4ve.com/"),
        ("https://ex ample.org/", "https://ex ample.org/", "https://ex ample.org/"),   # a mistake in it
        (f"https://evil.example/{'x' * 300}", "https://evil.example/xxx", "xxx…"),
        (f"https://bank.example{'-login' * 100}@evil.example/", "https://evil.example/", "https://evil.example/"),
        (f"https://bank.example{'.login' * 35}.evil.example/", "…", ".login.evil.example"),
    ):
        shown = in_one_line(address, letters)
        assert shown.startswith(begins) and shown.endswith(ends), shown
        assert letters.horizontalAdvance(shown) <= 520, "the menu has to fit on the screen"
