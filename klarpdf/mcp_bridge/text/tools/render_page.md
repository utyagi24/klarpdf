# Summary

Render one page to a PNG image.

# Description

Render one page (1-based) to a PNG image at `dpi` (default 150).

For what the text layer cannot tell you: scanned pages, figures, tables whose structure
matters, signatures, stamps, and any question about layout or appearance. Higher `dpi` costs
proportionally more — 150 reads body text comfortably, 300 is for fine print. A picture has at
most 140 million pixels, such as an A0 page at 300 dpi. Past that, the tool refuses and names the
dpi that works.

`clip` renders just one region: `[x0, y0, x1, y1]` in page points, the same coordinates
`search` reports hits in — so you can pass a hit's box straight back to see the actual
pixels of a match. Use it on a marked copy to show someone what is about to be deleted,
and to read a stamp, signature or table cell at high `dpi` without paying for the whole
page. A `search` hit carries `boxes` (one per line, so a match that wraps has several):
pass one, or their bounding box to see the whole match at once. A clip running off the edge
of the page is an error naming the page's rect, not a quietly smaller image.

On a **rotated** page, `clip` is in the same unrotated coordinates `search` reports and
`mark_regions` consumes, so a hit still feeds straight back; the image you get is the
region as displayed, with its width and height swapped for a quarter turn. Note that
`get_info.page_sizes` reports *displayed* dimensions, so a box may legitimately extend past
the width shown there.

# Parameters

- `path` (string, required): the PDF to read.
- `page` (integer, required): the page to render, numbered from 1.
- `dpi` (integer, default 150): the resolution, in dots per inch. 150 reads body text, and 300 is
  for fine print.
- `password` (string or null, default null): the password, if the file needs one to open.
- `clip` (array of numbers or null, default null): render only this region, `[x0, y0, x1, y1]` in
  page points, the same space `search` reports boxes in. Leave it out for the whole page.

# Reply

The reply is the page as a PNG picture. It has no fields.
