"""Use the built app once, from the files that the installer brings (M216.6).

    build/venv/Scripts/python.exe packaging/app/check_build.py [folder]

The tests run the app from its source, with the packages that are installed there. So they pass too when the build
leaves something out. This takes every module and library from the built folder (``dist/klarpdf``, or where KlarPDF is
installed) and from nowhere else. It starts as ``klarpdf.exe`` does, with the start-up code that is in that file, up to
the point where ``launcher.py`` would run. Then it opens a test PDF, searches it with Find and Redact, and saves it with
the matches removed. It opens no window, and leaves the reader's settings alone.

It needs PyInstaller, to read what is in the ``.exe``, and the Python of the build.
"""

from __future__ import annotations

import marshal
import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent.parent
PDF = ROOT / "functional_tests" / "pdfs" / "settlement.pdf"
#: Only PDFium finds it in that file, on page 3.
NUMBER = "44179902"


def become_the_app(folder: Path) -> None:
    """Do what the start of ``klarpdf.exe`` does, so that each import from here on is one from the build."""
    from PyInstaller.archive.readers import CArchiveReader

    exe = folder / ("klarpdf.exe" if os.name == "nt" else "klarpdf")
    archive = CArchiveReader(str(exe))
    inside = folder / "_internal"
    sys._MEIPASS = str(inside)
    sys._pyinstaller_pyz = f"{exe}?{archive._start_offset + archive.toc['PYZ.pyz'][0]}"
    sys.path[:] = [str(inside / "base_library.zip"), *map(str, inside.glob("python3*/lib-dynload")), str(inside)]
    for name, (*_place, kind) in archive.toc.items():
        if kind == "m":
            module = sys.modules[name] = ModuleType(name)
            exec(marshal.loads(archive.extract(name)), module.__dict__)
        elif kind == "s" and name != "launcher":
            exec(marshal.loads(archive.extract(name)), {"__name__": "__main__"})


def use_the_app(work: Path) -> None:
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtWidgets import QDialog, QFileDialog

    QStandardPaths.setTestModeEnabled(True)   # the reader's own settings stay as they are

    from app import PdfApp
    from ui import asking
    from viewer import search

    search.SEARCH_IN_STEPS = False
    new = work / "redacted.pdf"

    def answer(dialog: QDialog) -> None:
        """Save the file as ``new``, and agree to everything else."""
        if isinstance(dialog, QFileDialog):
            dialog.selectFile(str(new))
        dialog.accept()

    asking._show = answer
    app = PdfApp([])
    window = app.open_document(shutil.copy(PDF, work))
    window._find_and_redact()
    panel = window.redact_panel

    def find(words: str) -> tuple[int, list[str]]:
        panel.words.setText(words)
        panel._search_button.click()
        found = panel.finds.of(panel.finds.last)
        return len(found.matches), [place.found.kind for place in found.reports]

    assert find(NUMBER) == (0, ["Second check"]), "PDFium does not find its number"
    matches, reports = find("Harkness")
    assert matches == 12 and len(reports) == 24, (matches, reports)
    panel._mark_button.click()
    assert window.save_as() and new.is_file(), "the file with the marks applied was not written"
    matches, reports = find("Harkness")
    assert matches == 0 and len(reports) == 24, (matches, reports)
    window.close()


def check_the_files(folder: Path) -> None:
    """Each library that was loaded is the one in the build. The toolbar's pictures and the licence texts are there."""
    inside = folder / "_internal"
    for name in ("app", "PySide6.QtWidgets", "pymupdf", "pypdfium2", "pypdfium2_raw"):
        file = sys.modules[name].__file__
        assert file and Path(file).is_relative_to(inside), f"{name} is not from the build, but from {file}"
    pictures = {file.name for file in (ROOT / "ui" / "icons").glob("*.svg")}
    missing = pictures - {file.name for file in (inside / "ui" / "icons").glob("*.svg")}
    assert pictures and not missing, f"pictures of the toolbar are not there: {missing}"
    texts = [inside / "LICENSE", inside / "THIRD_PARTY_LICENSES",
             *(file for file in inside.glob("pypdfium2-*.dist-info/licenses/**/*") if file.is_file())]
    assert all(text.stat().st_size for text in texts), texts
    names = {text.name for text in texts}
    print(f"{len(texts)} licence texts:", ", ".join(sorted(names)))
    assert any("pdfium" in name.lower() for name in names), "PDFium's licence is not there"


def main() -> None:
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist" / "klarpdf").resolve()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    become_the_app(folder)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        use_the_app(Path(work))
    check_the_files(folder)
    print(f"The app in {folder} finds, marks and removes, and PDFium checks it.")


if __name__ == "__main__":
    main()
