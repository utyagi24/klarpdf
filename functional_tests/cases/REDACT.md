# REDACT: Redaction

Taking words and areas out of a file for good. In the app, this is Tools ▸ Find and Redact…, Tools ▸ Redact, and
saving. In the bridge, it is `mark_text`, `mark_regions` and `apply_redactions`.

These are the first cases of the group. They are for M214: the words that a search finds in the file and cannot mark.
The app shows them from [M216](../../docs/milestones/M216.md) on, and the bridge from
[M217](../../docs/milestones/M217.md) on, so all of these cases are not built yet. M215 to M217 add the cases for the
marks and for removing what is under them.

**A mark.** Find and Redact puts a mark on each match that has a place on the page. Saving, or `apply_redactions`,
then removes what is under the marks.

**A report.** The file can hold the same words where no mark can go, such as in its title. Find and Redact does not
remove those. It says where they are, and what to do about them. In the app, they are in a list of their own, apart
from the marks, which says that they will not be redacted. In the bridge, they are a list of their own in the reply of
`mark_text`. Reports are never counted as matches. Each report has these:

* **Its page**, if the place is on a page.
* **Its place on the page**, if it has one that a viewer shows. The app draws an outline there, and the bridge gives a
  box. A word outside the page has none, and neither has a bookmark.
* **The kind of place**, and the advice for it:

  | Kind | What it is | Advice |
  | --- | --- | --- |
  | Cut off | Text on the page that is cut off, so that none of it shows | Run Sanitize |
  | Outside the page | Text outside the part of the page that shows | Run Sanitize |
  | Hidden layer | Text, a comment or a field in a layer that is off | Run Sanitize |
  | Picture description | What a picture says to screen readers | Draw a region over the picture |
  | Deleted content | Words for screen readers, about something that is no longer on the page | Run Sanitize |
  | Comment | The text of a comment, or of the note on a highlight | Edit or delete the comment |
  | Hidden comment | The text of a comment that is set not to show, or an old copy of a text box's text | Run Sanitize |
  | Comment author | The name on a comment or on another mark | Run Sanitize |
  | Form data | What a form field holds and does not show | Flatten the field |
  | Hidden form field | What a hidden field holds | Run Sanitize |
  | Old form data | The second copy of the answers, in an older format | Run Sanitize |
  | Bookmark | A bookmark, or the name of a place in the file | Run Sanitize |
  | Second check | A word on the page that only PDFium finds (see below) | Draw a region over the word |
  | Document properties | The title, the author, the keywords and other details of the file, of a page or of a picture | Run Sanitize |

* **Its text**: the words, with a few words around them.

**The second check.** PDFium, the PDF program inside Chrome, reads the same pages for the same words. A place where only
PDFium finds the words is a report. Such a word is on the page, so Sanitize would leave it there.

**One report for each place.** Where one text holds the words twice, it is one report. So is a title that the file
keeps in two places. The name on 40 comments is one report too.

**What is not reported.** The name and the tip of a form field, and the names the file gives to its pages. They say what
the form or the page is, and not what somebody wrote in it. Flatten removes the first two, and Sanitize the last.

**The order.** The reports go page by page, and those of the whole file come last.

The scope table, [`docs/redaction-scope.md`](../../docs/redaction-scope.md), decides what is marked and what is
reported. [`pdfs/README.md`](../pdfs/README.md) says what each test PDF holds. Unless a case says otherwise, Match case
and Whole words are not ticked. "Search for" means: in the app, choose Tools ▸ Find and Redact…, type the words and
press Enter. In the bridge, call `mark_text` with the words.

## REDACT-01: Text cut off, and text outside the page (app and bridge, not built yet)

Scope table: `clipped-text`, `outside-visible-area`

Open `page-content.pdf`, and look at page 3. Search for each of these:

