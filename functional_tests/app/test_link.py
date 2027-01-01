"""The app's cases in functional_tests/cases/LINK.md: bookmarks and links."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

import pytest
from PySide6.QtCore import QObject, QUrl, Slot
from PySide6.QtGui import QDesktopServices

if TYPE_CHECKING:
    from functional_tests.app.window import Shown, User
    from functional_tests.conftest import CopyPdf

#: Where page 1 of ``offer.pdf`` shows these links.
_WEBSITE, _EMAIL, _PAPERS = (100, 378), (100, 398), (100, 294)
_SITE, _MAIL = "https://ashdown.example/offers?customer=meridian&key=7f3a-9920", "mailto:offers@ashdown.example"


class Browser(QObject):
    """Stands in for the browser and the email program. Qt gives it each address that the app opens, in place of the
    system."""

    def __init__(self) -> None:
        super().__init__()
        self._opened: list[str] = []

    @Slot(QUrl)
    def take(self, url: QUrl) -> None:
        self._opened.append(url.toString(QUrl.ComponentFormattingOption.FullyEncoded))

    def opened(self) -> list[str]:
        """The addresses opened since the last look."""
        opened, self._opened = self._opened, []
        return opened


@pytest.fixture
def browser() -> Iterator[Browser]:
    stand_in, kinds = Browser(), ("http", "https", "mailto")
    for kind in kinds:
        QDesktopServices.setUrlHandler(kind, stand_in, "take")
    yield stand_in
    for kind in kinds:
        QDesktopServices.unsetUrlHandler(kind)


@pytest.mark.case("LINK-01")
def test_it_asks_before_it_opens_a_web_link(user: User, copy_pdf: CopyPdf, browser: Browser) -> None:
    window = user.open(copy_pdf("offer.pdf"))

    def click(place: tuple[int, int], button: str) -> Shown:
        said = user.watch.read("Open this link?", button)
        window.click_on_page(1, *place)
        return said

    before = window.scrolled_to()
    said = click(_WEBSITE, "Cancel")
    assert "goes to a web page" in said.text
    assert said.boxes == [_SITE]
    assert (said.buttons, said.enter) == (["Cancel", "Open Link"], "Cancel")
    assert browser.opened() == [], "the reader chose Cancel"
    assert window.scrolled_to() == before, "the page moved"
    assert window.selected() == []
    assert not window.can_choose("Edit ▸ Undo")

    click(_WEBSITE, "Open Link")
    assert browser.opened() == [_SITE]

    menu = window.right_click_on_page(1, *_WEBSITE, "Open Link")   # a question would fail the case here
    assert menu == [_SITE, "Open Link", "Copy Link Address"]
    assert browser.opened() == [_SITE]

    said = click(_EMAIL, "Open Link")
    assert "starts an email" in said.text
    assert said.boxes == [_MAIL]
    assert browser.opened() == [_MAIL]

    window.click_on_page(1, *_PAPERS)   # a question would fail the case here
    assert window.page_shown() == 3
    assert browser.opened() == []


@pytest.mark.case("LINK-02")
def test_the_tip_of_a_link_shows_its_address_as_it_is(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("odd-link.pdf"))
    assert window.tip_on_page(1, 380, 108) == "https://ashdown.example/search?for=<b>quay</b>&amp;page=2"


@pytest.mark.case("LINK-03")
def test_a_click_goes_to_a_place_by_its_name(user: User, copy_pdf: CopyPdf) -> None:
    window = user.open(copy_pdf("references.pdf"))
    window.click_on_page(1, 334, 176)
    assert window.page_shown() == 2
    window.go_to_page(1)
    before = window.scrolled_to()
    window.click_on_page(1, 287, 206)   # a message would fail the case here
    assert (window.page_shown(), window.scrolled_to()) == (1, before), "no place has that name"


@pytest.mark.case("LINK-04")
def test_a_link_by_name_goes_to_the_right_height(user: User, copy_pdf: CopyPdf) -> None:
    path, link = copy_pdf("named-place.pdf"), (110, 136)
    window = user.open(path)
    window.click_on_page(1, *link)
    assert window.page_shown() == 3
    assert 510 < window.top_of_window_on(3) < 540, "the line is at the top, with a little room above it"

    window.choose("View ▸ Sidebar")
    window.click_page(3)
    window.drag_selected_pages(onto=window, below=1)
    window.save()
    window.choose("File ▸ Close")
    window = user.open(path)
    window.go_to_page(1)
    window.click_on_page(1, *link)
    assert window.page_shown() == 2
    assert 510 < window.top_of_window_on(2) < 540
