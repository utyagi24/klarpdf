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
Text a viewer does not show counts too. `extract_text` lists text that is cut off or outside the
page in `hidden_text`.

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

# Reply

- `path` (string): the full path of the PDF.
- `pages` (integer, sometimes): how many pages it has. Only when the file opened.
- `size_bytes` (integer): the file's size, in bytes.
- `encrypted` (boolean): `true` when the file is encrypted: when it needs a password to open, or
  when it opens freely and restricts what may be done with it.
- `encryption` (string or null, sometimes): how the file is encrypted, as it names it, or `null`
  when it is not. Only when the file opened.
- `needs_password` (boolean): `true` when the file needs a password to open and the right one was
  not given. The reply then has only `path`, `size_bytes`, `encrypted` and this field.
- `permissions` (object of booleans, sometimes): what the file allows, such as `copy`, `modify` and
  `assemble`, each `true` or `false`, as the file says, whichever password was given. They are
  advisory: nothing but the password enforces them. Only when the file opened.
- `has_text_layer` (boolean, sometimes): `true` when one of the first 20 pages has text, whether a
  viewer shows it or not. `false` means a scan, or no text that far in. Only when the file opened.
- `first_page_with_text` (integer or null, sometimes): the first page with text, shown or not,
  numbered from 1, or `null` when the first 20 pages have none. Only when the file opened.
- `has_outline` (boolean, sometimes): `true` when the document has bookmarks. Only when the file
  opened.
- `title` (string or null, sometimes): the title in the document's properties, or `null`. Only when
  the file opened.
- `author` (string or null, sometimes): the author in the document's properties, or `null`. Only
  when the file opened.
- `page_sizes` (array of objects, sometimes): one entry for each different page size, with the pages
  that have it. Only when the file opened. Each one has:
  - `width_pt` (number): the width as displayed, in points.
  - `height_pt` (number): the height as displayed, in points.
  - `rotation` (integer): the page's rotation, in degrees. When it is not 0, `clip` and
    `redact_regions` measure the unrotated page, so this width and height are not their axes.
  - `pages` (array of integers): the pages with this size and rotation, numbered from 1.
