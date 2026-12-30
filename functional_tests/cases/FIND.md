# FIND: Find

Finding text. In the app, this is the find bar: Ctrl+F opens it, and Esc closes it. It has a box to type
in, the tick boxes Match case and Whole words, the count, and the buttons Previous, Next and List All.
In the bridge, it is the `search` tool, with `match_case` and `whole_words`. Both should give the same
matches.

Find and Redact runs the same search, but its cases are in the Redaction group.

**What a match looks like in the app.** Every match is highlighted in yellow, and the current one in
orange. The count says which match is current, such as "4 of 6". List All opens a list under the find
bar, with one row for each match: its page, and the text around it.

**Labels.** Some matches are not text a reader can see on the page. Each of those has a label that says
what it is: "Hidden text", "Covered text", "Partly cut off", "Screen-reader text", "Comment",
"Text box", "Stamp" or "Form field". A match can have two: what it is in, and then why it does not show, or
not all of it. In the app, the labels are beside the count while that match is
current, and at the end of its row in List All. There each is in a small blue tag, so that nobody takes it
for text of the file. In the bridge, they are the hit's `labels`. A match with no label is ordinary text that
shows on the page. The scope table,
[`docs/redaction-scope.md`](../../docs/redaction-scope.md), decides what is found and which label it
gets.

**The test PDFs.** [`pdfs/README.md`](../pdfs/README.md) says what each one holds. In the PDFs made for
the scope table, each kind of content holds a word of its own that ends in WORD. For example, WHITEWORD
is white text on the white page. So one search for "WORD" shows everything Find sees in that file.

Unless a case says otherwise, Match case and Whole words are not ticked, and a case starts with the file
newly opened. "Go to page 12" means: type 12 in the page box in the toolbar, and press Enter.

Find has been in the app and the bridge for a long time, so its cases start with hard ones (decision 12
in [M212](../../docs/milestones/M212.md)). They were written for M213, which built all of them. FIND-28 was
dropped in the owner's review, on 2026-12-22.

## FIND-01: One phrase, with each option (app and bridge)

Scope table: `word-ends`

Open `phrases.pdf`. Search for each of these:

| Search for | Options | Matches |
| --- | --- | ---: |
| fast car | none | 5 |
| fast car | Whole words | 4 |
| fast car | Match case | 4 |
| fast car | both | 3 |
| FAST CAR | Match case | 1 |
| car fast | none | 1 |

The first search finds these five:

1. "The fast car won the race."
2. "Two superfast cars came second.", where the phrase is inside longer words. Whole words leaves it
   out.
3. "FAST CAR was painted on the door." Match case leaves it out.
4. "such a fast", with "car before that day." on the next line. It is one match, highlighted on both
   lines. In the bridge, it is one hit with two boxes.
5. "Was it the (fast car)? It was." Whole words keeps it, because brackets are not part of a word.

It does not find "The fast red car", "A fast-car club", or the "fast" at the end of page 1 with the
"car" at the start of page 2.

## FIND-02: Extra spaces make no difference (app and bridge)

Open `phrases.pdf`. Type two spaces, "fast", three spaces, "car" and two spaces.

You should see 5 matches, as for "fast car". Tick Whole words: 4 matches, as in FIND-01.

## FIND-03: A word split over two lines, and joined letters (app and bridge)

Scope table: `split-words`

1. Open `words.pdf`, and look at page 1. Some of its words are split at the end of a line. Search for each
   of these, with Whole words off and then on. The count is the same both times:

   | Search for | What the page shows | Matches |
   | --- | --- | ---: |
   | automobile | "auto-", and "mobile" on the next line | 1 |
   | auto-mobile | The same | 1 |
   | telephone | "tele-", and "phone" on the next line. The file marks this hyphen as there only because the line ended | 1 |
   | tele-phone | The same | 1 |
   | Smith-Jones | "Smith-", and "Jones" on the next line. Further down, "Smith-Jones" on one line | 2 |
   | SmithJones | The same. Only the split one matches | 1 |
   | part-time | "part-time" on one line | 1 |
   | parttime | The same | 0 |
   | newspaper | "news-" at the end of page 1, and "paper" at the start of page 2 | 0 |

   A split word is one match, highlighted on both lines. In the bridge, it is one hit with two boxes.
2. Open `phrases.pdf`, and look at page 2. In "The fire door was shut.", the page draws "fi" as one joined
   shape. Search for "fire". You should see one match. The same with Whole words. Its text in List All,
   and in the bridge's `snippet`, reads "The fire door was shut."

## FIND-04: A match in two letter sizes shows its line once (app and bridge)

Open `phrases.pdf`. Tick Match case, and search for "John SMITH". On page 2, "John" is smaller than
"SMITH said".

You should see one match. Its text in List All, and in the bridge's `snippet`, is "John SMITH said".

## FIND-05: Letters that do not show do not make a word longer (app and bridge)

Scope table: `hidden-text`, `covered-content`, `clipped-text`, `outside-visible-area`, `word-ends-unseen-letters`

Tick Whole words.

1. Open `phrases.pdf`, and look at page 2. It shows "ZX4471" twice: in "Reference ZX4471 applies.", and
   alone on a line. The word "old", in white, follows the second one at once, and a reader cannot see it.
   Search for "ZX4471". You should see 2 matches, and neither has a label.
2. Search for "ZX4471old". You should see one match, labelled "Hidden text". Search for "old". You should
   see "No results": the letters before it show, so it is inside a longer word. Untick Whole words. You
   should see one match, labelled "Hidden text". Tick Whole words again.
3. Open `page-content.pdf`, and look at page 2. It shows "HALF", and a white box covers the "WORD" after
   it. Tick Match case too, and search for "HALF". You should see one match, with no label. Search for
   "HALFWORD". You should see one match, labelled "Covered text". Untick Match case.
