# REDACT: Redaction

Taking words and areas out of a file for good. In the app, this is Tools ▸ Find and Redact…, Tools ▸ Redact, and
saving. In the bridge, it is `mark_text`, `mark_regions` and `apply_redactions`.

REDACT-01 to REDACT-12 are for M214: the words that a search finds in the file and cannot mark. REDACT-13 to REDACT-30
are for M215: what each mark covers, and what goes when the marks are applied. REDACT-31 to REDACT-46 are for M216: the
app's windows, and marks together with the app's other features. REDACT-47 to REDACT-57 are for M217: the bridge's
tools. [M216](../../docs/milestones/M216.md) builds this for the app, and [M217](../../docs/milestones/M217.md) for the
bridge. REDACT-39 is for [M218](../../docs/milestones/M218.md): no export and no printing while there are marks. REDACT-58 is
dropped.

**"Search for"** means this in every case here:

* In the app, choose Tools ▸ Find and Redact…, type the words and press Enter. It does not mean the find bar (Ctrl+F).
* In the bridge, call `mark_text` with the words. It does not mean the tool `search`.

Match case and Whole words are not ticked, unless a case says so.

**A mark.** Find and Redact puts a mark on each match that has a place on the page. Saving, or `apply_redactions`,
then removes what is under the marks.

**A report.** The file can hold the same words where no mark can go, such as in its title. Find and Redact does not
remove those. It says where they are, and what to do about them. In the app, they are in a list of their own, apart
from the marks, called "Stays in the file". In the bridge, they are a list of their own in the reply of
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

**Applying the marks** removes what is under them. In the app, choose File ▸ Save As…, type a new name, and confirm. In
the bridge, call `apply_redactions` on the marked copy. A letter goes when any of its ink is under a mark.

**What KlarPDF says before anything is removed.** On one mark:

| It says | When |
| --- | --- |
| Inside a longer word | The match is only a part of a word. It names the word. The rest of the word stays |
| Also covers | The mark lies over other text that shows, and that text will go too. It names the words. Words that another mark of yours is for are not named |
| Its words are gone | You deleted what the mark was made for, such as a text box. The mark is still there, and does not cover those words any more. In the app only |

And for all the marks together:

| It says | When |
| --- | --- |
| Will be flattened | A comment, a text box, a stamp or a form field is under a mark. It names each one. Flattening draws what it shows into the page, so nobody can edit it any more. A sticky note shows no text, so it is just removed |
| Will be removed with its note | A mark touches words that are highlighted, underlined or struck out. The highlight goes, and so does its note. It gives the text of the note |
| Picture description | A mark touches a picture that has a description for screen readers. It gives the old description. The new one will be "Picture, partly redacted" |
| Picture on other pages | A mark touches a picture, and other pages show the same picture with no mark on it. It names those pages. It finds only a picture that the file stores once and uses again, and not a second copy or a similar picture |
| Second copy of the answers | A form field under a mark belongs to a form that keeps its answers in an older format too. The advice is Sanitize |
| Signature | The file is signed. Any change to the file breaks the signature, so it will be removed |
| Marks that were there before | How many redaction marks the file already held, such as those of another program. They are applied too, each in its own colour and with the words that it asks for |

**What it says after.** How many marks it applied, and which drawn shapes it left whole. KlarPDF cannot cut a drawn line
or a drawn box at the edge of a mark. So a shape that is wholly under a mark goes, and a shape that crosses the edge of
one stays. KlarPDF gives the page and the place of each. It does not name a plain background that lies behind the whole
mark, such as the colour of a table's row.

### What the app shows

**The Find and Redact panel.** Tools ▸ Find and Redact… opens it, on the right side of the window. It never covers the
page. So you can scroll the page, draw a region on it or undo a step while the panel is open. Drag its edge to make it
wider or narrower. It cannot be taken out of the window. Each window has a panel of its own, for its own file.

It has three sections, one below the other. Click the heading of a section to fold it, and click it again to open it.
Drag the line between two sections to make one of them larger. Each list scrolls by itself. **Each place is in one
section only.**

1. **Search** has the places that you have not decided on yet.
   * At the top are the box for the words, the button Search, and the options Match case and Whole words. Before a
     search, it says in a few words how marking works.
   * Then it says how many matches there are, and how many of them are under a mark already, such as "12 matches, 11 of
     them under a mark". It also says how many the options leave out, and the words they are in.
   * The list has each match that is not under a mark. Each has a tick box, its page and the words around it. A second
     line gives the match's labels, such as "Covered text", and what KlarPDF says about its mark, such as "Inside a
     longer word: Harknesses". Each label is in a small blue tag, in this list and in the two others, so that nobody takes
     it for text of the file. Each match in the list is highlighted on its page.
   * **Mark for Redaction** puts a mark on each match that is ticked. The match then moves from this list to Marks.
2. **Marks** has every mark in the document. Its heading has the number, such as "Marks (12)".
   * The marks are in groups: one for each search, such as "Harkness, whole words", then Selected text, then Areas for
     the regions you drew, and Marks that were there before. Click the heading of a group to fold it.
   * Each row has the page and the words, and what KlarPDF says about the mark.
   * **The × at the end of a row** takes that mark away. So does the Delete key, when the row is selected. The × of a
     group takes away all its marks. Each is one step for Edit ▸ Undo. A match whose mark is gone goes back to Search,
     or to "Stays in the file" when you have searched for something else since.
   * **Apply and Save As…** asks for a new name, and then does what saving does. It suggests the file's name with
     "-redacted" after it.
3. **Stays in the file** has what no mark will remove, such as "Stays in the file (25)". It speaks of the last search,
   of each search that has a mark in the document, and of each that found only reports. There is a group for each of
   these, with the words that were searched for:
   * **matches with no mark**: those that you did not mark before you searched for something else;
   * **left out by the options**: words such as "Harknesses", when Whole words is ticked;
   * **no mark possible**: the reports, each with the kind of place and the advice. Each that has a place is outlined on
     its page. A report that lies wholly under a mark is not here, because it goes.

   A row of the first two has the button **Mark**, which puts a mark on that place. So has the group.

A list with nothing in it does not show.

Click a row in any section, and the page goes to that place. The arrow keys move along the rows, and Enter goes to the
place.

**Closing the panel** takes the highlights and the outlines off the pages. The marks stay. Open the panel again, and all
three sections are as they were.

**When you change the document in another way**, such as by deleting a comment, the places that were found may not be
right any more. So KlarPDF searches again for everything, without being asked. The old rows of Search and of "Stays in
the file" go, with their numbers, their highlights and their outlines, and the new ones come page by page. A match that
you took the tick off has none afterwards, and each list is scrolled to where it was. The list of marks is always right,
and stays. While the panel is closed, KlarPDF does not search. It does when you open the panel.

When KlarPDF cannot read all of the document, the panel says so, and lists nothing. It then has a button, **Look
Again**.

The find bar and this panel are not open at the same time. Opening one closes the other.

**A mark on the page** is a black shape with a thin red line around it. It lies over everything else on the page. To
take it away, right-click it and choose Remove redaction, or use the × in the panel. One click of Mark for Redaction is
one step for Edit ▸ Undo.

**What is under a mark cannot be moved or changed.** A mark covers a place on the page. If a text box moved away from
it, the words would stay in the file. So while a mark touches a text box, a stamp, a drawn shape, a sticky note or a
form field, you cannot move it, change its size or style, or type in it. This is so for your own and for those of
another program. When you try, KlarPDF says why, in a short message beside it: "This text box has a redaction mark on
it. Remove the mark to move or change it." You can still delete it, because its words then go too.

