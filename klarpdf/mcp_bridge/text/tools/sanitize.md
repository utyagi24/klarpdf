# Summary

Remove what a file holds and its pages do not show.

# Description

Write a copy of a PDF without what the file holds and its pages do not show: comments and author
names, the title and other properties, bookmarks, attached files, hidden or covered text, hidden
layers, scripts and more. It removes by kind, and not by word. To remove a word, use `mark_text` and
`apply_redactions`.

**It takes two calls.** The first has only `path`. It writes nothing. The reply lists in `found` each kind
that is in the file, with its pages and words, and says in `ticked` whether it is usually removed. The
second call has `remove`, the kinds to remove, and `out`. It writes the new file.

**You may go on with the kinds that are ticked without asking the user**, because the input is never
changed. Then tell the user what was removed, and what `still_there` lists.

**A signed file needs the user's agreement first**, because the new file does not have the signature.
The reply then has `when_sanitized`. Show that to the user. Only when they agree, call with
`confirm: true`.

**The pages look as they did.** Form fields can still be filled in. Three signs go with their kind: the
icon of a sticky note, the sign of an attached file, and the still picture of a video.

**A file with redaction marks is refused.** Call `apply_redactions` first, and sanitize the file that it
writes.

**It is a clean file.** It is written whole, and never added to the end of the old one. It holds no
earlier version of the document, no part that nothing uses any more, and nothing after its end. KlarPDF
looks through it again. If something that was to go is still there, the call fails and writes no file.

`klarpdf://docs/sanitize` has all the kinds, and every field of the reply.

# Parameters

- `path` (string, required): the PDF to look through. It is never changed.
- `remove` (array of strings or null, default null): the kinds to remove, such as `["comments",
  "properties"]`. Without it, nothing is written. A kind that the file does not have is no error.
- `out` (string or null, default null): where to write the new PDF. Needed with `remove`.
- `confirm` (boolean, default false): the user has seen what `when_sanitized` says about this file, and
  agrees. It makes no difference for a file with no signature.
- `password` (string or null, default null): the password, if the file needs one to open. The new file
  keeps it.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `written` (boolean): whether the new PDF was written.
- `note` (string): what the reply means, and what to do next.
- `out` (string or null): the full path of the new PDF. `null` when it was not written.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `found` (array of objects, sometimes): what the file holds and its pages do not show. Only when the new
  PDF was not written. One entry for each kind that is in the file. Each one has:
  - `kind` (string): the kind, as `remove` takes it.
  - `name` (string): the kind, as the app calls it, to show to the user.
  - `ticked` (boolean): whether it is usually removed.
  - `count` (integer): how many there are.
  - `things` (array of objects): each of them. Each one has:
    - `page` (integer or null): its page, numbered from 1. `null` for the whole file.
    - `text` (string): what it says, or what it is.
  - `not_listed` (integer, sometimes): how many this reply leaves out, to stay short. Only when there
    are some.
- `shapes_not_checked` (array of integers, sometimes): the pages, numbered from 1, on which KlarPDF did not
  look for covered shapes, because too many lie on top of each other. Only when there are some, also after
  the new PDF was written.
- `when_sanitized` (array of objects, sometimes): what the user has to agree to. Only for a signed file
  that was not written. Each one has:
  - `kind` (string): the kind, `Signature`.
  - `means` (string): what that means.
  - `found` (array of objects): what it is about. Each one has:
    - `about` (string): who signed.
    - `pages` (array of integers): its pages, numbered from 1. Empty for the whole file.
    - `marks` (integer): how many marks it is about.
  - `not_listed` (integer, sometimes): how many this reply leaves out, to stay short. Only when there
    are some.
- `pages` (integer, sometimes): how many pages the new PDF has. This field and all those below are there
  only when the new PDF was written.
