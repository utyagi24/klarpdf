# Summary

Split into several PDFs by page range.

# Description

Split the document into several PDFs written into `out_dir`. For one new PDF with some of the pages,
use `organize_pages`.

`ranges` are print-dialog page-range strings — `["1-3", "4", "5-"]` gives three files; `"5-"`
means page 5 to the end. Omit `ranges` to write one file per page. Each part keeps its text
layer, its form fields, and the bookmarks whose targets landed in it, and the file's passwords and
limits.

# Parameters

- `path` (string, required): the PDF to split. It is never changed.
- `out_dir` (string, required): the folder to write the parts into. It must already exist.
- `ranges` (array of strings or null, default null): one page range for each part, written as in a
  print dialog, such as `["1-3", "4", "5-"]`. Leave it out for one part per page. A page past the
  end is an error.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace a part's file if it already exists in `out_dir`. The
  input is never replaced.

# Reply

- `parts` (array of objects): one entry for each file written, in order. Each one has:
  - `out` (string): the full path of the part.
  - `pages` (integer): how many pages it has.
  - `source_pages` (array of integers): the input's pages it holds, numbered from 1.
- `count` (integer): how many parts were written.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
