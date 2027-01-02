# SANITIZE: Sanitized PDF

Removing what a file holds and does not show, such as comments, the author's name, or text under a black box. In the app,
this is File ▸ Export ▸ Sanitized PDF…. In the bridge, it is `sanitize`.

The cases are for [M219](../../docs/milestones/M219.md).

**"Sanitize"** means this in every case here:

* In the app, choose File ▸ Export ▸ Sanitized PDF…. The Sanitize panel opens beside the page, and KlarPDF reads every page. The
  panel then lists the kinds that it found, each with a number and a tick box. Change only the ticks that the case names.
  Click Sanitize and Save As…, and save under the name that KlarPDF suggests. For `offer.pdf`, that is "offer
  (sanitized).pdf". Read what the panel says then, and close the panel. Then open the new file.
* In the bridge, call `sanitize` with the file as `path`. The reply lists the kinds that it found, and no file is written.
  Call it again, with a new name as `out`. As `remove`, give the kinds that the reply calls ticked, with the changes that
  the case names. Then look at the new file.

**"Search for"** means the same as in [`REDACT.md`](REDACT.md): with Find and Redact in the app, and with `mark_text` in
the bridge. It gives matches, which have a place on the page, and reports, which have none. In the app, do not mark the
matches.

**The kinds.** The scope table decides what each one holds: the Sanitize column of
[`docs/redaction-scope.md`](../../docs/redaction-scope.md), and its decisions under "Sanitize". Those of the first table
are ticked when the panel opens:

| Kind | In the bridge | What goes | The number counts |
| --- | --- | --- | --- |
| Comments and author names | `comments` | Sticky notes and replies, with their icons. The notes, author names and dates of highlights, text boxes, stamps and drawn shapes. An old copy of a text box's text | Each comment, reply and note, each old copy, and each highlight or other mark that has only an author or a date |
| Document properties | `properties` | The title, the author and the other details of the file. The details that a picture has of its own, such as who took it | Each detail of the file, and each picture that has some |
| Bookmarks | `bookmarks` | Bookmarks, and the names that the file gives to places and to its pages | Each bookmark and each name of a place. The names of the pages count as 1 |
| Attached files | `attached_files` | Attached files, and their paperclips | Each file |
| Hidden text | `hidden_text` | Text that its own colour, size or transparency hides. The answer of a form field, when no letter of it shows. The field stays | Each piece of text on a line, and each such answer |
| Covered text and pictures | `covered` | Text and pictures under something else. Drawn shapes under a filled area or a picture | Each piece of text on a line, and each picture. All the drawn shapes on a page count as 1 |
| Cut-off text and pictures | `cut_off` | What is cut off, or lies outside the page | The same |
| Hidden layers | `hidden_layers` | Everything in a layer that is off, and the layer's name | The same, and each comment, field and text box |
| Hidden form fields | `hidden_fields` | Fields that no page shows | Each field |
| Old copy of the form's answers | `old_form_data` | A second copy of the answers, in an older format | Each answer in it |
| Video, sound and 3D | `media` | A video, with its still picture | Each one |
| Scripts and actions | `scripts` | What runs when the file opens, or when a button is pressed. The buttons stay, and do nothing | Each script of the file, and each button |
| Links to files and programs | `file_links` | Links to something on the author's computer. The words stay | Each link |
| Leftovers | `leftovers` | Stored small pictures of pages. A second version of a picture. Words for screen readers about something that is no longer on the page. Data of other programs | Each one |

These have no tick when the panel opens:

| Kind | In the bridge | What goes | The number counts |
| --- | --- | --- | --- |
| Web links | `web_links` | Links to web and email addresses. The words stay | Each link |
| Form data that never shows | `form_data` | The codes of choices, default answers, and the text behind a password's stars | Each field |
| Field checks and calculations | `field_scripts` | The scripts that check, format or add up what a field holds | Each field |
| Searchable text over a scan | `scan_text` | The text that a program read from a scan | Each page |
| Invisible characters | `invisible_characters` | Characters that take no space, such as a zero-width space | Each character |

**What stays.** Form fields, highlights, text boxes, stamps and drawn shapes stay as they are. The panel says so, and says
to use Flattened PDF first to make them a part of the page. The descriptions of pictures for screen readers stay too, and
so do the links from one page to another.

**What KlarPDF says after.** For each kind that was removed, its number. Then "Still in the file": each kind that was found
and had no tick, with its number. In the app, the panel says it. In the bridge it is in the reply, which also lists each
thing with its page.

**Warnings.** Three messages of the panel stand out. Each has the system's warning sign, on a yellow ground with an edge. They say
that a signature goes, that KlarPDF did not look for covered drawings on a page, and that a field or a text box shows
something else than it holds. See this in every case that has one of them.

**See this after every case**, unless it says otherwise:

