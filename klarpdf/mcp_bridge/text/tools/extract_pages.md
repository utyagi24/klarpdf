# Summary

Write named pages out as one new PDF.

# Description

Write `pages` (1-based) to a single new PDF — "give me pages 10-20 as a file".

Use this whenever someone asks to **extract**, **pull out**, or **save a few pages as their
own document**. `split` is for cutting a document into several files at once; this is for
taking one piece out of it, and it lets you name the output.

The text layer, form fields and annotations come with the pages, and bookmarks and internal
links are re-pointed at the extracted page numbers instead of dangling. What does not come
is what a PDF keeps at the document level: an extract of a tagged document is not tagged,
and an extract of an encrypted one is not encrypted.

# Parameters

- `path` (string, required): the PDF to copy. It is never changed.
- `pages` (array of integers, required): the pages to write out, numbered from 1. They come out in
  the document's order.
- `out` (string, required): where to write the new PDF.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the new PDF.
- `pages` (integer): how many pages the new PDF has.
- `source_pages` (array of integers): the input's pages it holds, numbered from 1, in the document's
  order.
- `bytes` (integer): the size of the new PDF, in bytes.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