**The question before saving.** With marks in the document, File ▸ Save and File ▸ Save As… ask before they write
anything. A window says how many marks there are, that everything under them goes for good, and which file it writes or
replaces. Under that is a list of all that KlarPDF says before anything is removed, each with its page. A longer word
that several marks are inside of is there once, with the number of marks. The buttons are Apply and Save, and Cancel.

**When the save replaces the file that is open,** the question also warns that KlarPDF keeps no copy of it. It then has
one more button, **Apply and Save As…**. That asks for another name, and suggests the file's name with "-redacted" after
it. The file that was open stays as it is. Enter chooses this button. It does not matter whether the panel is open.

**After saving,** the panel opens if it was closed. The section Marks is empty, and says how many marks were applied and
that KlarPDF checked the new file. Then KlarPDF looks for the words again in the new file, and "Stays in the file" shows
what is still there:

* the shapes left whole, in a group of their own;
* for each search that had a mark applied, and for each that found only reports: the matches with no mark, what the
  options leave out, and the reports.

Words that are gone from the file are not there. When all the words are gone, the section says 0 and has no list. A
search whose matches you all left alone is not there either.

When the save closes the window, all this shows in a window of its own.

**No export and no printing while there are marks.** Everything under File ▸ Export, and File ▸ Print…, first needs a
document with no marks, your own or those of another program. Otherwise a window says "Apply the redaction marks first",
with how many marks the document has. Its buttons are Cancel, and Show Marks, which opens the panel. Nothing else in
KlarPDF waits for the marks: you can scroll, search, type, turn pages and save as before.

**When something goes wrong.** No test PDF makes these two happen, so unit tests check them:

* PDFium cannot read a page. The panel then names the page: "The second check could not read page 3. Only
  KlarPDF looked for the words there."
* The check of the new file finds something, such as a letter under a mark. Then nothing is saved. KlarPDF says what it
  found and on which page. Your file is as it was, and the marks are still on the pages.

### What the bridge shows

**Marking and removing are two steps.** `mark_text` takes words, and `mark_regions` takes areas. Each writes its marks
into a copy of the file, the **marked copy**. Nothing is removed yet. In the marked copy, each mark is a red outline,
and every word can still be read. `apply_redactions` then removes what is under the marks, and the marked copy becomes
the redacted file. So there are two files at the end: the one you gave, as it was, and the redacted one.

**Which file a call writes.** This is the same for the three tools:

| The file given as `path` | With `out` | With no `out` |
| --- | --- | --- |
| A marked copy | Writes a new file. The marked copy stays as it was | Changes the marked copy itself |
| Any other file | Writes a new file | Refused |

"Any other file" can be the original, a file that only another program has marked, or a file whose marks are applied.
KlarPDF knows a marked copy by a sign that it leaves on its own marks. Applying the marks takes the sign away.

**The reply of `mark_text`** says that nothing is removed yet. For each text you asked for, it has these:

* **The marks.** Each has an ID that stays the same, its page, its place, and the words with those around them. It also
  has the match's labels, and what KlarPDF says about that mark. A match that is under a mark already gets no second one.
  The reply says how many of these there are.
* **The reports**, each with its kind, its page, its place and the advice. A report that lies wholly under a mark is not
  there, because it goes.
* **What the options leave out**: how many, all the words they are in, and their pages.

Then it has these for the marked copy as a whole: how many marks it holds, how many of them were there before, and all
that KlarPDF says before anything is removed. That is about every mark in the copy, and not only about the new ones.

When there is nothing to mark, no file is written. The reply says so, and still lists the reports.

**The reply of `mark_regions`** has each region's mark, with its ID and the words that show under it. Then it has the
same for the marked copy as a whole. One region is one mark. A region is a page and a box. It can also be what another
tool gave, just as it is: a match, a report, a comment, a form field, a link or a picture.

**The reply of `apply_redactions`** has how many marks it applied, the shapes it left whole, and what it flattened or
removed. It says that KlarPDF and PDFium both checked the new file. `reject` takes the IDs of the marks that you do not
want. These are taken out of the file, and what is under them stays. The reply names each one, with its words.

**`get_pictures`** gives each picture's page and its exact place. A region removes a picture only when it covers all of
it. Otherwise, the rest of the picture stays.

**When something goes wrong.** No test PDF makes these two happen, so unit tests check them:

* PDFium cannot read a page. The reply then names the page, and says that only KlarPDF looked for the words there.
* The check of the new file finds something, such as a letter under a mark. Then `apply_redactions` fails, and says what
  it found and on which page. No new file is written. The marked copy is as it was, with its marks.

### After every case

**See this after every case**, unless it says otherwise:

* Each mark is a solid black shape, and nothing shows through it. In the cases, ▇ stands for one. A mark of another
  program has the colour and the words that it asks for (REDACT-30).
* All other text on the page looks and reads as it did before.
* Search for the same words again in the new file. You should see no marks, and the same reports as before.

The scope table, [`docs/redaction-scope.md`](../../docs/redaction-scope.md), decides what is marked and what is
reported. [`pdfs/README.md`](../pdfs/README.md) says what each test PDF holds.

## REDACT-01: Text cut off, and text outside the page (app and bridge)

Scope table: `clipped-text`, `outside-visible-area`, `reported-out-of-view`, `partly-cut-off`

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

## REDACT-02: Layers that are off (app and bridge)

Scope table: `layer-on`, `layer-off`, `one-search`

Open `layers.pdf`, and search for "WORD". You should see 5 marks, the same words Find finds (FIND-21). You should see 4
reports of the kind Hidden layer, and each advises Sanitize:

* OFFWORD, in a layer that is off;
* PAPERWORD, in a layer that shows on paper and not on screen;
* BOXEDWORD, in a text box in the layer that is off;
* MUTEDWORD, in a sticky note in the same layer.

Each has an outline at its place on the page, although nothing shows there. The note is a Hidden layer report, and not a
Comment, because the reader cannot open it.

## REDACT-03: Words for screen readers (app and bridge)

Scope table: `actualtext`, `alt-text`, `tags-to-nothing`, `extra-look`, `reported-no-place`

1. Open `screen-reader.pdf`, and search for "WORD". You should see 3 marks, and 2 reports:
   * "Photo of the ALTWORD bridge": Picture description, with an outline around the blue box. The advice is to draw a
     region over the picture.
   * "Signed: LOSTWORD": Deleted content, with no place. The advice is Sanitize.
2. Search for "John Smith". You should see 1 mark, on the whole signature, and no report. The signature is on the page,
   so a mark can go on it.

## REDACT-04: Comments, and the names on them (app and bridge)

Scope table: `comments`, `highlight-marks`, `text-boxes-and-stamps`, `reported-no-place`

1. Open `annotations.pdf`, and search for "WORD". You should see 8 marks, and 5 reports:
   * NOTEWORD, REPLYWORD, REMARKWORD and ECHOWORD: Comment. The advice is to edit or delete the comment. ECHOWORD also
     has a mark, on the page.
   * STALEWORD: Hidden comment. It is an old copy of a text box's text, and the box shows other words.
2. Search for "Priya". You should see no marks, and 2 reports: the comment "Ask Priya about the NOTEWORD figure.", and a
   Comment author.
