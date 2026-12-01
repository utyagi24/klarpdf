# Summary

Destructively remove regions, verified.

# Description

**Destructively** remove rectangular regions and write a verified copy.

`regions` is a list of `{"page": 1, "box": [x0, y0, x1, y1]}` in page points — the same
coordinate space `search` and `get_form_fields` report boxes in. A region may carry
`boxes` (a list) instead of `box`, which is the shape a `search` hit already has, so a hit
can be handed straight back as one region without being taken apart. Use this when you know
*where* rather than *what*: a signature block, a letterhead, a photo, a table cell.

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
