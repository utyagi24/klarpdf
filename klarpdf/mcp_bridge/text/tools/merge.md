# Summary

Concatenate several PDFs into one.

# Description

Concatenate two or more PDFs into one, in the order given.

Form fields with colliding names are renamed rather than dropped, so merging two documents
that both have a field called `name` leaves you with two working fields.

`merge` takes no password. A file that needs one to open is refused, and the error says how
to make a copy without the password to merge instead. The output opens without a password. It has
every limit on printing, copying or changes that any of the files has, and keeps the owner
password of a file whose limits are all of them.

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
