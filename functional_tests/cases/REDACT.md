# REDACT: Redaction

Taking words and areas out of a file for good. In the app, this is Tools ▸ Find and Redact…, Tools ▸ Redact, and
saving. In the bridge, it is `mark_text`, `mark_regions` and `apply_redactions`.

REDACT-01 to REDACT-12 are for M214: the words that a search finds in the file and cannot mark. REDACT-13 to REDACT-30
are for M215: what each mark covers, and what goes when the marks are applied. The app shows all of this from
[M216](../../docs/milestones/M216.md) on, and the bridge from [M217](../../docs/milestones/M217.md) on, so none of these
cases is built yet. M216 and M217 add cases for the window and for the tools.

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
  | Comment | The text of a comment, or of the note on a highlight. Also the words that another program's redaction mark asks for: they will be on the page once the mark is applied | Edit or delete the comment |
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

**A region** is a mark with no search: an area you choose, whatever is in it. In the app, choose Tools ▸ Redact and drag
over the place. In the bridge, call `mark_regions` with the box that the case gives: its left, top, right and bottom
edges, in points from the top left corner of the page.

**Applying the marks** removes what is under them. In the app, choose File ▸ Save As…, confirm, and type a new name. In
the bridge, call `apply_redactions` on the marked copy. A letter goes when any of its ink is under a mark.

**What KlarPDF says before anything is removed.** On one mark:

| It says | When |
| --- | --- |
| Inside a longer word | The match is only a part of a word. It names the word. The rest of the word stays |
| Also covers | The mark lies over other text that shows, and that text will go too. It names the words. Words that another mark of yours is for are not named |

And for all the marks together:

| It says | When |
| --- | --- |
| Will be flattened | A comment, a text box, a stamp or a form field is under a mark. It names each one. Flattening draws what it shows into the page, so nobody can edit it any more. A sticky note shows no text, so it is just removed |
| Will be removed with its note | A mark touches words that are highlighted, underlined or struck out. The highlight goes, and so does its note. It gives the text of the note |
| Picture description | A mark touches a picture that has a description for screen readers. It gives the old description. The new one will be "Picture, partly redacted" |
| Picture on other pages | A mark touches a picture, and other pages show the same picture with no mark on it. It names those pages. It finds only a picture that the file stores once and uses again, and not a second copy or a similar picture |
| Second copy of the answers | A form field under a mark belongs to a form that keeps its answers in an older format too. The advice is Sanitize |
| Signature | The file is signed. Removing anything breaks the signature, so it will be removed |
| Marks that were there before | How many redaction marks the file already held, such as those of another program. They are applied too, each in its own colour and with the words that it asks for |

**What it says after.** How many marks it applied, and which drawn shapes it left whole. KlarPDF cannot cut a drawn line
or a drawn box at the edge of a mark. So a shape that is wholly under a mark goes, and a shape that crosses the edge of
one stays. KlarPDF gives the page and the place of each. It does not name a plain background that lies behind the whole
mark, such as the colour of a table's row.

**See this after every case**, unless it says otherwise:

* Each mark is a solid black shape, and nothing shows through it. In the cases, ▇ stands for one. A mark of another
  program has the colour and the words that it asks for (REDACT-30).
* All other text on the page looks and reads as it did before.
* Search for the same words again in the new file. You should see no marks, and the same reports as before.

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

## REDACT-13: One name, all over a file, is removed (app and bridge, not built yet)

Scope table: `visible-text`, `covered-content`, `actualtext`, `field-filled`, `xfa-data`

1. Open `settlement.pdf`, search for "Harkness", and mark all 12 matches. KlarPDF says this before anything is removed:
   * One mark is inside a longer word: Harknesses.
   * The form field "claimant", beside "Full name", will be flattened.
   * The form keeps a second copy of its answers. The advice is Sanitize.
   * No mark covers other text.