* Each page looks as it did before, but for three things that go: the icons of sticky notes, the paperclips, and the still
  pictures of videos.
* The numbers that the panel says are those of its list. In the bridge, those of the second reply are those of the first.
* Sanitize the new file once more, and only look. The kinds that you removed are not in the list.
* The form can still be filled in, and the text boxes and highlights can still be changed.
* The file that you sanitized is unchanged.

**What only unit tests check**, because no test PDF has it: a file that Adobe has sealed, so that the free Adobe Reader may
fill it in (Reader extensions), a picture that is kept outside the PDF, the details that a page or a font has of its own, and
an action that runs when a page opens or when the file is closed. KlarPDF warns about such a seal in the same way as about a
signature.

[`pdfs/README.md`](../pdfs/README.md) says what each test PDF holds.

## SANITIZE-01: One name, all over an agreement (app and bridge)

Scope table: `sanitize-by-category`, `sanitize-looks-first`, `sanitize-categories`, `sanitize-summary`, `comments`, `highlight-marks`, `text-boxes-and-stamps`, `metadata`, `bookmarks`, `clipped-text`, `outside-visible-area`, `field-hidden`, `xfa-data`, `alt-text`, `actualtext`, `visible-text`, `clean-file`

1. Open `settlement.pdf`, and search for "Harkness". There are 12 matches and 24 reports.
2. Sanitize it. KlarPDF lists these kinds, and no others:

   | Kind | Number | Ticked |
   | --- | ---: | --- |
   | Comments and author names | 5 | Yes |
   | Document properties | 6 | Yes |
   | Bookmarks | 6 | Yes |
   | Covered text and pictures | 1 | Yes |
   | Cut-off text and pictures | 4 | Yes |
   | Hidden layers | 2 | Yes |
   | Hidden form fields | 1 | Yes |
   | Old copy of the form's answers | 3 | Yes |
   | Leftovers | 1 | Yes |
   | Form data that never shows | 2 | No |

3. Each kind can be opened. Look at these:
   * Comments and author names has "J. Abara: Ask Harkness to sign both copies." and "T. Harkness: Signed and returned on
     Monday.", both on page 1.
   * Covered text and pictures has "I. Harkness, 5520-1187-0346" on page 2.
   * Cut-off text and pictures has the end of "for Imogen Harkness" on page 2, and three things below the edge of page 1:
     the name of a layout file, a date, and the printer's lines.
4. Change no tick, and go on. The panel then says the nine kinds with their numbers. Under "Still in the file" is Form data
   that never shows, with 2.
5. On page 1, the icon of the sticky note is gone, and "the dates given there" is still yellow. "Copy for the file" is still
   in its text box. On page 2, the black box is still there. On page 3, "Full name" can be filled in.
6. Search for "Harkness" again. There are 11 matches, and none is labelled "Covered text". There are 6 reports: 5 Form data
   and 1 Picture description.
7. In the app, choose Tools ▸ Remove Crop on page 1. The paper gets larger, and what was not on the page before is empty.
   In the bridge, look through every part of the file. It does not hold "harkness-settlement-v3".

## SANITIZE-02: What a file holds apart from its pages (app and bridge)

Scope table: `sanitize-categories`, `metadata`, `bookmarks`, `attachments`, `xfa-data`, `media`, `javascript`, `search-index`, `app-private-data`, `links`, `earlier-versions`, `unused-objects`, `clean-file`

1. Sanitize `whole-file.pdf`. KlarPDF lists Document properties with 6, Bookmarks with 4, Leftovers with 2, and these with 1
   each: Attached files, Old copy of the form's answers, Video, sound and 3D, Scripts and actions, and Web links. Only Web
   links has no tick. It gives the whole address, https://example.com/LINKWORD.
2. Search for "WORD" in the new file. There is 1 match, PAGEWORD, and no reports.
3. Look through every part of the new file. Of the words that end in WORD, it holds PAGEWORD and LINKWORD. The other 17 are
   gone, also EARLIERWORD, from an earlier version of page 1, and UNUSEDWORD, which nothing in the file used.
4. "click here" on page 1 still goes to its web address. On page 2, the place of the video is empty.
5. Sanitize `offer.pdf`. Document properties has 4: the title, "N. Lindqvist", and two programs, "make_pdfs.py" and "Harbour
   Office 4.1", which wrote the PDF. The new file names neither of them.

## SANITIZE-03: One kind at a time (bridge)

Scope table: `sanitize-by-category`, `sanitize-two-calls`, `sanitize-summary`, `sanitize-one-category`

Call `sanitize` on `whole-file.pdf` eight times, each time with one kind as `remove`, and look through every part of each new
file. Only the words of that kind are gone, and EARLIERWORD and UNUSEDWORD, which no new file has. The reply lists the seven
other kinds as still there.

