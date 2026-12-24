"""Page-range parsing — "1-3, 7, 12-" → page indices (PLAN.md §R4, M62).

Small and shared: the stamp dialog's "apply to pages" (M62) and the watermark dialog's page range
both need it, and M64's search-&-redact scope will too. Kept GUI-free so it is headless-testable.

The syntax is the one every print dialog uses, so nobody has to learn it: comma-separated terms,
each a single page or an ``a-b`` span, 1-based and inclusive. Open-ended spans (``5-`` = "5 to the
end", ``-3`` = "up to 3") are accepted because "watermark from here on" is a real request.

Deliberately **forgiving on order and overlap** (``3-1`` is the same span as ``1-3``; duplicates
collapse) and **strict on nonsense** (a non-numeric term raises). Out-of-range numbers are clamped
rather than rejected — a range typed against a 10-page document that then loses a page should keep
working, not start erroring.

:func:`parse_page_list` reads the same terms for the bridge's ``organize_pages`` (M220), where the
order and the repeats are the point: it keeps both, and refuses a page past the end.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

#: The dashes that look like a hyphen and are not one. Text copied from a document often has them.
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")


class PageRangeError(ValueError):
    """A page-range string that could not be parsed. The message is user-facing."""


def parse_page_range(text: str, page_count: int, *, clamp: bool = True) -> list[int]:
    """``text`` → sorted 0-based page indices within ``page_count``.

    An empty / whitespace-only string means **every page** — the natural reading of an untouched
    "Pages:" box, and what a watermark dialog should default to.

    ``clamp=False`` refuses a page past the end instead of moving it to the last page (M199,
    #523). The bridge's ``split`` asks for this: it names each part's file after the range it was
    given, so ``"7"`` on a 3-page file wrote page 3 into a file named for page 7, and reported
    success. The app's dialogs keep the default, for the reason in this module's docstring.
    """
    if page_count <= 0:
        return []
    text = (text or "").strip()
    if not text:
        return list(range(page_count))

    pages: set[int] = set()
    for raw in text.split(","):
        term = raw.strip()
        if not term:
            continue
        start, end = sorted(_span(term, page_count))
        if not clamp and end > page_count:
            raise PageRangeError(
                f"Page {end} is past the end ({term!r}): the document has {page_count} pages."
            )
        start = max(1, min(start, page_count))
        end = max(1, min(end, page_count))
        pages.update(range(start - 1, end))
    if not pages:
        raise PageRangeError(f"No pages in {text!r}.")
    return sorted(pages)


def parse_page_list(items: Sequence[int | str], page_count: int) -> list[int]:
    """Page numbers and ranges → 0-based page indices, in the order given, repeats included (M220).

    An item is a page number, or text with the same terms :func:`parse_page_range` reads: ``"4-6"``,
    ``"5-"``, ``"1-3, 7"``. Here ``"3-1"`` is pages 3, 2, 1, since the order is what the caller asks
    for. ``"-3"`` is refused: it is page 1 to page 3 in a print dialog, and the third page from the
    end to a programmer.
    """
    if not items:
        raise PageRangeError("`pages` is an empty list. Name at least one page for the new file.")
    spans: list[tuple[int, int]] = []
    for item in items:
        if isinstance(item, int):
            spans.append((item, item))
            continue
        for term in (part.strip() for part in item.split(",")):
            start, end = _span(term, page_count)
            if term.startswith("-"):
                raise PageRangeError(f"{term!r} can mean two things. Write '1-{end}' for page 1 to page {end}.")
            spans.append((start, end))
    pages: list[int] = []
    for start, end in spans:
        for page in (start, end):
            if not 1 <= page <= page_count:
                raise PageRangeError(
                    f"There is no page {page}: the document's pages are numbered from 1 to {page_count}."
                )
        pages += range(start - 1, end) if start <= end else range(start - 1, end - 2, -1)
    return pages


def format_page_ranges(indices: Iterable[int]) -> list[str]:
    """0-based page indices → ranges in the document's order, such as ``["1-2", "7"]`` (M220)."""
    spans: list[list[int]] = []
    for page in sorted({i + 1 for i in indices}):
        if spans and page == spans[-1][1] + 1:
            spans[-1][1] = page
        else:
            spans.append([page, page])
    return [str(start) if start == end else f"{start}-{end}" for start, end in spans]


def _span(term: str, page_count: int) -> tuple[int, int]:
    """One term → its first and last page, as written: ``"3-1"`` is ``(3, 1)``, ``"5-"`` ends on the
    last page, and ``"-3"`` starts on page 1.

    A page number is ASCII digits and nothing else. ``int`` also takes ``"1_2"``, as 12, and a lone
    ``"-"`` used to be every page (M220).
    """
    hyphens = term.translate(_DASHES)
    if hyphens != term:
        raise PageRangeError(f"{term!r} has a dash that is not a plain hyphen. Write {hyphens!r}.")
    first, hyphen, last = (part.strip() for part in term.partition("-"))
    written = [part for part in (first, last) if part]
    if not written or not all(part.isascii() and part.isdigit() for part in written):
        raise PageRangeError(f"{term!r} is not a page number or a range such as '4-6'.")
    if any(int(part) < 1 for part in written):
        raise PageRangeError(f"Page numbers start at 1 ({term!r}).")
    if not hyphen:
        return int(first), int(first)
    return int(first or 1), int(last or page_count)