| Search for | What the page shows | Marks | Reports |
| --- | --- | ---: | --- |
| CUTWORD | Nothing: all of it is cut off | 0 | Cut off |
| super | Nothing. "natural", the rest of the word, shows | 0 | Cut off |
| supernatural | "natural" | 1 | none |
| OUTSIDEWORD | Nothing: it is outside the page | 0 | Outside the page |
| 63303 | Nothing. "Account 220885-10", the rest of the number, shows | 0 | Outside the page |
| 220885-1063303 | "Account 220885-10" | 1 | none |

Each report is on page 3, and advises Sanitize. A Cut off report has an outline where the letters would be. An Outside
the page report has none.

## REDACT-02: Layers that are off (app and bridge, not built yet)

Scope table: `layer-on`, `layer-off`

Open `layers.pdf`, and search for "WORD". You should see 5 marks, the same words Find finds (FIND-21). You should see 4
reports of the kind Hidden layer, and each advises Sanitize:

* OFFWORD, in a layer that is off;
* PAPERWORD, in a layer that shows on paper and not on screen;
* BOXEDWORD, in a text box in the layer that is off;
* MUTEDWORD, in a sticky note in the same layer.

Each has an outline at its place on the page, although nothing shows there. The note is a Hidden layer report, and not a
Comment, because the reader cannot open it.

## REDACT-03: Words for screen readers (app and bridge, not built yet)

Scope table: `actualtext`, `alt-text`, `tags-to-nothing`

1. Open `screen-reader.pdf`, and search for "WORD". You should see 3 marks, and 2 reports:
   * "Photo of the ALTWORD bridge": Picture description, with an outline around the blue box. The advice is to draw a
     region over the picture.
   * "Signed: LOSTWORD": Deleted content, with no place. The advice is Sanitize.
2. Search for "John Smith". You should see 1 mark, on the whole signature, and no report. The signature is on the page,
   so a mark can go on it.

## REDACT-04: Comments, and the names on them (app and bridge, not built yet)

Scope table: `comments`, `highlight-marks`, `text-boxes-and-stamps`

1. Open `annotations.pdf`, and search for "WORD". You should see 8 marks, and 5 reports:
   * NOTEWORD, REPLYWORD, REMARKWORD and ECHOWORD: Comment. The advice is to edit or delete the comment. ECHOWORD also
     has a mark, on the page.
   * STALEWORD: Hidden comment. It is an old copy of a text box's text, and the box shows other words.
2. Search for "Priya". You should see no marks, and 2 reports: the comment "Ask Priya about the NOTEWORD figure.", and a
   Comment author.
3. Search for "Sam". You should see 1 report, a Comment author: the reply to the note is by Sam, and does not say so in
   its text.

## REDACT-05: What form fields hold and do not show (app and bridge, not built yet)

Scope table: `field-filled`, `field-blank`, `field-hidden`

1. Open `form-fields.pdf`, and search for "WORD". You should see 6 marks, the same words Find finds (FIND-25), and 9
   reports. Eight are Form data, on page 1, with an outline around the field. The advice is to flatten the field:

   | Report | What it is |
   | --- | --- |
   | STOREDWORD | The newer answer of a field that shows an old one |
   | OVERFLOWWORD | The end of an answer too long for its field |
   | SECRETWORD | The answer in a field that shows stars |
   | OTHERWORD | A choice not made |
   | EXPORTWORD | The code stored for the choice made |
   | UNPICKEDWORD | A choice in a dropdown with no choice made |
   | BELOWWORD | A row of a list that is out of view |
   | DEFAULTWORD | The default answer of a blank field |

   The last is HIDDENWORD: Hidden form field. The advice is Sanitize. TIPWORD and NAMEWORD, the tip and the name of the
   blank field, are not reported.
2. Search for "1000". You should see no marks, and 1 report: the field that shows "$1,000" stores "1000.4375".
3. Search for "FIELDWORD". You should see 2 marks and no report. The field stores just what it shows.
4. Search for "long answer". You should see 1 mark and no report. The field shows these words, and only the end of its
   answer is out of view.

