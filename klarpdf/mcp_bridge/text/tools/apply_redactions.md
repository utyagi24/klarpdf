# Summary

Remove everything under the redaction marks, and check it.

# Description

Remove everything under the redaction marks of a PDF. **It is gone from the file**, and not only
covered: text, pictures, drawings, comments and form fields. A black shape is left in each place.

Make the marks first, with `mark_text` and `mark_regions`. They write a marked copy. Give that copy
as `path`, with no `out`: it becomes the redacted file. Marks of another program are applied too. A
file with only such marks needs an `out`, and is never changed.

Give the IDs of wrong marks in `reject`. Those marks are taken out of the file, and what is under
them stays. The reply names each one. An ID that no mark has is an error.

**The new file is checked before you get it.** KlarPDF reads it again, and so does PDFium, the PDF
program inside Chrome. If text is left under a mark, or other text is gone, the call fails. Then no
file is new, and the marked copy still has its marks.

**It is a clean file.** It is written whole, and never added to the end of the old one. It holds no
earlier version of the document, no part that nothing uses any more, and nothing after its end.

What is somewhere else in the file stays there, such as a name in the title. The `reports` of
`mark_text` say where. To check, call `mark_text` on the finished file with the same texts and a new
`out`: it should find nothing to mark, but for the marks you rejected.

A signature in the file goes, because any change breaks it. Say so to the user: `when_applied` in
the reply of the marking tools names it.

`klarpdf://docs/apply_redactions` has every field of the reply.

# Parameters

- `path` (string, required): the PDF with the marks: a marked copy, or a file that another program
  marked.
- `out` (string or null, default null): where to write the redacted file. Leave it out only when `path`
  is a marked copy: it then becomes the redacted file itself.
- `reject` (array of strings or null, default null): the IDs of marks to leave out, as `mark_text`,
  `mark_regions` or `get_annotations` gives them.
- `password` (string or null, default null): the password, if the file needs one to open. The redacted
  file keeps it.
- `overwrite` (boolean, default false): replace `out` if it already exists. A marked copy is never
  replaced by another file.

# Reply

- `out` (string): the full path of the redacted file.
- `applied` (integer): how many marks were applied.
- `rejected` (array of objects): the marks that `reject` named. Each one has:
  - `id` (string): the mark's ID.
  - `page` (integer): the page, numbered from 1.
  - `text` (string): the words it was for, which are still in the file. For an area, or a mark of
    another program, the words that show there.
- `rejected_not_listed` (integer, sometimes): how many of these the reply leaves out, to stay short.
  Only when there are some.
- `left_whole` (array of objects): the drawn shapes that cross the edge of a mark. A drawn line or box
  cannot be cut there, so it stays whole. Look at each place with `render_page`. Each one has:
  - `page` (integer): the page, numbered from 1.
  - `box` (array of numbers): the shape's place, `[x0, y0, x1, y1]` in page points from the top left.
- `left_whole_not_listed` (integer, sometimes): as `rejected_not_listed`, for `left_whole`.
- `flattened` (array of objects): the form fields, text boxes and stamps that a mark touched. What they
  show is now a part of the page, and nobody can edit it. Each one has:
  - `kind` (string): what it is, such as `form field`.
  - `text` (string): its words, or the name of the field.
  - `pages` (array of integers): its pages, numbered from 1.
- `flattened_not_listed` (integer, sometimes): as `rejected_not_listed`, for `flattened`.
- `removed` (array of objects): the comments and highlights that a mark touched. They are gone, with
  their notes. Each one has:
  - `kind` (string): as above.
  - `text` (string): as above.
  - `pages` (array of integers): as above.
- `removed_not_listed` (integer, sometimes): as `rejected_not_listed`, for `removed`.
- `checked_with` (array of strings): the programs that read the new file and found it right.

# Reference

## What the check proves

KlarPDF reads the new file from the disk again. These must all be true, or the call fails and says on
which page the fault is:

* No text is left under a mark. KlarPDF and PDFium both look.
* No comment, form field or link is left under a mark.
* The text that is not under a mark is all there.
* Each mark covers its place on the page.
* The file holds no part that nothing uses, no earlier version, and nothing after its end.

It checks what is under the marks. It does not look for the same words in other places. `mark_text` on
the finished file does that.

A picture under a mark is made black there, in the picture's own data. No check can read words in a
picture, so look at a scan with `render_page`.
