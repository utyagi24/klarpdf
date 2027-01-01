"""The app's cases in functional_tests/cases/SAVE.md: saving and file safety."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.app.window import User
from functional_tests.conftest import fingerprint
from functional_tests.locked_folder import no_new_files
from functional_tests.saved_file import labels, turns


@pytest.mark.case("SAVE-01")
def test_a_folder_where_you_may_not_write(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    folder = tmp_path / "locked"
    folder.mkdir()
    path = Path(shutil.move(copy_pdf("six-pages.pdf"), folder / "six-pages.pdf"))
    before = fingerprint(path)
    window, watch = user.open(path), user.watch
    window.choose("Edit ▸ Rotate Right")

    def refused(title: str, name: str, step: Callable[[], None]) -> None:
        """Do ``step``, and read the message that ``name`` was not saved. The turn is still there, and not saved."""
        said = watch.read(title, "OK")
        step()
        assert f"“{name}” was not saved" in said.text
        assert f"KlarPDF is not allowed to write in the folder {folder}." in said.text
        assert "tmp" not in said.text.replace(str(folder), ""), "the name of a file that the reader never chose"
        assert window.can_choose("File ▸ Revert to Saved") and window.shape_on_page(1) == "wide"

    with no_new_files(folder):
        refused("Save failed", "six-pages.pdf", window.save)

        def write(item: str) -> Callable[[], None]:
            return lambda: window.choose(f"File ▸ {item}")

        watch.save_to(folder / "out.pdf")
        refused("Save failed", "out.pdf", write("Save As…"))
        for item in ("Selected Pages as PDF…", "Flattened PDF…", "Reduced Size PDF…"):
            if item == "Reduced Size PDF…":
                watch.read("Reduce File Size", "OK")
            watch.save_to(folder / "out.pdf")
            refused("Export failed", "out.pdf", write(f"Export ▸ {item}"))

        watch.answer("Save", "Save changes to six-pages.pdf")
        refused("Save failed", "six-pages.pdf", write("Close"))
        assert window.is_open(), "the window closed, and the turn is lost"
        assert [file.name for file in folder.iterdir()] == ["six-pages.pdf"] and fingerprint(path) == before

    watch.save_to(tmp_path / "turned.pdf")
    window.choose("File ▸ Save As…")
    was = turns(path)
    assert (was[0], turns(tmp_path / "turned.pdf")) == (0, [90, *was[1:]]) and fingerprint(path) == before


def _copies(copy_pdf: Callable[..., Path], tmp_path: Path, *names: str) -> list[Path]:
    """Copies of ``six-pages.pdf`` with these names."""
    return [Path(shutil.copy(copy_pdf("six-pages.pdf"), tmp_path / f"{name}.pdf")) for name in names]


@pytest.mark.case("SAVE-03")
def test_save_as_while_you_use_other_documents(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    a_path, b_path, c_path, d_path = _copies(copy_pdf, tmp_path, "A", "B", "C", "D")
    before, new = fingerprint(a_path), tmp_path / "New.pdf"
    user.open(c_path).choose("File ▸ Close")

    a, b = user.open(a_path), user.open(b_path)
    a.choose("Edit ▸ Rotate Right")
    asks = user.watch.leave_open("Save PDF As")
    a.choose("File ▸ Save As…")

    for other in (b.open_recent(c_path), user.open(d_path)):
        other.click_in_toolbar("Rotate Left")
        assert other.shape_on_page(1) == "wide", f"{other.title()} cannot be used"

    b.choose("Edit ▸ Rotate Left")
    b.save()
    assert turns(b_path)[0] == 270 and not b.is_changed()

    # A click on the cross cannot be tried: the system does not pass it on to a window that is locked.
    a.click_in_toolbar("Rotate Left")
    assert a.shape_on_page(1) == "wide", "the turn to the right is gone, so A.pdf could be used"
    b.open_recent(a_path)
    assert asks.has_the_keys(), "the window that asks for the name is not in front"

    user.watch.save_to(new)
    user.answer_left_open(asks)
    assert a.title() == "New.pdf" and not a.is_changed()
    assert turns(new) == [90, *turns(c_path)[1:]] and fingerprint(a_path) == before

    a.click_in_toolbar("Rotate Left")
    assert a.shape_on_page(1) == "tall" and a.is_changed(), "New.pdf cannot be used"


@pytest.mark.case("SAVE-04")
def test_two_documents_ask_at_the_same_time(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    a_path, b_path = _copies(copy_pdf, tmp_path, "A", "B")
    a = user.open(a_path)
    a.choose("View ▸ Sidebar")   # B.pdf opens with it too
    b = user.open(b_path)
    for window, page in ((a, 2), (b, 5)):
        window.click_page(page)
        window.choose("Edit ▸ Delete Pages")
    pages = {a: [f"Page {number}" for number in (1, 3, 4, 5, 6)], b: [f"Page {number}" for number in (1, 2, 3, 4, 6)]}
    turned = {a: 0, b: 0}

    for number, (first, second) in enumerate([(a, b), (b, a)]):
        asks = {}
        for window in (a, b):
            asks[window] = user.watch.leave_open("Save PDF As")
            window.choose("File ▸ Save As…")
        new = {window: tmp_path / f"{name}{number}.pdf" for window, name in ((a, "A"), (b, "B"))}

        user.watch.save_to(new[first])
        user.answer_left_open(asks[first])
        assert labels(new[first]) == pages[first], "it is not there at once"
        assert asks[second].is_open() and not new[second].exists()

        first.go_to_page(1)
        first.click_in_toolbar("Rotate Left")
        first.save()
        turned[first] -= 90
        assert turns(new[first])[0] == turned[first] % 360, "the first document cannot be used"

        user.watch.save_to(new[second])
        user.answer_left_open(asks[second])
        assert labels(new[second]) == pages[second] and turns(new[second])[0] == turned[second] % 360


@pytest.mark.case("SAVE-06")
def test_close_one_document_while_another_one_asks(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    a_path, b_path = _copies(copy_pdf, tmp_path, "A", "B")
    before = fingerprint(b_path)
    a, b = user.open(a_path), user.open(b_path)
    for window in (a, b):
        window.choose("Edit ▸ Rotate Right")

    asks = user.watch.leave_open("Unsaved changes")
    a.choose("File ▸ Close")
    user.watch.answer("Discard", "Save changes to B.pdf")
    b.choose("File ▸ Close")
    assert not b.is_open() and fingerprint(b_path) == before and asks.is_open() and a.is_open()

    user.watch.answer("Cancel", "Save changes to A.pdf")
    user.answer_left_open(asks)
    assert a.is_open() and a.is_changed() and a.shape_on_page(1) == "wide"

    user.watch.answer("Save", "Save changes to A.pdf")
    assert user.ends_klarpdf(lambda: a.choose("File ▸ Close")), "no document is open any more, and KlarPDF goes on"
    assert not a.is_open() and turns(a_path)[0] == 90


@pytest.mark.case("SAVE-07")
def test_the_file_changes_while_its_document_asks(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    a_path, b_path = _copies(copy_pdf, tmp_path, "A", "B")
    a, b = user.open(a_path), user.open(b_path)
    asks = user.watch.leave_open("Document Properties")
    a.choose("File ▸ Properties…")
    asks.type_in("Title:", "Harbour survey")

    shutil.copy(copy_pdf("settlement.pdf"), a_path)
    user.step_done()   # a window over A.pdf would fail the case here, and in the two steps below
    b.press("Ctrl+R")
    assert b.shape_on_page(1) == "wide"
    a.to_front()

    user.watch.fill_in("Document Properties", "OK")
    said = user.watch.read("File changed on disk", "Keep My Version")
    user.answer_left_open(asks)
    assert "A.pdf has been modified by another program" in said.text
    assert "discard your unsaved changes" in said.text, "KlarPDF asked before the title was there"

    asks = user.watch.leave_open("Document Properties")
    a.choose("File ▸ Properties…")
    assert asks.reads("Title:") == "Harbour survey" and a.page_count_shown() == "of 6"
    user.watch.fill_in("Document Properties", "Cancel")
    user.answer_left_open(asks)


@pytest.mark.case("SAVE-08")
def test_the_name_of_a_file_that_is_open(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    a_path, b_path = _copies(copy_pdf, tmp_path, "A", "B")
    before = fingerprint(a_path)
    a, b = user.open(a_path), user.open(b_path)
    a.choose("View ▸ Sidebar")
    a.click_page(1)
    a.choose("Edit ▸ Delete Pages")
    b.choose("Edit ▸ Rotate Right")

    user.watch.save_to(b_path)
    user.watch.answer("Yes", "already exists")
    user.watch.answer("OK", "“B.pdf” is open in another window")
    a.choose("File ▸ Save As…")
    assert fingerprint(a_path) == fingerprint(b_path) == before
    assert (a.title(), a.is_changed(), a.page_count_shown()) == ("A.pdf", True, "of 5")
    assert (b.title(), b.is_changed(), b.shape_on_page(1)) == ("B.pdf", True, "wide")

    user.watch.save_to(b_path)
    user.watch.answer("Yes", "already exists")
    user.watch.read("File flattened", "Close")
    a.choose("File ▸ Export ▸ Flattened PDF…")
    assert a.title() == "A.pdf" and a.is_changed() and len(labels(b_path)) == 5
    said = user.watch.read("File changed on disk", "Keep My Version")
    b.to_front()
    assert "KlarPDF has replaced B.pdf with the file that you exported." in said.text
    assert "another program" not in said.text
    assert b.is_changed() and b.shape_on_page(1) == "wide" and b.page_count_shown() == "of 6"

    user.watch.answer("Discard", "Save changes to B.pdf")
    b.choose("File ▸ Close")
    user.watch.save_to(b_path)
    user.watch.answer("Yes", "already exists")
    a.choose("File ▸ Save As…")
    assert a.title() == "B.pdf" and not a.is_changed()
    assert labels(b_path) == [f"Page {number}" for number in range(2, 7)] and fingerprint(a_path) == before