## REDACT-06: Words in the file, but on no page (app and bridge, not built yet)

Scope table: `bookmarks`, `metadata`, `xfa-data`, `links`, `javascript`, `attachments`, `media`, `search-index`, `app-private-data`, `earlier-versions`, `unused-objects`

Open `whole-file.pdf`, and search for "WORD". You should see 1 mark, on PAGEWORD, and 7 reports. None has a place on a
page, and each advises Sanitize:

| Report | Kind |
| --- | --- |
| TITLEWORD, AUTHORWORD, KEYWORDWORD and XMPWORD, one report each | Document properties |
| About the BOOKMARKWORD | Bookmark |
| DESTWORD, the name of a place in the file | Bookmark |
| XFAWORD | Old form data |

The file holds eleven more such words, and Find and Redact says nothing about them: in the names of its pages, in the
address of a link, in an attached file, in a script, in a video, in search data and private data for other programs, in
an earlier version of the page, and in a part that nothing uses.

## REDACT-07: One name, all over a file (app and bridge, not built yet)

Scope table: `visible-text`, `covered-content`, `clipped-text`, `outside-visible-area`, `layer-off`, `actualtext`, `alt-text`, `tags-to-nothing`, `comments`, `highlight-marks`, `text-boxes-and-stamps`, `field-filled`, `field-blank`, `field-hidden`, `xfa-data`, `bookmarks`, `metadata`

Open `settlement.pdf`, and search for "Harkness". It is an ordinary-looking agreement of four pages.

You should see 12 marks: 5 on page 1, 4 on page 2, 1 on page 3 and 2 on page 4. The last on page 2 is labelled "Covered
text": the name is still under the black box. The one on page 3 is labelled "Form field". The signature on page 4 is
labelled "Screen-reader text".

You should see 24 reports, in this order. A report for each page:

| Page | Kind | Text |
| ---: | --- | --- |
| 1 | Hidden layer | Harkness will take 18,000 if we … |
| 1 | Outside the page | harkness-settlement-v3.indd |
| 1 | Comment | Ask Harkness to sign both copies. |
| 1 | Comment | Harkness has asked for earlier dates. |
| 1 | Hidden comment | Do not tell Harkness that the limit is 22,000. |
| 1 | Hidden comment | Copy for Ms Harkness |
| 1 | Comment author | T. Harkness |
| 2 | Cut off | Abara & Finch Solicitors, for Imogen Harkness |
| 3 | Form data | The end of the address: "care of Tobias Harkness" |
| 3 | Form data | Tobias Harkness, a choice for the witness |
| 3 | Form data | harkness-i, the code for "The claimant" |
| 3 | Form data | HARKNESS-014, the default reference |
| 3 | Form data | T. Harkness, on 16 March, where the field shows "Nobody yet" |
| 3 | Hidden form field | Harkness file: hold until paid |
| 4 | Picture description | Imogen Harkness on the fish quay, beside the broken rail |
| 4 | Deleted content | Witness: Tobias Harkness |
| 4 | Document properties | Tobias Harkness, who took the photograph |

And for the whole file:

| Kind | Text |
| --- | --- |
| Bookmark | Payments to Imogen Harkness |
| Bookmark | harkness-photo, the name of a place in the file |
| Old form data | Imogen Harkness |
| Old form data | 14 Quay Street, Lower Meridian, care of Tobias Harkness |
| Document properties | Settlement agreement: Harkness, the title. The file keeps it in two places, and it is one report |
| Document properties | settlement, harkness, confidential |
| Document properties | Send to Harkness on Friday |

In the bridge, the file is unchanged.

## REDACT-08: A person the page never names (app and bridge, not built yet)

Scope table: `field-filled`, `field-blank`, `tags-to-nothing`, `xfa-data`, `metadata`

