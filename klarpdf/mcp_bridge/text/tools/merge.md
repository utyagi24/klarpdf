# Summary

Concatenate several PDFs into one.

# Description

Concatenate two or more PDFs into one, in the order given.

Form fields with colliding names are renamed rather than dropped, so merging two documents
that both have a field called `name` leaves you with two working fields.

Each file's links and bookmarks go to that file's own pages. If the same file is in `paths` twice, they
go to the first copy, and its bookmarks are there once. This is by design, as in `organize_pages`.

`merge` takes no password. A file that needs one to open is refused, and the error says how
to make a copy without the password to merge instead. The output keeps the first file's owner
password and limits, if it has them. The other files' limits are not kept, and the reply's
`warnings` names each file whose limits were dropped.

# Parameters

- `paths` (array of strings, required): the PDFs to join, in order. At least two. None of them is
  changed.
- `out` (string, required): where to write the new PDF.
- `overwrite` (boolean, default false): replace `out` if it already exists. The inputs are never
  replaced.

# Reply

- `out` (string): the full path of the new PDF.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `sources` (array of strings): the full paths of the input PDFs, in order.
- `source_unchanged` (boolean): always `true`: no input file was changed.
- `warnings` (array of strings, sometimes): there when a file after the first limits printing,
  copying or changes in a way the first file does not. The merged file keeps only the first file's
  limits. Relay them to the user.