3. Search for "Sam". You should see 1 report, a Comment author: the reply to the note is by Sam, and does not say so in
   its text.

## REDACT-05: What form fields hold and do not show (app and bridge)

Scope table: `field-filled`, `field-blank`, `field-hidden`, `one-search`, `extra-look`, `reported-no-place`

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

## REDACT-06: Words in the file, but on no page (app and bridge)

Scope table: `bookmarks`, `metadata`, `xfa-data`, `links`, `javascript`, `attachments`, `media`, `search-index`, `app-private-data`, `earlier-versions`, `unused-objects`, `extra-look`, `reported-no-place`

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

## REDACT-07: One name, all over a file (app and bridge)

Scope table: `visible-text`, `covered-content`, `clipped-text`, `outside-visible-area`, `layer-off`, `actualtext`, `alt-text`, `tags-to-nothing`, `comments`, `highlight-marks`, `text-boxes-and-stamps`, `field-filled`, `field-blank`, `field-hidden`, `xfa-data`, `bookmarks`, `metadata`, `gets-a-mark`, `extra-look`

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

## REDACT-08: A person the page never names (app and bridge)

Scope table: `field-filled`, `field-blank`, `tags-to-nothing`, `xfa-data`, `metadata`, `nothing-to-mark`

1. Open `settlement.pdf`, and search for "Tobias Harkness". You should see no marks, and 5 reports: two of Form data,
   one of Deleted content, one of Old form data, and the photograph's Document properties. In the app, there is nothing
   to mark, and the reports are still listed. In the bridge, `mark_text` writes no file. Its reply says so, and lists
   the reports.
2. Search for "Rosalind". You should see no marks and no reports, and KlarPDF says that the file does not hold the word
   in any place it looks.

## REDACT-09: Match case and Whole words, on marks and on reports (app and bridge)

Scope table: `options-leave-out`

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

## REDACT-10: More words left out than there is room for (app and bridge)

Scope table: `options-leave-out-many`

Open `annual-report.pdf`. Tick Whole words, and search for "in". You should see 31 marks. 59 more are not included, in
44 different words. The first ten are named: meeting, spring, begin, winter, Corvina, inner, basin, findings,
footing and engineers. Then it says that there are 34 others.

In the app, "Stays in the file" lists all 59, each with its page. In the bridge, the reply names them all.

## REDACT-11: A number only the second check finds (app and bridge)

Scope table: `visible-text`, `second-check`

Open `settlement.pdf`, and look at the top of page 3. The claim number is "44179902", with its digits set apart. The
search never joins digits that stand apart, because in a table they are often separate cells.

1. Search for "44179902". You should see no marks, and 1 report: Second check, on page 3, with an outline around the
   number. The advice is to draw a region over it.
2. Search for "4 4 1 7 9 9 0 2". You should see 1 mark, on the same number, and no report.

## REDACT-12: What you changed and did not save (app)

Scope table: `outside-visible-area`, `comments`, `metadata`, `field-filled`

1. Open `long-report.pdf`, and go to page 4. "heron" is in the upper half of the page. Choose Tools ▸ Crop Pages, drag
   over the lower half, and choose This Page. Search for "heron". You should see 5 marks, and 1 report: Outside the
   page, on page 4.
2. Leave the panel open. Take the tick off the match on page 28, and choose Tools ▸ Remove Crop. KlarPDF searches again
   without being asked. You should see 6 matches, one of them on page 4, and no report. Only the one on page 28 has no
   tick. Take the tick off the one on page 4 too.
   * Choose Edit ▸ Undo. The match on page 4 goes, and the report is back. Put the tick on the match on page 28 again.
   * Choose Edit ▸ Redo. The report goes. The match on page 4 is back. It is the only one with no tick.
   * Show the Pages tab, click page 1, and choose Edit ▸ Delete Pages. The matches are on pages 3, 8, 8, 16, 20 and 27.
     Only the one on page 3 has no tick.

   Choose Edit ▸ Undo twice.
3. Close the panel. Choose File ▸ Properties…, and type "The heron survey" as the title. Choose Tools ▸ Note, select
   "Page 2" at the top of page 2, and type "Count the heron again". Search for "heron". You should see 5 marks and 3
   reports: a Comment on page 2, the one on page 4, and Document properties.
4. Close the panel. Choose Edit ▸ Undo until it cannot be chosen, and search again. You should see 6 marks and no
   report.
5. Open `form-fields.pdf`. In the field beside "A field too short for its value", type "Ask the harbour office in Lower
   Meridian about the pelican". Search for "pelican". You should see no marks, and 1 report: Form data.

## REDACT-13: One name, all over a file, is removed (app and bridge)

Scope table: `visible-text`, `covered-content`, `actualtext`, `field-filled`, `xfa-data`, `mark-in-longer-word`, `flatten-before-redaction`, `flatten-warning`, `flatten-only-under-marks`, `reports-only`, `nothing-left-under-marks`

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

## REDACT-14: Lines close together, and marks that overlap (app and bridge)

Scope table: `visible-text`, `mark-in-longer-word`, `outside-marks-unchanged`

Each line takes a fresh copy of the file. No mark covers other text.

| File | Search for, and mark | What the page then reads |
| --- | --- | --- |
| `annual-report.pdf`, page 3 | Jürgen Strauß | … Zoë Müller, ▇ and Łucja Żak. … The line below is whole: "May. The lease runs for 2024–2029, and the board—after a long talk—renewed it. Room 14 is free." |
| `annual-report.pdf`, page 3 | Zoë Müller, Jürgen, and then Jürgen Strauß | The new members are José Álvarez, ▇ and Łucja Żak. … The two marks overlap |
| `annual-report.pdf`, page 3 | Müll | … Zoë ▇er, Jürgen Strauß … KlarPDF first says that the mark is inside a longer word: Müller |
| `settlement.pdf`, page 4 | Harkness was | ▇ carrying a crate … The heading above still reads "What happened" |

## REDACT-15: A word drawn at an angle (app and bridge)

Scope table: `visible-text`, `mark-covers-other-text`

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

## REDACT-16: Text that lies over other text (app and bridge)

Scope table: `covered-content`, `text-boxes-and-stamps`, `field-filled`, `mark-covers-other-text`, `flatten-warning`, `printed-twice`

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

## REDACT-17: Words that are partly cut off (app and bridge)

Scope table: `clipped-text`, `outside-visible-area`, `partly-cut-off`, `mark-in-longer-word`, `mark-covers-other-text`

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

## REDACT-18: Every way to draw a word (app and bridge)

Scope table: `visible-text`, `hidden-text`, `invisible-characters`, `covered-content`, `clipped-text`, `images`, `vector-graphics`, `gets-a-mark`, `nothing-left-under-marks`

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

## REDACT-19: A scan, and words on a photograph (app and bridge)

Scope table: `ocr-text`, `images`, `outside-marks-unchanged`, `marks-painted-solid`

1. Open `scanned-letter.pdf`, search for "5520-7713-0846", and mark the 3 matches, on pages 1, 2 and 4. Page 3 has no
   text, so no search can mark it. Draw a region over the number there (85, 239, 192, 253).
2. Apply them. All four pages show "The account number is" and then ▇, on the next line. Copy each page's picture out of
   the file. The number is blank in it, and the rest of the letter is as it was.
3. Open `annual-report.pdf`, search for "the outer wall at dusk", and mark it, on page 2. These are white words on a
   photograph. Apply the mark. The photograph is blank under the mark, and as it was everywhere else. "Photograph:"
   still stands before the mark.