2. Apply the marks. The pages now read:

   | Page | The text |
   | ---: | --- |
   | 1 | ▇ v MERIDIAN HARBOUR TRUST |
   | 1 | … between Meridian Harbour Trust and Imogen ▇, of 14 Quay Street, … |
   | 1 | … every claim that Ms ▇ has made … |
   | 1 | The Trust will pay Ms ▇ the sums … |
   | 1 | Neither the Trust nor the ▇es will speak … |
   | 2 | Imogen ▇, in two rows of the table |
   | 2 | Payments to Ms ▇ are made by bank transfer, … |
   | 3 | Imogen ▇, beside "Full name" |
   | 4 | ▇ was carrying a crate … The large "H" is under the mark too |

   On page 4, a black shape is where the signature was. The heading "What happened", just above "Harkness", is whole.
3. Try to type in the box beside "Full name". You cannot. The other fields on the page can still be filled in.
4. Search for "Harkness" again. You should see no marks, and the same 24 reports as in REDACT-07.
5. Search for "5520-1187-0346". You should see 1 mark, labelled "Covered text". The number is still under the old black
   box on page 2, because no mark was on it. The name beside it is gone.

## REDACT-14: Lines close together, and marks that overlap (app and bridge, not built yet)

Scope table: `visible-text`

Each line takes a fresh copy of the file. No mark covers other text.

| File | Search for, and mark | What the page then reads |
| --- | --- | --- |
| `annual-report.pdf`, page 3 | Jürgen Strauß | … Zoë Müller, ▇ and Łucja Żak. … The line below is whole: "May. The lease runs for 2024–2029, and the board—after a long talk—renewed it. Room 14 is free." |
| `annual-report.pdf`, page 3 | Zoë Müller, Jürgen, and then Jürgen Strauß | The new members are José Álvarez, ▇ and Łucja Żak. … The two marks overlap |
| `annual-report.pdf`, page 3 | Müll | … Zoë ▇er, Jürgen Strauß … KlarPDF first says that the mark is inside a longer word: Müller |
| `settlement.pdf`, page 4 | Harkness was | ▇ carrying a crate … The heading above still reads "What happened" |

## REDACT-15: A word drawn at an angle (app and bridge, not built yet)

Scope table: `visible-text`

Page 3 of `phrases.pdf` has three lines, "John Smith, account 4417-9902-5531", with a large grey "SAMPLE" across them.

1. Search for "SAMPLE", and mark it. The mark tilts with the word. It lies over parts of all three lines, so KlarPDF
   says that it also covers "4417-9902-5531" of the first line, "account 4417-9902-5531" of the second, and
   "Smith, account 4417-9902-5531" of the third.
2. Apply it. The letters under the black shape are gone, and the others stay:

   | Line | It reads |
   | ---: | --- |
   | 1 | John Smith, account 4417-990▇ |
   | 2 | John Smith, accoun▇ |
   | 3 | John Sm▇-9902-5531 |
3. In a fresh copy, search for "4417-9902-5531", and mark it. You should see 3 marks. Each also covers "SAMPLE".
4. Apply them. Each line reads "John Smith, account ▇". Of "SAMPLE", only "SA" is left.

## REDACT-16: Text that lies over other text (app and bridge, not built yet)

Scope table: `covered-content`, `text-boxes-and-stamps`, `field-filled`

Each line takes a fresh copy of `overlaps.pdf`.

| Page | Search for, and mark | KlarPDF says | What is left |
| ---: | --- | --- | --- |
| 1 | 1,101 | Also covers 8,201. The yellow text box will be flattened | The rent is ▇ a month |
| 1 | 1,103 | Also covers 8,203 | The rent is ▇ a month |
| 1 | 1,105 | The blank form field will be flattened | The rent is ▇ a month |
| 2 | COPY | Also covers "Paid by Pelican Dredging". The form field will be flattened | P▇ing |
| 2 | Friday | Also covers DRAFT | The next rent is due on ▇RAFT |
| 4 | My PASSPORT is lost | Nothing | Nothing of the line, which was printed twice |

