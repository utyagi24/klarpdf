# Summary

Make a final copy that nobody can edit.

# Description

Write a final copy of a PDF. What a page shows of its form fields, text boxes, highlights, stamps and
drawn shapes becomes a part of the page. It looks the same, its text can be copied, and nobody can
edit it any more.

**The rest of each one is gone from the new file**: notes and comments, hidden fields, scripts, a
stored answer that differs from the one that shows, and the second copy of a form's answers. The
reply lists it all. Links, bookmarks, attached files and the title stay. So do the fields and
comments in a layer that is turned off, and the reply names them.

**Some files need the user's agreement first.** If the file has redaction marks, they are applied:
everything under them is removed for good. If the file is signed, the new file does not have the
signature. For such a file, the first call writes nothing, and the reply has `written: false` and
`when_flattened`. Show that to the user. Only when they agree, call again with `confirm: true`.

**It is a clean file.** It is written whole, and never added to the end of the old one. It holds no
earlier version of the document, no part that nothing uses any more, and nothing after its end.
KlarPDF checks that before you get it.

It is not a redaction. Words that the pages do not show can still be in the file. To remove words, use
`mark_text` and `apply_redactions`.

`klarpdf://docs/flatten` has every field of the reply.

# Parameters

- `path` (string, required): the PDF to flatten. It is never changed.
- `out` (string, required): where to write the new PDF.
- `confirm` (boolean, default false): the user has seen what `when_flattened` says about this file, and
  agrees. It makes no difference for a file with no redaction marks and no signature.
- `password` (string or null, default null): the password, if the file needs one to open. The new file
  keeps it.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `written` (boolean): whether the new PDF was written. If it is `false`, the user has to agree first.
- `note` (string): what the reply means, and what to do next.
- `out` (string or null): the full path of the new PDF. `null` when it was not written.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `when_flattened` (array of objects, sometimes): what the user has to agree to. Only when the new PDF
  was not written. One entry for each kind. Each one has:
  - `kind` (string): the kind, such as `Marks that were there before` or `Signature`.
  - `means` (string): what that means.
  - `found` (array of objects): what it is about. Each one has:
    - `about` (string): the words, or the name of the thing. For a signature, who signed.
    - `pages` (array of integers): its pages, numbered from 1. Empty for the whole file.
    - `marks` (integer): how many marks it is about.
  - `not_listed` (integer, sometimes): how many this reply leaves out, to stay short. Only when there
    are some.
- `pages` (integer, sometimes): how many pages the new PDF has. This field and all those below are there
  only when the new PDF was written.
- `bytes` (integer, sometimes): the size of the new PDF, in bytes.
- `flattened` (array of objects, sometimes): what is a part of the pages now. Each one has:
  - `kind` (string): `form field`, `text box`, `highlight`, `underline`, `strikeout`, `stamp`,
    `drawn shape`, `paperclip`, `video`, `sound`, `3D model` or `other annotation`. A paperclip is the
    sign of a file that is attached at this place.
  - `text` (string): the name of a field, or the text of another one. It can be empty.
  - `pages` (array of integers): its pages, numbered from 1. A field can be on several.
- `flattened_not_listed` (integer, sometimes): how many of these the reply leaves out, to stay short.
  Only when there are some.
- `unseen` (array of objects, sometimes): what was removed because no page showed it. It was hidden,
  had no size or lay outside the page. Each one has:
  - `kind` (string): as in `flattened`.
  - `text` (string): the name of a field, or the text of another one.
  - `pages` (array of integers): its pages, numbered from 1. Empty for a field that is on no page.
- `unseen_not_listed` (integer, sometimes): as `flattened_not_listed`, for `unseen`.
- `in_layers_off` (array of objects, sometimes): what was left as it was, because its layer is turned
  off. No page shows it, and a reader who turns the layer on sees it. Each one has:
  - `kind` (string): as in `flattened`, or `note` for a comment.
  - `text` (string): the name of a field, or the text of another one.
  - `pages` (array of integers): its page, numbered from 1.
- `in_layers_off_not_listed` (integer, sometimes): as `flattened_not_listed`, for `in_layers_off`.
- `notes_removed` (array of objects, sometimes): the notes that were removed. Each one has:
  - `kind` (string): `note` for a comment, which has an icon on the page, and for a reply to one. For a
    note on something else, its kind, such as `highlight`.
  - `text` (string): what the note said.
  - `pages` (array of integers): its page, numbered from 1.
- `notes_removed_not_listed` (integer, sometimes): as `flattened_not_listed`, for `notes_removed`.
- `files_moved` (array of objects, sometimes): the files that were attached to a place on a page. They
  are now attached to the whole document. Each one has:
  - `kind` (string): always `paperclip`.
  - `text` (string): the name of the file.
  - `pages` (array of integers): the page it was attached to, numbered from 1.
- `files_moved_not_listed` (integer, sometimes): as `flattened_not_listed`, for `files_moved`.
- `scripts_removed` (array of objects, sometimes): the form fields that ran a script. Each one has:
  - `kind` (string): always `form field`.
  - `text` (string): the name of the field.
  - `pages` (array of integers): its pages, numbered from 1.
- `scripts_removed_not_listed` (integer, sometimes): as `flattened_not_listed`, for `scripts_removed`.
- `second_copy_removed` (boolean, sometimes): whether the form kept its answers in an older format too
  (XFA). That copy is gone.
- `signatures_removed` (array of strings, sometimes): who had signed the file. The new PDF does not have
  the signature.
- `applied` (integer, sometimes): how many redaction marks were applied.
- `left_whole` (array of objects, sometimes): the drawn shapes that cross the edge of a redaction mark.
  A drawn line or box cannot be cut there, so it stays whole. Look at each place with `render_page`.
  Each one has:
  - `page` (integer): the page, numbered from 1.
  - `box` (array of numbers): the shape's place, `[x0, y0, x1, y1]` in page points from the top left.
- `left_whole_not_listed` (integer, sometimes): as `flattened_not_listed`, for `left_whole`.