| `remove` | What is gone |
| --- | --- |
| `properties` | TITLEWORD, AUTHORWORD, KEYWORDWORD, XMPWORD |
| `bookmarks` | BOOKMARKWORD, DESTWORD, LABELWORD |
| `attached_files` | ATTACHEDWORD, LEAFWORD, INSIDEWORD |
| `old_form_data` | XFAWORD |
| `media` | VIDEOWORD |
| `scripts` | SCRIPTWORD |
| `leftovers` | INDEXWORD, PRIVATEWORD |
| `web_links` | LINKWORD. "click here" stays on the page |

## SANITIZE-04: Other ticks than those that KlarPDF suggests (app)

Scope table: `sanitize-looks-first`, `sanitize-summary`, `comments`, `bookmarks`, `field-filled`, `field-blank`

1. Open `settlement.pdf`, and sanitize it. In the panel, take the ticks off Comments and author names and Bookmarks, and
   tick Form data that never shows.
2. The message has eight kinds. Under "Still in the file" are Comments and author names, with 5, and Bookmarks, with 6. It
   also says that the field "received" on page 3 shows something else than it holds, and to use Flattened PDF for that.
3. In the new file, the sticky note is still on page 1, with its reply. The bookmarks work.
4. Search for "Harkness". There are 11 matches and 11 reports: 2 Comment, 2 Hidden comment, 1 Comment author, 3 Form data, 1
   Picture description and 2 Bookmark. Two of Form data are gone: the code of a choice, and a default answer.
5. On page 3, "Pay the money to" still shows "The claimant". Choose "The solicitor" in its list. It shows that.

## SANITIZE-05: Every way to hide a word (app and bridge)

Scope table: `hidden-text`, `covered-content`, `clipped-text`, `outside-visible-area`, `ocr-text`, `invisible-characters`, `sanitize-keeps-the-look`

1. Sanitize `page-content.pdf`. KlarPDF lists these kinds, and Document properties:

   | Kind | Number | What it lists | Ticked |
   | --- | ---: | --- | --- |
   | Hidden text | 7 | On page 1: WHITEWORD, DARKWORD, CLEARWORD, GHOSTWORD, TINYWORD, ZEROWORD and NARROWWORD | Yes |
   | Covered text and pictures | 5 | On page 2: ROOMYWORD, TIGHTWORD, BLANKWORD, PHOTOWORD, and the "WORD" of HALFWORD | Yes |
   | Cut-off text and pictures | 6 | On page 3: CUTWORD, OUTSIDEWORD, and a part of SNIPWORD, EDGEWORD, "supernatural" and "220885-1063303" | Yes |
   | Searchable text over a scan | 1 | On page 4: SCANWORD and TWICEWORD | No |
   | Invisible characters | 4 | On page 1, in four words | No |

   Also tick Invisible characters.
2. Search for "WORD" in the new file. There are 11 matches, none with a label, and no reports: 6 on page 1, 1 on page 2, 1 on
   page 3 and 3 on page 4.
3. Search for each of these:

   | Search for | What you should see |
   | --- | --- |
   | HALFWORD | Nothing. The page still shows HALF |
   | supernatural | Nothing |
   | natural | 1 match, and it is not inside a longer word |
   | 220885-1063303 | Nothing |
   | 220885-10 | 1 match |
   | SCANWORD | 1 match |

4. On page 1, copy "SPACEWORD". You get 9 letters, and no invisible character among them.

## SANITIZE-06: Letters under a photograph, a seal and other text (app and bridge)

Scope table: `covered-content`, `clipped-text`, `sanitize-keeps-the-look`

Sanitize each of these files. No page looks different afterwards. Then search the new file:

| File | Search for | What you should see |
| --- | --- | --- |
| `annual-report.pdf` | Pelican Dredging | Nothing. It was under a photograph |
| | Ashdown Marine | 1 match, beside the photograph |
| | Saltmarsh | 1 match. It can be read through the yellow strip |
| | Whitcombe | Nothing. The red seal hides one letter of it, and KlarPDF took this letter out. The page still shows the others |
| `tables.pdf` | Engineering Limited | Nothing |
| | Ashdown Marine Engineering L | 1 match |
| | Cooperative of Low | 1 match. Half of the "w" shows, so the letter stays |
| `overlaps.pdf` | 1,101 | Nothing. It was under a text box |
| | 8,201 | 1 match, in the text box. The box can still be moved, and nothing is under it |
| | 1,106 | 1 match. Its text box is see-through |
| | Friday | Nothing. A large "DRAFT" hides its "i" |
| | PASSPORT | 1 match, as before. It is printed twice to look bold |

## SANITIZE-07: Pictures and drawings that show in part, or not at all (app and bridge)

Scope table: `images`, `covered-content`, `vector-graphics`, `shared-drawing`, `outside-visible-area`, `sanitize-keeps-the-look`

