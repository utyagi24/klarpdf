"""The app's cases about files with a password, and about how KlarPDF starts and ends (M240.4). The cases are in
``functional_tests/cases/LOCK.md``."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.app.window import User, Window

CopyPdf = Callable[..., Path]

#: The title of the window that asks for a password.
ASKS = "Password required"
PASSWORDS = {"tide.pdf": "tide-31", "quay.pdf": "quay-58"}


@pytest.fixture
def locked(user: User, copy_pdf: CopyPdf) -> dict[str, Path]:
    """tide.pdf and quay.pdf, each with its password."""
    paths = {name: copy_pdf("six-pages.pdf", as_name=name) for name in PASSWORDS}
    for name, path in paths.items():
        window, password = user.open(path), (PASSWORDS[name],)
        user.watch.fill_in("Password Protection", "OK", tick=("Add a password",),
                           **{"New password:": password, "Confirm:": password})
        window.choose("File ▸ Password Protection…")
        window.save()
        window.choose("File ▸ Close")
    return paths


def _can_be_turned(window: Window) -> bool:
    """Turn page 1 with the button in the toolbar. False if nothing happens."""
    was = window.shape_on_page(1)
    window.click_in_toolbar("Rotate Left")
    return window.shape_on_page(1) != was


@pytest.mark.case("LOCK-01")
def test_the_password_to_open_a_file(user: User, copy_pdf: CopyPdf, locked: dict[str, Path]) -> None:
    watch, tide, quay, six = user.watch, locked["tide.pdf"], locked["quay.pdf"], copy_pdf("six-pages.pdf")
    document = user.open(six)
    asks_tide = watch.leave_open(ASKS)
    user.double_click(tide)
    assert "“tide.pdf” is password-protected" in asks_tide.says()
    document.to_front()
    assert _can_be_turned(document), "six-pages.pdf cannot be used while KlarPDF asks for a password"
    watch.fill_in("Document Properties", "Cancel")
    document.choose("File ▸ Properties…")

    assert not asks_tide.has_the_keys()
    user.double_click(tide)   # a second window that asks would fail the case here
    assert asks_tide.has_the_keys(), "the question is not in front"

    watch.type_in(ASKS, PASSWORDS["tide.pdf"], "OK")
    asks_quay = watch.leave_open(ASKS)
    user.double_click(quay)
    assert "Incorrect password. Try again for “quay.pdf”" in asks_quay.says()

    watch.type_in(ASKS, PASSWORDS["tide.pdf"], "OK")
    user.answer_left_open(asks_tide)
    opened = user.window_of(tide)
    assert opened is not None and opened.page_count_shown() == "of 6" and asks_quay.is_open()
    watch.type_in(ASKS, "", "Cancel")
    user.answer_left_open(asks_quay)
    assert user.window_of(quay) is None and document.recent() == ["tide.pdf", "six-pages.pdf", "quay.pdf"]

    watch.answer("Discard", "Save changes to six-pages.pdf")
    user.ends_klarpdf(lambda: document.choose("File ▸ Close"), lambda: opened.choose("File ▸ Close"))

    asks = [watch.leave_open(ASKS)]

    def cancel() -> None:
        watch.type_in(ASKS, "", "Cancel")
        user.answer_left_open(asks.pop())

    def open_six_pages() -> None:
        assert asks[0].is_open() and not [path for path in (six, tide) if user.window_of(path)]
        user.open(six)

    def ask_again() -> None:
        assert user.window_of(six) is not None, "six-pages.pdf did not stay open"
        asks.append(watch.leave_open(ASKS))
        user.double_click(tide)

    def close_six_pages() -> None:
        window = user.window_of(six)
        assert window is not None
        window.choose("File ▸ Close")
        assert asks[0].is_open()

    user.start_klarpdf(tide, open_six_pages, cancel, ask_again, close_six_pages, cancel)
    asks.append(watch.leave_open(ASKS))
    user.start_klarpdf(tide, cancel)


@pytest.mark.case("LOCK-02")
def test_pages_from_a_file_with_a_password(user: User, copy_pdf: CopyPdf, locked: dict[str, Path]) -> None:
    watch = user.watch
    a, b = [user.open(copy_pdf("six-pages.pdf", as_name=name)) for name in ("A.pdf", "B.pdf")]
    for window in (a, b):
        window.choose("View ▸ Sidebar")
    old = a.page_labels()
    a.click_page(2)
    watch.save_to(locked["tide.pdf"], "Open")
    asks = watch.leave_open(ASKS)
    a.choose("Edit ▸ Insert Pages from File…")

    b.click_page(1)
    b.choose("Edit ▸ Delete Pages")
    assert b.page_count_shown() == "of 5"
    a.click_in_toolbar("Rotate Left")
    assert not a.is_changed(), "A.pdf can be used while it asks for the password of its new pages"

    watch.type_in(ASKS, PASSWORDS["tide.pdf"], "OK")
    said = watch.read("Pages added", "OK")
    user.answer_left_open(asks)
    assert a.page_labels() == old[:2] + old + old[2:]
    assert "“tide.pdf”" in said.text and "without a password" in said.text

    watch.type_in(ASKS, "", "Cancel")
    a.drop_file(locked["quay.pdf"], below=1)
    assert a.page_count_shown() == "of 12"
    a.click_page(1)
    assert _can_be_turned(a)

    def drop_tide() -> str:
        """Drop tide.pdf on B.pdf, and give the number of its pages then."""
        watch.read("Pages added", "OK")
        b.drop_file(locked["tide.pdf"], below=1)
        return b.page_count_shown()

    watch.type_in(ASKS, PASSWORDS["tide.pdf"], "OK")
    tide = user.open(locked["tide.pdf"])
    tide.click_page(1)
    watch.read("Pages added", "OK")
    tide.drag_selected_pages(onto=b, below=1)
    tide.choose("File ▸ Close")
    assert drop_tide() == "of 12"   # a question about the password would fail the case here
    shutil.copy(locked["quay.pdf"], locked["tide.pdf"])
    watch.type_in(ASKS, PASSWORDS["quay.pdf"], "OK")
    assert drop_tide() == "of 18"


@pytest.mark.case("LOCK-03")
def test_another_file_takes_its_place(user: User, locked: dict[str, Path], tmp_path: Path) -> None:
    watch, tide = user.watch, locked["tide.pdf"]
    watch.type_in(ASKS, PASSWORDS["tide.pdf"], "OK")
    document = user.open(tide)
    assert _can_be_turned(document)

    watch.answer("Reload", "tide.pdf has been modified by another program")
    watch.type_in(ASKS, "", "Cancel")
    shutil.copy(locked["quay.pdf"], tide)
    document.to_front()
    assert document.shape_on_page(1) == "wide" and document.is_changed()
    document.to_front()   # a second question about the file would fail the case here

    watch.answer("Discard", "Discard all changes to tide.pdf")
    watch.type_in(ASKS, PASSWORDS["quay.pdf"], "OK")
    document.choose("File ▸ Revert to Saved")
    assert document.shape_on_page(1) == "tall" and not document.is_changed()

    assert _can_be_turned(document)
    text = tmp_path / "notes.txt"
    text.write_text("Dear Bob,")
    watch.answer("Reload", "tide.pdf has been modified by another program")
    said = watch.read("Can't open document", "OK")
    shutil.copy(text, tide)
    document.to_front()
    assert "“tide.pdf” can't be opened. Keeping your version." in said.text
    assert document.page_labels() == [f"Page {number}" for number in range(1, 7)]
    assert document.shape_on_page(1) == "wide"


@pytest.mark.case("LOCK-04")
def test_klarpdf_starts_without_a_document(user: User, copy_pdf: CopyPdf) -> None:
    watch, path = user.watch, copy_pdf("six-pages.pdf")
    asks = watch.leave_open("Open PDF")

    def use_six_pages() -> None:
        assert _can_be_turned(user.open(path)), "six-pages.pdf cannot be used while KlarPDF asks for a file"

    def close(*, answer: bool) -> None:
        if answer:
            watch.answer("Discard", "Save changes to six-pages.pdf")
        window = user.window_of(path)
        assert window is not None, "six-pages.pdf did not open"
        window.choose("File ▸ Close")
        assert not window.is_open()

    def cancel() -> None:
        assert asks.is_open()
        watch.save_to(None, "Cancel")
        user.answer_left_open(asks)

    user.start_klarpdf(None, use_six_pages, lambda: close(answer=True), cancel)
    watch.save_to(path, "Open")
    user.start_klarpdf(None, lambda: close(answer=False))

    path.with_name("notes.pdf").write_text("Dear Bob,")
    said = watch.leave_open("Can't open document")

    def click_ok() -> None:
        assert "“notes.pdf” can't be opened" in said.says()
        watch.answer("OK", "notes.pdf")
        user.answer_left_open(said)

    user.start_klarpdf(path.with_name("notes.pdf"), click_ok)