## REDACT-20: A header that every page shares (app and bridge)

Scope table: `shared-drawing`

The file keeps the header of `long-report.pdf` once, and its 30 pages all show it.

1. Draw a region over the header of page 3 (60, 25, 200, 45), and apply it. Page 3 has no header any more. Search for
   "Meridian Quarterly Review". You should see 29 marks, one on each of the other pages.
2. In a fresh copy, search for "Meridian Quarterly Review", mark all 30 matches, and apply them. No page has the header.
   The file still keeps that drawing once, and not 30 copies of it.

## REDACT-21: A photograph on two pages (app and bridge)

Scope table: `images`, `alt-text`, `page-thumbnail`, `metadata`

Page 2 of `survey.pdf` shows a photograph of a trawler, with the number "LM 417" on its bow. Page 3 shows the same
photograph, smaller.

1. Draw a region over the number on page 2 (165, 318, 240, 342). KlarPDF says this before anything is removed:
   * The picture's description will be replaced: "The trawler Corvina, LM 417, beside the fish quay".
   * The picture is also on page 3, where no mark covers it.
   * The file is signed by Edda Varn, and the signature will be removed (REDACT-28).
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

## REDACT-22: Drawn shapes: a chart and a table (app and bridge)

Scope table: `vector-graphics`

1. On page 3 of `survey.pdf`, draw a region over the bars of February and March, and over the edge of April's bar
   (145, 150, 249, 335). Apply it. The two bars are gone, with their numbers and the names of the months. The bars of
   January, April, May and June are whole.
2. KlarPDF says that 4 shapes cross the edge of the region and were left whole: April's bar, the lines of the grid, the
   line at the foot of the bars, and the red line. It does not name the pale blue panel, which lies behind the whole
   region.
3. In a fresh copy, search for "Crane track", and mark it, on page 1. It is in a pale blue row of a table. Apply it. The
   row reads ▇, 1964, none. The colour and the borders are as they were. KlarPDF names no shape.

## REDACT-23: A link, a video, and nothing left of them in the file (app and bridge)

Scope table: `links`, `media`, `earlier-versions`, `unused-objects`, `clean-file`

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

## REDACT-24: Comments, text boxes, stamps and highlights (app and bridge)

Scope table: `comments`, `text-boxes-and-stamps`, `highlight-marks`, `unapplied-redactions`, `covered-content`, `flatten-before-redaction`, `flatten-warning`, `drawn-shapes`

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

## REDACT-25: Form fields (app and bridge)

Scope table: `field-filled`, `field-blank`, `xfa-data`, `flatten-before-redaction`, `flatten-only-under-marks`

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

## REDACT-26: Words for screen readers (app and bridge)

Scope table: `actualtext`, `abbreviation`, `alt-text`, `vector-graphics`, `tag-text-goes-whole`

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

## REDACT-27: A region over a layer that is off (app and bridge)

Scope table: `layer-on`, `layer-off`

Open `layers.pdf`. Draw one region over all the words on the right (320, 90, 480, 400), and apply it. The words on the
left still show. Search for "WORD". You should see no marks and no reports. A region removes what is under it in every
layer. So the 4 words in layers that are off went too, and nothing of them shows: OFFWORD, PAPERWORD, BOXEDWORD and
MUTEDWORD.

## REDACT-28: A signed file (app and bridge)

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

## REDACT-29: Text written from top to bottom (app and bridge)

Scope table: `visible-text`

1. Open `downwards.pdf`. Search for "港区", and mark the 2 matches: one in the column on the right, and one in the line at
   the foot. Then search for "注", the small letter in the column on the left, and mark it.
2. Apply the 3 marks. Each black shape is on the letters it is for, and on no other. In the column on the right, "東京都"
   is above it and "の魚市場" is below it. In the column on the left, "魚市場" is above it and "東京都" is below it. All of
   these stand where they did before.

## REDACT-30: Words that another program's marks ask for (app and bridge)

Scope table: `unapplied-redactions`, `marks-painted-solid`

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

## REDACT-31: The panel, the marks and undo (app)

Scope table: `visible-text`, `clipped-text`, `mark-then-apply`, `options-start-off`

1. Open `settlement.pdf`, and choose Tools ▸ Find and Redact…. The panel opens on the right, with the sections Search,
   Marks (0) and Stays in the file (0). They begin at the top of the panel, and the space that is left is below them. No
   other window shows, not even for a moment.
2. Search for "Harkness". You should see 12 matches, each with a tick. The row of "Harknesses" also says "Inside a longer
   word: Harknesses". "Stays in the file" has 24 places where no mark is possible. The kind of each place is in a blue
   tag. So are the labels of the matches, such as "Covered text". The rows with no label have no tag.
3. In "Stays in the file", click "… Finch Solicitors, for Imogen Harkness". The page goes to the table on page 2. An
   outline shows where the words are cut off.
4. Take the tick off "Harknesses", and click Mark for Redaction. There are 11 marks on the pages. The section Marks has
   11 rows, in the group "Harkness". Search says "12 matches, 11 of them under a mark". Its list has only "Harknesses",
   with no tick.
5. On page 1, right-click the mark on "HARKNESS" in the heading, and choose Remove redaction. Only that mark goes. Its row
   is in the list of Search again, and Marks has 10 rows.
6. Choose Edit ▸ Undo. The mark is back, on the page and in Marks. Choose Edit ▸ Undo again. All 11 marks are gone, and
   all 12 matches are in Search. Choose Edit ▸ Redo. All 11 are back.
7. In Marks, only one of the 11 is labelled "Covered text": the name under the black box on page 2, which was there
   before.
8. Close the panel. The highlights and the outlines go. The 11 marks stay.
9. Choose File ▸ Save As…, type a new name, and choose Apply and Save. The panel opens again. Marks is empty, and says
   that 11 marks were applied. "Stays in the file" has two groups for "Harkness": 1 match with no mark, and 24 places
   where no mark is possible. Click the match. The page goes to "Neither the Trust nor the Harknesses will speak".

## REDACT-32: A region over a report, and a change to the document (app)

Scope table: `visible-text`, `highlight-marks`

1. Open `settlement.pdf`, and search for "44179902". You should see no matches, and 1 report in "Stays in the file":
   Second check. You cannot click Mark for Redaction. Click the report. The page goes to the claim number on page 3,
   with an outline around it.
2. Leave the panel open. Choose Tools ▸ Redact, and drag from just outside one corner of the outline to just outside the
   opposite corner. The number is under a mark. The report is gone from "Stays in the file". Marks has 1 row, under
   Areas.
3. Search for "Harkness". You should see 12 matches and 24 reports. Mark none of them.
4. Scroll down in "Stays in the file", until the last report on page 1 is no longer in the list. On page 1, right-click
   the highlighted words, and delete the highlight. KlarPDF searches again without being asked. You should see 12
   matches and 23 reports: the note on that highlight is gone. The list is still scrolled down, and the mark on page 3
   is still in Marks.
5. Save under a new name. The panel says that 1 mark was applied. "Stays in the file" says 0, and has no list. It does
   not name "44179902", because that is gone. It does not name "Harkness", because you left all its matches alone.

## REDACT-33: Several words, and one save (app)

Scope table: `visible-text`, `covered-content`

1. Open `settlement.pdf`. Tick Whole words, and search for "Harkness". You should see 11 matches, 24 reports, and "1 more
   is not included: Harknesses". Click Mark for Redaction.