`offer.pdf` is an offer to mend a quay. The firm made it from an older offer to somebody else.

1. Sanitize it. Covered text and pictures has 6: the old price on page 1, the letterhead on page 2, and on page 3 a chart, its
   words "Profit: 31 percent", a part of the delivery note, and an old signature. Cut-off text and pictures has 2: the
   picture of the yard, and the picture at the right edge of page 2.
2. The pages look the same, also the words "The stones are cut here", where the rest of the yard's picture would be. The
   letterhead is still on pages 1, 3 and 4. "48,200 crowns" is still on page 1.
3. Take the pictures out of the new file with another program.
   * The yard's picture has no board with "GATE CODE 4417". It still has all that page 2 or page 3 shows of it.
   * The picture at the right edge of page 2 ends where the page ends.
   * On the delivery note, the place of "Rosalind Penn" is blank. The rest of the note is as it was.
   * The old signature is not there. The five other pictures are.
4. Look through every part of the file. It does not hold "39,500" or "31 percent".

## SANITIZE-08: Links (app and bridge)

Scope table: `links`, `bookmarks`

1. Sanitize `offer.pdf`. Links to files and programs has 3, and shows where each goes, such as
   "C:/Users/nora.lindqvist/Offers/Price list 2026.pdf". Web links has 2, with the whole addresses, and has no tick.
2. In the new file, all the words of page 1 are still there. A click on "The price list", "The drawings of the quay" or "The
   report on the wall" does nothing. "Our website" and "Write to us" still go to their addresses.
3. Under "Contents", click each of the three lines. They go to pages 2, 3 and 4, as before. The first one used the name of a
   place, "work-for-pelican", which went with the bookmarks.
4. Look through every part of the file. It does not hold "nora.lindqvist" or "pelican".
5. Sanitize `offer.pdf` again, and tick Web links too. In that file, only the three lines under "Contents" go somewhere.

## SANITIZE-09: A form that adds up (app and bridge)

Scope table: `javascript`, `sanitize-categories`

Page 4 of `offer.pdf` is a form. Its total is the days times the price, and its date has to be a real date. Acrobat runs such
scripts, and KlarPDF does not.

1. Sanitize it. Scripts and actions has 4: two that run when the file opens, and the buttons "Send the order" and "Print".
   Field checks and calculations has 2, the fields "total" and "start", and has no tick.
2. In the new file, both buttons are still on the page. Pressing them does nothing.
3. Open the new file in Acrobat. No message appears, and before, "For Pelican Dredging only." did. Type 10 for the days. The
   total becomes 40000. A script of the whole file adds it up, and it is still there because the total needs it. Type "soon"
   for the start. Acrobat does not take it.
4. Sanitize `offer.pdf` again, and tick Field checks and calculations too. Open that file in Acrobat, and type 10 for the
   days. The total stays 48000.

## SANITIZE-10: What form fields hold and never show (app and bridge)

Scope table: `field-filled`, `field-blank`, `field-hidden`, `sanitize-does-not-flatten`

1. Open `form-fields.pdf`, and search for "WORD". There are 6 matches and 9 reports.
2. Sanitize it, and tick Form data that never shows. It has 3: the text of the password, the codes of a dropdown, and a default
   answer. Hidden form fields has 1.
3. KlarPDF says that two fields show something else than they hold, "status" and "amount", and to use Flattened PDF for that.
4. Search for "WORD" in the new file. There are the same 6 matches, and 5 reports, all Form data: STOREDWORD, OVERFLOWWORD,
   OTHERWORD, UNPICKEDWORD and BELOWWORD. These are answers, and choices that somebody can still make.
5. The password still shows as stars. The dropdown still shows CHOSENWORD, and OTHERWORD can be chosen.
6. Look through every part of the file. It does not hold SECRETWORD, EXPORTWORD, DEFAULTWORD or HIDDENWORD. It holds NAMEWORD
   and TIPWORD, the name and the tip of a field.

## SANITIZE-11: Layers that are on, and layers that are off (app and bridge)

Scope table: `layer-off`, `layer-on`, `covered-content`, `sanitize-one-category`

1. Open `layers.pdf`, and search for "WORD". There are 5 matches and 4 reports.
2. Sanitize it. Hidden layers has 5: OFFWORD, PAPERWORD, BOXEDWORD, MUTEDWORD, and the black box over BAREWORD, which nobody
   saw. Covered text and pictures has 1, SHADEDWORD. The text box BOXEDWORD and the note MUTEDWORD are in no other kind.
3. Search again. There are 4 matches, PLAINWORD, ONWORD, SCREENWORD and BAREWORD, and no reports.
4. Print the page, or look at it as it would be printed. PAPERWORD is not there. Before, it was only on paper.
5. Open the new file in a program that lists the layers, such as Acrobat. It has "Street names" and "Screen only". Turn off
   "Street names", and ONWORD goes. "Internal notes" and "Paper only" are not in the list.

