# Summary

Page count, size, encryption, text layer, outline.

# Description

Summarise a PDF without loading its content: page count, file size, page sizes, whether
it is encrypted and what it permits, whether it has an outline, and whether it has a text
layer.

Call this first. It is the cheapest way to decide what to do next, and it answers the
question that changes everything else — a document with no text layer is a scan, so `search`
and `extract_text` will come back empty and `render_page` is the only way in.

`has_text_layer` is sampled over the first 20 pages, so `false` means "no text that far in".

`page_sizes` gives the **displayed** dimensions, and each entry carries the page
`rotation`. Read it before computing a box by hand: `clip` and `redact_regions` take
**unrotated** coordinates, so on a page with a non-zero rotation the width and height here
are not the axes those boxes are measured in. Boxes that come from `search` are already in
the right space and need no adjustment.

`encrypted` describes the **file**, not this call: it is `true` both for a file that needs a
password to open (`needs_password: true` — call again with `password`) and for one that
opens freely but restricts what may be done with it, which is the usual shape for a
published form. `permissions` names those restrictions (`copy`, `modify`, `assemble`, …);
they are advisory, honoured by most viewers and enforced by nothing but the password, so
treat a `false` as what the document asks for rather than as a wall. Tell the user when
they are about to act against one.

# Parameters

- `path` (string, required): the PDF to read.
- `password` (string or null, default null): the password, if the file needs one to open. Without
  it, such a file is reported with `needs_password: true`.
