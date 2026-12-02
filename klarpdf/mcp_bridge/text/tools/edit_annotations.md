# Summary

Delete, recolour, re-note or adopt marks a document already carries.

# Description

Change marks a document already carries, whoever made them, and write the result to a new
file. Name each mark by the `id` that `get_annotations` reports. Pass every edit for the
document in one call.

Each edit is one mark: `{"id": "…", "delete": true}`, `{"id": "…", "color": "green", "note":
"approved"}` or `{"id": "…", "adopt": true}`.

- `delete` removes the mark, of any type. The marks around it stay as they were.
- `color` and `note` change a highlight, underline or strikeout. `color` takes a palette name
  (highlights: Yellow, Green, Blue, Pink, Orange; lines: Red, Blue, Green, Black) or
  `[r, g, b]` in 0..1. `note` replaces the note; `""` removes it.
- `adopt` makes another program's mark KlarPDF's, so the app can edit it and `annotate`
  merges with it. Changing another program's mark adopts it too. A sticky note cannot be
  adopted, only deleted.

A mark keeps its `id` through every change here, so one read serves several calls.

Adopting draws the mark again, so anything KlarPDF cannot hold, such as transparency, would
be lost. Then the call is refused and the error lists what. To go ahead, add
`"accept_loss": true` to that edit; the reply's `losses` says what went.

An `id` that matches no mark is an error, never a different mark. If one `id` is on two
pages, add `"page"` to the edit to say which. Any other key in an edit is an error.

If any edit is refused, no file is written.

`klarpdf://docs/edit_annotations` has the details.

# Parameters

- `path` (string, required): the PDF whose marks to change. It is never changed.
- `edits` (array of objects, required): the changes, one object for each mark. The keys of an edit
  are in the description, and in full under *The keys of an edit* below.
- `out` (string, required): where to write the new PDF.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the new PDF.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `deleted` (array of strings): the IDs of the marks this call deleted.
- `adopted` (array of strings): the IDs of other programs' marks that this call made KlarPDF's.
  Each keeps its ID.
- `losses` (array of objects): one entry for each adopted mark that lost something, which happens
  only with `accept_loss`. Empty otherwise. Each one has:
  - `id` (string): the mark's ID.
  - `lost` (array of strings): what it lost, in the words the refusal used.
- `annotations` (array of objects): every mark this call named and did not delete, read back from
  the written file, in page order. Each one is in `get_annotations`' form. See
  `klarpdf://docs/get_annotations` for what each field means.
  - `id` (string): the mark's ID, the same as before the call.
  - `page` (integer): the page, numbered from 1.
  - `type` (string): the kind of mark, such as `highlight`.
  - `boxes` (array of arrays of numbers): one rectangle for each line the mark covers,
    `[x0, y0, x1, y1]` in unrotated page points from the top-left.
  - `snippet` (string): the text the boxes cover, cut to a window for reading.
  - `text_length` (integer): the full length of that text, in characters.
  - `color` (array of numbers or null): the colour as stored, or `null` when the mark has none.
  - `color_name` (string or null): the nearest palette name, or `null` when none is close. It is
    advisory.
  - `color_exact` (boolean): `true` only when the colour is one of the app's current swatches.
  - `note` (string): the note on the mark, or an empty string.
  - `author` (string): who wrote the mark, as the file records it. After an adoption it is
    KlarPDF's.
  - `mine` (boolean): `true` when KlarPDF wrote the mark. Every adopted mark has `true`.
  - `editable` (boolean): `true` when the mark opens as an editable mark in the app.
  - `note_truncated` (boolean, sometimes): `true` when `note` was cut because it alone was too long
    for a reply. Only then.
  - `note_length` (integer, sometimes): the full length of the note, in characters. Only when
    `note_truncated` is `true`.
- `warnings` (array of strings, sometimes): there when the document's permissions ask readers not to
  annotate it. That request is advisory and the edits were made; tell the user before the file is
  shared.

# Reference

## The keys of an edit

An edit is an object with `id` and at least one of `delete`, `adopt`, `color` and `note`. Any key
not listed here is refused, so a misspelt `colour` is an error rather than a change that silently
does nothing.

- `id` (string, required): the mark's ID, from `get_annotations`.
- `page` (integer, optional): the page the mark is on, numbered from 1. Needed only when one ID is
  on two pages. When it is given, only that page is searched.