## SANITIZE-12: Comments, attached files and tags in a report (app and bridge)

Scope table: `comments`, `drawn-shapes`, `highlight-marks`, `text-boxes-and-stamps`, `attachments`, `tags-to-nothing`, `field-hidden`, `layer-off`, `abbreviation`, `actualtext`, `alt-text`

1. Sanitize `inspection.pdf`. KlarPDF lists these kinds, and Document properties. All have a tick:

   | Kind | Number | What it lists |
   | --- | ---: | --- |
   | Comments and author names | 4 | The sticky note, the reply to it, the note on the highlight, and the note on the red ring |
   | Attached files | 3 | certificate.txt, and two files named load-test.csv |
   | Cut-off text and pictures | 1 | The text box "Old plan", to the right of page 3 |
   | Hidden layers | 3 | A text box, a note and a field, on page 3 |
   | Hidden form fields | 2 | "case_id" and "discount" |
   | Scripts and actions | 1 | The button "Clear the form" |

2. The message also says that the text box "Turning circle, 14 metres" on page 3 shows only in part, and to use Flattened PDF
   for that. Its last letter is past the edge of the page. The text box still has all its words.
3. The icon of the sticky note and both paperclips are gone. The yellow words, the red ring, the red line and the text boxes are
   as they were.
4. In the app, double-click "Seen by the insurer, 12 June", so that KlarPDF can change it. Double-click it again, and change
   it. In the bridge, `get_annotations` lists the highlights, the ring, the line and the four text boxes that show. None has a
   note, an author or a date.
5. Page 1 has tags for screen readers. In the new file, the tags of the sticky note and of the paperclip are gone. The other
   six are as they were, and "Inspector" still leads to its field.
6. Look through every part of the file. It does not hold "Does the insurer need a copy?", "CASE-0609-B", "The insurer has not
   been told" or "For the office only".
7. Sanitize `screen-reader.pdf`. Leftovers has 1, "Signed: LOSTWORD", which a tag says of something that is not on the page.
   Search the new file. "LOSTWORD" gives nothing. "Doctor Lee", "John Smith" and "123-45-6789" give 1 match each, as before,
   and "ALTWORD" gives 1 report. These are what the other tags say.

## SANITIZE-13: Text boxes and stamps that nobody sees, and a sticky note on a word (app and bridge)

Scope table: `text-boxes-and-stamps`, `drawn-shapes`, `covered-content`, `hidden-text`, `tags-to-nothing`, `comments`, `sanitize-keeps-the-look`

1. Sanitize `two-labels.pdf`. Covered text and pictures has 3: the text box "The owner of the quay has heard nothing yet", the
   stamp "QUAY CLOSED", and the text "Q. 88". Hidden text has 1: the text box "The tenant of the quay", in white letters.
2. Search for "quay" in the new file. There are 2 matches, the heading and the form field. Before, there were 6. Search for
   "eighty-eight", which a tag said of "Q. 88". There is nothing.
3. Both black boxes and "See page nine for this" are as they were. In the app, drag the text box "See page nine for this" to
   another place. Nothing shows where it was.
4. Sanitize `offer.pdf`. Comments and author names has 2: a note, and the stamp "Approved", which has an author and dates and
   no note. The stamp stays.
5. On page 1 of `offer.pdf`, the icon of the note lies over the word "twelve". In the new file, the icon is gone, and the page
   shows "The work takes twelve days." Search for "twelve". There is 1 match.

## SANITIZE-14: A scan with its text (app and bridge)

Scope table: `ocr-text`, `covered-content`

`scanned-letter.pdf` is one letter, scanned four times. On pages 1 and 4, the text that a program read lies over the picture.
On page 2, it is painted under the picture. Page 3 has none.

1. Sanitize it. Searchable text over a scan has 2, pages 1 and 4, and has no tick. Covered text and pictures has the words of
   page 2. KlarPDF cannot read a picture, so it cannot tell that these are the words that the picture shows.
2. Search for "5520-7713-0846" in the new file. There are 2 matches, on pages 1 and 4.
3. Sanitize `scanned-letter.pdf` again. Take the tick off Covered text and pictures, and tick Searchable text over a scan.
   Search again. There is 1 match, on page 2.
4. All four pages look the same in both files.

## SANITIZE-15: A signed file (app and bridge)

Scope table: `signatures`, `flatten-confirm`, `sanitize-looks-first`, `images`, `metadata`, `page-thumbnail`

`survey.pdf` is signed by Edda Varn. Its photograph says who took it and where, and has a second version for printing.

