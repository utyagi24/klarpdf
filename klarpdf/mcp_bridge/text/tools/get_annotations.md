# Summary

List every annotation, with notes, colours and boxes.

# Description

List the annotations a document carries — highlights, underlines, strike-throughs, sticky
notes, shapes, text boxes — with their `note` text, colour and position.

Reads **everyone's** marks, not just this app's. `mine` says whether KlarPDF wrote a mark;
`editable` whether it opens as an editable mark in the app rather than being displayed
as-is. Use it to read a colleague's review, or to check your own `annotate` call landed.

`boxes` is in the same **unrotated page-point** space `search` reports and `mark_regions`
consumes, so a filtered list goes straight into a redaction untouched — read, filter on
`color_name`, pass the survivors to `mark_regions`. A mark spanning two lines has one box
per line, all of them its own. Coordinates run from the **top-left**, y downward; the PDF
format measures from the bottom-left, so a box from a raw PDF read needs
`y' = page_height - y`. `snippet` and `text_length` give the text each mark covers.

`color_name` is the nearest palette name, or `null` when none is close, and is advisory;
`color_exact` is `true` only when
the colour *is* a palette swatch, which a KlarPDF mark carries and an Acrobat one usually
does not. Filter on colour, then show the user what you matched.

**This reply paginates.** It is bounded by a mark count *and* a character budget, so it can
stop short even within one page. When `more_available` is `true`, call again with `offset`
set to this reply's `offset + count` until it is `false`; `total_annotations` is how many
are in scope. Narrowing `pages` does **not** help when one page holds them all. A filtered
first batch is an incomplete answer that looks complete — never report "everything in
orange" from a reply whose `more_available` is `true`.

Form fields are not listed here — `get_form_fields` reports those.
`klarpdf://docs/get_annotations` has the field contract.

# Parameters

- `path` (string, required): the PDF to read.
- `pages` (array of integers or null, default null): the pages to read, numbered from 1. Leave it
  out for every page.
- `password` (string or null, default null): the password, if the file needs one to open.
- `offset` (integer, default 0): where this reply starts in the full list. For the next part of a
  long reply, pass that reply's `offset + count`.

# Reply

- `count` (integer): how many marks this reply holds. See *Reading the whole document: `offset` and
  `more_available`* below.
- `total_annotations` (integer): how many marks are in scope in all, whatever came back.
- `offset` (integer): where this reply starts in the full list, counted from 0.
- `annotations` (array of objects): the marks, in page order, then each page's own order. Each one
  has:
  - `id` (string): the mark's ID. It stays the same when the mark is edited, saved or moved. See
    *`id`* below.
  - `page` (integer): the page, numbered from 1.
  - `type` (string): the kind of mark, such as `highlight`, `underline`, `strikeout`, or `text` for
    a sticky note.
  - `boxes` (array of arrays of numbers): one rectangle for each line the mark covers,
    `[x0, y0, x1, y1]` in unrotated page points from the top-left. See *`boxes` and the redaction
    hand-off* below.
  - `snippet` (string): the text the boxes cover, cut to a window for reading. See *`snippet` and
    `text_length`* below.
  - `text_length` (integer): the full length of that text, in characters.
  - `color` (array of numbers or null): the colour as stored, or `null` when the mark has none. See
    *Colour* below.
  - `color_name` (string or null): the nearest palette name, or `null` when none is close. It is
    advisory.
  - `color_exact` (boolean): `true` only when the colour is one of the app's current swatches.
  - `note` (string): the note on the mark, or an empty string. See *`note`* below.
  - `shows` (string, sometimes): the words that a text box, a stamp or another mark itself shows on the
    page. Only when they are not the words of its `note`. See *`snippet` and `text_length`* below.
  - `author` (string): who wrote the mark, as the file records it, or an empty string.
  - `mine` (boolean): `true` when KlarPDF wrote the mark. See *Every mark, not just this app's*
    below.
  - `editable` (boolean): `true` when the mark opens as an editable mark in the app. It does not say
    what `edit_annotations` can change: see *Every mark, not just this app's* below.
  - `note_truncated` (boolean, sometimes): `true` when `note` was cut because it alone was too long
    for a reply. Only then. See *Reading the whole document: `offset` and `more_available`* below.
  - `note_length` (integer, sometimes): the full length of the note, in characters. Only when
    `note_truncated` is `true`.