- `bytes` (integer, sometimes): the size of the new PDF, in bytes.
- `removed` (array of objects, sometimes): what is not in the new PDF. It has the same fields as `found`:
  - `kind` (string): the kind, as `remove` takes it.
  - `name` (string): the kind, as the app calls it.
  - `ticked` (boolean): whether it is usually removed.
  - `count` (integer): how many were removed.
  - `things` (array of objects): each of them. Each one has:
    - `page` (integer or null): its page, numbered from 1. `null` for the whole file.
    - `text` (string): what it said, or what it was.
  - `not_listed` (integer, sometimes): how many this reply leaves out, to stay short. Only when there
    are some.
- `still_there` (array of objects, sometimes): what was found, and is still in the new PDF, because its
  kind was not in `remove`. It has the same fields as `found`:
  - `kind` (string): the kind, as `remove` takes it.
  - `name` (string): the kind, as the app calls it.
  - `ticked` (boolean): whether it is usually removed.
  - `count` (integer): how many there are.
  - `things` (array of objects): each of them. Each one has:
    - `page` (integer or null): its page, numbered from 1. `null` for the whole file.
    - `text` (string): what it says, or what it is.
  - `not_listed` (integer, sometimes): how many this reply leaves out, to stay short. Only when there
    are some.
- `signatures_removed` (array of strings, sometimes): who had signed the file. The new PDF does not have
  the signature.
- `needs_flatten` (array of objects, sometimes): the fields and text boxes that show something else than
  they hold. Each one has:
  - `kind` (string): `form field` or `text box`.
  - `text` (string): the name of the field, or the text of the box.
  - `pages` (array of integers): its pages, numbered from 1.
- `needs_flatten_not_listed` (integer, sometimes): how many of these the reply leaves out, to stay
  short. Only when there are some.

# Reference

## The kinds

| Kind | What it is | Ticked |
| --- | --- | --- |
| `comments` | Comments, notes on highlights and other marks, and the names of their authors. A highlight, a drawing or a text box stays | Yes |
| `properties` | The title, the author, the keywords and other details, also those that a picture keeps, such as where a photograph was taken | Yes |
| `bookmarks` | Bookmarks, the names of places in the file, and the names of pages. A link to a named place still works | Yes |
| `attached_files` | Files attached to the document, or to a place on a page | Yes |
| `hidden_text` | Text that is there and does not show, such as white text on white paper. Also the answer of a form field, when no letter of it shows. The field stays, and is empty | Yes |
| `covered` | Text and pictures that something else covers, and drawn shapes under a filled area or a picture. A shape that only other lines hide stays, and is not in the list | Yes |
| `cut_off` | Text, pictures and shapes outside the part of the page that shows, or cut off on it | Yes |
| `hidden_layers` | Everything in a layer that is off | Yes |
| `hidden_fields` | Form fields that no page shows, with their answers | Yes |
| `old_form_data` | A second copy of the form's answers, in an older format (XFA) | Yes |
| `media` | Video, sound and 3D models | Yes |
| `scripts` | Scripts, and other actions that run by themselves or when a button is used | Yes |
| `file_links` | Links that open another file or a program | Yes |
| `leftovers` | Small stored pictures of the pages, a second version of a picture, data of the program that made the file, and tags for something that is gone | Yes |
| `web_links` | Links to web pages | No |
| `form_data` | What a form field holds and never shows, such as its default answer or the code behind a choice | No |
| `field_scripts` | Scripts that check, format or calculate what a field holds | No |
| `scan_text` | The text that makes a scan searchable | No |
| `invisible_characters` | Characters with no width between the letters of a word | No |

Each thing is in one kind only. What is in a layer that is off is in `hidden_layers`, whatever it is.

## What it does not remove

* **A field or a text box that shows something else than it holds.** `needs_flatten` lists these. `flatten`
  keeps what shows and removes the rest. Run it first, and then `sanitize` on the file that it writes.
* **Covered shapes on a page that has too many on top of each other**, such as a chart of thousands of dots.
  `shapes_not_checked` names the page. Covered text and pictures on it still go.
* **What a picture shows.** A name that is in a scan stays there.