1. In the app, choose File ▸ Export ▸ Sanitized PDF…. The panel says that Edda Varn signed the file, and that the new file
   will not have the signature. This line has no tick box. Close the panel. No file is written.

   In the bridge, call `sanitize` with only `path`. The reply says the same. Call it with `remove` and `out`. The answer is
   the warning again, and it says to call `sanitize` with `confirm`. No file is written.
2. Sanitize it. In the bridge, give `confirm` as true. Document properties has 3: the title, the program that made the file,
   and the photograph's own details. Leftovers has 2: a stored small picture of page 2, and the photograph's second version.
3. KlarPDF says that the signature of Edda Varn was removed. The page still shows "Signed by Edda Varn, 17 April 2026". Another
   PDF program says nothing about a signature.
4. Take the photograph out of the new file with another program. It does not say who took it or where, and it has no small
   preview. It looks as it did, and still has its description for screen readers.
5. Look through every part of the new file. It does not hold edda.varn@harbour.example.
6. Open `survey.pdf` in the other program. It says that the signature is valid, as before.

## SANITIZE-16: A file with redaction marks (bridge)

Scope table: `unapplied-redactions`, `bridge-marks-first`, `text-boxes-and-stamps`

1. Call `sanitize` on `annotations.pdf`, with only `path`. It is refused. The message says that the file has 2 redaction marks,
   and to call `apply_redactions` first. Call it with `remove`, `out` and `confirm`. It is refused in the same way, and no file
   is written.
2. Call `mark_text` with "Harkness" on `settlement.pdf`, and `sanitize` on the marked copy. It is refused, with 12 redaction
   marks.
3. Call `apply_redactions` on `annotations.pdf`, with an `out`, and sanitize the file that it wrote. Search for "WORD" in the
   new file. There are 5 matches, MARKEDWORD, ECHOWORD, TYPEDWORD, SHOWNWORD and STAMPWORD, and no reports.

## SANITIZE-17: A file with a password (app and bridge)

Scope table: `lock-kept`

Use a copy of `settlement.pdf` that is protected as in step 1 of REDACT-40.

1. In the bridge, call `sanitize` with no password. It is refused. Call it with "harbour-27".
2. In the app, open the file with the password, and sanitize it.
3. The new file asks for a password too, and opens with "harbour-27". Copying text is still not allowed. KlarPDF listed the
   same kinds and numbers as in SANITIZE-01.

## SANITIZE-18: Nothing to remove (app and bridge)

Scope table: `sanitize-nothing-found`, `sanitize-two-calls`

1. Sanitize `six-pages.pdf`. KlarPDF lists Document properties with 3, and Bookmarks with 6.
2. Sanitize the new file. KlarPDF says that it found nothing to remove. In the app, the panel has no list, and its button
   still works. In the bridge, the first reply has no kinds. In the second call, give `properties` and `bookmarks` as `remove`.
   That is no mistake, because an agent can use one list for many files.
3. KlarPDF says that nothing was removed. The file is written, and has the same 6 pages.

## SANITIZE-19: Changes that are not saved yet (app)

Scope table: `sanitize-looks-first`, `outside-visible-area`, `field-hidden`, `highlight-marks`

1. Open `berth-form.pdf`. Make these changes, and do not save:
   * choose Tools ▸ Note, drag over "Application for a berth", and type "Ask for the papers";
   * drag page 2 above page 1;
   * choose Tools ▸ Crop Pages, drag over the upper part of the page with "Application for a berth", down to just below
     "Rapeseed oil", and choose This Page;
   * type "Northern Light" in the field "Boat", and do not press Enter.
2. Sanitize it. Comments and author names has "Ask for the papers", on page 2. Hidden form fields has 6, and Cut-off text and
   pictures has "Postcode". They are in the part that you cropped, on page 2.
3. In the new file, page 2 shows "Northern Light", and "Application for a berth" is still marked. It has no note. The field
   "Boat" can be filled in.
4. Search for "Postcode" and for "NW1", the answer beside it. There is nothing. Choose Tools ▸ Remove Crop on page 2. The lower
   part is empty.
5. In the window of `berth-form.pdf`, all your changes are still there, and still not saved. The note has its text. Remove Crop
   brings the field "Postcode" back.

## SANITIZE-20: The file that is open is replaced (app)

Scope table: `flatten-open-file`, `clean-file`

1. Open `settlement.pdf`, and choose File ▸ Export ▸ Sanitized PDF…. Go on with the ticks as they are. The name that KlarPDF
   suggests is "settlement (sanitized).pdf". Choose settlement.pdf itself instead, and say that it may be replaced. KlarPDF
   asks nothing more.
2. The window now shows the new file. The sticky note is gone, and the sidebar has no Outline tab any more. KlarPDF does not say
   that another program changed the file. Edit ▸ Undo is greyed out. The panel is still open, and says what was removed.

## SANITIZE-21: From Find and Redact to Sanitize, and Cancel (app)

