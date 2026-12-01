# Summary

Write a copy with pages in a new order.

# Description

Write a copy with the pages in the sequence `order` — a full permutation of 1..N.

`order: [3, 1, 2]` puts page 3 first. Every page must appear exactly once; to drop pages use
`delete_pages` instead. Text, form fields and remapped bookmarks all survive the move.

# Parameters

- `path` (string, required): the PDF to copy. It is never changed.
- `order` (array of integers, required): every page number, from 1, in the new order. Each page
  appears exactly once.
- `out` (string, required): where to write the new PDF.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the new PDF.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `order` (array of integers): the new order, as passed.
