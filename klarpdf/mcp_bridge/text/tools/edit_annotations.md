# Summary

Delete, recolour or re-note marks a document already carries.

# Description

Change marks a document already carries, whoever made them, and write the result to a new
file. Name each mark by the `id` that `get_annotations` reports. Pass every edit for the
document in one call.

Each edit is one mark: `{"id": "…", "delete": true}` or `{"id": "…", "color": "green",
"note": "approved"}`.

- `delete` removes the mark, of any type, and the notes that answer it. The marks around it stay.
- `color` and `note` change a highlight, underline or strikeout. `color` takes a palette name
  (highlights: Yellow, Green, Blue, Pink, Orange; lines: Red, Blue, Green, Black) or
  `[r, g, b]` in 0..1. `note` replaces the note; `""` removes it.

Marks from other programs take the same edits. A new colour or note makes such a mark
KlarPDF's: it is drawn again, and its author becomes KlarPDF. Anything KlarPDF cannot hold,
such as transparency, is then lost. The edit is still made, and the reply's `losses` lists
what each mark lost: tell the user. The input file is never changed.

Every other kind of mark can only be deleted: a sticky note, a pen stroke, a line, a shape, a
text box. `get_annotations` shows some of them with `editable: true`, which is about the app,
not this tool.

A mark keeps its `id` through every change here, so one read serves several calls.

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
- `deleted` (array of strings): the IDs of the marks this call deleted: first those you named, then the
  notes that went because they answered one of them.
- `changed` (array of strings): the IDs of the marks this call gave a new colour or note, in the
  order of the edits. Each keeps its ID. The tool checked that each one is in the written file.
- `adopted` (array of strings): the IDs of other programs' marks that this call made KlarPDF's,
  because it gave them a new colour or note. Each keeps its ID, and its author is now KlarPDF.
- `losses` (array of objects): one entry for each of those marks that lost something KlarPDF
  cannot hold. Empty when nothing was lost. Tell the user what is here. Each one has:
  - `id` (string): the mark's ID.
  - `lost` (array of strings): what it lost, in plain words. See *What a mark from another program
    can lose* below.
- `warnings` (array of strings, sometimes): there when the document's permissions ask readers not to
  annotate it. That request is advisory and the edits were made; tell the user before the file is
  shared.

# Reference

## The keys of an edit

An edit is an object with `id` and either `delete` or at least one of `color` and `note`. Any key
not listed here is refused, so a misspelt `colour` is an error rather than a change that silently
does nothing.

- `id` (string, required): the mark's ID, from `get_annotations`.
- `page` (integer, optional): the page the mark is on, numbered from 1. Needed only when one ID is
  on two pages. When it is given, only that page is searched.
- `delete` (boolean, optional): `true` removes the mark. A deletion takes no other change.
- `color` (string or array of numbers, optional): the new colour of a highlight, underline or
  strikeout. A palette name for its type, or `[r, g, b]` in 0..1. A name outside the type's palette
  is an error, not a default.
- `note` (string, optional): the new note of a highlight, underline or strikeout. It **replaces**
  the note; `""` removes it. To add to a note, read it with `get_annotations` and send the old text
  with the new. `annotate` joins notes instead, because there a mark may merge with another that
  already has one.

## What each change does

**Deleting** removes the mark, and every note that somebody wrote as an answer to it, also an answer to
such an answer. `deleted` lists them all. Every other mark on the page stays as it was, with its ID, its
colour and its note. A mark from another program is deleted the same way as one of KlarPDF's. An answer
that gets a new colour or note in the same call stays, as a mark of its own.

**Changing a colour or a note** keeps the mark where it is and keeps its ID. It does not merge the
mark with another of the same colour that it now touches: an edit changes one mark, and only
`annotate` merges.

**A mark from another program** is left as it is until an edit gives it a new colour or note.
Deleting it does not change that. A new colour or note makes it an ordinary KlarPDF mark, as
double-clicking it in the app does, because KlarPDF can only change a mark it holds. The file holds
KlarPDF's mark in its place, with the same ID, so the ID read before the call still names it. Its
`author` becomes KlarPDF, and it is drawn above the marks other programs left on the page. From then
on, `annotate` merges with it like any mark KlarPDF wrote. The reply lists it in `adopted`.

Only highlights, underlines and strikeouts take a new colour or note here. Every other kind can only
be deleted: a pen stroke, a line, a shape, a text box, a sticky note, a squiggly underline, a stamp.
That holds even where `get_annotations` reports `editable: true`. That field says whether the app
can edit the mark, and the app can change more kinds than this tool.

## What a mark from another program can lose

A new colour or note draws the mark again from what KlarPDF holds of it, so a feature it cannot hold
is dropped. The edit is still made: this tool never changes its input file, so nothing is lost for
good, and the user can go back to the input. The reply's `losses` lists each mark that lost
something, and what, in these words:

- `rich text formatting`: the formatting of the mark's note, when it is given a new colour only.
- `its reply thread`, on a mark that answers another.
- `its dashed border`.
- `its cloud-shaped edge`.
- `its printing-ink colour (it will become the screen colour it is drawn in)`, when it is given a
  new note only.
- `its lack of colour (it will become …)`, when a mark with no colour is given a new note only. It
  gets the default colour for its type.
- `its transparency`.

What the edit itself replaces is not listed. A new colour replaces a missing or printing-ink colour,
and a new note replaces the old note's formatting.

The app shows the same words as a warning, with Yes and Cancel, when a person double-clicks such a
mark.

## IDs

A mark keeps its ID through every change here. So the IDs from one `get_annotations` call serve for
several edits in a row, each on the file the last one wrote. See `klarpdf://docs/get_annotations`
for how IDs are made, and for the few times an ID changes.

An ID that matches no mark is refused, and the error says so. That means the mark was deleted, or
was a highlight joined into another one by `annotate`. An ID never comes to name a different mark.

One ID can be on two pages, in a file another program assembled from copies of one page. Then the
edit is refused and the error lists the pages. Add `page` to say which. Two edits may name the same
ID only when each names a different page.

## Seeing the result

The reply does not send the changed marks back, because they are what the edits asked for. It lists
their IDs in `changed` and `deleted`. What an edit cannot predict has its own fields: `adopted` and
`losses`. To show the user the marks, read `out` with `get_annotations`.

Before it replies, the tool reads the written file and checks that every changed mark is there
under its ID. If one is not, the file is removed and the call fails.

## All or nothing

Every edit is checked before any is made. If any is refused, nothing is written, and the error lists
every refused edit with its number in the list, its ID and the reason. So a call with ten edits
reports all three that cannot be made, not only the first. A loss is not a refusal: it is reported
in `losses`, and the edit is made.
