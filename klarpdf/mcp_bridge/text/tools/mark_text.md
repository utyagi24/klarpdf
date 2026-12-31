# Summary

Mark every match of some words for redaction, in a copy.

# Description

Put a redaction mark on every match of `texts`, in a copy of the PDF: the **marked copy**.

**Nothing is removed yet.** Each mark is a red outline, and every word under it can still be read.
`apply_redactions` then removes what is under the marks. Never give anyone a marked copy as the
redacted file.

1. Call `mark_text` on the original, with a new file as `out`.
2. Read the reply:
   * `marks` has each match, with the words around it. `inside` names a longer word that the match
     is only a part of: "Smith" is also in "Smithsonian". Keep the `id` of each wrong mark.
   * `reports` has the places that hold the text and can get **no mark**, such as the title or a
     comment. They **stay in the file**. Each has its `advice`. Tell the user.
   * `when_applied` says what else goes or changes, such as a form field or a signature.
3. For more words or areas, call `mark_text` or `mark_regions` on the marked copy, with no `out`.
4. Call `apply_redactions` on the marked copy, with the IDs of the wrong marks in `reject`.
5. To check, call `mark_text` on the finished file with the same texts and a new `out`. It should
   find nothing to mark.

Each text is one phrase: "John Smith" finds the two words together. Capital letters and accents
make no difference. With `whole_words`, a match may not start or end inside a longer word, and with
`match_case` the capital letters must be the same. `left_out` then names the words that this leaves
out, and they stay in the file. Letters, digits and `_` make up a word, so `whole_words` misses
`4471` in `ID4471`. For a number, leave it off.

A marked copy is changed in place when there is no `out`. Any other file needs an `out`, and is
never changed. With nothing to mark, no file is written.

`klarpdf://docs/mark_text` has every field of the reply.

# Parameters

- `path` (string, required): the PDF to mark. It can be a marked copy.
- `texts` (array of strings, required): the texts to look for. Several words in one text are one
  phrase.
- `out` (string or null, default null): where to write the marked copy. Leave it out only when `path`
  is a marked copy: its new marks then go into that same file.
- `match_case` (boolean, default false): mark only text with the same capital letters.
- `whole_words` (boolean, default false): mark only matches with neither end inside a longer word.
- `pages` (array of integers or null, default null): the pages to look at for matches, numbered from
  1. Leave it out for every page. Places that belong to the whole file, such as the title, are
  reported either way.
- `password` (string or null, default null): the password, if the file needs one to open. The marked
  copy keeps it.
- `overwrite` (boolean, default false): replace `out` if it already exists. The file given as `path`
  is never replaced, and neither is a marked copy.

# Reply

- `out` (string or null): the full path of the marked copy. `null` when there was nothing to mark, so
  no file was written.
- `note` (string): what the reply means, and what to do next.
- `texts` (array of objects): one entry for each text, in the order given. Each one has:
  - `text` (string): the text.
  - `count` (integer): how many matches got a mark in this call.
  - `marks` (array of objects): those marks, page by page. A long reply lists only the first ones.
    Each one has:
    - `id` (string): the mark's ID, for `reject` in `apply_redactions`. It stays the same when the
      pages are moved or the file is saved.
    - `page` (integer): the page, numbered from 1.
    - `text` (string): the match, with a few words around it.
    - `boxes` (array of arrays of numbers): one rectangle for each line, `[x0, y0, x1, y1]` in page
      points from the top left, on the page without its rotation. `search` gives boxes the same way.
    - `outlines` (array of arrays of arrays of numbers, sometimes): the four corners of each shape,
      in order around it. Only when the text is slanted.
    - `labels` (array of strings): what is special about how the text shows, such as `Covered text`.
      Empty for ordinary text. `klarpdf://docs/search` lists the labels.
    - `inside` (string, sometimes): the longer word that the match is only a part of. The rest of that
      word stays. Only when there is one.
    - `also_covers` (array of strings, sometimes): other words that the mark lies over. They go too.
      Words that another mark is for are not here. Only when there are some.
  - `marks_not_listed` (integer, sometimes): how many of the marks this reply leaves out, to stay
    short. Read them with `get_annotations` on the marked copy. Only when there are some.
  - `already_marked` (integer): how many matches were under a mark already. They got no second one.
  - `reports` (array of objects): the places that hold the text and can get no mark. They stay in the
    file. A place that lies wholly under a mark is not here, because it goes. Each one has:
    - `kind` (string): the kind of place. See *The kinds of report* below.
    - `page` (integer or null): the page, numbered from 1. `null` when the place belongs to the whole
      file.
    - `text` (string): the text, with a few words around it.
    - `advice` (string): what to do about it.
    - `boxes` (array of arrays of numbers): where it is on the page, as in `marks`. Empty when it has
      no place that a viewer shows.
    - `outlines` (array of arrays of arrays of numbers, sometimes): as in `marks`.
  - `reports_not_listed` (integer, sometimes): how many of the reports this reply leaves out, to stay
    short. Ask for fewer `pages` to see them. Only when there are some.
  - `left_out` (object, sometimes): what only `match_case` and `whole_words` leave out. It stays in
    the file. Only when there is some. It has:
    - `count` (integer): how many places.
    - `words` (array of strings): the words they are in, each once.
    - `words_not_listed` (integer, sometimes): how many of the words this reply leaves out, to stay
      short. Only when there are some.
    - `pages` (array of integers): their pages, numbered from 1. A place that belongs to the whole
      file has none.