Scope table: `reports-only`, `export-while-marks-wait`, `sanitize-looks-first`

1. Open `settlement.pdf`, and search for "Tobias Harkness". There is nothing to mark, and there are 5 reports. For 3 of them, the
   advice is "Run Sanitize". Beside it is a button, Sanitize….
2. Click it. The Sanitize panel opens in the place of Find and Redact, with the kinds of SANITIZE-01. Take the tick off
   Bookmarks. Click Sanitize and Save As…, and choose Cancel where KlarPDF asks for the name. The panel is still open, and
   Bookmarks still has no tick. Close the panel. No file is written, and nothing in the document has changed. Find and Redact
   is back, with the reports for "Tobias Harkness".
3. Search for "Harkness", and mark all 12 matches. Click Sanitize… in the panel. The window "Apply the redaction marks first"
   comes instead, and says 12 marks. Choose Cancel. Choose File ▸ Export ▸ Sanitized PDF…. The same window comes.
4. Choose Edit ▸ Undo, so that the marks are gone. Click Sanitize… once more, and go on with the ticks as they are. Open the new
   file, and search for "Tobias Harkness". There are 2 reports, both Form data, and there is no button Sanitize….

## SANITIZE-22: Calls that cannot be right (bridge)

Scope table: `sanitize-two-calls`

Each of these is refused, and no file is written or changed. The answer says what is wrong:

| The call | What the answer says |
| --- | --- |
| `remove` with "bookmark" | There is no such kind. It names all 19 |
| `remove` without `out` | It needs a name for the new file |
| `out` is the file itself, also with `overwrite` | `out` has to be another file |
| `out` is a file that exists | It exists, and `overwrite` replaces it |

A call with `out` and without `remove` only looks. The reply lists the kinds, and says that no file was written.

## SANITIZE-23: An answer that nobody sees (app and bridge)

Scope table: `field-filled`, `hidden-text`, `sanitize-keeps-the-look`

1. Open `offer.pdf`. On page 4, the field "Remarks" looks empty. Its answer is in white letters.
2. Sanitize it. Hidden text has 1, "We can go down to 44,000 crowns.", on page 4.
3. In the new file, "Remarks" still has its frame, and it is empty. In the app, click it. There is nothing in it. The total
   still says 48000.
4. Look through every part of the file. It does not hold "44,000".

## SANITIZE-24: A click on a finding shows its place (app)

Scope table: `sanitize-looks-first`, `covered-content`, `comments`, `field-filled`, `bookmarks`, `metadata`

1. Open `settlement.pdf`, and choose File ▸ Export ▸ Sanitized PDF…. Open the kinds, and click these findings, one after the
   other. The document goes to the page, and a purple outline shows the place. Only the last one that you clicked has an
   outline.

   | Kind | Click | The document shows | The outline is around |
   | --- | --- | --- | --- |
   | Covered text and pictures | p. 2 "I. Harkness, 5520-1187-0346" | Page 2 | The part of the black box where these words are |
   | Comments and author names | p. 1 "J. Abara: Ask Harkness to sign both copies." | Page 1 | The icon of the sticky note |
   | Form data that never shows | p. 3 "reference" | Page 3 | The field "Reference" |
   | Bookmarks | p. 4 "Exhibit A" | Page 4 | None. A bookmark goes to a page |

2. Press the Up arrow. "p. 3 Claim form" is chosen, and the document shows page 3.
3. Click "I. Harkness, 5520-1187-0346" again, and then "File  J. Abara" in Document properties. That one is about the whole
   file, and has no page. It cannot be chosen, the document stays at page 2, and there is no outline any more.
4. Click "I. Harkness, 5520-1187-0346" again, and close the panel. The outline is gone. The document is still at page 2, and there
   is nothing to undo.
5. Open `berth-form.pdf`. Choose Tools ▸ Crop Pages, drag over the part of page 1 from just above "Home port" to below
   "Postcode", and choose This Page. Do not save. Choose File ▸ Export ▸ Sanitized PDF…. In Form data that never shows, click
   p. 1 "service". The outline is around that field, and not beside it.

## SANITIZE-25: The list follows the document (app)

Scope table: `sanitize-looks-first`, `export-while-marks-wait`, `outside-visible-area`

KlarPDF remembers what it found, and reads the pages again only when the document has changed. Unit tests check that it does not
read them twice, and what happens to a change while it reads or writes. This case checks that the list is never an old one.

1. Open `settlement.pdf`, and choose File ▸ Export ▸ Sanitized PDF…. The kinds and the numbers are as in SANITIZE-01. Take the
   tick off Bookmarks. Close the panel, and open it again. The list is the same, and Bookmarks still has no tick.
2. Leave the panel open. Choose Tools ▸ Crop Pages, drag over the upper part of page 2, down to just below the table, and choose
   This Page. The panel says "The document has changed", and has a button Look Again. The list and Sanitize and Save As… are
   greyed out.