2. Without closing the panel, search for "5520-1187-0346", and mark the 1 match. Marks has two groups now, with 11 rows
   and 1. "Stays in the file" still has what is left of "Harkness": Harknesses, and the 24 places.
3. Search for "Tobias Harkness". You should see no matches and 5 reports. They are in a group of their own, and those of
   "Harkness" are still there.
4. Search for "Trust". You should see 10 matches. Mark none. Search for "5520-1187-0346" again. Search says "1 match,
   under a mark already", and "Trust" is not in "Stays in the file".
5. Save under a new name. The question speaks of 12 marks. "Stays in the file" then has this:

   | Words | What is still in the file |
   | --- | --- |
   | Harkness, whole words | 24 places where no mark is possible, and 1 left out by Whole words: Harknesses |
   | Tobias Harkness | 5 places where no mark is possible |

   It does not name "5520-1187-0346", because that is gone, and it does not name "Trust".

## REDACT-34: Marks made by selecting text (app)

Scope table: `visible-text`, `actualtext`, `field-filled`, `manual-selection`

Selecting text makes the same mark as searching for it. Each line takes a fresh copy of the file. For the first three,
select the text, right-click it, and choose Redact Selection. For the others, choose Tools ▸ Redact first, and then drag
over the text. Save each under a new name.

| File | Select | What you should then see |
| --- | --- | --- |
| `annual-report.pdf`, page 3 | "Jürgen Strauß" | The same as in the first line of REDACT-14. The line below is whole |
| `phrases.pdf`, page 3 | "SAMPLE", with a double-click | The mark tilts with the word. The question says that it also covers the words of three lines, and the lines then read as in REDACT-15 |
| `phrases.pdf`, page 3 | "4417-9902-5531" in the second line | The question says that the mark also covers "SAMPLE". The second line reads "John Smith, account ▇". The other two are whole. Of "SAMPLE", only "SA" and "E" are left |
| `settlement.pdf`, page 1 | From "This agreement" to "2 May 2025." | One mark, with a bar on each of the 3 lines. No bar has a gap that would show where a word ends. The heading above and the paragraph below are whole |
| `lease.pdf` | From "For the landlord:" to the end of the signature | Both are gone. "24 March 2026" is still there. Search for "John Smith". You should see no marks and no reports |
| `settlement.pdf`, page 3 | From "Full name" into the field beside it | The mark is only on "Full name". The field still shows "Imogen Harkness", and you can type in it |

## REDACT-35: Marks go with their pages (app)

Scope table: `visible-text`, `outside-visible-area`

1. Open `long-report.pdf`. Search for "heron", and mark the 6 matches: 2 on page 9, and 1 each on pages 4, 17, 21 and 28.
   Close the panel.
2. Go to page 4. Choose Tools ▸ Crop Pages, drag over the lower half, and choose This Page. The mark is not on the part
   that shows.
3. Choose View ▸ Sidebar. In the Pages tab, do this in order:
   * click page 17, and choose Edit ▸ Rotate Right;
   * click page 28, and choose Edit ▸ Delete Pages;
   * click page 9, and choose Edit ▸ Duplicate Pages;
   * drag page 22, which was page 21, above page 1.

   Open Find and Redact. The section Marks follows the pages. Its 7 rows are on pages 1, 5, 10, 10, 11, 11 and 19.
4. Save under a new name. The question speaks of 7 marks. The panel then says that 7 marks were applied, and
   "Stays in the file" says 0.
5. In the new file, page 1 has one black shape, pages 10 and 11 have two each, and page 19, which is turned, has one.
   Each is where "heron" was, and the words beside it are whole.
6. In the Pages tab, click page 5, and choose Tools ▸ Remove Crop. The upper half shows again. It reads "A ▇ stood on the slipway."

## REDACT-36: A marked page in another window (app)

Scope table: `visible-text`

1. Open `settlement.pdf`, search for "Harkness", and mark all 12 matches. Close Find and Redact.
2. Open `six-pages.pdf` too. Show the Pages tab in both windows. Drag page 2 of `settlement.pdf` into the other window,
   and drop it below page 2. The page has its 4 marks there. The panel of that window lists them under "Harkness".
3. Save the document with the seven pages under a new name. The question speaks of 4 marks. Page 3 of the new file shows
   "Imogen ▇" twice in the table, and "Payments to Ms ▇ are made by bank transfer". You cannot undo in this window.
4. Look at `settlement.pdf` in its own window. It still has its 12 marks, and Edit ▸ Undo takes them away. Its file is
   unchanged.

## REDACT-37: Cancel, close, and replace the file (app)

Scope table: `visible-text`, `earlier-versions`

1. Open `settlement.pdf`, search for "Harkness", and mark all 12 matches. Press Ctrl+S. The question says that
   settlement.pdf will be replaced. Choose Cancel. The file is unchanged. The 12 marks are still there.
2. Choose File ▸ Close. KlarPDF asks whether to save. Choose Save, and then Cancel in the question about the marks. The
   window stays open with its 12 marks, and the file is unchanged.
3. Press Ctrl+S, and choose Apply and Save. The window shows the page as it is in the file now. You can select the text
   beside a black shape, and nothing under it.
4. You cannot choose Edit ▸ Undo or File ▸ Revert to Saved. File ▸ Close closes the window and asks nothing.
5. Open the file again. Search for "Harkness". You should see no matches and 24 reports.

## REDACT-38: Marks over what you added yourself (app)

Scope table: `highlight-marks`, `text-boxes-and-stamps`

1. Open `long-report.pdf`, and go to page 4. Make these three, and do not save:
   * highlight "heron stood", and add the note "Ask Ms Holt about this" to the highlight;
   * add a text box at the top right, beside the header, with "Seen by Ms Holt on Friday";
   * with Tools ▸ Stamp / Watermark…, put "DRAFT" on page 2.
2. Search for "heron", and mark the 6 matches. Choose Tools ▸ Redact, and draw a region over "on Friday" in the text box.
   Both marks lie on top of what you added.
3. Save under a new name. The question speaks of 7 marks. It says that the text box will be flattened, that the highlight
   will be removed with its note, and that the stamp becomes a part of its page.
4. Page 4 reads "A ▇ stood on the slipway.", with no highlight. The text at the top right reads "Seen by Ms Holt ▇". You
   can select it, and you cannot move it or type in it. Page 2 shows the stamp.
5. Search for "Holt". You should see 1 match with no label, and no report.

## REDACT-39: No export and no printing while there are marks (app)

Scope table: `unapplied-redactions`, `export-while-marks-wait`

1. Open `settlement.pdf`, search for "5520-1187-0346", and mark the 1 match. It is on page 2. Close the panel, and go to
   page 1. Choose File ▸ Export ▸ Image…. A window says "Apply the redaction marks first", and that the document has 1
   redaction mark that is not applied. Page 1 has no mark, and that makes no difference. Choose Cancel.
2. Search for "Harkness", and mark all 12 matches. Choose each of these: File ▸ Export ▸ Flattened PDF…, Selected Pages as
   PDF…, Reduced Size PDF… and Image…, and File ▸ Print…. Each time, the same window comes at once, and says 13 marks.
   KlarPDF asks for no name, no size and no printer first. Choose Cancel each time. No file is written, and the 13 marks
   are still there.
3. Close the panel. Choose Reduced Size PDF… again, and this time Show Marks. The panel opens, and Marks lists the 13
   marks.