4. Look at page 3. It shows "natural", and the "super" before it is cut off.
   It shows "Account 220885-10", and the rest of the number is outside the page. Search for each of these:

   | Search for | Matches | Label |
   | --- | ---: | --- |
   | natural | 1 | none |
   | supernatural | 1 | Partly cut off |
   | super | 0 | |
   | 220885-10 | 1 | none |
   | 220885-1063303 | 1 | Partly cut off |
   | 63303 | 0 | |

   These are the same results as with Whole words off, in FIND-18.

## FIND-06: A word drawn at an angle, on a turned page (app and bridge)

Page 3 of `phrases.pdf` is stored turned a quarter turn. It shows three lines that each read "John Smith,
account 4417-9902-5531", with a large grey "SAMPLE" drawn at an angle across them.

1. Tick Match case and Whole words, and search for "John Smith". You should see 3 matches, one on each
   line.
2. Search for "SAMPLE" with the same options. You should see one match. Its text is "SAMPLE", and not a
   line it crosses. In the app, its highlight tilts with the word and covers only the word. In the
   bridge, the hit has `outlines`, the tilted shape.
3. In the app, choose Edit ▸ Rotate Left. The count is still "1 of 1", and the highlight still covers the
   word, now turned with the page. Choose Edit ▸ Undo. Revert to Saved, in the File menu, cannot be
   chosen: searching changed nothing in the document.

In the bridge, the file is unchanged.

## FIND-07: The search starts where you are reading (app)

Open `long-report.pdf`. "heron" is on pages 4, 9 (twice), 17, 21 and 28.

1. Go to page 12, and search for "heron". You should go to page 17, and the count is "4 of 6".
2. Click Previous three times. You go to page 9, page 9 again, and page 4: "3 of 6", "2 of 6" and
   "1 of 6".
3. Click Previous again. You go to the last match, on page 28: "6 of 6". Click Next. You are back on page
   4: "1 of 6".
4. Close the find bar. Go to page 20, and search for "lantern". It is on pages 2, 5 and 8 only, all of
   them before page 20. You should go to the closest, on page 8: "3 of 3". Click Next: page 2, "1 of 3".

## FIND-08: A match already on screen does not move the page (app)

Open `long-report.pdf`. Choose View ▸ Fit Width, so a page is taller than the window. Go to page 15.
Click the page, and press Page Down. "kestrel" is near the top of page 15, now above the window, and near
its foot, now on screen. It is also on page 16.

Search for "kestrel". You should see "2 of 3", with the match near the foot of page 15 in orange. The page
does not move. Click Next: page 16, "3 of 3". Click Next: the match near the top of page 15, "1 of 3".

## FIND-09: Next and Previous while the search is still running (app)

Open `long-report.pdf`. Go to page 15, and search for "e". There are 14,095 of them, so the search takes a
second or two. As soon as the count shows a number, click Next three times, then Previous once.

Each click should act at once. The count keeps growing while the search runs, and the match you are on
stays the same. When the search ends, you are still on page 15, on the third "e" from its top, and the
count is "6545 of 14095".

## FIND-10: Changing an option keeps the match you are on (app)

Open `long-report.pdf`. It has "otters" on page 11, "otter" on page 13, "Otter" on page 14 and "otter" on
page 19.

1. Go to page 11, and search for "otter". You should see "1 of 4". Click Next: page 13, "2 of 4".
2. Tick Whole words. You stay on the match on page 13, the page does not move, and the count is "1 of 3".
3. Tick Match case. You stay there: "1 of 2". Click Next: page 19, "2 of 2".
4. Untick both. You stay on page 19: "4 of 4". Click Next: page 11, "1 of 4".
5. Tick Whole words. "otters" is no longer a match, so you go to the next one from there, on page 13:
   "1 of 3".
6. Go to page 9, and search for "heron". It is on that page twice: "2 of 6". Click Next: "3 of 6", the
   lower one. Tick Match case. You stay on the lower one, "3 of 6", although the other is on screen too.

## FIND-11: Editing pages while the find bar is open (app)

Open `long-report.pdf`, and choose View ▸ Sidebar. Go to page 12, and search for "heron". You are on page
17: "4 of 6".

1. In the Pages tab, click page 9, and choose Edit ▸ Delete Pages. Page 9 held two matches. You should see
   "2 of 4", and the match on "Page 17" is still the current one.
2. Choose Edit ▸ Undo. The count is "4 of 6" again.
3. Click page 17, and choose Edit ▸ Rotate Right. The count stays "4 of 6", and the highlight still covers
   "heron" on the turned page.
4. Click page 28, and drag it above page 1. Its match is now the first in the document, so the count is
   "5 of 6". Click Next twice: the match on "Page 21", "6 of 6", and then the one on "Page 28", now the
   first page, "1 of 6".
5. Click page 1, which shows "Page 28", and choose Edit ▸ Delete Pages. The current match is gone, so the
   count is "5 matches", with none of them current. Click Next: the match on "Page 4", "1 of 5".

## FIND-12: Close the find bar, edit, and open it again (app)

Open `long-report.pdf`, and choose View ▸ Sidebar. Go to page 12, and search for "heron". You see
"4 of 6".

1. Press Esc. The find bar closes, and no match is highlighted. Go to page 2. Press Ctrl+F. The box still
   says "heron", the matches are highlighted again, the count is "4 of 6", and the window stays on page 2.
2. Press Esc. In the Pages tab, click page 4, and press Delete. Press Ctrl+F. One match is gone, and the
   current one is the same: "3 of 5".

## FIND-13: List All, and a search that finds nothing (app)

Open `long-report.pdf`. Go to page 12, search for "heron", and click List All.

1. You should see six rows, in the order of the pages: 4, 9, 9, 17, 21 and 28. The fourth is chosen. The
   first reads "A heron stood on the slipway. …"
2. Click the second row. You go to page 9, and the count is "2 of 6".
3. Press the Down key three times. The fifth row is chosen, and the page does not move. Press Enter: you
   go to page 21, "5 of 6". Click Next: page 28, "6 of 6", and the sixth row is chosen.
