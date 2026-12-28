# Summary

Bake annotations and fields into page content.

# Description

Write a copy with annotations and form fields baked into the page content.

The text layer survives; what goes away is the ability to edit or un-fill any of it. Use it
for a final copy — a filled form nobody can change back.

A file with redaction marks that are not applied is refused. Flattening them would only draw their
outlines on the page, and the words under them would stay. Use `apply_redactions` first.

# Parameters

- `path` (string, required): the PDF to flatten. It is never changed.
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
- `flattened` (boolean): always `true`.
