# Summary

Write highlights, underlines and strike-throughs, with notes.

# Description

Write highlights, underlines and strike-throughs onto a copy — each able to carry a note.
Nothing is deleted and the text stays intact and selectable.

Each mark is `{"type": "highlight", "page": 1, "boxes": [[x0, y0, x1, y1]], "color":
"orange", "note": "why this matters"}`. `type` is `highlight`, `underline` or `strikeout`
and defaults to `highlight`; `color` and `note` are optional. A mark may carry `box`
instead of `boxes`. Other keys are an error, except a `search` hit's other keys, so a
hit can go in whole.

This tool does not find text. You give the position of each mark. Get it from `search`,
which returns one hit for each place the phrase occurs. Make one mark from each hit, with its
`page` and all its `boxes`. A phrase split over two lines has a box for each line. One mark
per hit gives one highlight. One mark per word gives one highlight per word.

Boxes measure from the **top-left**, y downward. The PDF format measures from the
bottom-left, so a box from a raw PDF read needs `y' = page_height - y` or it lands mirrored
— valid, on the page, no error, wrong line.

Pass every mark for the document in one call to avoid creating intermediate copies.

A mark **merges** with markup already on the page instead of stacking: same type and colour
over the same span is absorbed, a different colour takes the span over, and notes are
carried onto the survivor. Re-running a call is therefore safe. Merging covers only marks
**KlarPDF wrote** — one made in Acrobat, Edge or Preview is never absorbed or deleted, so a
mark laid over one is added beside it and `warnings` says so.

`color` takes a palette name — highlights are Yellow, Green, Blue, Pink, Orange; lines are
Red, Blue, Green, Black — or `[r, g, b]` floats in 0..1. A name outside the palette is an
error, not a silent default.

`klarpdf://docs/annotate` has the field contract and the review workflow.

# Parameters

- `path` (string, required): the PDF to mark up. It is never changed.
- `marks` (array of objects, required): the marks to write. The keys of a mark are in the
  description.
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
- `marks_requested` (integer): how many marks you passed.
- `pages_annotated` (array of integers): the pages touched, 1-based.
- `marks_added` (integer): the net change in annotation count. It differs from `marks_requested`
  whenever a mark merged into one already on the page, which is normal and not a failure —
  re-running the same call gives `marks_added: 0` and a file identical in content to the first
  run's, note included. **`marks_added` can also be negative**, and that is correct rather than a
  bug: a mark that bridges two existing same-colour marks absorbs both and leaves one where there
  were two, so a call requesting one mark reports `marks_added: -1`. Read it as "the net change in
  how many annotations the page carries", never as "how many marks were laid".
- `removed` (array of strings): the IDs of marks that were on the pages this call touched and are not
  there now, because this call joined them into another mark or a new colour covered them whole.
  The mark they became keeps the ID of the one that was first on the page. Empty when no mark went.
  An agent holding one of these IDs from an earlier read should drop it: it now matches no mark.