For each of the first three, KlarPDF says afterwards that it left one shape whole: the yellow or white box that lay
over the amount. The mark reaches a little above the box.

Search the new file for each word that KlarPDF named. The first two, "8,201" and "8,203", are gone. "Pelican" and
"DRAFT" are not whole any more.

## REDACT-17: Words that are partly cut off (app and bridge, not built yet)

Scope table: `clipped-text`, `outside-visible-area`

1. Open `page-content.pdf`. Search for "220885-1063303", and mark it. Apply the mark. Page 3 shows "Account ▇". Search
   for "63303", the part that was outside the page. You should see no marks and no reports.
2. In a fresh copy, search for "natural", and mark it. KlarPDF says that the mark is inside a longer word: supernatural.
   Apply it, and search for "super". You should see 1 report, Cut off, because no mark was on that part.
3. In a fresh copy, search for "CUTWORD". It is only a report. Draw a region over its outline (328, 95, 405, 118), and
   apply it. Search for "CUTWORD" again. You should see no marks and no reports.
4. Open `settlement.pdf`. Search for "Abara & Finch Solicitors, for Imogen Harkness", and mark it. The end of it is cut
   off, and lies under the next cell. So the mark goes over both cells, and KlarPDF says that it also covers "Legal
   costs". Apply it. Both are gone, and "2,450" in the last cell stays. KlarPDF says that 2 shapes cross the edge of the
   mark and were left whole: the borders of the two cells.

## REDACT-18: Every way to draw a word (app and bridge, not built yet)

Scope table: `visible-text`, `hidden-text`, `invisible-characters`, `covered-content`, `clipped-text`, `images`, `vector-graphics`

1. Open `page-content.pdf`, search for "WORD", and mark all 23 matches. Apply the marks. The first part of each word
   stays: VISIBLE, WHITE, BANNER, DARK and so on. That holds for words nobody can see too: those in white, in tiny
   letters, and under a box or a picture. Tick Match case, and search for "WHITE", "TINY" and "PHOTO". Each gives one
   mark.
2. Two words go whole, ZEROWORD and NARROWWORD. Their letters have no width, and all stand at the same place. So the
   whole word is under the mark. With Match case ticked, search for "ZERO" and "NARROW". Neither gives a mark or a
   report.
3. KlarPDF says that it left one shape whole: the black box over TIGHTWORD. It is lower than the mark.
4. Search for "WORD" again. You should see no marks, and 3 reports: CUTWORD, OUTSIDEWORD and EDGEWORD.
5. On page 4, no search finds PIXELWORD, which is a picture, or SHAPEWORD, which is drawn shapes. Draw a region over the
   second half of each, (369.6, 163, 425, 189) and (377.2, 200, 425, 218), and apply both. The page shows PIXEL▇ and
   SHAPE▇. Copy the picture out of the file: its second half is blank. The four shapes W, O, R and D are gone.

## REDACT-19: A scan, and words on a photograph (app and bridge, not built yet)

Scope table: `ocr-text`, `images`

1. Open `scanned-letter.pdf`, search for "5520-7713-0846", and mark the 3 matches, on pages 1, 2 and 4. Page 3 has no
   text, so no search can mark it. Draw a region over the number there (85, 239, 192, 253).
2. Apply them. All four pages show "The account number is" and then ▇, on the next line. Copy each page's picture out of
   the file. The number is blank in it, and the rest of the letter is as it was.
3. Open `annual-report.pdf`, search for "the outer wall at dusk", and mark it, on page 2. These are white words on a
   photograph. Apply the mark. The photograph is blank under the mark, and as it was everywhere else. "Photograph:"
   still stands before the mark.

## REDACT-20: A header that every page shares (app and bridge, not built yet)

Scope table: `shared-drawing`

The file keeps the header of `long-report.pdf` once, and its 30 pages all show it.

1. Draw a region over the header of page 3 (60, 25, 200, 45), and apply it. Page 3 has no header any more. Search for
   "Meridian Quarterly Review". You should see 29 marks, one on each of the other pages.
