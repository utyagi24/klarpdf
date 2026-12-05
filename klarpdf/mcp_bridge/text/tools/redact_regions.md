# Summary

Destructively remove regions, verified.

# Description

**Destructively** remove rectangular regions and write a verified copy.

`regions` is a list of `{"page": 1, "box": [x0, y0, x1, y1]}` in page points — the same
coordinate space `search` and `get_form_fields` report boxes in. A region may carry
`boxes` (a list) instead of `box`, which is the shape a `search` hit already has, so a hit
can be handed straight back as one region without being taken apart. Any other key is an
error, except the other keys of a `search` hit or a `get_annotations` entry, which can go in
whole. Use this when you know *where* rather than *what*: a signature block, a letterhead, a
photo, a table cell.

A box wholly off the page is an error, unless text lies under it. A box may reach outside
the part of the page a viewer shows: what lies there is removed and checked too. See
`klarpdf://docs/redact_regions`.

Content is physically deleted, the written file is re-read and verified (PyMuPDF, plus
Poppler when installed), and the output is deleted if anything survives. Images and vector
graphics under a box are removed too — but only text can be verified, so a region over a
scanned image comes back with an empty `verified_text`.

There is no `residual_matches` here, and the difference is worth knowing: `redact_text` can
re-run its own query against the output to prove it covered every occurrence, while a
region redaction has no query to re-run. You said *where*, so the boxes are the whole of
the request — and the check confirms those boxes are empty, nothing wider.

So read `verified_text`: it lists what actually came out of the boxes, which is often more
than you aimed at — a rectangle over a name may take the address under it too. If you are
removing **PII rather than blanking an area**, search those strings before you send the
file on, or use `redact_text`, which proves it removed every occurrence rather than every
occurrence *here*.

# Parameters

- `path` (string, required): the PDF to redact. It is never changed.
- `regions` (array of objects, required): the areas to remove, each
  `{"page": 1, "box": [x0, y0, x1, y1]}` in page points. A region may carry `boxes`, a list, instead
  of `box`.
- `out` (string, required): where to write the redacted copy.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the redacted copy.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `verified_text` (object of arrays of strings): for each page that had boxes, the text the boxes
  covered, now checked to be gone. The page number is the key, as text. It is empty for a scanned
  page, which has no text to check.
- `verified_with` (array of strings): the engines that checked the output: PyMuPDF, and Poppler when
  it is installed.
- `cross_engine_verified` (boolean): `true` when Poppler, a second engine, also checked the output.
- `verification_note` (string): what the check covered, in a sentence.
- `regions` (integer): how many regions were passed.
- `pages_redacted` (array of integers): the pages where boxes landed, numbered from 1.
- `images_recoded` (array of objects, sometimes): each image under a box that had to be stored
  again, losslessly. It can make the file larger. Only when it happened. Each one has:
  - `page` (integer): the page, numbered from 1.
  - `from` (string): how the image was stored before, as a PDF filter name such as `DCTDecode`.
  - `to` (string): how it is stored now, such as `FlateDecode`.
  - `bytes_before` (integer): the image's size before, in bytes.
  - `bytes_after` (integer): its size now, in bytes.
- `warnings` (array of strings, sometimes): how much larger the file grew from the images stored
  again, with `images_recoded`.

# Reference

## Boxes outside the part of the page a viewer shows

A page can show only part of itself. The rest still holds what was drawn there, and other programs
read text from it. A box may reach into that part: what lies there is removed, and the check after
the redaction reads it too. A page can also draw text beyond its edge, and `search` finds it there.
So a box wholly off the page is accepted when text lies under it, and refused when nothing does. A
`search` hit for such text can go in whole.