- `pages_scanned` (array of integers): the pages that were read, numbered from 1.
- `source` (string): the full path of the PDF that was read.
- `more_available` (boolean): `true` when the full list has more than this reply holds. Call again
  with `offset` set to this reply's `offset + count`, until it is `false`.
- `warnings` (array of strings, sometimes): a reminder to call again for the rest. Only when
  `more_available` is `true`.

# Reference

## Every mark, not just this app's

The listing walks the page's real annotations rather than only the ones the model can redraw, which
matters more than it sounds. A reviewer working in Acrobat or Edge may leave their comments as
**sticky notes** rather than as notes on highlights; those are a type this app displays but cannot
edit, and a listing built on what is editable would have skipped them silently. If someone wrote it
on the page, it is in this list.

Two flags separate the cases, and they differ in both directions:

* **`mine`** — KlarPDF wrote this mark: its author tag says so, or the sign that `mark_text` and
  `mark_regions` give each mark.
* **`editable`** — the mark round-trips as an editable object in the app. A foreign highlight is
  `editable: true, mine: false`: the app adopts it when you double-click it. A sticky note is
  `false` on both — displayed, movable, deletable, but not editable in place.

`editable` is about the app. `edit_annotations` can delete any mark listed here, but gives a new
colour or note only to a highlight, underline or strikeout. A rectangle can be `editable: true` and
still be refused a new colour by that tool.

Form-field widgets are excluded; `get_form_fields` reports those properly, with values and states.
Link rectangles are not annotations here either.

## `id`

Every mark has an ID, and it stays the same while the mark does. Editing a mark's colour or note,
moving it in the app, saving the file and opening it again all keep it. So an ID read once can be
used for several edits in a row, on the file each edit writes.

* **A mark KlarPDF made** has an ID written into the file when it was saved. A copy made in
  KlarPDF gets a new one: a pasted mark, and every mark on a duplicated, pasted or merged page,
  including marks from other programs.
* **A mark from another program** keeps the name that program gave it, such as
  `4383abe1-a826-4d4c-8981-23cc2eede812` from Edge or Acrobat.
* **A mark with no usable name** gets a code computed from its type, box, note, author, colours and
  dates, such as `c-1f0e9a7b3c5d2e8f4a6b`. Reading it does not change the file, and every read gives
  the same code. Two marks identical in all of these on one page end in `-1` and `-2`. If the mark
  is later changed, the file that change writes keeps the code.

When a highlight is joined with another of the same colour, the joined mark keeps the ID of the one
that was on the page first. The other ID then matches no mark, and `annotate`'s reply lists it in
`removed`. An ID that matches no mark always
means the mark is gone or was joined into another. It never means some other mark now has it.

An ID is unique on its page. Two pages show the same ID only in a file that arrived that way:
another program assembled it from copies of one page, or it holds identical marks with no name on
two pages.

`edit_annotations` takes these IDs to delete, recolour or re-note a mark. An edit whose ID is
on two pages must also name the page.

## Reading the whole document: `offset` and `more_available`

This is the one tool here that **paginates**, and it needs to be, because the usual advice does not
apply. Every other capped tool answers truncation with *narrow the request* — `search` says tighten
the query, `export_images` says list the directory. There is no query to tighten here: the marks are
simply on the page, so the only lever is `pages`, and it fails precisely in the case that overflows,
where one dense page carries four hundred marks and cannot be narrowed at all.

So the reply is bounded by a mark count **and** a character budget — a mark's JSON runs 213-613
characters depending on its note, so a count alone does not bound the size — and whole marks are
dropped rather than trimmed:

* **`total_annotations`** — how many marks are in scope in total, whatever came back. Read it first:
  it tells you how many rounds to expect before you start.
* **`count`** / **`offset`** — how many this reply holds, and where it started.
* **`more_available`** — `true` when marks were left behind. Call again with
  `offset = offset + count` and keep going until it is `false`.