2. In a fresh copy, search for "Meridian Quarterly Review", mark all 30 matches, and apply them. No page has the header.
   The file still keeps that drawing once, and not 30 copies of it.

## REDACT-21: A photograph on two pages (app and bridge, not built yet)

Scope table: `images`, `alt-text`, `page-thumbnail`, `metadata`

Page 2 of `survey.pdf` shows a photograph of a trawler, with the number "LM 417" on its bow. Page 3 shows the same
photograph, smaller.

1. Draw a region over the number on page 2 (165, 318, 240, 342). KlarPDF says this before anything is removed:
   * The picture's description will be replaced: "The trawler Corvina, LM 417, beside the fish quay".
   * The picture is also on page 3, where no mark covers it.
2. Apply it. On page 2, the number is gone and the rest of the photograph is as it was. Page 3 still shows the number.
   Search for "LM 417". You should see no marks and no reports, because the description is now "Picture, partly
   redacted".
3. Copy the photograph of page 2 out of the file. The number is blank in it. It has no photographer's name, no place
   where it was taken, and no preview. The small picture of page 2, which the file kept for the sidebar, is gone.
4. In a fresh copy, draw the same region, and one over the whole small photograph on page 3 (405, 125, 545, 220).
   KlarPDF does not say any more that the picture is on another page. Apply both. Page 3 shows a black box there, with
   "The boat, as on page 2" under it. Now the number is nowhere in the file. It is not in the preview, and not in the
   second version of the photograph, which was there for printing. Search for "Varn". You should see 2 marks and no
   report: the photographer's name is gone too.

## REDACT-22: Drawn shapes: a chart and a table (app and bridge, not built yet)

Scope table: `vector-graphics`

1. On page 3 of `survey.pdf`, draw a region over the bars of February and March, and over the edge of April's bar
   (145, 150, 249, 335). Apply it. The two bars are gone, with their numbers and the names of the months. The bars of
   January, April, May and June are whole.
2. KlarPDF says that 4 shapes cross the edge of the region and were left whole: April's bar, the lines of the grid, the
   line at the foot of the bars, and the red line. It does not name the pale blue panel, which lies behind the whole
   region.
3. In a fresh copy, search for "Crane track", and mark it, on page 1. It is in a pale blue row of a table. Apply it. The
   row reads ▇, 1964, none. The colour and the borders are as they were. KlarPDF names no shape.

## REDACT-23: A link, a video, and nothing left of them in the file (app and bridge, not built yet)

Scope table: `links`, `media`, `earlier-versions`, `unused-objects`

1. Open `whole-file.pdf`. Search for "PAGEWORD", and mark it. On page 1, draw a region over "here" of "click here"
   (360, 130, 391, 151). On page 2, draw one over a corner of the video (320, 162, 350, 190).
2. Apply the three marks. Page 1 reads "click ▇", and clicking "click" opens nothing. The whole video is gone.
3. Look through every part of the new file, as a program for repairing PDFs can. It holds none of these:
   * PAGEWORD.
   * LINKWORD, in the address of the link.
   * VIDEOWORD, the name of the video.
   * EARLIERWORD, in an earlier version of page 1.
   * UNUSEDWORD, in a part that nothing used.
4. Search for "WORD". You should see no marks, and the same 7 reports as in REDACT-06.

## REDACT-24: Comments, text boxes, stamps and highlights (app and bridge, not built yet)

Scope table: `comments`, `text-boxes-and-stamps`, `highlight-marks`, `unapplied-redactions`, `covered-content`

1. Open `annotations.pdf`, search for "WORD", and mark all 8 matches. KlarPDF says this before anything is removed:
   * These will be flattened: two text boxes, a stamp, and a filled box over COVEREDWORD.
   * The highlight and the underline will be removed with their notes: "Check the REMARKWORD here." and "ECHOWORD".
   * The file held 2 redaction marks before.
