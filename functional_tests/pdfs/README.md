# The functional tests' PDFs

The cases in [`../cases/`](../cases/) use these files. We make them ourselves, with
[`make_pdfs.py`](make_pdfs.py), and keep them here (M212):

* **Only files we make.** A document such as a company's annual report is not ours to publish. Once
  added, it stays in the repository's history for good. A case can name a public document as an extra
  check, with its download link and its checksum.
* **Words that are easy to count.** We decide where each word is, so a person can check a result by
  eye.
* **Each file is made with the cases that need it**, by the milestone that writes them. Later cases
  use it again where it fits. Add a file to `make_pdfs.py`, run it, and describe the file below.
* **A run works on copies.** A test never changes these files.

To make them again, run `python functional_tests/pdfs/make_pdfs.py` from the repository's root. Name one
or more files after it to make only those. It gives the same pages, but not the same bytes, because the
file's ID and dates change. So make them again only to change them.

## six-pages.pdf

Made for M212, for the cases in [`PAGES.md`](../cases/PAGES.md).

* Six pages. Each shows "Page 1" to "Page 6" in large letters at the top. Below that is a line about
  the page, and a line that names the file.
* Pages 1, 2, 3 and 5 are US Letter, upright: 612 by 792 points.
* Page 4 is wider than it is tall: 792 by 612 points.
* Page 6 looks upright, but the file stores it turned a quarter turn, as a scanner often does. Its
  paper is 792 by 612 points, its `/Rotate` is 90, and its text is drawn turned the other way.
* One bookmark for each page, named "Page 1" to "Page 6", each going to its page.
* No other content: no marks, no form fields, no password.

## phrases.pdf

Made for M213, for the cases in [`FIND.md`](../cases/FIND.md). Three pages, US Letter.

* Page 1: nine sentences with "fast" and "car": together, inside longer words, in capitals, the other way
  round, over two lines, with a word or a hyphen between them, and in brackets. The last word of the page
  is "fast".
* Page 2: its first word is "car". Then "fire", with "fi" drawn as one joined shape; "John SMITH said" in
  two letter sizes; and "ZX4471" twice, the second with "old" right after it in white.
* Page 3: the file stores it turned a quarter turn, and it looks upright. Three lines read "John Smith,
  account 4417-9902-5531", with a large grey "SAMPLE" drawn at an angle across them.

## words.pdf

Made for M213. Three pages, US Letter, on how characters are read and where a word ends.

* Page 1: "automobile", "telephone", "well-known" and "Mary Smith-Jones", each split at the end of a line.
  The hyphen in "telephone" is a soft hyphen: the file marks it as there only because the line ended.
  Then "Mary Smith-Jones" and "part-time", each on one line. The last word of the page is "news-".
* Page 2: its first word is "paper". Then "ZX4471" in ten forms, one on each line, such as "ZX4471-old",
  "<Ref:ZX4471-9>" and "ZX4471old".
* Page 3: "baker’s" with a curly apostrophe, "baker's" with a straight one, and "bakers". Then “tenant” and
  ‘lessor’ in curly quotes, each followed by a line that has it in straight ones. The last line has „mieter“,
  with quotes as German writes them.

## long-report.pdf

Made for M213. Thirty pages, US Letter, each with 45 lines of made-up text. Each page shows "Page 1" to
"Page 30" at the top, and has a bookmark of that name. The header, "Meridian Quarterly Review", is stored
once, and every page shows it.

Words to search for, and their pages: "heron" on 4, 9 (twice), 17, 21 and 28; "lantern" on 2, 5 and 8;
"kestrel" on 15 (near the top and near the foot) and 16; "otters" on 11, "otter" on 13 and 19, "Otter"
on 14. The letter "e" is in the file 12,528 times.

## The PDFs for the scope table

Six PDFs, made for M213, hold the kinds of content in the scope table,
[`docs/redaction-scope.md`](../../docs/redaction-scope.md). Each kind has a word of its own that ends in
WORD, so a search for "WORD" shows everything a feature sees in that file. On most pages, the left of
each line says what is on its right. The cases for Redaction, Flatten and Sanitize can use them too.

| File | What it holds |
| --- | --- |
| `page-content.pdf` | Page 1: text hidden by its colour, its size or how it is drawn, and words with an invisible character inside. Page 2: text under boxes and a picture. Page 3: text cut off, and text outside the page. Its paper is 792 points wide, and the page shows the left 612. Page 4: a scan with its text, ordinary text with a scan's text over it, a picture of a word, and a word drawn as shapes |
| `layers.pdf` | Text, boxes, a text box and a note in four layers: on, off, for the screen only, and for paper only |
| `screen-reader.pdf` | A page with tags for screen readers. Some of them say something else than the letters on the page. One describes a picture, and one points at nothing |
| `annotations.pdf` | A sticky note with a reply, a highlight and an underline with notes, two text boxes, a stamp, a filled box, and two redaction marks never applied |
| `form-fields.pdf` | Two pages of form fields: filled, out of date, formatted, too short, a password field, two dropdowns, a list, a blank field and a hidden one |
| `whole-file.pdf` | PAGEWORD on the page, and 18 words elsewhere in the file: in its details, a bookmark, a link, an attached file, a script, a video, place names, page labels, form data, other programs' data, an earlier version, and a part nothing uses |
