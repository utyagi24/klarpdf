# Summary

Mark areas of the page for redaction, in a copy.

# Description

Put a redaction mark on areas of the page, in a copy of the PDF: the **marked copy**.

**Nothing is removed yet.** Each mark is a red outline, and everything under it can still be seen.
`apply_redactions` then removes what is under the marks: text, pictures, drawings, comments and form
fields. Never give anyone a marked copy as the redacted file.

Use this when you know *where* and not *what*: a signature, a photo, a letterhead, a word in a scan.
For words, use `mark_text`, which finds them all.

`regions` is a list of `{"page": 1, "box": [x0, y0, x1, y1]}`, in page points from the top left. A
region can have several `boxes` instead. **What another tool gave can go in just as it is**: a hit
of `search`, a report of `mark_text`, or an entry of `get_annotations`, `get_form_fields`,
`get_links` or `get_pictures`.

Each region is one mark. In the reply, `text` has the words that show under it: often more than you
aimed at. A picture goes as a whole only when the region covers all of it. Otherwise only the part
under the region goes black. `get_pictures` gives the exact place of each. `when_applied` says what else goes or changes. Read it before you apply
the marks.

To mark words and areas in one copy, call the second tool on the marked copy, with no `out`. A
marked copy is then changed in place. Any other file needs an `out`, and is never changed.

A region wholly outside the page is an error. If one region is wrong, none is marked.

`klarpdf://docs/mark_regions` has every field of the reply. `klarpdf://docs/mark_text` describes all
the steps.

# Parameters

- `path` (string, required): the PDF to mark. It can be a marked copy.
- `regions` (array of objects, required): the areas, each `{"page": 1, "box": [x0, y0, x1, y1]}` in
  page points from the top left, on the page without its rotation. A region can have `boxes`, a list,
  instead of `box`. An entry of another tool can go in just as it is.
- `out` (string or null, default null): where to write the marked copy. Leave it out only when `path`
  is a marked copy: its new marks then go into that same file.
- `password` (string or null, default null): the password, if the file needs one to open. The marked
  copy keeps it.
- `overwrite` (boolean, default false): replace `out` if it already exists. The file given as `path`
  is never replaced, and neither is a marked copy.

# Reply

- `out` (string): the full path of the marked copy.
- `note` (string): what the reply means, and what to do next.
- `marks` (array of objects): one entry for each region, in the order given. Each one has:
  - `id` (string): the mark's ID, for `reject` in `apply_redactions`. It stays the same when the pages
    are moved or the file is saved.
  - `page` (integer): the page, numbered from 1.
  - `text` (string): the words that show under the region. Empty for a scan or a drawing.
  - `boxes` (array of arrays of numbers): the region's rectangles, `[x0, y0, x1, y1]` in page points
    from the top left.
  - `outlines` (array of arrays of arrays of numbers, sometimes): the four corners of each shape, in
    order around it. Only when the region is slanted, as one that `search` gave can be.
- `marks_not_listed` (integer, sometimes): how many of the marks this reply leaves out, to stay short.
  Read them with `get_annotations` on the marked copy. Only when there are some.
- `marks_in_copy` (integer): how many redaction marks the marked copy holds now.
- `marks_before` (integer): how many of them were there before this call. Another program's marks
  count too: `apply_redactions` applies them all.
- `when_applied` (array of objects): what applying all the marks in the copy does, besides removing
  what is under them. One entry for each kind. Each one has:
  - `kind` (string): the kind, such as `Will be flattened` or `Signature`.
  - `means` (string): what that means.
  - `found` (array of objects): what it is about. Each one has:
    - `about` (string): the words, or the name of the thing.
    - `pages` (array of integers): its pages, numbered from 1. Empty for the whole file.
    - `marks` (integer): how many marks it is about.
  - `not_listed` (integer, sometimes): how many this reply leaves out, to stay short. Only when there
    are some.

# Reference

## A region on a picture

A region removes a picture only when it covers all of it. Otherwise the part under the region is
blank, and the rest of the picture stays. `get_pictures` gives the exact place of each picture. Give
its entry just as it is.

## A region on a comment, a form field or a link

A region that touches a comment removes the comment, its text and the replies to it. One that touches
a highlight removes the highlight with its note, and the words under the region. A form field becomes a
part of the page, without what is under the region. A link goes with its address. `when_applied` names
the comments and the fields.

## A region outside the page

A page can hold text outside the part that shows. A region wholly out there is refused, because nobody
sees what is under it. KlarPDF's Sanitize removes such text. KlarPDF does not have it yet.