2. Apply the marks. The page reads MARKED▇, ECHO▇, TYPED▇, SHOWN▇ and STAMP▇. The two marks from before are black
   shapes over OUTLINEDWORD and FILLEDWORD, and no letter of either is left. "COVERED" is still under its filled box.
   "TYPED" is now ordinary text, which you can select and not edit.
3. Search for "WORD" again. You should see no marks, and 2 reports: the sticky note with NOTEWORD, and its reply with
   REPLYWORD. The other three from REDACT-04 went with the marks: two notes, and the old copy of a text box's text.
4. In a fresh copy, draw a region over the sticky note's icon (325, 93, 351, 119), and one over the words "A highlight
   with a note", to the left of the highlight (68, 134, 200, 150). KlarPDF says that the note and its reply will be
   removed. Apply them. The note and the reply are gone. The highlight is there, with its note. Search for "WORD". You
   should see 6 marks, because the two marks from before were applied too. You should see 3 reports: REMARKWORD,
   ECHOWORD and STALEWORD.

## REDACT-25: Form fields (app and bridge, not built yet)

Scope table: `field-filled`, `field-blank`, `xfa-data`

1. Open `form-fields.pdf`, search for "WORD", and mark the 6 matches. KlarPDF says that four fields will be flattened:
   client, on both pages, status, illness and team.
2. Apply the marks. The page reads FIELD▇, SHOWN▇, CHOSEN▇, LIST▇ and ROW▇. These are ordinary text now. The other
   fields can still be filled in.
3. Search for "WORD" again. You should see no marks, and 5 reports: OVERFLOWWORD, SECRETWORD, UNPICKEDWORD, DEFAULTWORD
   and HIDDENWORD. The other four from REDACT-05 went with their fields.
4. In a fresh copy, draw a region on page 1 over the right half of the field with the long answer (430, 198, 530, 222),
   and one over the dropdown with no choice made (324, 300, 528, 324). Apply them. The first field reads "A long answer
   that ▇". KlarPDF says that it left one shape whole, the border of that field. Search for "OVERFLOWWORD", and for
   "UNPICKEDWORD". You should see no marks and no reports: the end of the answer and the choices are gone too.
5. In a fresh copy, draw a region on page 2 over the field there (324, 96, 528, 120), and apply it. Page 1 still shows
   FIELDWORD, as ordinary text. It was the same field.
6. Open `settlement.pdf`. On page 3, draw a region over the empty field beside "Witness" (228, 210, 452, 234). KlarPDF
   says that the form keeps a second copy of its answers, and advises Sanitize. Apply it. Search for "Priya Nair", a
   choice of that field. You should see no marks and no reports.

## REDACT-26: Words for screen readers (app and bridge, not built yet)

Scope table: `actualtext`, `abbreviation`, `alt-text`, `vector-graphics`

1. Open `lease.pdf`. Search for each of these in turn, and mark it: "Once", "Northgate", "3 May", "Doctor" and "John".
   Then draw a region over the left half of the red seal (470, 385, 505, 445). KlarPDF says that the seal's description
   will be replaced: "Seal of the ALTWORD Trust".
2. Apply the six marks. Where a tag gave words for a place, copying the text now gives only the letters left there:

   | The page shows | What the file does not hold any more |
   | --- | --- |
   | ▇ a year the tenant pays the rent, … The blue square with the "O" is gone | The "O" of its tag |
   | The quay is let to ▇ for ten years. The mark is on two lines | Northgate Stone Ltd |
   | The first payment was paid in full on ▇. | 3 May, on the page and in the tag |
   | Seen by ▇, harbour master. | Doctor Lee |
   | For the landlord: ▇ 24 March 2026 | John Smith |
3. The seal stays whole under the black shape, and its right half shows. KlarPDF says that it left 2 shapes whole.
   Search for "ALTWORD". You should see no marks and no reports.

## REDACT-27: A region over a layer that is off (app and bridge, not built yet)