4. In the panel, click Apply and Save As…, and save under a new name. The window now shows the new file. Choose Reduced
   Size PDF…. KlarPDF asks for the size, and writes the file. It says nothing about marks. Search for "Harkness" in the
   file that it wrote. There are no matches and 24 reports.
5. Choose File ▸ Print… in the same window. The window for the printer opens. Choose Cancel there.
6. Open `released.pdf`, and make no mark. Choose File ▸ Print…. The window says that the document has 9 redaction marks.
   Another program made them. Choose Show Marks, and click the × of the group "Marks that were there before". All 9 go.
   Choose File ▸ Export ▸ Image…. KlarPDF writes a picture of page 1. It has no red outline, and "Edda Varn" can be read.
7. Choose Edit ▸ Undo. The 9 marks are back. Choose Image… again. The window of step 6 comes back too.

## REDACT-40: A file with a password (app)

Scope table: `visible-text`, `lock-kept`

1. Open `settlement.pdf`. Choose File ▸ Password Protection…. Choose Add a password, and type "harbour-27" twice. Take the
   tick off "Allow copying text and images", and choose OK. Save, and close the window.
2. Open the file again, and type the password. Search for "44179902". You should see 1 report, Second check: PDFium can
   read the locked file too.
3. Search for "Harkness", mark all 12 matches, and save.
4. Close the window, and open the file. It asks for a password, and opens with "harbour-27". File ▸ Password Protection…
   still shows no tick at "Allow copying text and images". Search for "Harkness". You should see no matches and 24
   reports.

## REDACT-41: A page with no text to search (app)

Scope table: `ocr-text`, `images`

1. Open `scanned-letter.pdf`, and choose Tools ▸ Find and Redact…. The panel says that page 3 is a picture, with no text
   in the file. So KlarPDF cannot find words on it. To remove something there, choose Tools ▸ Redact, and drag over it.
2. Search for "Penhaligon", and mark the 3 matches, on pages 1, 2 and 4. Save under a new name.
3. The panel then says that 3 marks were applied, and "Stays in the file" says 0. It also says that page 3 is a
   picture with no text, so you have to look at it yourself. Page 3 still shows "Thomas Penhaligon".

## REDACT-42: Marks that another program made (app)

Scope table: `unapplied-redactions`

1. Open `released.pdf`. Add a sticky note to page 1, and press Ctrl+S. KlarPDF asks nothing. Another program's marks are
   not applied when you made no mark yourself. Open the file again. The 9 red outlines are there, and you can read what is
   under them.
2. Open a fresh copy, and Find and Redact. The section Marks lists the 9 marks under "Marks that were there before".
   Click the × in the row of "417", which stands after "licence". Its red outline goes from the page. Search for "Holm",
   mark the 1 match, and save under a new name. The question says that the file held 8 redaction marks before.
3. You can read "417". The other places are redacted, as in REDACT-30.
4. In another fresh copy, make no mark. In the panel, click Apply and Save As…, and save under a new name. The question
   says that the file held 9 marks before. All 9 are applied, because you asked for it here.

## REDACT-43: Thousands of marks (app)

Scope table: `visible-text`

1. Open `long-report.pdf`, and search for "the". While KlarPDF reads the pages, the panel says that it is searching, and
   the number of matches grows. You can scroll the page. You cannot click Mark for Redaction, Select All or Select None.
2. At the end, you should see 4,164 matches. Click Mark for Redaction. Choose Edit ▸ Undo once, and there are no marks.
   Choose Edit ▸ Redo. In Marks, click the × of the group. All the marks go in one step. Choose Edit ▸ Undo.
3. Save under a new name. The question speaks of 4,164 marks. It says once that 147 of them are inside a longer word:
   weather. While it applies the marks, KlarPDF shows that it is busy.
4. No "the" is left on any page. "weather" reads "wea▇r".

## REDACT-44: Marks taken away in the panel, and the panel opened again (app)

Scope table: `visible-text`

1. Open `settlement.pdf`. Tick Whole words, search for "Harkness", and mark the 11 matches. Search for "5520-1187-0346",
   and mark the 1 match. The section Marks has 12 rows.
2. In Marks, click "Harkness was carrying a crate". The page goes to page 4. Press the down arrow and Enter. The page
   goes to the next mark, on the same page.
3. Click the × in the row of "Harkness was carrying a crate". The mark goes from the page, and its row from Marks. The
   match is in "Stays in the file" now, as a match with no mark.
4. In "Stays in the file", click Mark on that row, and then on "Harknesses". Both are under marks, and Marks has 13
   rows: 12 in the group "Harkness", and 1 in the other.
5. In Marks, click the × of the group "5520-1187-0346". The group goes, and the match is in the list of Search. Choose
   Edit ▸ Undo. The mark is back. Select its row, and press Delete. It goes again. Choose Edit ▸ Undo.
6. Press Esc. The panel closes. Choose Tools ▸ Find and Redact…. The three sections are as they were, with
   "5520-1187-0346" in the box.
7. Close the panel. On page 1, right-click the highlighted words, and delete the highlight. Open the panel. "Stays in the
   file" has 23 places now, and Marks still has 13 rows.
8. Click Apply and Save As…. The name in the window that opens is "settlement-redacted.pdf". Save there. The question
   speaks of 13 marks. `settlement.pdf` is unchanged.

## REDACT-45: What is under a mark cannot be moved or changed (app)

Scope table: `text-boxes-and-stamps`, `field-filled`, `locked-under-marks`

1. Open `settlement.pdf`. Add a text box with "Seen by Ms Harkness" at the top right of page 1. With Tools ▸ Stamp /
   Watermark…, put "DRAFT" at the bottom left of page 1.
2. Search for "Harkness", and mark the 13 matches. One is in your text box. Choose Tools ▸ Redact, and draw a region
   over the "FT" of the stamp. Draw another over "file" in the red "Copy for the file", which is a text box of another
   program.
3. Try each of these. Nothing moves or changes. A short message says that there is a redaction mark on it:

   | On | Try |
   | --- | --- |
   | Your text box | Drag it. Click it, and press an arrow key. Double-click it, and type |
   | The stamp | Drag it. Drag one of its corners |
   | "Copy for the file" | Drag it |
   | The field "Imogen Harkness" on page 3 | Click it, and type |

4. Right-click the mark on the stamp, and choose Remove redaction. Now you can drag the stamp. Choose Edit ▸ Undo twice.
5. Click your text box, and press Delete. It goes, and its mark stays. Save under a new name. The question says "Its
   words are gone" for the mark at the top right of page 1. Choose Apply and Save.
6. Search for "Harkness". You should see no matches. "Copy for the" and "DRA" can still be read, with a black shape
   after each.
7. Open `form-fields.pdf`. The field at the top of page 2 is another copy of the first field on page 1. Draw a region
   over it. You cannot type in the field on page 1 either, because both change together.

## REDACT-46: A warning before the file itself is replaced (app)

Scope table: `visible-text`, `earlier-versions`, `replace-open-file`

1. Open `settlement.pdf`, search for "Harkness", and mark all 12 matches. Close the panel.
2. Choose File ▸ Save As…, and type a new name. The question about the marks has no warning, and no button Apply and Save
   As…. Choose Cancel.
3. Press Ctrl+S. The question says that settlement.pdf is replaced, and that KlarPDF keeps no copy of it. It has the
   buttons Apply and Save, Apply and Save As…, and Cancel. Enter would choose Apply and Save As….