- `not_found` (array of strings): the texts that the file does not hold, on the pages looked at.
- `pages_searched` (array of integers, sometimes): the pages that were looked at for matches. Only when
  the call gave `pages`.
- `marks_in_copy` (integer): how many redaction marks the marked copy holds now. When no file was
  written, how many the file given holds.
- `marks_before` (integer): how many of them were there before this call. Another program's marks
  count too: `apply_redactions` applies them all.
- `when_applied` (array of objects): what applying all the marks in the copy does, besides removing
  what they are for. One entry for each kind. Each one has:
  - `kind` (string): the kind, such as `Will be flattened` or `Signature`.
  - `means` (string): what that means.
  - `found` (array of objects): what it is about. Each one has:
    - `about` (string): the words, or the name of the thing.
    - `pages` (array of integers): its pages, numbered from 1. Empty for the whole file.
    - `marks` (integer): how many marks it is about.
  - `not_listed` (integer, sometimes): how many this reply leaves out, to stay short. Only when there
    are some.
- `warnings` (array of strings, sometimes): the pages that the second check could not read. Only when
  there are some.

# Reference

## Marking and removing are two calls

`mark_text` and `mark_regions` write marks. `apply_redactions` removes what is under them. Between the
two, you can leave out a mark that is wrong, such as one inside a longer word. No tool does both in
one call.

A marked copy is a file that holds a mark of these two tools. `apply_redactions` changes it into the
redacted file, in the same place, when you give no `out`. So at the end there are two files: the
original, as it was, and the redacted one.

`organize_pages`, `rotate` and the other tools keep the marks. `render_page` shows them.
`fill_form` does not change a field that is under a mark. `flatten` and `export_images` refuse a file
with marks, until `apply_redactions` has applied them.

## The kinds of report

A file can hold text in places that no page shows, or where a mark cannot go.

| Kind | What it is | Advice |
| --- | --- | --- |
| Cut off | Text on the page that is cut off, so that none of it shows | Run Sanitize |
| Outside the page | Text outside the part of the page that shows | Run Sanitize |
| Hidden layer | Text, a comment or a field in a layer that is off | Run Sanitize |
| Picture description | What a picture says to screen readers | Draw a region over the picture |
| Deleted content | Words for screen readers, about something that is no longer on the page | Run Sanitize |
| Comment | The text of a comment, or of the note on a highlight | Edit or delete the comment |
| Hidden comment | The text of a comment that is set not to show | Run Sanitize |
| Comment author | The name on a comment or on another mark | Run Sanitize |
| Form data | What a form field holds and does not show | Flatten the field |
| Hidden form field | What a hidden field holds | Run Sanitize |
| Old form data | A second copy of a form's answers, in an older format | Run Sanitize |
| Bookmark | A bookmark, or the name of a place in the file | Run Sanitize |
| Second check | A word on the page that only a second PDF program finds | Draw a region over the word |
| Document properties | The title, the author, the keywords and other details | Run Sanitize |

* **Draw a region** is `mark_regions`. Give it the report just as it is.
* **Edit or delete the comment** is `edit_annotations`. `get_annotations` gives the comment's ID.
* **Flatten the field**: a mark on the field flattens it, and removes what it holds. Give
  `mark_regions` the field as `get_form_fields` gives it.
* **Run Sanitize** is `sanitize`. It removes what a file holds and does not show. Call it on the file
  that `apply_redactions` writes. It removes by kind, and not by word: all comments, or all bookmarks.

## The second check

PDFium, the PDF program inside Chrome, reads the same pages for the same words. A word that only PDFium
finds is a report. When it cannot read a page, `warnings` names the page.

## Characters that match each other

They are the same as for `search`. Accents make no difference, so `resume` also finds `résumé`. A
straight quote matches a curly one, and a hyphen matches the dash of `2024–2029`.

## A phrase over a line break or a page break

A phrase that wraps onto the next line is one match, and its mark has a box on each line. So is a
word split by a hyphen: `auto-` and `mobile` on two lines match both `automobile` and `auto-mobile`.
A phrase that starts at the bottom of one page and ends at the top of the next is not found: each
page is searched on its own. Look for its two parts.

## A scan

A scanned page with no text layer has nothing to find. `get_info` says whether the file has a text
layer. Look at the page with `render_page`, and mark the place with `mark_regions`.