4. Type "n" after "heron". You should see "No results". The list is gone, and Previous, Next and List All
   cannot be clicked. Press Backspace: the list and the six matches are back.
5. Empty the box. There is no count, and nothing is highlighted. Type three spaces: "No results".

## FIND-14: A header that every page shares (app and bridge)

Scope table: `visible-text`, `shared-drawing`

Open `long-report.pdf`, and search for "Meridian". The file holds its header once, and all 30 pages show
it. You should see 30 matches, one on each page.

## FIND-15: Text hidden by how it is drawn (app and bridge)

Scope table: `visible-text`, `hidden-text`, `hidden-text-always-found`

Open `page-content.pdf`, and look at page 1. The left of each line says how the text on its right is
drawn. Search for each word:

| Search for | How it is drawn | Matches | Label |
| --- | --- | ---: | --- |
| VISIBLEWORD | Ordinary text | 1 | none |
| WHITEWORD | White on the white page | 1 | Hidden text |
| BANNERWORD | White on a dark banner, where it shows | 1 | none |
| DARKWORD | Black on a black box | 1 | Hidden text |
| CLEARWORD | Fully see-through | 1 | Hidden text |
| GHOSTWORD | Not painted, as the text behind a scan is, but with no scan there | 1 | Hidden text |
| TINYWORD | In letters 0.1 point high | 1 | Hidden text |
| ZEROWORD | In letters of size 0 | 1 | Hidden text |
| NARROWWORD | Squeezed to no width | 1 | Hidden text |

Each match takes you to its place on the page, although nothing shows there. In the app, there is no
Hidden text tick box: these words are always found.

## FIND-16: Invisible characters inside a word (app and bridge)

Scope table: `invisible-characters`

On page 1 of `page-content.pdf`, four words each have a character inside them that takes no room and
does not show. Search for SPACEWORD, JOINERWORD, UNJOINEDWORD and GLUEDWORD, as the page shows them.

You should see one match for each, with no label. It is the same with Match case and Whole words ticked.

## FIND-17: Text covered by something (app and bridge)

Scope table: `covered-content`

Open `page-content.pdf`, and look at page 2. Search for each word:

| Search for | What covers it | Matches | Label |
| --- | --- | ---: | --- |
| ROOMYWORD | A black box | 1 | Covered text |
| TIGHTWORD | A black box just as tall as the letters | 1 | Covered text |
| BLANKWORD | A white box | 1 | Covered text |
| PHOTOWORD | A picture of many colours | 1 | Covered text |
| HALFWORD | A white box, over its second half only | 1 | Covered text |
| FRAMEDWORD | Nothing: it is inside a frame | 1 | none |

## FIND-18: Text cut off, and text that runs off the page (app and bridge)

Scope table: `clipped-text`, `outside-visible-area`, `partly-cut-off`, `bridge-search`

Open `page-content.pdf`, and look at page 3. Search for each of these:

| Search for | What the page shows | Matches | Label |
| --- | --- | ---: | --- |
| CUTWORD | Nothing: all of it is cut off | 0 | |
| SNIPWORD | "WORD": its first half is cut off | 1 | Partly cut off |
| supernatural | "natural" | 1 | Partly cut off |
| natural | "natural" | 1 | none |
| super | Nothing | 0 | |
| OUTSIDEWORD | Nothing: it is outside the page | 0 | |
| EDGEWORD | "EDGE": the rest runs off the page | 1 | Partly cut off |
| 220885-1063303 | "Account 220885-10" | 1 | Partly cut off |
| 220885-10 | "Account 220885-10" | 1 | none |
| 63303 | Nothing | 0 | |

The highlight of SNIPWORD and of "supernatural" covers the whole word, the part cut off included. The
highlight of EDGEWORD goes up to the edge of the page. In the bridge, the boxes cover the whole word.

## FIND-19: Cropping a page while the find bar is open (app)

Scope table: `outside-visible-area`

Open `long-report.pdf`. Go to page 4, and search for "heron". You see "1 of 6". The match is in the upper
half of page 4.

Choose Tools ▸ Crop Pages, drag over the lower half of page 4, and choose This Page. The match on page 4 no
longer shows, so the count starts with "5 matches", and none of them is current. Click Next: page 9,
"1 of 5". Choose Edit ▸ Undo. You stay on that match, and the count is "2 of 6".

The same goes for a drawing whose words only screen readers get. Open `settlement.pdf`, go to page 4, and search for
"Imogen Harkness". You see "6 of 6", on the signature. Crop page 4 to the photograph and the text below it. The count
starts with "5 matches".

## FIND-20: Scans, pictures and drawn shapes (app and bridge)

Scope table: `ocr-text`, `images`, `vector-graphics`

Open `page-content.pdf`, and look at page 4. Search for each word:

| Search for | What it is | Matches |
| --- | --- | ---: |
| SCANWORD | A scan, with the text a program read from it | 1 |
| TWICEWORD | Ordinary text, with a scan's text over it | 2 |
| PIXELWORD | A picture, with no text a program can read | 0 |
| SHAPEWORD | Drawn shapes that look like letters | 0 |

None of the matches has a label.

## FIND-21: Layers that are on and off (app and bridge)

Scope table: `layer-on`, `layer-off`, `covered-content`

A layer is a group of content that can be shown or hidden. Open `layers.pdf`, and search for "WORD".
You should see these 5 matches:

| Match | Where it is | Label |
| --- | --- | --- |
| PLAINWORD | In no layer | none |
| ONWORD | In a layer that is on | none |
| SCREENWORD | In a layer that shows on screen and not on paper | none |
| SHADEDWORD | Under a box in the layer that is on | Covered text |
| BAREWORD | Under a box in the layer that is off, so it shows | none |

These four are in layers that do not show on screen, and are not found: OFFWORD, PAPERWORD, the text box
BOXEDWORD and the note MUTEDWORD.

