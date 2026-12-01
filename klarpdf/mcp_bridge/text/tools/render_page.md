# Summary

Render one page to a PNG image.

# Description

Render one page (1-based) to a PNG image at `dpi` (default 150).

For what the text layer cannot tell you: scanned pages, figures, tables whose structure
matters, signatures, stamps, and any question about layout or appearance. Higher `dpi` costs
proportionally more — 150 reads body text comfortably, 300 is for fine print.

`clip` renders just one region: `[x0, y0, x1, y1]` in page points, the same coordinates
`search` reports hits in — so you can pass a hit's box straight back to see the actual
pixels of a match. Use it before `redact_text` to show someone what is about to be deleted,
and to read a stamp, signature or table cell at high `dpi` without paying for the whole
page. A `search` hit carries `boxes` (one per line, so a match that wraps has several):
pass one, or their bounding box to see the whole match at once. A clip running off the edge
of the page is an error naming the page's rect, not a quietly smaller image.

On a **rotated** page, `clip` is in the same unrotated coordinates `search` reports and
`redact_regions` consumes, so a hit still feeds straight back; the image you get is the
region as displayed, with its width and height swapped for a quarter turn. Note that
`get_info.page_sizes` reports *displayed* dimensions, so a box may legitimately extend past
the width shown there.
