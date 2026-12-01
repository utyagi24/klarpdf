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

# Parameters

- `path` (string, required): the PDF to read.
- `pages` (array of integers or null, default null): the pages to read, numbered from 1. Leave it
  out for the whole document.
- `password` (string or null, default null): the password, if the file needs one to open.

# Reply

- `page_count` (integer): how many pages the document has.
- `pages` (array of objects): the text of each page asked for. Each one has:
  - `page` (integer): the page, numbered from 1.
  - `text` (string): its text, in reading order. A table comes one cell per line.
- `table_pages` (array of integers): of the pages asked for, those with ruled lines or shaded bands,
  where `get_tables` may read a table as rows. It also names pages where `get_tables` finds none.
- `truncated` (boolean, sometimes): `true` when the text passed the size limit and some pages were
  left out. Only then.
- `pages_omitted` (array of integers, sometimes): the pages left out, numbered from 1. Only when
  `truncated` is `true`.
- `note` (string, sometimes): how to get the rest. Only when `truncated` is `true`.