- `annotations` (array of objects): `get_annotations`' own output narrowed to **the spans this call
  touched**, read back off the written file rather than echoed from the request. So it shows the
  marks as they *are* — post-merge geometry, the colour actually stored, any note inherited from an
  absorbed mark — which is what you want before showing a person what you did. Boxes here can be fed
  to `render_page(clip=...)` to show them the pixels. It is deliberately **not** every mark on the
  pages touched: adding one mark to a page already holding eighty would otherwise return eighty-one,
  a reply bounded by the page's history rather than by your request.

  **Four kinds of entry can appear.** A mark this call *wrote*; a mark it *merged into* (same type
  and colour, absorbed); a mark it *trimmed*, where a new colour took over part of it, so its boxes
  changed and its ID did not; and a mark it *landed beside* — one at the same span that this call
  could not merge with because KlarPDF did not write it (`mine: false`). The last is included on
  purpose: if you have just laid a highlight over a reviewer's, their mark is exactly what you need
  to see, and it pairs with the `warnings` entry naming its author.

  Each one has:
  - `id` (string): the mark's ID, which stays the same when the mark is edited, saved or moved. See
    `klarpdf://docs/get_annotations`.
  - `page` (integer): the page, numbered from 1.
  - `type` (string): the kind of mark, such as `highlight`, `underline`, `strikeout`, or `text` for
    a sticky note.
  - `boxes` (array of arrays of numbers): one rectangle for each line the mark covers,
    `[x0, y0, x1, y1]` in unrotated page points from the top-left. See
    `klarpdf://docs/get_annotations`.
  - `snippet` (string): the text the boxes cover, cut to a window for reading.
  - `text_length` (integer): the full length of that text, in characters.
  - `color` (array of numbers or null): the colour as stored, or `null` when the mark has none. See
    `klarpdf://docs/get_annotations`.
  - `color_name` (string or null): the nearest palette name, or `null` when none is close. It is
    advisory.
  - `color_exact` (boolean): `true` only when the colour is one of the app's current swatches.
  - `note` (string): the note on the mark, or an empty string.
  - `shows` (string, sometimes): the words that the mark itself shows on the page, as a text box or a
    stamp does. Only when they are not the words of its `note`.
  - `author` (string): who wrote the mark, as the file records it, or an empty string.
  - `mine` (boolean): `true` when KlarPDF wrote the mark.
  - `editable` (boolean): `true` when the mark opens as an editable mark in the app.
  - `note_truncated` (boolean, sometimes): `true` when `note` was cut because it alone was too long
    for a reply. Only then.
  - `note_length` (integer, sometimes): the full length of the note, in characters. Only when
    `note_truncated` is `true`.
- `warnings` (array of strings, sometimes): there when the document's permissions ask readers not to
  annotate it (advisory, enforced by nothing — the marks are written, and the user should be told
  before the file is shared), or when a requested mark overlaps one this app did not write. Relay
  both.

# Reference

## The review workflow this is built for

Marking up a document is worth doing on its own, but the shape it was designed around is a handover:
an agent **proposes**, a person **disposes**, and the agent then acts only on what was approved.

1. Locate what matters (`search`, `extract_text`) and `annotate` it — perhaps in one colour for
   "certain" and another for "please check", with a `note` on each saying why.
2. The person opens the output in KlarPDF and reviews it there. Every mark this tool writes is an
   ordinary editable mark in the app: they can recolour it, extend it, delete it, or type a reply
   into its note. That review surface is better than anything a tool reply can be.
3. Read the reviewed file back with `get_annotations`, filter on what they left, and act.

Colour is the natural verdict channel, and it is **the reviewer's convention, never this tool's**.
Nothing here decides that orange means delete. If deletion is the outcome, filter `get_annotations`
and pass its entries to `mark_regions`. `apply_redactions` then removes what is under them, and checks
the result. There is no "redact what I highlighted" shortcut on purpose, because that step should be
one you took deliberately rather than one a colour triggered.

## Where the output appears, and when

The file at `out` materialises only when the call **finishes**: the write goes to a temporary file
in the output directory and is renamed into place at the end, so a crash cannot leave a
half-written PDF where you expect a good one. A caller polling `out` mid-call sees nothing and
should not read that as failure. Nothing is ever written over the input — `out` must be a new path
(or pass `overwrite: true` to replace an existing file that is not the input).

## Marking a phrase, not its words

Search for the whole phrase. `search` returns one hit for each place its words occur together.

Pass the boxes of **one** `search` hit as **one** mark. Marking a phrase word by word gives one mark
per word, and the words do not touch: `New` ends at x=184.49 while `York` begins at 187.54, a 3 pt
gap, so the merge leaves two marks where the reader sees one continuous phrase. A hit's own `boxes`
already covers the whole phrase, including across a line wrap.

## Which corner the coordinates start from

Boxes are measured from the **top-left** of the page, y increasing **downward**. The PDF format
itself measures from the bottom-left with y increasing upward, and so does almost every other PDF
library — the flip is PyMuPDF's, applied on the way in and out, and the file written is always
standard PDF.

