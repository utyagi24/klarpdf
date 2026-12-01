# Summary

The document's bookmarks.

# Description

The document's outline (bookmarks) as `entries`, a flat list of
`{level, title, page, top}` in document order, with `level` giving the nesting depth
(1 = top), plus a `count`.

The fastest way to find the section you want in a long structured document — cheaper and
more reliable than searching for a heading. `count` is 0 if the PDF has no outline.

`top` is where on its page the bookmark lands: how far down it, in points from the top of
the page, or `null` when the bookmark names only the page. It is the same measurement
`search` and `get_heading_candidates` give in a `bbox`, and the same key `set_outline`
takes — so reading an outline, editing it and writing it back keeps every position, as
long as you send `top` back with the rest. Some documents name a spot outside their own
page; that is reported as the file has it, and a viewer pulls it back onto the page.

With no outline, `get_links` often finds a printed contents page, and
`get_heading_candidates` the lines set like headings; either feeds `set_outline`, which
writes real bookmarks. To add sections under an outline that has only chapters, call
`get_heading_candidates` with a chapter's pages.

# Parameters

- `path` (string, required): the PDF to read.
- `password` (string or null, default null): the password, if the file needs one to open.

# Reply

- `count` (integer): how many bookmarks there are. 0 when the document has none.
- `entries` (array of objects): the bookmarks, in document order. Each one has:
  - `level` (integer): how deep it is nested: 1 for the top level.
  - `title` (string): the bookmark's text.
  - `page` (integer): the page it opens, numbered from 1.
  - `top` (number or null): how far down that page it lands, in points from the top, or `null` when
    it names only the page. `set_outline` takes it back as it is.