4. Choose Apply and Save As…. The name in the window that opens is "settlement-redacted.pdf". Choose Cancel there.
   Nothing is saved, and the 12 marks are still there.
5. Press Ctrl+S, and choose Apply and Save As… again. This time type the name settlement.pdf, and say that it may be
   replaced. The question comes again, because this replaces the file.
6. Choose Apply and Save As… there too, and leave the name "settlement-redacted.pdf". KlarPDF does not ask about the marks
   again. The window now has settlement-redacted.pdf, and the panel says that 12 marks were applied. `settlement.pdf` is
   unchanged.
7. Search for "5520-1187-0346", and mark the 1 match. Choose File ▸ Close, and then Save. In the question, choose Apply
   and Save As…, and type a new name. A message says that 1 mark was applied. Close it, and the window closes too. The
   new file is there, and settlement-redacted.pdf is as it was after step 6.

## REDACT-47: Mark, leave two matches alone, apply, and look again (bridge)

Scope table: `visible-text`, `field-filled`, `bridge-tools`, `bridge-apply-in-place`, `mark-then-apply`, `mark-text-reply`, `reject-marks`, `agent-looks-again`, `options-start-off`

1. Call `mark_text` on `settlement.pdf` with "Harkness", and `out` as `marked.pdf`. The reply has 12 marks and 24
   reports. One mark is inside a longer word: Harknesses. The form field "claimant" will be flattened. The reply says
   that nothing is removed yet, and that `apply_redactions` is the next step.
2. Look at page 1 of `marked.pdf` with `render_page`. Five places have a red outline, and you can read the words in
   each.
3. Call `apply_redactions` on `marked.pdf`. In `reject`, give the ID of the mark in "Harknesses", and the ID of the one
   on page 3. The reply says that 10 marks were applied. It names the 2 that were not, with their words. It does not say
   that a field was flattened.
4. Look at the folder. It has two files: `settlement.pdf`, unchanged, and `marked.pdf`.
5. In `marked.pdf`, page 1 reads "Neither the Trust nor the Harknesses will speak". Page 3 still shows "Imogen Harkness"
   beside "Full name", and you can type in that field. The other 10 places are black. No red outline is left.
6. Call `mark_text` on `marked.pdf` with "Harkness" again, and a new `out`. The reply has 2 marks, the two that you left
   alone, and the same 24 reports.

## REDACT-48: Words and areas in one marked copy (bridge)

Scope table: `visible-text`, `second-check`, `bridge-marked-copy`

1. Call `mark_text` on `settlement.pdf` with "Harkness" and "44179902", and `out` as `marked.pdf`. "Harkness" has 12
   marks. "44179902" has no mark, and 1 report: Second check, on page 3.
2. Call `mark_regions` on `marked.pdf`, with no `out`. As the region, give that report just as it is. The reply has 1
   mark, and "4 4 1 7 9 9 0 2" as the words under it. The marked copy now holds 13 marks. No other file is written.
3. Call `mark_text` on `marked.pdf` with "5520-1187-0346", and no `out`. The copy now holds 14 marks. The first 13 still
   have the same IDs. The reply still says that the form field "claimant" will be flattened.
4. Call `mark_text` on `marked.pdf` with "Harkness" and "44179902", and no `out`. It adds no mark. It says that the 12
   matches of "Harkness" are under a mark already. "44179902" has no report now.
5. Call `apply_redactions` on `marked.pdf`. The reply says that 14 marks were applied. Then search for the three texts
   again. There are no marks, and the 24 reports of "Harkness".

## REDACT-49: Which file a call may write (bridge)

Scope table: `bridge-marked-copy`, `bridge-apply-in-place`

First call `mark_text` on `settlement.pdf` with "Harkness", and `out` as `marked.pdf`. Then make these calls, in this
order:

| The call | What happens |
| --- | --- |
| `mark_text` or `mark_regions` on `settlement.pdf`, with no `out` | Refused. It asks for an `out` |
| `mark_text` on `settlement.pdf`, with `settlement.pdf` as `out` | Refused, also with `overwrite`. It never replaces the file it is given |
| `mark_text` on `settlement.pdf` with "Trust", and `marked.pdf` as `out` | Refused. That file is a marked copy. To add to it, give it as `path`, with no `out` |
| `apply_redactions` on `settlement.pdf` | Refused. The file has no marks |
| `apply_redactions` on `released.pdf`, with no `out` | Refused. Another program made its marks, so the file is not a copy of KlarPDF's. It asks for an `out` |
| `mark_text` on `marked.pdf` with "Trust", and `second.pdf` as `out` | `second.pdf` has the marks for both words. `marked.pdf` still has only its 12 |
| `apply_redactions` on `second.pdf`, with `third.pdf` as `out` | `third.pdf` is redacted. `second.pdf` still has its marks |
| `apply_redactions` on `marked.pdf`, with no `out` | `marked.pdf` is redacted |
| `mark_text` on `marked.pdf` with "Trust", and no `out` | Refused. Its marks are applied, so it is an ordinary file now. It asks for an `out` |

After each refused call, no file is new and no file has changed.

## REDACT-50: Leave one of another program's marks alone (bridge)

Scope table: `unapplied-redactions`, `reject-marks`

1. Call `get_annotations` on `released.pdf`. It lists the 9 redaction marks of another program, each with an ID.
2. Call `mark_text` with "Holm", and `out` as `marked.pdf`. The reply has 1 mark and 1 report. It says that the copy
   holds 10 marks, and that 9 of them were there before.
3. Call `apply_redactions` on `marked.pdf`. In `reject`, give the ID that step 1 has for the mark on "417". The reply
   says that 9 marks were applied, and names "417" as the one that was not.
4. You can read "417" after "licence", and it has no red outline. The other places are redacted, as in REDACT-30.
5. Call `apply_redactions` on `released.pdf` itself, with a new `out`. All 9 marks are applied. `released.pdf` is
   unchanged.

## REDACT-51: Calls that cannot be right (bridge)

Scope table: `outside-visible-area`

Each of these is refused, and the message says what is wrong. No file is new, and no file has changed. For the last
two, first mark "Harkness" in a copy of `settlement.pdf`.

| The call | The message says |
| --- | --- |
| `mark_text` with no text, with an empty text, or with only spaces | Which text is empty |
| `mark_text` on page 9 of `settlement.pdf` | The file has 4 pages |
| `mark_regions` with three regions, of which the second is on page 9 | The second region is wrong, and the file has 4 pages. The other two are not marked either |
| `mark_regions` with a box whose right edge is left of its left edge, or with a box of no width | The box is empty |
| `mark_regions` with a box of three numbers | A box has four numbers |
| `mark_regions` on page 3 of `page-content.pdf`, with the box 620, 100, 780, 200 | The box is outside the page. Text can be there, and Sanitize removes it |
| `apply_redactions`, with an ID in `reject` that no mark has | Which ID it is |
| `apply_redactions`, with the IDs of all 12 marks in `reject` | Nothing would be redacted |

## REDACT-52: Thousands of marks (bridge)

Scope table: `visible-text`, `mark-text-reply`

1. Call `mark_text` on `long-report.pdf` with "the". The reply says that there are 4,164 marks. It lists only the first
   ones, and says how to read the others. It says once that 147 marks are inside a longer word: weather.
2. Read the marks of page 19 with `get_annotations`. There are 150. Call `apply_redactions`, and give the ID of the
   first of them in `reject`. The reply says that 4,163 marks were applied.