## FIND-22: Text given to screen readers (app and bridge)

Scope table: `actualtext`, `abbreviation`, `find-searches`

A PDF can give screen readers other words than the letters on the page. Open `screen-reader.pdf`. Its
first line shows "Patent No. US 8,301", and gives screen readers "Number United States" in place of
"No. US". Search for each of these:

| Search for | Matches | Label | What is highlighted |
| --- | ---: | --- | --- |
| No. US | 1 | none | "No. US" |
| Patent No. US 8,301 | 1 | none | The whole line |
| United States | 1 | Screen-reader text | "No. US" |
| Patent Number | 1 | Screen-reader text | "Patent No. US" |
| DRAWNWORD | 1 | none | "DRAWNWORD" |
| SPOKENWORD, given in place of DRAWNWORD | 1 | Screen-reader text | "DRAWNWORD" |
| 123-45-6789, given in place of "see file" | 1 | Screen-reader text | "see file" |
| see file | 1 | none | "see file" |
| Doctor, the full form given for "Dr. Lee" | 1 | Screen-reader text | "Dr. Lee" |
| firm, where the page draws "fi" as one shape | 1 | none | "firm" |
| Smith, given for a signature drawn as a line | 1 | Screen-reader text | The whole signature |
| INLINEWORD, given in place of "abbr." | 1 | Screen-reader text | "abbr." |

Then search for "WORD". You should see 3 matches. DRAWNWORD and SPOKENWORD are the same place, so
together they are one match, with no label.

The text of each match, in List All and in the bridge's `snippet`, is the line as the page shows it. The
signature has no letters, so its text is what screen readers get: "Signed: John Smith".

A signature can also be a scanned picture. Page 4 of `settlement.pdf` has one, and gives screen readers "Imogen
Harkness" for it. Open the file, and search for "Imogen Harkness". The last match is on page 4, with the label
Screen-reader text. The highlight covers the whole signature, and nothing else.

Then search for "Harkness", and make the window as narrow as it goes. In List All, each row with a label still has all of
its blue tag. The words before it are cut short with "…" where there is no room. The rows with no label have no tag.

## FIND-23: Comments, and the notes of highlights (app and bridge)

Scope table: `comments`, `highlight-marks`, `drawn-shapes`, `find-searches`

Open `annotations.pdf`. Search for each word:

| Search for | Where it is | Matches | Label |
| --- | --- | ---: | --- |
| NOTEWORD | In a sticky note | 1 | Comment |
| REPLYWORD | In a reply to that note | 1 | Comment |
| MARKEDWORD | On the page, highlighted | 1 | none |
| REMARKWORD | In the highlight's note | 1 | Comment |
| ECHOWORD | On the page, underlined, and again in the underline's note | 2 | none, and Comment |

The text of a Comment match is the comment's own text, such as "Ask Priya about the NOTEWORD figure."

In the app, going to a Comment match brings the note's icon into view and highlights it. The note opens,
with the match in orange. The find bar keeps the keyboard, so you can go on typing or press Enter for the
next match. Going to another match closes the note. So does clicking in the note, and then on an empty part
of the page. Edit ▸ Undo cannot be chosen, because opening a note changes nothing.

In the bridge, the hit's box is the sticky note's icon, or the marked words when the note belongs to a
highlight or an underline.

Then open `inspection.pdf`, and search for "half the load". It is in the note on the red ring, a shape that somebody drew by
hand around "The crane may be used". There is 1 match, with the label Comment. Its text is "Only with half the load." The
app highlights the ring, and the hit's box in the bridge is the box around it.

## FIND-24: Text boxes, stamps, and marks that cover text (app and bridge)

Scope table: `text-boxes-and-stamps`, `covered-content`, `unapplied-redactions`, `find-searches`

Open `annotations.pdf`. Search for each word:

| Search for | Where it is | Matches | Label |
| --- | --- | ---: | --- |
| TYPEDWORD | In a text box | 1 | Text box |
| SHOWNWORD | In a text box, as the page shows it | 1 | Text box |
| STALEWORD | In the plain copy the same box keeps, which does not show | 0 | |
| STAMPWORD | In a stamp | 1 | Stamp |
| COVEREDWORD | On the page, under a filled box drawn as a comment | 1 | Covered text |
| OUTLINEDWORD | On the page, under a redaction mark that shows as an outline | 1 | none |
| FILLEDWORD | On the page, under a redaction mark that shows filled | 1 | Covered text |

## FIND-25: Form fields (app and bridge)

Scope table: `field-filled`, `field-blank`, `field-hidden`, `find-searches`

Open `form-fields.pdf`, and search for "WORD". You should see these 6 matches, each labelled "Form
field":

* FIELDWORD, on page 1 and on page 2: the same field is on both.
* SHOWNWORD, in a field that shows an old answer.
* CHOSENWORD, the choice made in a dropdown.
* LISTWORD and ROWWORD, the two rows a list shows.

Search for "$1,000": 1 match, labelled "Form field".

Everything else is stored in the fields and does not show, so it is not found: STOREDWORD, the newer
answer of the field that shows an old one; "1000.4375", the value behind "$1,000"; OVERFLOWWORD, past the
edge of a field too short for it; SECRETWORD, in a field that shows stars; OTHERWORD and EXPORTWORD, in
the dropdown; UNPICKEDWORD, in a dropdown with no choice made; BELOWWORD, further down the list;
DEFAULTWORD, TIPWORD and NAMEWORD, the default, the tip and the name of a blank field; and HIDDENWORD, in
a hidden field.

## FIND-26: What you add is found before you save it (app)

Scope table: `comments`, `text-boxes-and-stamps`, `field-filled`

Open `form-fields.pdf`. No page holds "pelican".

1. On page 1, type "pelican" in the field beside "A blank field with a default, a tip and a name". On
   page 2, add a text box that says "pelican" (Tools ▸ Add Text Box). Then choose Tools ▸ Note, select
   "The same field again" at the top of the page, and type "pelican" as the note.
