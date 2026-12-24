# Summary

Write a copy without the named pages.

# Description

Write a copy of the document with `pages` (1-based) removed.

Bookmarks pointing at a deleted page are dropped and the survivors re-point at their new
positions, so the outline stays correct rather than dangling. Refuses to delete every page.

To delete, copy and move pages in one call, use `organize_pages`.

# Parameters

- `path` (string, required): the PDF to copy. It is never changed.
- `pages` (array of integers, required): the pages to remove, numbered from 1.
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
- `deleted` (array of integers): the pages removed, numbered from 1 in the input.