**One exception to "whole marks, never trimmed": a note long enough to blow the whole budget on its
own.** A mark is never dropped for being too big — a batch that returned nothing while saying more
was available would page forever — so instead that mark's **note** is cut, and only its note.
Everything you filter on (`boxes`, `color`, `color_name`, `page`, `type`, `snippet`, the flags) is
small, bounded and comes through intact. Such a mark carries **`note_truncated: true`** and
**`note_length`**, the original character count, so the reply says plainly that there is more text
and how much. Nothing else in the listing is affected.

The order is stable across calls (page order, then each page's own annotation order), and no write
tool can change the file underneath you — every one of them writes to a *new* path — so a plain
integer offset is safe here in a way it usually is not. No cursor, no snapshot, no staleness.

**The risk this trades for, and it is on you:** a truncated reply looks exactly like a complete one
once you have filtered it. If you are collecting "everything highlighted in orange" across a
document and you stop at the first batch, you have an incomplete answer that reads as total. Never
report a filtered result from a reply whose `more_available` is `true`.

## `boxes` and the redaction hand-off

`boxes` is in **unrotated page points** — the same space `search` reports hits in and
`mark_regions` and `clip` consume — at every page rotation. So a filtered list goes straight on:

    get_annotations → keep the ones you want → mark_regions([entry, …]) → apply_redactions

Text markup and redaction marks carry **one box per line** they cover, so a highlight over a phrase that
wraps has two, and both belong to that one mark. Pass all of a mark's boxes or you will redact half of
it. An entry can go into `mark_regions` just as it is. For types with no line geometry — a sticky note, a rectangle, a text box — `boxes` is the single
annotation rectangle.

The boxes come from the annotation's quad points, not its `/Rect`, which is padded a few points
wider on every side; using the rect would silently over-cover a redaction built from it.

Coordinates are measured from the **top-left**, y downward — see `klarpdf://docs/annotate` for the
conversion and for why a box from another library lands mirrored.

## `snippet` and `text_length`

The text each mark's own boxes actually cover. `snippet` is windowed for reading, the way a `search`
hit's is; `text_length` is the full character count, unwindowed, so a box that looks plausible but
covers three paragraphs still stands out.

They are not a text box's or a stamp's own words. Those are in `note`, or in `shows` when the page
shows other words than the note holds. A stamp can show `RECEIVED` while its note is `Approved`.

They are here to make a wrong box **self-revealing**: if a mark's snippet is not the text you meant,
the coordinates were wrong, whatever produced them. On a page with no text layer both come back
empty — which is indistinguishable from a wrong box, and the one case this cannot catch.

## Colour

* **`color`** is the colour as stored, `null` for an annotation that carries none: three values
  for RGB, one for grey, or four for CMYK (printing ink), which another program may write.
* **`color_name`** is the nearest palette name and is **advisory** — near enough to be useful for
  filtering, never a claim about what was intended. It is `null` when nothing is close, rather than
  a misleading guess. Nearness is judged perceptually (luma-weighted), not by raw RGB distance, so
  another tool's default yellow is named `Yellow` rather than being pulled toward `Orange` by a
  difference the eye reads as paleness rather than hue. A grey or CMYK colour is named as the RGB
  KlarPDF draws it in.
* **`color_exact`** is `true` only when the colour *is* one of the app's **current** swatches, so
  it is always `false` for grey or CMYK, which the app never writes. It is
  a fact about the stored value, not about who wrote the mark: a mark picked from KlarPDF's palette
  today is exact, one from Acrobat generally is not — but so is a KlarPDF mark written under an
  **older swatch set**, which reads `mine: true, color_exact: false`. Read it as "this is a palette
  colour I can match by name", never as "a human chose this from a menu".

**The two palettes are not one palette.** Highlights are Yellow, Green, Blue, Pink, Orange; lines
(underline and strikeout) are Red, Blue, Green, Black — and the shared names are **different
colours**: a highlight Blue is a pale wash, a line Blue is a saturated ink, and they sit further
apart than any two swatches within either set. So filtering `color_name == "Blue"` across mixed mark
types collects two visibly different colours. Filter on `type` as well when the distinction matters.

Filter on colour when the workflow assigned it a meaning, and show the user what matched before
acting on it — the meaning is theirs, and this tool has no opinion about it.

## `note`

The annotation's `/Contents`, empty string when there is none. This is the same field the app's note
editor writes and the same one Acrobat and Preview use for a comment on a highlight, so a review
done in any of them reads back here.
