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

`text` is what a person gets by selecting the whole page and copying it. Two kinds of words
are not in it:

- Answers in form fields, and words in text boxes and stamps. `other_text` names the pages
  that show some, and the tool to call: `get_form_fields` or `get_annotations`. Without it, a
  filled form reads as a blank one.
- Text the file holds and no viewer shows, because it is outside the page or cut off. It is
  in `hidden_text`. Other programs read it, so tell the user when a page has some.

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
  - `text` (string): its text, in reading order. A word printed twice to look bold is there once. A
    table comes one cell per line. Where a tag has
    ActualText, that text is in place of what the page draws. Use `render_page` to see the drawing.
  - `hidden_text` (array of objects, sometimes): text the page holds and does not show, in reading
    order. Only on a page that has some. Each one has:
    - `text` (string): the hidden characters, one run on one line.
    - `reason` (string): why they cannot be seen. `outside_visible_area`: they lie outside the part
      of the page a viewer shows. `clipped`: the page cuts them off.
    - `line` (string): the whole line as the file holds it, so `Ca` cut off from `Cash` can be read.
- `table_pages` (array of integers): of the pages asked for, those with ruled lines or shaded bands,
  where `get_tables` may read a table as rows. It also names pages where `get_tables` finds none.
- `other_text` (object of arrays of integers, sometimes): of the pages asked for, those that show words
  `text` leaves out, by the tool that reads them. Such as `{"get_form_fields": [1], "get_annotations": [1, 3]}`: page 1
  has a form field with something in it, and pages 1 and 3 have a text box or a stamp with words.
  Only when a page has some.
- `truncated` (boolean, sometimes): `true` when the text passed the size limit and some pages were
  left out. Only then.
- `pages_omitted` (array of integers, sometimes): the pages left out, numbered from 1. Only when
  `truncated` is `true`.
- `note` (string, sometimes): how to get the rest. Only when `truncated` is `true`.