Inside these tools it never matters: `search` → `annotate` → `get_annotations` → `mark_regions`
are one frame end to end, and boxes pass between them untouched. It matters at the seam with
anything that read the file directly. A box built against the PDF's own origin lands **mirrored
about the page's horizontal axis**: still valid, still on the page, no error raised — just the wrong
line. Convert with `y' = page_height - y` (`get_info` reports each page's height).

`get_annotations` reports `snippet` and `text_length` for every mark precisely so this is visible
rather than silent: if a mark's snippet is not the text you meant to mark, the box was wrong. On a
page with no text layer both come back empty, which is indistinguishable from a wrong box — the one
case this check cannot cover.

## Merging, in detail

`merge_markup` is the app's own function, so a mark written here and one drawn by hand **in
KlarPDF** resolve the same way. Against markup of the **same type** that the new boxes overlap:

* **Same colour** → absorbed. The old mark is dropped and its bars folded into the new one, so
  re-marking a marked span is a no-op and extending one grows it in place. A pass bridging two
  same-colour marks merges all three.
* **Different colour** → trimmed. The covered span is cut out of the old mark and the new colour
  takes it; a cut through the middle splits the old mark, leaving the parts you did not cover in
  their original colour.

Different types never interact: a highlight and an underline over the same words are two marks, as
they are in any PDF reader.

A merge can remove marks: two joined into one, or two covered whole by one new colour. The mark that
remains keeps the ID of the one that was first on the page, and the reply's `removed` lists the IDs
that went. A mark trimmed by a new colour keeps its ID. Boxes must genuinely **overlap** to merge — touching exactly does not,
and neither does a 0.01 pt intersection, though 0.5 pt does.

**Merging never crosses authorship.** A mark made in Acrobat, Edge, Preview or any other tool is
never absorbed and never trimmed, whatever its type or colour: a new mark over one is simply added
beside it, and the reply's `warnings` names the author whose mark you landed on. This is deliberate
and will not change — merging *deletes* a mark, and silently deleting a reviewer's annotation to
reattribute their span would be far worse than leaving a duplicate.

The consequence for the review workflow below: step 2 assumes the person reviews **in KlarPDF**,
where every mark this tool wrote is ordinary and editable. A reviewer working in Acrobat or Edge
produces marks the next `annotate` pass stacks against rather than merges with. Read them with
`get_annotations` — they are all reported, with `mine: false` — and decide what to do with them
yourself. A mark whose colour or note `edit_annotations` changed is KlarPDF's from then on, and
merges like any mark KlarPDF wrote.

**On a page with no text layer, merging works on plain geometry.** Two overlapping marks become the
single box *enclosing* both, which on a scan paints corners that were in neither. On a text page
this is invisible because the bars follow the lines; on a scan there is no such structure to follow.
The resulting box is in the reply, so nothing is hidden.

**Notes are never lost to a merge.** An absorbed mark's note is carried onto the survivor, joined
with a blank line when several arrive. A note you pass in this call joins them rather than replacing
them, and a note **already present on the mark is not added again** — so re-running a call leaves
the note reading once, not twice. (Matching is on the whole note as a blank-line-separated segment,
so a note that itself contains a blank line is ambiguous under that encoding and can still
duplicate.) The rule is that only deleting a mark deletes its note.

## Notes are a field of their mark, not an object

A note is the annotation's PDF `/Contents`, which is how Acrobat, Preview and Edge all store a
comment on a highlight — so a note written here shows up as a comment in those readers too, and a
comment written in them is readable by `get_annotations`. There is no standalone sticky note in this
tool: pass `note` with no `type` and it creates a highlight to carry it, which is what the app does
when a note is dropped on unmarked text.

Note text is **not** body text: `extract_text` does not return it. `search` and the app's find bar find it,
and label it `Comment`.

## What is not here

Ink, lines, rectangles, ellipses and text boxes are drawing rather than markup, take different
geometry, and are not written by this tool. Neither is changing an annotation that already exists —
recolouring one, deleting one, or changing the note on a mark someone else made. `annotate` adds
marks; `edit_annotations` changes them, by the `id` `get_annotations` reports.