3. Choose Edit ▸ Undo. The document is as it was, so the list counts again, without Look Again.
4. Choose Edit ▸ Redo, and click Look Again. Cut-off text and pictures now has the line "Payments to Ms Harkness are made by
   bank transfer", on page 2. Bookmarks still has no tick.
5. Choose Edit ▸ Undo, click Look Again, and put the tick back on Bookmarks. Choose Tools ▸ Redact, and drag over a word. The
   panel says to apply the redaction marks first, and Sanitize and Save As… is greyed out. Choose Edit ▸ Undo.
6. Choose Sanitize and Save As…. The new file is as in SANITIZE-01.

## SANITIZE-26: The documents stay usable (app)

Scope table: `sanitize-looks-first`

1. Open `settlement.pdf` and `six-pages.pdf`. In `settlement.pdf`, choose File ▸ Export ▸ Sanitized PDF…, and leave the panel
   open. Go to page 3, choose View ▸ Zoom In, and type "Imogen Finch" in the field "Claimant". All of that works.
2. In `six-pages.pdf`, choose Tools ▸ Add Text Box, click near the bottom of page 1, and type "Seen by Ms Abara". Click the page
   box in the toolbar. The text is on the page, and Edit ▸ Undo can take it back. Choose Edit ▸ Undo.
3. Choose File ▸ Export ▸ Sanitized PDF… there too. Each window has its own panel, with its own list.
4. In `settlement.pdf`, choose Edit ▸ Undo until the field is as it was, and then Sanitize and Save As…. The question for the
   name lies over that window. The new file is as in SANITIZE-01. The panel of `six-pages.pdf` has not changed.

## SANITIZE-27: A line drawing, and a signature under a box (app and bridge)

Scope table: `covered-content`, `vector-graphics`, `sanitize-keeps-the-look`

`pump-manual.pdf` is a manual for a pump, with three pages.

* Pages 1 and 2 have the same drawing, of about 2,000 lines. Each of its 12 bolts has a dark slot. The slot is one thick line. Small
  lines and parts of the bolt's rings lie under it.
* On page 2, a signature was drawn with a pen, as 49 short lines. A white box lies over it, with "see the last page" on it.
* On page 3, one thick black line lies over the name "Ines Moreau". Another one lies over a second signature.

1. Sanitize it. Covered text and pictures has 2: "Drawn shapes" on page 2, and "Ines Moreau" on page 3. It has nothing on page 1.
2. The file is saved. In the new file, the drawing has all its lines on page 1 and on page 2, also the small ones under the slots.
3. Take the white box off page 2 with another program. There is nothing under it.
4. Look through every part of the file. It does not hold "Ines Moreau".
5. The second signature is still on page 3, under its thick line. Only a filled area or a picture counts as the cover of a drawing.

## SANITIZE-28: A chart with too many dots on each other (app and bridge)

Scope table: `covered-content`, `sanitize-summary`

`sightings.pdf` has two pages.

* Page 1 has a chart of 2,000 dots. 1,200 of them lie on one place. The name "Petra Vondrak" is under a black box. A signature was
  drawn with a pen, and a white box lies over it.
* Page 2 has the same signature, under the same white box, and no chart.

1. Sanitize it. In the app, the panel warns above the list: "Page 1: KlarPDF looked for covered text and pictures, but not for covered
   drawings such as a signature, because too many shapes lie on top of each other." In the bridge, `shapes_not_checked` has page 1, and
   `note` says the same, and to tell the user.
2. Covered text and pictures has 2: "Petra Vondrak" on page 1, and "Drawn shapes" on page 2. It has no "Drawn shapes" on page 1.
3. The file is saved. KlarPDF says the same about page 1 once more.
4. Look through every part of the new file. It does not hold "Petra Vondrak".
5. Take the white boxes off with another program. On page 2, there is nothing under it. On page 1, the signature is still there. The chart
   has all its dots.

## SANITIZE-29: Closing the panel while a page takes long (app)

Scope table: `sanitize-looks-first`

`sea-map.pdf` has two pages. Page 2 has 20,000 dots, and KlarPDF needs more than a minute to read it. It stays just under the limit of
SANITIZE-28: at most 40 dots lie on one place, and KlarPDF draws the page 992 times. So it looks at the page in full, and does not warn.

1. Choose File ▸ Export ▸ Sanitized PDF…. The panel says "KlarPDF is reading the pages…", and its bar goes to the middle and stays there.
2. Wait 3 seconds, and click the X of the panel. The panel closes within 2 seconds.
3. Go to page 1, and choose View ▸ Zoom In. Both work at once. No file was written.
4. Choose File ▸ Export ▸ Sanitized PDF… again, and press Esc after 3 seconds. The panel closes within 2 seconds.
