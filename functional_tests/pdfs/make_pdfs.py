"""Make the functional tests' PDFs (M212).

Run it from the repository's root to make them again: ``python functional_tests/pdfs/make_pdfs.py``.
It writes each PDF beside this file. `README.md`, beside it too, says what each one holds.

The PDFs are kept in the repository, so a case can name a file a person opens by hand. Making one
again gives the same pages, but not the same bytes: the file's ID and dates change.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

HERE = Path(__file__).resolve().parent

#: US Letter, in points, upright.
_WIDTH, _HEIGHT = 612, 792


def _label(page: fitz.Page, lines: list[tuple[str, float]], turn: int) -> None:
    """Write ``lines`` at the top of ``page`` as it is shown, each with its font size.

    ``turn`` is the turn the file stores for the page. The text is drawn against it, so that it reads
    upright on screen.
    """
    y = 120.0
    for text, size in lines:
        point = fitz.Point(72, y) * page.derotation_matrix
        page.insert_text(point, text, fontsize=size, rotate=turn)
        y += size * 1.6


def six_pages(path: Path) -> None:
    """Six pages, each showing "Page N" in large letters at the top, and a bookmark each.

    Page 4 is wider than it is tall. Page 6 looks upright, but the file stores it turned a quarter
    turn: its paper is wide, its turn is 90, and its text is drawn turned the other way, as a scanner
    stores a page it turned upright.
    """
    doc = fitz.open()
    notes = {
        4: "This page is wider than it is tall.",
        6: "The file stores this page turned a quarter turn. It looks upright.",
    }
    for number in range(1, 7):
        wide = number in (4, 6)
        page = doc.new_page(width=_HEIGHT if wide else _WIDTH, height=_WIDTH if wide else _HEIGHT)
        turn = 90 if number == 6 else 0
        page.set_rotation(turn)
        lines = [(f"Page {number}", 48.0), (notes.get(number, "An ordinary page."), 14.0)]
        lines.append(("six-pages.pdf, made for KlarPDF's functional tests.", 10.0))
        _label(page, lines, turn)
    doc.set_toc([[1, f"Page {number}", number] for number in range(1, 7)])
    doc.set_metadata({"title": "six-pages.pdf", "subject": "KlarPDF functional tests", "creator": "make_pdfs.py"})
    doc.save(path, garbage=3, deflate=True)


def main() -> None:
    six_pages(HERE / "six-pages.pdf")


if __name__ == "__main__":
    main()