- `delete` (boolean, optional): `true` removes the mark. A deletion takes no other change.
- `adopt` (boolean, optional): `true` makes another program's mark KlarPDF's. On a mark KlarPDF
  already wrote it changes nothing.
- `color` (string or array of numbers, optional): the new colour of a highlight, underline or
  strikeout. A palette name for its type, or `[r, g, b]` in 0..1. A name outside the type's palette
  is an error, not a default.
- `note` (string, optional): the new note of a highlight, underline or strikeout. It **replaces**
  the note; `""` removes it. To add to a note, read it with `get_annotations` and send the old text
  with the new. `annotate` joins notes instead, because there a mark may merge with another that
  already has one.
- `accept_loss` (boolean, optional): `true` lets an adoption go ahead when it would lose something.

## What each change does

**Deleting** removes the one mark. Every other mark on the page stays as it was, with its ID, its
colour and its note. A mark from another program is deleted the same way as one of KlarPDF's.

**Changing a colour or a note** keeps the mark where it is and keeps its ID. It does not merge the
mark with another of the same colour that it now touches: an edit changes one mark, and only
`annotate` merges.

**Adopting** makes another program's mark an ordinary KlarPDF mark, as double-clicking it in the app
does. The file holds KlarPDF's mark in its place, with the same ID, so the ID read before the call
still names it. From then on, `annotate` merges with it like any mark KlarPDF wrote, and the app can
change it. Its `author` becomes KlarPDF's, and it is drawn above the marks other programs left on the
page. Changing the colour or the note of another program's mark adopts it, because KlarPDF can only
change a mark it holds.

KlarPDF can adopt highlights, underlines, strikeouts, pen strokes, lines, rectangles, ellipses and
text boxes: the marks `get_annotations` reports with `editable: true`. A sticky note, a squiggly
underline, a stamp from another program and the other kinds can only be deleted. Only highlights,
underlines and strikeouts take a new colour or note here.

## When adopting would lose something

Adopting draws the mark again from what KlarPDF holds of it, so a feature it cannot hold is dropped.
The things that can be lost, in the words the refusal uses:

- `rich text formatting`: the formatting of a note, or of a text box's text.
- `its callout line`, on a text box drawn as a callout.
- `its reply thread`, on a mark that answers another.
- `its comment`, on a pen stroke, line or shape, which KlarPDF's marks of those kinds cannot carry.
- `its dashed border`, on any kind but a pen stroke, line or shape. Those keep their dashes, and
  lose only `its dash spacing` when it differs from KlarPDF's.
- `its cloud-shaped edge`.
- `its printing-ink colour`: a CMYK colour becomes the screen colour it is drawn in.
- `its lack of colour`: a highlight, underline, strikeout, pen stroke or line with no colour gets the
  default colour for its type.
- `its transparency`, on any kind but a pen stroke, line or shape.
- `its font`, on a text box set in a font other than Helvetica, Times or Courier.
- `its separate border colour`, on a text box.

When an adoption would lose any of these, the call is refused, nothing is written, and the error
says which mark and what. Send the call again with `"accept_loss": true` in that edit to go ahead.
Then the reply's `losses` lists the mark and what it lost. This is the warning the app shows before
an adoption, with its Yes and Cancel buttons, given as a refusal.

A new colour or note in the same edit is not a loss. Recolouring a mark that had no colour, or a
printing-ink colour, loses nothing, and neither does giving a new note to a mark whose old note had
formatting. Those edits are not refused for it.

## IDs

A mark keeps its ID through every change here. So the IDs from one `get_annotations` call serve for
several edits in a row, each on the file the last one wrote. See `klarpdf://docs/get_annotations`
for how IDs are made, and for the few times an ID changes.

An ID that matches no mark is refused, and the error says so. That means the mark was deleted, or
was a highlight joined into another one by `annotate`. An ID never comes to name a different mark.

One ID can be on two pages, in a file another program assembled from copies of one page. Then the
edit is refused and the error lists the pages. Add `page` to say which. Two edits may name the same
ID only when each names a different page.

## All or nothing

Every edit is checked before any is made. If any is refused, nothing is written, and the error lists
every refused edit with its number in the list, its ID and the reason. So a call with ten edits
reports all three that would lose something, not only the first.