1. Open `settlement.pdf`, and search for "Tobias Harkness". You should see no marks, and 5 reports: two of Form data,
   one of Deleted content, one of Old form data, and the photograph's Document properties. In the app, there is nothing
   to mark, and the reports are still listed. In the bridge, `mark_text` writes no file. Its reply says so, and lists
   the reports.
2. Search for "Rosalind". You should see no marks and no reports, and KlarPDF says that the file does not hold the word
   in any place it looks.

## REDACT-09: Match case and Whole words, on marks and on reports (app and bridge, not built yet)

With either option ticked, Find and Redact also says how many matches and reports it leaves out, and names the words
they are in. For example: "11 matches. 1 more is not included: Harknesses." Each word is named
once, in the order of the file, without the comma or the full stop after it.

| File | Search for | Ticked | Marks | Reports | Not included |
| --- | --- | --- | ---: | ---: | --- |
| `settlement.pdf` | Harkness | Whole words | 11 | 24 | 1: Harknesses |
| `settlement.pdf` | Harkness | Match case | 11 | 19 | 6: HARKNESS, harkness-settlement-v3.indd, harkness-i, HARKNESS-014, harkness-photo, harkness |
| `words.pdf` | ZX4471 | Whole words | 8 | 0 | 2: ZX4471_old, ZX4471old |
| `words.pdf` | smith | Match case | 0 | 0 | 2: Smith-Jones. One of the two is split over two lines |
| `phrases.pdf` | fast car | both | 3 | 0 | 2: superfast cars, FAST CAR |
| `annual-report.pdf` | revenue | Whole words | 0 | 0 | 1: revenue2, where the 2 is small and raised |
| `page-content.pdf` | super | Whole words | 0 | 0 | 1: supernatural. Without the option, it is a report |
| `long-report.pdf` | the | Whole words | 4,017 | 0 | 147: weather |

With neither option ticked, it says nothing about words that are not included.

## REDACT-10: More words left out than there is room for (app and bridge, not built yet)

Open `annual-report.pdf`. Tick Whole words, and search for "in". You should see 31 marks. 59 more are not included, in
44 different words. The first ten are named: meeting, spring, begin, winter, Corvina, inner, basin, findings,
footing and engineers. Then it says that there are 34 others.

In the app, you can open the full list. In the bridge, the reply names them all.

## REDACT-11: A number only the second check finds (app and bridge, not built yet)

Scope table: `visible-text`

Open `settlement.pdf`, and look at the top of page 3. The claim number is "44179902", with its digits set apart. The
search never joins digits that stand apart, because in a table they are often separate cells.

1. Search for "44179902". You should see no marks, and 1 report: Second check, on page 3, with an outline around the
   number. The advice is to draw a region over it.
2. Search for "4 4 1 7 9 9 0 2". You should see 1 mark, on the same number, and no report.

## REDACT-12: What you changed and did not save (app, not built yet)

Scope table: `outside-visible-area`, `comments`, `metadata`, `field-filled`

1. Open `long-report.pdf`, and go to page 4. "heron" is in the upper half of the page. Choose Tools ▸ Crop Pages, drag
   over the lower half, and choose This Page. Search for "heron". You should see 5 marks, and 1 report: Outside the
   page, on page 4.
2. Close the window. Choose File ▸ Properties…, and type "The heron survey" as the title. Choose Tools ▸ Note, select
   "Page 2" at the top of page 2, and type "Count the heron again". Search for "heron". You should see 5 marks and 3
   reports: a Comment on page 2, the one on page 4, and Document properties.
3. Close the window. Choose Edit ▸ Undo until it cannot be chosen, and search again. You should see 6 marks and no
   report.
4. Open `form-fields.pdf`. In the field beside "A field too short for its value", type "Ask the harbour office in Lower
   Meridian about the pelican". Search for "pelican". You should see no marks, and 1 report: Form data.
