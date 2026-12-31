"""The app's cases in functional_tests/cases/SAVE.md: saving and file safety."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.app.window import User
from functional_tests.conftest import fingerprint
from functional_tests.locked_folder import no_new_files
from functional_tests.saved_file import turns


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
