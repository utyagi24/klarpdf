# Summary

Turn pages by a multiple of 90 degrees.

# Description

Turn `pages` (1-based; omit for all) by `degrees` — a multiple of 90.

`degrees` is a **delta** applied to each page's current rotation, so 90 is a quarter turn
clockwise from wherever the page already sits and calling it twice gives 180.

# Parameters

- `path` (string, required): the PDF to copy. It is never changed.
- `degrees` (integer, required): how far to turn each page clockwise, a multiple of 90. It is added
  to the page's current rotation.
- `out` (string, required): where to write the new PDF.
- `pages` (array of integers or null, default null): the pages to turn, numbered from 1. Leave it
  out for every page.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the new PDF.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `rotated` (array of integers): the pages turned, numbered from 1.
- `degrees` (integer): how far each page was turned, as passed.