3. Search for "the" again. You should see 1 mark, on page 19. "weather" reads "wea▇r" on every page.

## REDACT-53: A whole picture (bridge)

Scope table: `images`, `alt-text`, `bridge-pictures`

1. Call `get_pictures` on each file. It gives these pictures:

   | File | Pictures |
   | --- | --- |
   | `survey.pdf` | One on page 2 and one on page 3. It says that they are the same picture |
   | `annual-report.pdf` | Four, all on page 2 |
   | `settlement.pdf` | Two, both on page 4: the photograph and the signature |
   | `scanned-letter.pdf` | One on each of the 4 pages. Each covers the whole page |

2. Call `mark_regions` on `survey.pdf`. As the region, give the entry of page 2 just as it is. The reply says that page
   3 shows the same picture with no mark on it, and that the file is signed.
3. Apply it. A black shape is where the photograph was on page 2, and no strip of the photograph shows at its edges.
   `get_pictures` gives only the picture on page 3, which looks as it did.
4. In a fresh copy, mark both entries, and apply them. `get_pictures` gives no picture. The file holds no part of the
   photograph any more: not its version for printing, not what the camera wrote into it, and not its description.
5. Mark the entry of page 4 of `scanned-letter.pdf`, which the file stores turned a quarter turn. Apply it. Page 4 is
   black, and nothing of the letter shows there. The other three pages look as they did.

## REDACT-54: The marked copy is changed before the marks are applied (bridge)

Scope table: `visible-text`, `field-filled`, `standard-marks`, `locked-under-marks`

1. Call `mark_text` on `long-report.pdf` with "heron", and `out` as `marked.pdf`. The reply has 6 marks: 1 on page 4, 2
   on page 9, and 1 on each of pages 17, 21 and 28.
2. Call `organize_pages` on `marked.pdf`, with the pages 21, 1-9, 9-20, 22-27 and 29-30. So page 21 comes first, page 9
   is there twice, and page 28 is gone. In the new file, turn page 19 to the right with `rotate`.
3. Call `apply_redactions` on the turned file, with no `out`. It is still a marked copy. The reply says that 7 marks
   were applied: 1 on page 1, 1 on page 5, 2 on page 10, 2 on page 11, and 1 on page 19. Search for "heron". Nothing is
   left.
4. Call `mark_text` on `settlement.pdf` with "Harkness". Call `fill_form` on the marked copy, with "Imogen Alexandra
   Harkness" for the field "claimant". It is refused: the field has a redaction mark on it, and the longer name would
   not be under the mark. Choose "The solicitor" for "payee" instead. That works, and the 12 marks are still there.
5. In `berth-form.pdf`, the field "applicant" is on page 1 and on page 2, with the same answer. Call `mark_regions` with
   the place that `get_form_fields` gives for the one on page 2. Call `fill_form` on the marked copy, with "Imogen
   Harkness" for "applicant". It is refused, and the message names page 2: the field on page 1 has no mark, but both
   change together.
6. In a fresh copy of `berth-form.pdf`, put a redaction mark on the field "boat" with another PDF program, and do not
   apply it. Call `fill_form` with "Meridian Dawn" for "boat", and a new `out`. It is refused in the same way, and no
   file is written. Delete the mark with `edit_annotations`, and call `fill_form` again. Now the field has the new
   answer.

## REDACT-55: A file with a password (bridge)

Scope table: `visible-text`, `lock-kept`

Use a copy of `settlement.pdf` that is protected as in step 1 of REDACT-40.

1. Call `mark_text` with "Harkness" and no password. It is refused. Call it with "harbour-27". The reply has 12 marks.
   Search for "44179902" in the same way. There is 1 report, Second check: PDFium can read the locked file too.
2. The marked copy asks for a password too. Call `apply_redactions` on it with no password. It is refused, and the
   marked copy is as it was. Call it with "harbour-27".
3. The redacted file opens only with a password. Copying text is still not allowed. Search for "Harkness". There are no
   marks and 24 reports.

## REDACT-56: Several texts, on one page only (bridge)

Scope table: `visible-text`, `mark-text-reply`

1. Call `mark_text` on `settlement.pdf` with "Harkness", "5520-1187-0346" and "Rosalind", on page 2 only. The reply says
   that it looked only at page 2 for marks. It has these:

   | Text | Marks | Reports |
   | --- | ---: | --- |
   | Harkness | 4 | 8: the one of page 2, and the 7 of the whole file |
   | 5520-1187-0346 | 1 | none |
   | Rosalind | 0 | none. The reply says that it was not found |

2. Apply the marks. Search page 2 for "Harkness" and for the number again. There are no marks. Pages 1, 3 and 4 look as
   they did, and still show the name.

## REDACT-57: What other tools give, used as a region (bridge)

Scope table: `comments`, `highlight-marks`, `links`, `field-filled`

Each line takes a fresh copy of the file. Give `mark_regions` the page and the place that the other tool gave, just as
they are. Then apply the mark.

| File | Where the region comes from | What is gone |
| --- | --- | --- |
| `annotations.pdf` | `get_annotations`: the sticky note "Ask Priya about the NOTEWORD figure." | The note, and Sam's reply to it, "The REPLYWORD figure is right." The reply of `mark_regions` names both |
| `annotations.pdf` | `search`: "REMARKWORD", which is found in the note of a highlight | The highlight, its note, and the word under it, "MARKEDWORD" |
| `settlement.pdf` | `get_form_fields`: "witness" | The field, and the names that it lets you choose from. "Priya Nair" is nowhere in the file |
| `whole-file.pdf` | `get_links`: the link "click here" | The words, and the address that the link goes to |
| `phrases.pdf` | `search`: "SAMPLE", the slanted word | The slanted word. The black shape tilts with it. It is a little wider than the letters, so the three lines read "John Smith, account 441▇", "John Smith, ▇" and "Joh▇-5531" |

## REDACT-59: Matches with two labels (app and bridge)

Scope table: `more-than-one-label`, `text-boxes-and-stamps`, `field-filled`, `actualtext`, `covered-content`, `hidden-text`, `clipped-text`

1. Open `two-labels.pdf`, and search for "quay". You should see 6 matches and no report. All but the first have two
   labels, the same as in FIND-50. In the panel, each label is in a blue tag of its own.
2. In the app, mark all 6. In Marks, the rows have the same labels.

## REDACT-60: Letters that state a wrong size (app and bridge)

Scope table: `visible-text`, `second-check`, `nothing-left-under-marks`

Some billing programs draw each letter as a small picture, and state a size for it that is about four times too large.
`harbour-bill.pdf` is such a bill. It has the account number at the top, in the part to send back, and inside the long
number at the foot.

1. Open `harbour-bill.pdf`. Search for "Account # 551203847". You should see 1 match, in the part to send back, and no
   report. The line at the top has a colon, so it is not a match.
2. Search for "551203847". You should see 3 matches and no report. Mark them, and apply the marks. The file is written.
   The number is gone from all three places. The lines below still read "Bill Date: 12 May 2025" and "DUE TODAY", and the
   long number reads "1048090▇0000004761".
3. In a fresh copy, draw a region over "Account #" and the number in the part to send back. Start it well above the line,
   and end it above "DUE TODAY". In the bridge, the box is 345, 505, 575, 545. Apply it. The file is written, and "Due
   Date" and "DUE TODAY" are still there. So is the number at the top.