2. Search for "pelican". You should see 3 matches, labelled "Form field", "Text box" and "Comment".
3. Change the text box to say "puffin". The count goes to 2 matches. Choose Edit ▸ Undo: 3 matches.
4. Save with Ctrl+S. There are still 3 matches, with the same labels.

## FIND-27: Match case and Whole words work on every kind of match (app and bridge)

Scope table: `comments`, `text-boxes-and-stamps`, `field-filled`, `actualtext`

| File | Search for | Options | Matches | Label |
| --- | --- | --- | ---: | --- |
| `annotations.pdf` | noteword figure | Whole words | 1 | Comment |
| `annotations.pdf` | noteword figure | Match case | 0 | |
| `annotations.pdf` | REMARK | Match case | 1 | Comment |
| `annotations.pdf` | REMARK | Whole words | 0 | |
| `annotations.pdf` | typedword | Whole words | 1 | Text box |
| `annotations.pdf` | typedword | Match case | 0 | |
| `form-fields.pdf` | CHOSEN | Match case | 1 | Form field |
| `form-fields.pdf` | CHOSEN | Whole words | 0 | |
| `screen-reader.pdf` | united states | Whole words | 1 | Screen-reader text |
| `screen-reader.pdf` | united states | Match case | 0 | |
| `screen-reader.pdf` | United State | Whole words | 0 | |

## FIND-29: Words in the file that Find leaves alone (app and bridge)

Scope table: `alt-text`, `tags-to-nothing`, `media`, `xfa-data`, `bookmarks`, `links`, `javascript`, `attachments`, `metadata`, `search-index`, `app-private-data`, `earlier-versions`, `unused-objects`

1. Open `whole-file.pdf`, and search for "WORD". You should see one match: PAGEWORD, on page 1. The file
   holds 18 other such words, and Find does not look for them: in its title, author, keywords and other
   details; in a bookmark; in the address of a web link; in the name, the description and the contents of
   an attached file; in a script; in a video; in the names of places and pages; in form data, search data
   and private data kept for other programs; in an earlier version of the page; and in a part of the file
   that nothing uses.
2. Open `screen-reader.pdf`. Search for "ALTWORD", in the description of a picture, and for "LOSTWORD",
   in a tag that points at nothing on the page. Neither is found.

## FIND-30: More matches than one reply holds (bridge)

Call `search` on `long-report.pdf` twice. Each time there are more matches than one reply holds:

1. For "e". There are 14,095 matches.
2. For "the", with `whole_words`. There are 4,017.

Each reply gives the first 500, and `truncated` is `true`. `total_matches` is 14095, and then 4017. `note`
says how to narrow the search, and names only settings that `search` has.

## FIND-31: Where a word ends, with Whole words (app and bridge)

Scope table: `word-ends`

Open `words.pdf`, and look at page 2. It shows "ZX4471" in ten forms, one on each line. Search for
"ZX4471". You should see 10 matches. Tick Whole words. You should see 8 matches:

| The page shows | With Whole words |
| --- | --- |
| ZX4471 | Found |
| ZX4471. | Found |
| (ZX4471) | Found |
| ZX4471-old | Found |
| old-ZX4471 | Found |
| ZX4471/old | Found |
| <Ref:ZX4471-9> | Found |
| a@ZX4471.com | Found |
| ZX4471_old | Not found |
| ZX4471old | Not found |

Each match highlights "ZX4471" only. Then search for "Smith", still with Whole words. You should see 2
matches, both on page 1, in "Smith-Jones".

## FIND-32: Straight quotes and curly ones (app and bridge)

Scope table: `quotes`

