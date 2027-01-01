"""The app's cases in functional_tests/cases/SAVE.md: saving and file safety."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests.app.form import Form
from functional_tests.app.sanitizing import GO_ON
from functional_tests.app.window import User, Window
from functional_tests.conftest import fingerprint
from functional_tests.letters import line_at
from functional_tests.locked_folder import no_new_files
from functional_tests.saved_file import answers, as_shown, highlight_notes, labels, text_boxes, turns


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


@dataclass
class _Opens:
    """A window that A.pdf opens: its title, the step that opens it, and the button that closes it."""

    title: str
    step: Callable[[], None]
    close: str = "Cancel"
    #: The windows that it opens itself, and the button for each.
    inside: tuple[tuple[str, str], ...] = ()
    #: Says what to answer in the window that comes before it.
    first: Callable[[], object] = lambda: None
    #: What shows that A.pdf can be used again. Without it, a turn does.
    afterwards: Callable[[], None] | None = None


def _from_the_menus(a: Window) -> Iterator[_Opens]:
    no_pdf = a.path.with_name("notes.pdf")
    no_pdf.write_text("Dear Bob,")
    yield _Opens("Can't open document", partial(a.choose, "File ▸ Open…"), close="OK",
                 first=partial(a.user.watch.save_to, no_pdf, "Open"))
    for title, item in (("Open PDF", "File ▸ Open…"), ("Insert Pages from PDF", "Edit ▸ Insert Pages from File…"),
                        ("Document Properties", "File ▸ Properties…"),
                        ("Password Protection", "File ▸ Password Protection…"), ("Go to Page", "View ▸ Go to Page…"),
                        ("Add Form Field", "Tools ▸ Add Form Field ▸ Text Field…")):
        yield _Opens(title, partial(a.choose, item))
    yield _Opens("Add Stamp or Watermark", partial(a.choose, "Tools ▸ Stamp / Watermark…"),
                 inside=(("Mark colour", "Colour"),))
    yield _Opens("Place Signature or Image", partial(a.choose, "Tools ▸ Signature / Image…"),
                 inside=(("Choose a signature or image", "Choose Image…"), ("Ink colour", "Other…")))
    for title, item in (("About KlarPDF", "About KlarPDF"), ("Open-Source Licenses", "Open-Source Licenses")):
        yield _Opens(title, partial(a.choose, f"Help ▸ {item}"), close="Close")


def _from_the_page(a: Window) -> Iterator[_Opens]:
    a.choose("Tools ▸ Rectangle")
    yield _Opens("Border colour", a.choose_custom_border)

    a.choose("Tools ▸ Crop Pages")
    yield _Opens("Crop pages", partial(a.drag_on_page, 1, (100, 300), (400, 600)))

    def type_on() -> None:
        assert a.typing()[0] == "North", "the letters are gone"
        a.type(" quay")
        assert a.typing()[0] == "North quay"

    a.choose("Tools ▸ Add Text Box")
    a.click_on_page(1, 300, 500)
    a.type("North")
    yield _Opens("Text colour", a.click_text_colour, afterwards=type_on)
    a.click_on_page(1, 300, 700)
    a.choose("Edit ▸ Undo")


def _when_something_is_not_saved(a: Window) -> Iterator[_Opens]:
    a.click_in_toolbar("Rotate Left")
    yield _Opens("Revert to saved", partial(a.choose, "File ▸ Revert to Saved"))
    yield _Opens("Unsaved changes", partial(a.choose, "File ▸ Close"))
    a.choose("Edit ▸ Undo")
    a.add_stamp(1, "Draft", at=(300, 500))
    yield _Opens("Bake stamps into the pages?", a.save)
    a.choose("Edit ▸ Undo")
    a.draw_region(1, (100, 300, 400, 600))
    yield _Opens("Apply redactions?", a.save)
    yield _Opens("Apply the redaction marks first", partial(a.choose, "File ▸ Print…"))
    a.choose("Edit ▸ Undo")


def _from_the_exports(a: Window, new: Path) -> Iterator[_Opens]:
    def export(item: str) -> Callable[[], None]:
        return partial(a.choose, f"File ▸ Export ▸ {item}")

    named = partial(a.user.watch.save_to, new)
    yield _Opens("Reduce File Size", export("Reduced Size PDF…"))
    yield _Opens("Export Reduced Size PDF", export("Reduced Size PDF…"),
                 first=partial(a.user.watch.read, "Reduce File Size", "OK"))
    for title, item in (("Export Selected Pages", "Selected Pages as PDF…"), ("Export Flattened PDF", "Flattened PDF…"),
                        ("Export Image", "Image…")):
        yield _Opens(title, export(item))
    yield _Opens("Export Image", export("Image…"), first=named)
    assert not new.exists()
    yield _Opens("File flattened", export("Flattened PDF…"), first=named, close="Close")
    a.sanitize.open()
    yield _Opens("Export Sanitized PDF", partial(a.sanitize.click, GO_ON))
    a.sanitize.close()


@pytest.mark.case("SAVE-05")
@pytest.mark.parametrize("windows", ["menus", "page", "not saved", "exports"])
def test_each_window_locks_only_its_own_document(user: User, copy_pdf: Callable[..., Path], tmp_path: Path,
                                                 windows: str) -> None:
    paths = _copies(copy_pdf, tmp_path, "A", "B")
    before = [fingerprint(path) for path in paths]
    a, b = [user.open(path) for path in paths]
    watch = user.watch

    def turns(window: Window) -> bool:
        """Turn page 1, and take it back. False if nothing happens."""
        was, changed = window.shape_on_page(1), window.is_changed()
        window.click_in_toolbar("Rotate Left")
        if window.shape_on_page(1) == was:
            return False
        window.choose("Edit ▸ Undo")
        assert window.shape_on_page(1) == was and window.is_changed() == changed
        return True

    def only_b_can_be_used(title: str) -> None:
        assert turns(b), f"B.pdf cannot be used while A.pdf shows {title!r}"
        assert not turns(a), f"A.pdf can be used while it shows {title!r}"

    groups = {"menus": _from_the_menus, "page": _from_the_page, "not saved": _when_something_is_not_saved,
              "exports": partial(_from_the_exports, new=tmp_path / "new.pdf")}
    for one in groups[windows](a):
        one.first()
        asks = watch.leave_open(one.title)
        one.step()
        only_b_can_be_used(one.title)
        for title, button in one.inside:
            inner = watch.leave_open(title)
            asks.click(button)
            user.step_done()
            only_b_can_be_used(title)
            asks.click("Cancel")
            assert asks.is_open(), f"{one.title!r} can be used while {title!r} is open"
            watch.fill_in(title, "Cancel")
            user.answer_left_open(inner)
            assert not inner.is_open()
        watch.fill_in(one.title, one.close)
        user.answer_left_open(asks)
        assert not asks.is_open()
        if one.afterwards is not None:
            one.afterwards()
        else:
            assert turns(a), f"A.pdf cannot be used after {one.title!r}"
    assert not b.is_changed() and [fingerprint(path) for path in paths] == before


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
    user.ends_klarpdf(lambda: a.choose("File ▸ Close"))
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


def _type_box(window: Window, text: str, y: float, page: int = 1) -> None:
    """Add a text box on a page, and type in it. Nothing is clicked after that."""
    window.go_to_page(page)
    window.choose("Tools ▸ Add Text Box")
    window.click_on_page(page, 300, y)
    window.type(text)


def _shown(path: Path) -> list[str]:
    """The lines that page 1 shows, with those of its text boxes."""
    return [text for text, _way, _box in as_shown(path, 1)]


@pytest.mark.case("SAVE-09")
def test_what_is_typed_is_in_the_file(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    path = copy_pdf("six-pages.pdf")
    window, watch = user.open(path), user.watch
    _type_box(window, "Seen by Ms Abara", 200)
    with window.pointer_on_font_bar():
        window.save()
    assert text_boxes(path, 1) == ["SeenbyMsAbara"] and not window.is_changed()

    window.double_click_on_page(1, 305, 208)
    window.press("Ctrl+A")
    window.type("Read by Mr Okoro")
    window.save()
    assert text_boxes(path, 1) == ["ReadbyMrOkoro"] and not window.is_changed()

    line = line_at(path, 2, "Page 2")
    window.go_to_page(2)
    window.highlight(2, line)
    window.right_click_on_page(2, line.x0 + 5, (line.y0 + line.y1) / 2, "Add Note…")
    window.type("Ask the harbour office")
    window.save()
    assert highlight_notes(path) == ["Ask the harbour office"] and not window.is_changed()
    window.right_click_on_page(2, line.x0 + 5, (line.y0 + line.y1) / 2, "Edit Note…")
    window.save()
    assert window.open_note(), "a note that is only being read was closed"

    _type_box(window, "For the council", 240)
    watch.save_to(tmp_path / "council.pdf")
    window.choose("File ▸ Save As…")
    assert "For the council" in _shown(tmp_path / "council.pdf")


@pytest.mark.case("SAVE-09")
def test_what_is_typed_is_in_an_export(user: User, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    window, watch = user.open(copy_pdf("six-pages.pdf")), user.watch
    messages = {"Flattened PDF…": ("File flattened", "Close"), "Reduced Size PDF…": ("Reduced Size PDF", "OK")}
    for number, item in enumerate(("Selected Pages as PDF…", *messages)):
        words, new = f"For copy {number}", tmp_path / f"copy{number}.pdf"
        _type_box(window, words, 300 + 40 * number)
        if item == "Reduced Size PDF…":
            watch.read("Reduce File Size", "OK")
        watch.save_to(new)
        if item in messages:
            watch.read(*messages[item])
        window.choose(f"File ▸ Export ▸ {item}")
        assert words in _shown(new), item

    _type_box(window, "For the archive", 420)
    window.sanitize.open()
    assert "For the archive" in _shown(window.sanitize.write(tmp_path / "archive.pdf")[0])
    window.sanitize.close()

    window.choose("View ▸ Sidebar")
    window.click_page(2)
    window.click_page(3, ctrl=True)
    _type_box(window, "For the picture", 460, page=3)
    watch.save_to(tmp_path / "picture.png")
    watch.type_in("Export Image", "72", "OK")
    watch.read("Export Image", "OK")
    window.choose("File ▸ Export ▸ Image…")
    assert sorted(new.name for new in tmp_path.glob("picture*")) == ["picture-2.png", "picture-3.png"]
    picture = fitz.Pixmap(str(tmp_path / "picture-3.png"))
    drawn = [picture.pixel(x, y)[0] for x in range(300, 380) for y in range(460, 480)]
    assert min(drawn) < 128, "no words in the picture"


@pytest.mark.case("SAVE-09")
def test_what_is_typed_is_not_lost(user: User, copy_pdf: Callable[..., Path]) -> None:
    path, watch = copy_pdf("six-pages.pdf"), user.watch
    window = user.open(path)
    _type_box(window, "Closing remark", 200)
    watch.answer("Cancel", "Save changes to six-pages.pdf")
    window.choose("File ▸ Close")
    assert window.is_open() and window.text_boxes(1) == [("Closing remark", "upright")]
    watch.answer("Save", "Save changes to six-pages.pdf")
    window.choose("File ▸ Close")
    assert not window.is_open() and text_boxes(path, 1) == ["Closingremark"]

    form = user.open(copy_pdf("form-fields.pdf"))
    Form(form).click("client")
    form.press("Ctrl+A")
    form.type("Abara")
    watch.answer("Save", "Save changes to form-fields.pdf")
    form.choose("File ▸ Close")
    assert answers(form.path, 1)["client"] == "Abara"

    window = user.open(path)
    _type_box(window, "Second remark", 300)
    said = watch.read("File changed on disk", "Keep My Version")
    shutil.copy(copy_pdf("settlement.pdf"), path)
    user.step_done()
    assert "discard your unsaved changes" in said.text
    assert ("Second remark", "upright") in window.text_boxes(1) and window.is_changed()

    window = user.open(copy_pdf("six-pages.pdf", "reverted.pdf"))
    window.go_to_page(6)
    window.choose("Edit ▸ Insert Blank Page")
    _type_box(window, "Third remark", 300, page=7)
    watch.answer("Discard", "Discard all changes")
    window.choose("File ▸ Revert to Saved")
    assert window.page_count_shown() == "of 6" and not window.is_changed()
