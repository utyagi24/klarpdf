# Summary

Text of named pages.

# Description

Extract the text of specific pages (1-based). Omit `pages` for the whole document.

Prefer naming the pages you need — that is the point of this server over reading the file
directly. Use `search` or `get_outline` to find them first. A very large request is cut off
at a character budget and reports `truncated: true` with the pages that made it.

A table's text comes back **complete but flattened** — every cell, in reading order, one
value per line, so a row arrives as consecutive lines rather than as a row. `table_pages`
names the pages carrying ruled lines or shaded bands, where **`get_tables`** may return that
same content as actual rows. It is deliberately over-inclusive — it also names pages where
`get_tables` finds no table — and it is the only signal that a table was there at all.

`text` is what the page shows. Text the file holds and no viewer shows comes apart from it,
in `hidden_text`: text outside the part of the page a viewer shows, and text the page cuts
off. Other programs read it, so tell the user when a page has some.

A tagged PDF can say that a piece of a page reads as something else than what is drawn there: a
name for a signature, a letter for a capital drawn as a picture. `text` then has those words
(ActualText) in its place, once.

# Parameters

- `path` (string, required): the PDF to read.
- `pages` (array of integers or null, default null): the pages to read, numbered from 1. Leave it
  out for the whole document.
- `password` (string or null, default null): the password, if the file needs one to open.

# Reply

- `page_count` (integer): how many pages the document has.
- `pages` (array of objects): the text of each page asked for. Each one has:
  - `page` (integer): the page, numbered from 1.
  - `text` (string): its text, in reading order. A table comes one cell per line. Where a tag has
    ActualText, that text is in place of what the page draws. Use `render_page` to see the drawing.
  - `hidden_text` (array of objects, sometimes): text the page holds and does not show, in reading
    order. Only on a page that has some. Each one has:
    - `text` (string): the hidden characters, one run on one line.
    - `reason` (string): why they cannot be seen. `outside_visible_area`: they lie outside the part
      of the page a viewer shows. `clipped`: the page cuts them off.
    - `line` (string): the whole line as the file holds it, so `Ca` cut off from `Cash` can be read.
- `table_pages` (array of integers): of the pages asked for, those with ruled lines or shaded bands,
  where `get_tables` may read a table as rows. It also names pages where `get_tables` finds none.
- `truncated` (boolean, sometimes): `true` when the text passed the size limit and some pages were
  left out. Only then.
- `pages_omitted` (array of integers, sometimes): the pages left out, numbered from 1. Only when
  `truncated` is `true`.
- `note` (string, sometimes): how to get the rest. Only when `truncated` is `true`.