The keyboard types straight quotes, and most documents show curly ones
([#601](https://github.com/utyagi24/klarpdf/issues/601)).

1. Open `words.pdf`, and look at page 3. Search for each of these. Type the quotes too, where there are
   any:

   | Search for | What the page shows | Matches |
   | --- | --- | ---: |
   | baker's | "baker’s", and further down "baker's" | 2 |
   | "tenant" | “tenant” in curly quotes, and "tenant" in straight ones | 2 |
   | 'lessor' | ‘lessor’ in curly quotes, and 'lessor' in straight ones | 2 |
   | "mieter" | „mieter“, with quotes as German writes them | 1 |
   | 'tenant' | The same as "tenant". Single quotes do not match double ones | 0 |
   | bakers | "bakers", with no apostrophe. The apostrophe in "baker's" is not skipped | 1 |

   Each highlight covers the quotes too. For "baker's", List All and the bridge's `snippet` keep the quotes
   as the page has them: "The baker’s van was late." and "The baker's shop was shut."
2. Curly quotes, copied from the page, work the same way. Search for "baker’s", for “tenant” with its
   quotes, and for ‘lessor’ with its quotes. You should see 2 matches each time.
3. Tick Match case and Whole words, and do step 1 again. The counts are the same. Then search for "baker".
   You should see 2 matches, in "baker’s" and "baker's": an apostrophe ends a word, curly or straight.

## FIND-33: Paragraphs, columns and coloured backgrounds (app and bridge)

Open `annual-report.pdf`, and look at pages 1 and 2. Search for each of these:

| Search for | What the page shows | Matches |
| --- | --- | ---: |
| tidal barrier commission | Once on one line. Once with "tidal" at the foot of the left column, and "barrier commission" at the top of the right one | 2 |
| Trade was better than anyone expected. The ferry carried more people than in any year since the bridge was built, and the fish market took on nine more stalls. | Two sentences in the left column, over four lines | 1 |
| The letter praised the survey and asked two questions about money. | One sentence in the right column, over two lines | 1 |
| outer wall at dusk | White words on a photograph | 1 |
| the Trust owes nothing | White words on a dark blue panel | 1 |

None of the matches has a label. The second "tidal barrier commission" is one match, highlighted in both columns.
Each long search is one match, and all of its words are highlighted, on every line. Where the words of a line stand
far apart, the gaps between them may be left white. In the bridge, each match is one hit with several boxes.

## FIND-34: Pictures over part of the words (app and bridge)

Scope table: `covered-content`

Open `annual-report.pdf`, and look at the lower half of page 2. Search for each of these:

| Search for | What the page shows | Label |
| --- | --- | --- |
| Pelican Dredging | Nothing: a photograph covers it | Covered text |
| Northgate Stone | "Stone". The photograph covers "Northgate" | Covered text |
| Ashdown Marine | The words, just before the photograph | none |
| Quayside Electrical | The words, over two lines, after the photograph and before it | none |
| Eleanor Whitcombe | The name, with a red seal over three of its letters | Covered text |
| treasurer | The word, beside the seal | none |
| Saltmarsh | The word, through a pale yellow strip | none |

You should see one match each time.

## FIND-35: Tables (app and bridge)

Scope table: `clipped-text`, `covered-content`

Open `tables.pdf`. Search for each of these:

| Search for | What the page shows | Matches | Label |
| --- | --- | ---: | --- |
| Deferred income released from the harbour school grant | One item, over three lines of its cell | 1 | none |
| Pelican Dredging and Ashdown Marine | The end of a remark, over two lines of its cell | 1 | none |
| Repairs to the outer wall (2,340) (415) Paid to Northgate Stone, Pelican Dredging and Ashdown Marine | A whole row: the item, two amounts, and a remark over three lines | 1 | none |
| Year ended 31 March | A heading in white on dark blue | 1 | none |
| Waiting list | A heading turned on its side | 1 | none |
| Quay Berths let Berths free Waiting list Tenant | A row of headings. The three in the middle are turned on their side | 1 | none |
| (1,204) | "1,204" in one row, and "(1,204)" in another | 1 | none |
| Fish quay | "Fish quay and iceh": the next cell covers the rest | 1 | none |
| Fish quay and icehouse | The same | 1 | Covered text |
| Ashdown Marine Engineering | "Ashdown Marine Engineering L": the edge of the cell cuts off the rest | 1 | none |
| Ashdown Marine Engineering Limited | The same | 1 | Partly cut off |
| INV-4338 | An invoice number, in the first row of page 3 | 1 | none |
| Harbour Lamps | The first line of a name, nine times on pages 2 and 3 | 9 | none |
| Harbour Lamps and Signal Company | The whole name, over two lines. Dots, an invoice, a date and an amount come between them | 0 | |

An item over several lines is one match, highlighted on each line, and the amounts beside it are not. The highlight
of "Waiting list" stands upright, over the words. In the row of headings, the highlights of "Quay" and "Tenant" lie
flat, and the three between them stand upright.

Now drag over the row of "Repairs to the outer wall", from its first word to its last, "Marine". Copy it, and paste it
into the search box. It has a line end after each cell, and after each line of the remark. You should see the same one
match, highlighted in all four columns. Do the same with the row of headings, from "Quay" to "Tenant". In the bridge,
send the same texts with their line ends.

The last search finds nothing because the file writes each printed line from left to right. Firefox and Chrome read
the lines in the same order.

## FIND-36: A scanned letter (app and bridge)

Scope table: `ocr-text`, `images`, `covered-content`

Open `scanned-letter.pdf`. The same letter is on each of its four pages, as a picture. Search for each of these:

| Search for | Page 1 | Page 2 | Page 3 | Page 4 |
| --- | --- | --- | --- | --- |
| 5520-7713-0846 | Match | Match, "Covered text" | No match | Match |
| account number is 5520-7713-0846 | Match | Match, "Covered text" | No match | Match |
| Penhaligon | Match | Match, "Covered text" | No match | Match |
| modern | No match | Match, "Covered text" | No match | Match |

* On page 1, the highlight lies over the words in the picture, though the scan is a little askew. The second search is
  over two lines, and both are highlighted. The page shows "modern", but the program that read the scan wrote "modem".
  So "modern" is not found there, and "modem" is found once.
* On page 2, the file has the text under the picture, painted in the ordinary way. KlarPDF cannot read a picture, so
  it cannot tell that the picture shows the same words.
* Page 3 is only a picture.
* The file stores page 4 on its side. The page looks upright, and so do the highlights.

## FIND-37: Accents, dashes and other alphabets (app and bridge)

Scope table: `accents`, `dashes`

Open `annual-report.pdf`, and look at page 3. Search for each of these. You should see one match each time:

| Search for | What the page shows |
| --- | --- |
| José Álvarez | The name |
| Jose Alvarez | The same name, "José Álvarez". A search takes no notice of accents |
| ZOË MÜLLER | "Zoë Müller" |
| René Fauché | The name. The file stores each of its accents as a character of its own, after the letter |
| Rene Fauche | The same name |
| Strauß | The name. "Strauss" does not find it: "ß" is a letter, and not an accent |
| 2024-2029 | "2024–2029", with a longer dash than the keyboard types |
| -5 degrees | "−5 degrees", with a minus sign |
| co-operative | "co‑operative", with a hyphen that never ends a line |
| порт одесса | "Порт Одесса", in Russian |
| Πειραιά | The same, in Greek |
| 東京 | The start of "東京港湾局", in Japanese |
| חיפה | The same, in Hebrew, which is read from right to left |

Each highlight covers the words searched for, with their accents. Then search for "Strauss". You should see "No
results", and the bridge gives no hits. Tick Match case: "ZOË MÜLLER" and "порт одесса" are not found now, and the
others still are.

## FIND-38: A heading with its letters spaced out (app and bridge)

Scope table: `spaced-out-headings`

Some documents put a space between the letters of a heading. Open `annual-report.pdf`, and look at the top of page 3.
The heading is "S T A T E M E N T  O F  A C C O U N T S". Tick Match case, and search for each of these:

| Search for | Matches | With Whole words too |
| --- | ---: | ---: |
| STATEMENT OF ACCOUNTS | 1 | 1 |
| ACCOUNTS | 1 | 1 |
| S T A T E M E N T | 1 | 1 |
| STATE | 1 | 0 |

Each highlight covers the letters searched for. "STATE" is only a part of the word "STATEMENT".

## FIND-39: Text that runs on from a drawing (app and bridge)

Scope table: `actualtext`, `large-first-letter`

What you copy from a page, you can search for. `lease.pdf` has a large "O" drawn as a picture, a row of dots, and a
signature. Each has a text of its own, which is what copying gives (TEXT-01). Search for each of these:

| Search for | Matches | Label | What is highlighted |
| --- | ---: | --- | --- |
| Once a year | 1 | Screen-reader text | The drawn "O", and "nce a year" beside it |
| nce a year | 1 | none | "nce a year" |
| first year 1,250 | 1 | Screen-reader text | "first year", the dots, and "1,250" |
| landlord: John Smith | 1 | Screen-reader text | "landlord:", and the whole signature |
| let to Northgate Stone Ltd for ten years | 1 | Screen-reader text | From "let to" to "for ten years", over both lines |
| harbour office | 1 | none | "harbour office" |

Tick Whole words, and search for "Once". You should see 1 match.

## FIND-40: A word that starts with a large letter (app and bridge)

Scope table: `large-first-letter`

Some paragraphs start with a letter several lines tall. The rest of its word starts right beside it, in small letters.
Tick Match case, and search for each of these:

| File | Search for | What the page shows | Matches | With Whole words too |
| --- | --- | --- | ---: | ---: |
| `settlement.pdf` | Harkness was carrying | On page 4, "Harkness was carrying a crate", with a large "H" | 1 | 1 |
| `settlement.pdf` | arkness was | The same | 1 | 0 |
| `annual-report.pdf` | The auditors visited | On page 3, the same words, with a large "T" | 1 | 1 |

None has a label. The highlight covers the large letter too, where it is searched for. In the bridge, the match is one
hit with a box for the large letter and one for the rest. The text of the first match, in List All and in the bridge's
`snippet`, starts with "Harkness was carrying".

## FIND-41: A spaced-out heading with two letters close together (app and bridge)

Scope table: `spaced-out-headings`

Page-layout programs space out the letters of a heading, and still put some pairs closer together, such as "A" and
"Y". Open `settlement.pdf`, and look at the heading of page 2: "S C H E D U L E  O F  P AY M E N T S". Tick Match case,
and search for each of these:

| Search for | Matches | With Whole words too |
| --- | ---: | ---: |
| SCHEDULE OF PAYMENTS | 1 | 1 |
| PAYMENTS | 1 | 1 |
| SCHEDULE | 1 | 1 |
| PAY | 1 | 0 |

None has a label. Each highlight covers the letters searched for.

## FIND-42: Text over text of the same size (app and bridge)

Scope table: `covered-content`, `text-boxes-and-stamps`, `field-filled`, `field-blank`

Open `overlaps.pdf`, and look at page 1. Each line reads "The rent is … a month", and something lies over its amount.
Search for each of these ([#621](https://github.com/utyagi24/klarpdf/issues/621)):

| Search for | What lies over it | Matches | Label |
| --- | --- | ---: | --- |
| 1,101 | A yellow text box that says 8,201 | 1 | Covered text |
| 1,102 | A white form field that says 8,202 | 1 | Covered text |
| 1,103 | A white box, and 8,203 typed on it | 1 | Covered text |
| 1,104 | A white text box that says 1,104 too | 2 | Covered text, and Text box |
| 1,105 | A white form field, left blank | 1 | Covered text |
| 1,106 | A see-through text box that says 8,206 | 1 | none |
| 1,107 | A see-through form field that says 8,207 | 1 | none |
| 1,108 | A see-through text box that says 1,108 too | 2 | none, and Text box |
| 1,109 | A see-through form field that says 1,109 too | 2 | none, and Form field |

Then search for each new amount. You should see one match each time. 8,201 and 8,206 are labelled "Text box", and 8,202
and 8,207 "Form field". 8,203 has no label.

The text of a match never mixes the two. For 1,106, it is "The rent is 1,106 a month", and for 8,206 it is "8,206".

## FIND-43: Large text and small text over each other (app and bridge)

Scope table: `visible-text`, `covered-content`, `text-boxes-and-stamps`, `field-filled`

Open `overlaps.pdf`, and look at page 2. Tick Match case, and search for each of these. The results are the same with
Whole words ticked ([#622](https://github.com/utyagi24/klarpdf/issues/622)):

| Search for | What the page shows | Label |
| --- | --- | --- |
| Paid by Ashdown Marine | A line of small text, with a large red "FINAL" over it. Every letter still shows in part | none |
| FINAL | The large word, in a text box | Text box |
| Paid by Pelican Dredging | A line of small text, with a large "COPY" over it | none |
| COPY | The large word, in a form field | Form field |
| INVOICE | A large, pale word, with small text over it | none |
| see page nine | The small text, in a text box | Text box |
| tide | Nothing: a thick "I" covers the whole word | Covered text |
| next rent is due on Friday | The line, with a large, pale "DRAFT" over its end. It hides the "i" of "Friday" | Covered text |
| Friday | The same | Covered text |
| DRAFT | The large word | none |
| lease ends in October | The line, with a large, pale "VOID" right after it | none |
| October | The same | none |
| VOID | The large word | none |

You should see one match each time. The highlight covers the word searched for, in its own size. The text of the match
for "October", in List All and in the bridge's `snippet`, is "The lease ends in October", without "VOID".

## FIND-44: Text over text in another direction (app and bridge)

Scope table: `visible-text`, `text-boxes-and-stamps`

1. Open `overlaps.pdf`, and look at page 3. Tick Match case and Whole words, and search for each of these:

   | Search for | What the page shows | Matches | Label |
   | --- | --- | ---: | --- |
   | Mary Jones, account | Three lines, with a word on its side over them | 3 | none |
   | CHECKED | The word on its side, in a text box | 1 | Text box |
   | Peter Brown, account | Three lines, with a slanted word over them | 3 | none |
   | RECEIVED | The slanted word, in a stamp | 1 | Stamp |
   | Alice Green, account | Three lines, with a word upside down over the second | 3 | none |
   | FLIPPED | The word upside down | 1 | none |
   | ACROSS | A word with another crossing it | 1 | none |
   | UPWARD | The word that crosses it, from the foot up | 1 | none |

   The highlight of CHECKED and of UPWARD stands upright, over the word. The highlight of RECEIVED slants with it. In
   the bridge, the hit of RECEIVED has `outlines`, the slanted shape.
2. In the app, search for "RECEIVED", and choose Edit ▸ Rotate Right. The count is still "1 of 1", and the highlight
   still covers the word, now turned with the page.

## FIND-45: A word printed twice, to look bold (app and bridge)

Scope table: `printed-twice`

Some programs print a word twice, the second time a little to the right, to make it look bold. The reader sees one word.
Open `overlaps.pdf`, and look at page 4. Tick Match case, and search for each of these. The results are the same with
Whole words ticked:

| Search for | How it is printed | Matches |
| --- | --- | ---: |
| PHONE | The word, and then the word again | 1 |
| My PHONE is lost | The same. The other words are printed once | 1 |
| WALLET | Each letter twice, one after the other | 1 |
| My WALLET is lost | The same, for the whole line | 1 |
| PASSPORT | The whole line, and then the line again | 1 |
| My PASSPORT is lost | The same | 1 |

None of the matches has a label. The text of each match is the line, with each word once, such as "My PHONE is lost".

## FIND-46: A line the file draws in pieces (app and bridge)

Scope table: `visible-text`

A file can draw most of the letters of a line, and then go back and draw the ones between them. The reader sees an
ordinary line. Open `pieces.pdf`, tick Match case and Whole words, and search for each of these:

| Search for | Where it is | Matches | Text of the match |
| --- | --- | ---: | --- |
| policy number | A line drawn in two goes | 1 | Your policy number is on page one. |
| paid within ten | A line drawn from the last word to the first | 1 | Claims are paid within ten days. |
| Chapter one | A line of a table of contents. Its dots are drawn last | 1 | Chapter one, the dots, and 7 |
| this page for your | A line that runs up the page, drawn in two goes | 1 | Keep this page for your records. |
| ur | Two letters that the file draws in one go. The page shows them only inside "Your" and "your" | 0 | |

None of the matches has a label. Each highlight is one box, and covers the words searched for and nothing else. The one
of "this page for your" stands upright.

## FIND-47: A short word the file draws backwards (app and bridge, known defect #633)

Scope table: `visible-text`

Open `pieces.pdf`, and look at page 3. The page shows "Clause (ii) applies." The file draws the letters of "(ii)" from
the last one to the first. Search for "(ii)". You should see 1 match, with no label, and its text is the whole line.

Today it is not found.

## FIND-48: Text written from top to bottom (app and bridge)

Scope table: `visible-text`

Japanese and Chinese books can be written from top to bottom. `downwards.pdf` has three columns of such text, and the
same words in an ordinary line at the foot. Open it, tick Match case, and search for each of these. Copy them from here:

| Search for | Where it is | Matches |
| --- | --- | ---: |
| 港区 | The fourth and fifth letters of the column on the right, and the line at the foot | 2 |
| 4471 | The last four letters of the middle column, and the line at the foot | 2 |
| 場注東 | The column on the left: the small letter, the one above it and the one below it | 1 |

None of the matches has a label. The text of a match in a column is the whole column. Its highlight is one box, and
covers the letters searched for and nothing else.

## FIND-49: Text that Remove Crop shows again (app)

Scope table: `visible-text`

1. Open `long-report.pdf`, and go to page 4. Choose Tools ▸ Crop Pages, drag over the lower half, and choose This Page.
   Save, close the file, and open it again.
2. Choose View ▸ Sidebar. In the Pages tab, click page 4, and choose Tools ▸ Remove Crop. The upper half shows again, and
   you can read "A heron stood on the slipway." in it. Do not save.
3. Search for "heron". You should see 6 matches, with no label. One of them is on page 4, in "A heron stood on the
   slipway."
4. Close the find bar. Drag over "heron stood", and press Ctrl+C. You should have copied "heron stood".
5. Save, close the file, and open it again. Page 4 is still whole. A search for "heron" gives the same 6 matches.

## FIND-50: Text boxes, stamps and fields that do not show (app and bridge)

Scope table: `more-than-one-label`, `text-boxes-and-stamps`, `field-filled`, `actualtext`, `covered-content`, `hidden-text`, `clipped-text`

1. Open `two-labels.pdf`, and search for "quay". You should see 6 matches. The first is the heading, and it has no label.
   Beside the count, the find bar says "1 hidden, 3 covered, 1 partly cut off".
2. Click List All. Each of the other rows has two blue tags:

   | The row | What the page shows | Labels |
   | --- | --- | --- |
   | The owner of the quay has heard nothing yet | A black box over a text box | Text box, Covered text |
   | The tenant of the quay | Nothing: the letters in the text box are white | Text box, Hidden text |
   | QUAY CLOSED | A yellow text box over a stamp | Stamp, Covered text |
   | Mooring at the north quay | A form field, too narrow for its last word | Form field, Partly cut off |
   | Q. 88 | A black box over "Q. 88". A tag gives it to screen readers as "Quay eighty-eight" | Screen-reader text, Covered text |

3. In the app, click the second row. Beside the count, the find bar says "Text box, Covered text". Rest the mouse on the
   row. The tip explains both labels.
4. In the app, make the window as narrow as it goes. Each of the five rows still has both of its tags, and each tag is
   whole. The words of the second row are cut short with "…".