Scope table: `layer-on`, `layer-off`

Open `layers.pdf`. Draw one region over all the words on the right (320, 90, 480, 400), and apply it. The words on the
left still show. Search for "WORD". You should see no marks and no reports. A region removes what is under it in every
layer. So the 4 words in layers that are off went too, and nothing of them shows: OFFWORD, PAPERWORD, BOXEDWORD and
MUTEDWORD.

## REDACT-28: A signed file (app and bridge, not built yet)

Scope table: `signatures`, `field-filled`

`survey.pdf` is signed by Edda Varn. Another PDF program says that the signature is valid, and that it does not know the
signer.

1. Search for "Varn", and mark the 2 matches: one in the first line, and one in the picture of the signature. KlarPDF
   says that the file is signed by Edda Varn, and that the signature will be removed. Apply them. Page 1 reads
   "Edda ▇ surveyed the fish quay". The picture of the signature is still there, and reads "Signed by Edda ▇,
   17 April 2026".
2. Open the new file in another PDF program. It says nothing about a signature, neither a valid one nor a broken one.
   Look through every part of the file. It does not hold the signer's email address, edda.varn@harbour.example.
3. In a fresh copy, search for "Ice house", and mark it. KlarPDF says the same about the signature, although the mark is
   nowhere near it.

## REDACT-29: Text written from top to bottom (app and bridge, not built yet)

Scope table: `visible-text`

1. Open `downwards.pdf`. Search for "港区", and mark the 2 matches: one in the column on the right, and one in the line at
   the foot. Then search for "注", the small letter in the column on the left, and mark it.
2. Apply the 3 marks. Each black shape is on the letters it is for, and on no other. In the column on the right, "東京都"
   is above it and "の魚市場" is below it. In the column on the left, "魚市場" is above it and "東京都" is below it. All of
   these stand where they did before.

## REDACT-30: Words that another program's marks ask for (app and bridge, not built yet)

Scope table: `unapplied-redactions`

An office that gives out a copy of a letter often says why something is missing, such as "Exemption 6". A redaction mark
can hold such words. They are printed on the bar when the mark is applied. `released.pdf` has nine marks that another
program made and did not apply. Each shows as a red outline.

1. Open `released.pdf`, and search for "Holm". You should see 1 mark, on "Dear Mr Holm". You should also see 1 report, a
   comment that says "Ask Mr Holm": one of the marks will print these words. Mark the match. KlarPDF says that the file
   held 9 redaction marks before.
2. Apply the marks. The page looks like this:

   | Where | What you should see |
   | --- | --- |
   | After "Dear Mr" | A black bar with no words. It is your mark |
   | After "made by" | A black bar with (b)(6) in its middle |
   | After "who", and at the start of the next line | Two black bars of one mark. The words are there once, on the longer bar: Exemption 6 |
   | After "telephone number is" | A black bar with yellow words, as large as fits: Ask Mr Holm |
   | The line about the lawyer | A black bar with white words in the middle: Exemption 5, the advice of a lawyer. The mark asks for red words, and for no colour for the bar |
   | After "licence" | A small black bar. The words are tiny, and all of them are there: Exemption 4 |
   | The lines about the crane | A grey area with WITHHELD, 8 times on each of 4 lines. None is cut off |
   | After "The trust paid" | A blue bar with white words: Removed by the Records Office. The mark has a drawing of its own, which is longer than the bar. The full stop after it still shows |
   | Page 2, after "insurer," | A black bar with Exemption 4. It reads from left to right, as the page does. The bar is one whole shape |
   | Page 2, after "from" | A black bar with 非公開 at its right end |

3. Select the words on a bar, and copy them. They are ordinary text now. Search for "Exemption". You should see 4 matches,
   3 on page 1 and 1 on page 2.
4. Search for "Varn", for "Quay" and for "Brandt". You should see no marks and no reports.
5. Search for "Holm". You should see 1 mark, on "Ask Mr Holm", and no reports.
