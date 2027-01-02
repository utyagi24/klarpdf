# Find, redact, flatten and sanitize: what each one does to each part of a PDF

This table says what KlarPDF's search and redaction features, Flatten and Sanitize should do with
each part of a PDF file: what each one finds, removes, keeps or reports. It describes the intended
behaviour. It does not describe what KlarPDF does today, and some of it is not built yet. Use it as
the reference when planning, building and testing that work, and check a change in behaviour against it.

**How to change it.** Edit this file. Keep its shape: the review page is built from it, and the
build checks the shape. Rows are numbered in order, and a row added or removed changes the numbers
after it, so update every "row N" in the text too, and the index of rows below. The script prints
the index as it should be: `python tools/redaction_scope_page.py --index`. To build the review page,
a single HTML file with headings that stay in view while you scroll:

```
python tools/redaction_scope_page.py build/redaction-scope.html
```

**Each row has a lasting name**, such as `clipped-text`, on its Name line. Outside this file, a row is
named by its name, never by its number, because numbers change when a row is added or removed. Never
change a name, and never give a removed row's name to another row. A new row gets a new name, in
lower case, with words joined by hyphens.

**Each decision has a lasting name too**, such as `word-ends`. The same rules hold for it. No row and decision have the
same name. A decision reads: the title, its name in brackets, a dash, and then the rule. The title has no full stop.

**Decisions are numbered through all the headings.** GitHub starts a list again after a heading, so the first decision
under each heading has its own number written out, and the others have `1.`. A decision added or removed changes the first
number under each heading after it. The build says which number is wrong.

**Three words have one meaning here.** A "redaction mark" is a place that is marked for redaction, and not redacted yet.
It can still be removed, and then nothing is redacted. It is always written in full. A highlight, a comment or a stamp
is never called a mark: together they are annotations. "Flatten" is the command only. When redaction makes a text box or
a form field part of the page first, the text says that. A comment is a note whose text does not show on the page. It
never becomes part of the page (row 18).

**Where a rule goes.** A rule about one row goes in that row. A rule about more than one row, or about how a feature
works, is a decision. It goes under the heading of its feature, and its title makes sense when it is read alone. A
decision has one rule, so that a test case that names it says which rule it checks. Where only a unit test can check a
rule, the decision ends with "Unit tests check this, and no case can." Say the rule once, and do
not repeat the title. Do not write who decided it or when: the Git history has that.

**What has no test case yet.** A test case names the rows and the decisions that it checks. At its end, the run of the
functional tests lists what no case names: the decisions, and the rows for each column (`functional_tests/README.md`).

The build fails if a number is out of order, a decision stands under no heading, a name is missing, malformed or used twice, a
column is missing, a "row N" points past the last row, a name in the text is in backticks and belongs to no row or
decision, or the index does not list every row in order. The run of the functional tests fails then too.

## Rows

| Row | Name | Item | Group |
| ---: | --- | --- | --- |
| 1 | `visible-text` | [Visible text](#1-visible-text) | Page content |
| 2 | `ocr-text` | [Invisible OCR text over a scan (render mode 3)](#2-invisible-ocr-text-over-a-scan-render-mode-3) | Page content |
| 3 | `hidden-text` | [Text that cannot be seen because of how it is drawn](#3-text-that-cannot-be-seen-because-of-how-it-is-drawn-examples-white-text-on-a-white-page-text-in-a-01-pt-font-text-at-font-size-0-or-squeezed-to-zero-width-text-drawn-fully-transparent-opacity-0) | Page content |
| 4 | `invisible-characters` | [Invisible characters inside text, such as the zero-width space](#4-invisible-characters-inside-text-such-as-the-zero-width-space-example-a-zero-width-space-between-sm-and-ith-in-smith) | Page content |
| 5 | `covered-content` | [Anything covered by another object drawn on top of it](#5-anything-covered-by-another-object-drawn-on-top-of-it-examples-text-under-a-black-box-drawn-as-a-fake-redaction-a-signature-image-under-a-white-rectangle-an-old-chart-under-a-newer-picture-pasted-over-it) | Page content |
| 6 | `clipped-text` | [Text cut off by a clipping path](#6-text-cut-off-by-a-clipping-path-examples-a-long-entry-cut-off-at-the-edge-of-a-table-cell-overflow-text-in-a-text-box-from-a-design-program-text-cut-away-by-a-tool-that-hides-words-this-way) | Page content |
| 7 | `outside-visible-area` | [Content outside the visible page area (CropBox): text, images and drawings](#7-content-outside-the-visible-page-area-cropbox-text-images-and-drawings) | Page content |
| 8 | `shared-drawing` | [Text inside a shared drawing (Form XObject), such as a header on every page](#8-text-inside-a-shared-drawing-form-xobject-such-as-a-header-on-every-page) | Page content |
| 9 | `images` | [Images](#9-images) | Page content |
| 10 | `vector-graphics` | [Vector graphics](#10-vector-graphics) | Page content |
| 11 | `page-thumbnail` | [Page thumbnail stored in the file (/Thumb)](#11-page-thumbnail-stored-in-the-file-thumb) | Page content |
| 12 | `layer-on` | [Content in a layer that is on](#12-content-in-a-layer-that-is-on-example-a-map-with-a-street-names-layer-turned-on) | Layers (OCG) |
| 13 | `layer-off` | [Content in a layer that is off](#13-content-in-a-layer-that-is-off) | Layers (OCG) |
| 14 | `actualtext` | [ActualText](#14-actualtext) | Screen-reader layer |
| 15 | `abbreviation` | [The spelled-out form of an abbreviation](#15-the-spelled-out-form-of-an-abbreviation) | Screen-reader layer |
| 16 | `alt-text` | [Alt text on figures](#16-alt-text-on-figures) | Screen-reader layer |
| 17 | `tags-to-nothing` | [Tags that point at removed content](#17-tags-that-point-at-removed-content) | Screen-reader layer |
| 18 | `comments` | [Comments and sticky notes, with their pop-ups](#18-comments-and-sticky-notes-with-their-pop-ups) | Annotations |
| 19 | `text-boxes-and-stamps` | [Text boxes (FreeText) and stamps](#19-text-boxes-freetext-and-stamps) | Annotations |
| 20 | `highlight-marks` | [Highlights, underlines and strike-outs](#20-highlights-underlines-and-strike-outs) | Annotations |
| 21 | `drawn-shapes` | [Drawn shapes added as annotations: lines, boxes, rings and freehand drawings](#21-drawn-shapes-added-as-annotations-lines-boxes-rings-and-freehand-drawings) | Annotations |
| 22 | `unapplied-redactions` | [Redaction marks from another tool that were never applied](#22-redaction-marks-from-another-tool-that-were-never-applied) | Annotations |
| 23 | `media` | [Embedded media: video, sound and 3D models](#23-embedded-media-video-sound-and-3d-models) | Annotations |
| 24 | `field-filled` | [Visible field, filled](#24-visible-field-filled) | Form fields |
| 25 | `field-blank` | [Visible field, blank](#25-visible-field-blank) | Form fields |
| 26 | `field-hidden` | [Hidden field: hidden flag, zero size, or off the page](#26-hidden-field-hidden-flag-zero-size-or-off-the-page) | Form fields |
| 27 | `xfa-data` | [XFA form data, an older form format stored apart from the page](#27-xfa-form-data-an-older-form-format-stored-apart-from-the-page) | Form fields |
| 28 | `signatures` | [Digital signatures and Reader extensions](#28-digital-signatures-and-reader-extensions) | Form fields |
| 29 | `bookmarks` | [Bookmarks](#29-bookmarks) | Navigation |
| 30 | `links` | [Links, and references to other files](#30-links-and-references-to-other-files) | Navigation |
| 31 | `javascript` | [JavaScript and actions, such as an action when the file opens](#31-javascript-and-actions-such-as-an-action-when-the-file-opens) | Navigation |
| 32 | `attachments` | [Embedded files and attachments, including attachment annotations](#32-embedded-files-and-attachments-including-attachment-annotations) | File level |
| 33 | `metadata` | [Metadata: document info (title, author, subject), XMP, and metadata attached to pages, images and fonts](#33-metadata-document-info-title-author-subject-xmp-and-metadata-attached-to-pages-images-and-fonts) | File level |
| 34 | `search-index` | [Embedded search index](#34-embedded-search-index) | File level |
| 35 | `app-private-data` | [Private data other apps store (PieceInfo), and review and forms workflow data](#35-private-data-other-apps-store-pieceinfo-and-review-and-forms-workflow-data) | File level |
| 36 | `earlier-versions` | [Earlier versions kept by incremental saves, and data after the end of the file](#36-earlier-versions-kept-by-incremental-saves-and-data-after-the-end-of-the-file) | File level |
| 37 | `unused-objects` | [Unused objects left in the file](#37-unused-objects-left-in-the-file) | File level |

## How to read the table

### Columns

- **Selection:** Whether a mouse drag on the page selects the item's text. Most viewers do the same. ActualText (row 14) is different: some viewers, such as Edge and Brave, copy the drawn letters.
- **Find:** The search bar. It helps a reader move around the document. In the bridge, this is the search tool.
- **Find and Redact:** The first step of redacting words. It works in two parts. First, it runs the search Find uses, and puts a redaction mark on each match that has a place on the page. A redaction mark is a box over what is to be removed, and nothing is removed yet. A match with no place for a redaction mark is reported. Second, it looks for the same words in places that search skips, and reports what it finds there. In the bridge, this is the mark_text tool.
- **Redact (in the area):** The removal step, shared by region redaction and text redaction. It applies the redaction marks: in the app when the user saves, and in the bridge with the apply_redactions tool. "The area" is each redaction mark: the region the user drew, or the box of each line of a match. Everything at that place is removed, whatever is on top of it.
- **Flatten:** Draws annotations and form fields into the page content, then removes them as separate objects. What they showed becomes page text. What they did not show, such as the text inside a sticky note, is lost. It writes a new file, and the file it was given stays as it was. In the app, this is File ▸ Export ▸ Flattened PDF…, and it includes the changes that are not saved yet. In the bridge, this is the flatten tool.
- **Sanitize:** Works on the whole file, one category at a time. It removes what has no place on the visible page. It first looks through the file and lists only the categories it found, each with a tick box set to its default. It writes a new file, and the file it was given stays as it was. In the app, this is File ▸ Export ▸ Sanitized PDF…, and it includes the changes that are not saved yet. In the bridge, this is the sanitize tool.
- **Notes:** Why the row is handled this way, with examples.

### Values in the cells

- **Yes, No:** In the Selection column: whether a mouse drag selects the item's text.
- **Match:** The search finds the words here. Find shows them as a result. Find and Redact puts a redaction mark on them.
- **Match, labelled "…":** A match shown with a label for where it was found: "Hidden text" (row 3), "Covered text" (row 5), "Partly cut off" (row 6), "Screen-reader text" (rows 14 and 15), "Comment", "Text box", "Stamp" or "Form field". A match can have more than one (`more-than-one-label`). Matches on the page that can be seen have no label.
- **No match:** The search does not look here.
- **Report:** Find and Redact puts no redaction mark on the item, but tells the user the words are there. Find does not report. Each report gives the advice for its kind: "Flatten the field" for form data that does not show (row 24), "Draw a region over the picture" for Alt text (row 16), "Edit or delete the comment" for the text of a comment or of a highlight's note (rows 18 and 20), "Draw a region over the word" for a word on the page that only the second reader finds (`second-check`), and "Run Sanitize" for everything else. In the app, a list apart from the redaction marks says these will not be redacted. Where an item has a place on the page, the list outlines that place. The message after the redaction repeats the count and the advice, for example: "Redacted 12 matches. 3 more are still in the file, in places not shown on the page. Run Sanitize to remove them." In the bridge, mark_text's reply lists them apart from the redaction marks, each with its page, its box where it has one, the kind of place it was found, and the advice. They are never counted as matches.
- **Region only:** Text redaction cannot reach the item, because Find and Redact puts no redaction mark on it. Only a region the user draws removes it.
- **Remove:** The item is deleted from the file.
- **As its kind in Page content:** The item follows the Page content row for its kind (row 12).
- **—:** The operation does nothing to the item.

## Decisions

### Made

#### Find

1. **What Find searches** (`find-searches`) - Two kinds of text. The first is the page text a mouse drag can select: text inside the visible page area, in layers that are on, with the ActualText that stands for it (row 14). The second is text a mouse drag cannot select, which Find searches as well: the spelled-out form of an abbreviation (row 15), and the text of comments, text boxes, stamps and filled form fields.
1. **Find always finds hidden and covered text** (`hidden-text-always-found`) - This is the text of rows 3 and 5. Each such result has its label. There is no setting to turn it on or off, so the "Hidden text" tick box in the find bar goes.
1. **A match can have more than one label** (`more-than-one-label`) - The first says what the match is in: "Text box", "Stamp", "Form field" or "Screen-reader text". The next one says why the reader does not see all of it: "Hidden text", "Covered text" or "Partly cut off". For example, a word of a text box that lies under a black box is labelled "Text box" and "Covered text". Text of a comment has the label "Comment" only.

#### Find and Redact: putting on the redaction marks

4. **Redacting takes two steps: first the redaction marks, then applying them** (`mark-then-apply`) - Find and Redact puts on the redaction marks, and a separate step applies them. Keeping the file unchanged between the two steps is the user's responsibility. In the app, the redaction marks wait on the page, the user removes any they do not want, and saving applies the rest. The app never writes these redaction marks into a file without applying them. In the bridge, the agent checks the matches, and no person needs to.
1. **A redaction mark is the standard PDF kind, which Acrobat also reads** (`standard-marks`) - A redaction mark records the exact place, so applying it does not search again.
1. **Find and Redact runs the search that Find uses** (`one-search`) - So it finds the same matches, hidden text included. It puts a redaction mark on each match that has a place on the page, and reports each one that has none, such as a match in a comment's text (row 18). The decisions `gets-a-mark`, `reported-out-of-view` and `reported-no-place` say what has a place.
1. **Find and Redact also looks where Find does not** (`extra-look`) - It looks for the same words, by the same rules, in places the search skips: text with no letter in the visible area (rows 6 and 7), a layer that is off (row 13), Alt text (row 16), a tag that points at nothing (row 17), form data that does not show (rows 24 and 25), a hidden field (row 26), XFA form data (row 27), bookmarks and the names of places in the file (row 29) and metadata (row 33). What it finds there is only ever reported, and never gets a redaction mark. Personal and confidential data rarely ends up there, and putting redaction marks there would make redaction much more complex.
1. **Which matches get a redaction mark** (`gets-a-mark`) - In these decisions, the visible area means the part of the page where a viewer can draw: inside the visible page, and not cut off by a clipping path. A match gets a redaction mark when its text has a place in the visible area. This holds even when the reader cannot see the text: when its own colour, size or transparency hides it, as with OCR text over a scan or white text on a white page (rows 2 and 3), or when another object covers it (row 5). It holds as well for the text a form field or a text box shows (rows 19 and 24), and for the letters or drawing that ActualText or a spelled-out form belongs to (rows 14 and 15).
1. **A match that is partly cut off gets a redaction mark over all of it** (`partly-cut-off`) - If any letter of a match lies in the visible area, even a sliver, the match gets a redaction mark, labelled "Partly cut off". Find highlights the whole match, and the redaction mark covers the whole match, cut-off letters included. If no letter does, Find does not match it, and Find and Redact reports it. The rule is the same whether a clipping path cuts the match off (row 6) or the edge of the visible page does (row 7). This needs no threshold. Each letter is measured by the rectangle around its shape, so a letter can count as in the visible area when only its empty middle crosses the edge. That mistake only ever turns a report into a redaction mark.
1. **Find and Redact reports a match that is out of view** (`reported-out-of-view`) - A match is reported when none of its letters lies in the visible area, because a clipping path cuts them all off or they all lie outside the visible page (rows 6 and 7). If any letter lies there, the match gets a redaction mark (`partly-cut-off`).
1. **Find and Redact reports a match that has no place for a redaction mark** (`reported-no-place`) - A match is reported when it is in something that is not page content and has no place for a redaction mark: the text of a comment or of a highlight's note (rows 18 and 20), Alt text (row 16), a tag that points at nothing (row 17), form data that does not show (rows 24 and 25), a hidden field (row 26), XFA form data (row 27), a bookmark or the name of a place in the file (row 29) or metadata (row 33). The one exception: content in a layer that is off has a place, but it is reported, because hidden layers are out of scope for text redaction (row 13). Reporting every match in something the user can edit was considered and rejected: it would not make the work simpler to build, it would leave the user to edit each field and text box by hand, and the same word would be removed or only reported depending on where the redaction mark came from.
1. **Find and Redact does not run Flatten or Sanitize itself** (`reports-only`) - What it reports, it only reports, with the advice for its kind (see Report).
1. **A second PDF reader looks for the same words before anything is redacted** (`second-check`) - Checks about the words happen when the redaction marks are put on. A second PDF reader reads the same pages for the same words, and a place that it finds and that has no redaction mark becomes a report. Such a word is on the page, so the advice is to draw a region over it. The second reader is PDFium, the PDF engine of Chrome. It comes with the app and with the bridge, so the check runs on every computer.
1. **A redaction mark on a part of a longer word says so** (`mark-in-longer-word`) - For example, a redaction mark on "Smith" in "Smithsonian".
1. **A redaction mark that also covers other text says so** (`mark-covers-other-text`) - This is visible text outside the match, and KlarPDF names it: for example, a redaction mark that reaches into the next table cell (row 6).
1. **Find and Redact says what Match case and Whole words leave out** (`options-leave-out`) - With either on, KlarPDF also counts the matches that the same search finds with both off. It says how many are not included, and names the words they are in: for example, "8 matches. 2 more are not included: ZX4471old, ZX4471_old." The count holds the places that would only be reported, too: with Match case on, a search for "Harkness" leaves out the keyword "harkness" in the file's properties. The words matter as much as the number. They show at once that "ZX4471old" may need redacting, and that the "annual" and "Hannah" left out of a search for "Ann" do not. A small raised number after a word, as in "revenue²", is covered by this too. With Whole words on, a search for "revenue" does not match it, and Find and Redact names it. In the app, this shows before the user puts on any redaction mark, and again in the message after saving. In the bridge, it is in mark_text's reply. Find does not say it, because Find removes nothing.
1. **When Match case and Whole words leave out many words, ten are named** (`options-leave-out-many`) - When there are many different words, the message names the first ten and says how many others there are. The app can show the full list, and the bridge's reply names them all.
1. **What selecting text for redaction by hand reaches** (`manual-selection`) - The user drags across the page to choose text for redaction. It reaches only the page text in the rows with Yes in the Selection column. That includes a drawing with ActualText, such as a signature, which gets one redaction mark over all of it (row 14). It does not reach comments or form fields. For form fields, the user uses Find and Redact. The spelled-out form of an abbreviation goes when a redaction mark touches the abbreviation (row 15). Alt text goes when a redaction mark touches its picture (row 16). A comment the user edits or deletes.
1. **What is under a redaction mark is locked** (`locked-under-marks`) - A redaction mark covers a place on the page. If a text box moved away from under it, or got other words, the words that it was put on could stay in the file. So while a redaction mark touches a text box, its position and its content cannot be changed. The same holds for a form field and its answer, and for a stamp, an image, a drawing and a sticky note. A form field is locked when a redaction mark touches any copy of it, because all copies have the same answer. The redaction marks of another tool lock what is under them too. Removing the redaction mark unlocks the item. The item can still be deleted, because its words go with it. In the app, a message says why the item cannot be changed. In the bridge, fill_form refuses a field that is under a redaction mark, and says so.

#### Redact: applying the redaction marks

20. **Redaction never edits a comment, a text box or a form field in place** (`flatten-before-redaction`) - There are two reasons. First, the user can already change or delete them by hand, so they do not need Redact for that. Second, a user who chooses Redact anyway wants the result fixed: once something is part of the page, nobody can change it. Everything under a redaction mark goes, with no exceptions. So a text box, a stamp, a shape or a form field that a redaction mark overlaps becomes part of the page first, including one with a redaction mark on a match in its own text. A comment never becomes part of the page: it is removed, with its icon (row 18). Then the redaction runs on page content. This is a step of redaction, and not the Flatten command, which works on the whole file.
1. **Before redacting, KlarPDF says what will be removed and what will become part of the page** (`flatten-warning`) - The user always confirms first: a warning names each comment that will be removed, and each text box, stamp, shape and form field that will become part of the page. In a form with XFA data, the warning also says that the form keeps a second copy of its answers, and advises Sanitize (row 27). In the bridge, the reply of mark_text or mark_regions lists each one, with that warning, and calling apply_redactions counts as agreeing.
1. **Redaction changes only the comments, text boxes and form fields under a redaction mark** (`flatten-only-under-marks`) - One in a layer that is off is never drawn into the page: it is reported, and only Sanitize deals with it (row 13).
1. **Redacting any part of what a tag describes removes the tag's whole text** (`tag-text-goes-whole`) - When a redaction mark touches any of a tag's content, even in part, the tag's ActualText and the spelled-out form of an abbreviation (such as "Doctor" for "Dr.") are removed. Copy and screen readers then read the letters left on the page. The tag's Alt text is replaced with "Picture, partly redacted" (row 16). This text says what a whole stretch of content reads, and its letters have no place of their own, so KlarPDF cannot tell which words belong to the part removed. Text with its own place on the page, such as OCR text and content in any layer, needs no such rule: applying the redaction mark removes whatever lies under it (rows 14 and 15).
1. **After redacting, no text is left under a redaction mark** (`nothing-left-under-marks`) - Three checks run after the redaction marks are applied, and none of them needs the words. This is the first: both readers find no text left under any redaction mark, except the words that the redaction mark itself asks for (row 22).
1. **After redacting, the text outside the redaction marks is unchanged** (`outside-marks-unchanged`) - This is the second of the three checks.
1. **After redacting, nothing shows through a redaction mark** (`marks-painted-solid`) - This is the third of the three checks: the place of each redaction mark is drawn after applying, and every pixel inside its edge is its fill colour, or part of the words it asks for, so no part of a picture or a drawing still shows there.

#### Flatten

27. **Flatten goes by what shows on the screen** (`flatten-what-shows`) - This is about what Flatten draws into the page, such as a form field, a text box, a stamp, a highlight or a shape (rows 19, 20, 21, 24 and 25). One that does not show at all, because it is hidden, has no size or lies outside the page, is removed, and nothing is drawn for it. Of one that shows in part, only that part stays: text that the edge of a field or of the page cuts off is gone. One that shows on the screen and is set not to print becomes part of the page, so from then on it is printed. A comment is never drawn: it is removed, with its icon (row 18). What is in a layer that is off is not touched, and that includes comments (row 13).
1. **Flatten says afterwards what it changed** (`flatten-summary`) - Afterwards, a summary gives the number of each kind: what became part of the pages, such as form fields, highlights and text boxes; what was removed because no page showed it; the notes that were removed, with replies, hidden comments, and the notes attached to highlights, stamps and other annotations; the attached files that were moved; the scripts, the XFA data and the signatures that were removed; and what was left in layers that are off, with the advice to run Sanitize. When Flatten had nothing to change, it says so, and the new file is still written. In the app, this is a message. In the bridge, it is in flatten's reply, which also lists each one with its page.
1. **In the bridge, a signed file is flattened or sanitized only with confirm** (`flatten-confirm`) - This is for a signed file (row 28), with flatten and with sanitize. A call without confirm writes nothing and gives the warning. A call with confirm set to true goes on, and counts as agreeing. KlarPDF does not remember earlier calls, so it cannot check that the warning was read, or that the user was asked. The description of each tool tells the agent to show the user the warning before it sets confirm.
1. **When Flatten or Sanitize replaces the open file, the window then shows the new file** (`flatten-open-file`) - This is when the user chooses the name of the open file, and agrees to replace it. The app does not say that another program has changed the file.

#### Sanitize

31. **Sanitize works by category, not by search term** (`sanitize-by-category`) - It removes everything in each category the user ticks, whatever the words are. Removing a chosen term is the job of Redact.
1. **Sanitize looks first and offers defaults** (`sanitize-looks-first`) - Before removing anything, Sanitize looks through every page of the file and lists the categories it found (`sanitize-categories`). Each comes with a default tick, and the user can change any of them. Each can be opened, to see the pages and the words. This is how Acrobat's Sanitize works. In the app, the list is a panel beside the page, and the user can go on only when the whole file was read. A click on something that has a page shows its place. The document can be used and changed while the panel is open. After a change, the panel says that its list is old, and the user can go on only after another look. KlarPDF remembers what it found until the document changes.
1. **The categories that Sanitize lists** (`sanitize-categories`) - Ticked by default: Comments and author names (rows 18 to 21), Document properties (row 33), Bookmarks (row 29), Attached files (row 32), Hidden text (rows 3 and 24), Covered text and pictures (row 5), Cut-off text and pictures (rows 6, 7 and 9), Hidden layers (row 13), Hidden form fields (row 26), Old copy of the form's answers (row 27), Video, sound and 3D (row 23), Scripts and actions (row 31), Links to files and programs (row 30), and Leftovers (rows 9, 11, 17, 34 and 35). Not ticked: Web links (row 30), Form data that never shows (rows 24 and 25), Field checks and calculations (row 31), Searchable text over a scan (row 2), and Invisible characters (row 4). A signature has no tick, because every change breaks it: the app says who signed, and that the signature goes (row 28).
1. **Sanitize lists each thing in one category** (`sanitize-one-category`) - It goes when that category is ticked. What is in a layer that is off is in Hidden layers, whatever it is. A file attached to a place on a page is in Attached files, with the name of its author. Text that does not show for two reasons is listed once.
1. **After Sanitize, the pages look as they did** (`sanitize-keeps-the-look`) - What goes did not show on the screen. Three things did, and go with their category: the icon of a sticky note, the sign of an attached file, and the still picture of a video. Text goes letter by letter, and a letter that shows in part stays. KlarPDF cannot tell whether something was put over a word to hide it. So when a seal hides one letter of a name, that letter goes too, and a search no longer finds the name.
1. **When Sanitize finds nothing, it says so** (`sanitize-nothing-found`) - The user can still write the new file. It holds no earlier version of the pages, and no part that nothing uses (`clean-file`).
1. **Sanitize looks again at the new file** (`sanitize-looks-again`) - When something that the user ticked is still there, no file is written, and KlarPDF says what it found. Unit tests check this, and no case can.
1. **Sanitize says afterwards what it removed and what is still there** (`sanitize-summary`) - For each category, the number of what was removed. Then the categories that were found and that the user left without a tick. In the app, the panel says it. In the bridge, it is in sanitize's reply, which also lists each one with its page.
1. **Sanitize does not run Flatten** (`sanitize-does-not-flatten`) - Flatten is a command of its own. To keep only what shows and drop everything else, the user runs Flatten before Sanitize. Sanitize's list of categories says so.

#### Saving, exporting and printing

40. **Every write that removes content makes a clean file** (`clean-file`) - This holds for applying redaction marks, in the app and with apply_redactions, and for Flatten and Sanitize. Each one writes a whole new file, and never adds to the end of the old one. It drops every part of the file that nothing points to any more (garbage collection). It keeps no earlier version, and nothing after the end of the file (rows 36 and 37). The reason: a test with PyMuPDF 1.27.2.3 redacted a word and wrote a whole new file without garbage collection. The page's old content stayed in the file, as a part nothing points to, and it still held the word. With garbage collection, the word was gone. Trimming each embedded font to the letters still in use was considered and not required. A font keeps a letter's shape only when that letter appears nowhere else in the document, and it shows only that the letter was used: not the words, their order or where they were.
1. **KlarPDF checks the clean file as it was written** (`clean-file-check`) - The checks read the file as written, reopened from disk, not the document still open in memory. One check confirms that the file holds no part that nothing points to, no earlier version and nothing after its end. The text readers cannot see such a part, because they follow what the page points to, so only that check would notice. Unit tests check this, and no case can.
1. **The new file keeps the password and the limits** (`lock-kept`) - This holds for applying redaction marks, Flatten and Sanitize. The new file opens with the same password as the old one, and has the same limits, such as that text may not be copied.
1. **No export and no printing while the document has redaction marks** (`export-while-marks-wait`) - This is for everything under File ▸ Export, and for File ▸ Print, on every printer, because a printer can also write a PDF. It holds while any page has a redaction mark, the user's own or one of another program, also when that page is not one of those to export. The app says how many redaction marks there are, and to apply them or remove them first. It offers to show them, and nothing is written. So an export and a printed page say nothing about redaction, and the user reads all of that in the Find and Redact panel and when the redaction marks are applied. Everything else in the app works while there are redaction marks.
1. **An export does not change the open document** (`export-open-document`) - When the new file has a name of its own, the window goes on showing the open document. When Selected Pages or Reduced Size replaces the open file, the app says that the file on the disk has changed, and asks whether to load it again, as it does for any other change on the disk. When Flatten or Sanitize replaces the open file, `flatten-open-file` says what the window shows.
1. **When a save with redaction marks replaces the open file, the app warns first** (`replace-open-file`) - Save writes the file without asking for a name. So the window "Apply redactions?" says that KlarPDF keeps no copy of the file. It offers to save under another name instead, and Enter chooses that. An export has no such warning, because it always asks for a name first, and the computer asks before a file that exists is replaced.

#### The bridge's tools

46. **The bridge has three tools for redaction** (`bridge-tools`) - mark_text puts redaction marks on words, mark_regions puts them on areas, and apply_redactions applies them. The three tools replace redact_text and redact_regions. The old names are retired: an agent that expects the text to be gone must never get a marked copy. That is a copy with redaction marks that are not applied: every secret is still readable, with a box drawn around it. No tool puts on redaction marks and applies them in one call, because the agent's chance to drop a wrong match is between the two calls.
1. **Which file each of the bridge's redaction tools writes** (`bridge-marked-copy`) - mark_text and mark_regions each write a marked copy, and never change the file they were given. Given a marked copy that KlarPDF made, and no out, they add their redaction marks to that copy in place. Given any other file, they write a new marked copy to out, and refuse without one. That includes the original and a file with redaction marks from another tool. apply_redactions follows the same rule: given a file that has only another tool's redaction marks, it writes the redacted copy to out, and refuses without one. The tools know a copy that KlarPDF made by a sign left in it, and applying the redaction marks removes the sign. So an agent can put redaction marks on words and on regions in one copy, or add one after reading a reply, and still ends with two files: the original, unchanged, and the redacted copy.
1. **apply_redactions works on the marked copy itself** (`bridge-apply-in-place`) - The redaction marks are applied in place, and the marked copy becomes the redacted file.
1. **When a redaction in the bridge fails its checks, nothing is changed** (`bridge-failed-check`) - apply_redactions writes to a temporary file, checks it, and only then replaces the marked copy. If the check fails, the marked copy stays as it was. Unit tests check this, and no case can.
1. **Three of the bridge's tools refuse a file with redaction marks** (`bridge-marks-first`) - These are flatten, sanitize and export_images, because what they write is for others to read. The message says how many redaction marks the file has, and to call apply_redactions first. It holds for KlarPDF's own and for those of another program, and confirm makes no difference. The tools that move pages keep the redaction marks, and render_page shows them, so that the agent can look at them.
1. **In the bridge, sanitize only looks until the call says what to remove** (`sanitize-two-calls`) - Without remove, it writes nothing, and the reply lists the categories it found, each with its default. With remove, a list of categories, it writes the new file to out. The agent may go on with the defaults without asking the user, because the file it was given is never changed. It then tells the user what was removed and what is still there. For a signed file, it asks the user first (`flatten-confirm`).
1. **What mark_text's reply holds** (`mark-text-reply`) - For each redaction mark, the reply gives a lasting ID, its page, its box and the text around it. The text around it shows whether a search for "Smith" also caught "Smithsonian". The reply also lists what applying the redaction marks does to other things: each comment that will be removed, and each text box, stamp, shape and form field that will become part of the page. It lists the reports, how many redaction marks the file held before, and the other pages that show a picture under a redaction mark (row 9).
1. **When mark_text finds nothing to redact, no file is written** (`nothing-to-mark`) - mark_text says that it found nothing, and still lists the reports.
1. **apply_redactions can leave out some of the redaction marks** (`reject-marks`) - It takes reject, a list of the IDs of redaction marks. A rejected redaction mark is deleted: it is neither applied nor left in the file. The reply names each one it rejected.
1. **After redacting, the agent looks again at the finished file** (`agent-looks-again`) - To verify, the agent runs mark_text again on the finished file. It should find no matches, except those whose redaction mark the agent rejected, and the same reports as before.
1. **The description of each tool that removes content says that it writes a clean file** (`clean-file-in-descriptions`) - It states the rules of `clean-file`. Unit tests check this, and no case can.
1. **The bridge can read where each picture is** (`bridge-pictures`) - A region removes a picture, with its metadata, mask and other versions, only when it covers the whole picture (row 9). Otherwise the picture stays, blanked only inside the region, and a strip of it can still show. An agent cannot read a picture's exact box from the image render_page returns. So a bridge tool reports each picture with its page and its exact box.
1. **The bridge's search tool follows Find** (`bridge-search`) - It no longer returns a match with no letter in the visible area, whether it is cut off or outside the visible page. mark_text reports those (rows 6 and 7). A partly cut-off match is a match labelled "Partly cut off", not an invisible one.
1. **The bridge's extract_text gives what copying gives** (`extract-text-as-copied`) - Its text for a page has the same words, in the same order, as selecting the whole page in the app and copying it. So the Selection line of each row holds for extract_text too.
1. **extract_text says which tool reads the other words** (`extract-text-other-words`) - The words of a text box or a form field are not in a page's text (rows 19 and 24): the reply names the pages that show such words and the tool that reads them, get_form_fields or get_annotations.
1. **extract_text lists apart the text that does not show** (`extract-text-hidden`) - Text that is cut off or outside the visible page is not in a page's text either (rows 6 and 7). The reply lists that text apart, in hidden_text.

#### Which words match, in Find and in Find and Redact

62. **Match case and Whole words both stay, and both start off** (`options-start-off`) - Taking both options away was considered and rejected: a search for a first name such as "Ann" would then list every "annual".
1. **Where a word ends, with Whole words on** (`word-ends`) - With Whole words on, a match may not start or end inside a longer word. Letters, digits and the underscore make up a word, and anything else ends it: a space, a hyphen, a slash, a colon or other punctuation. So "ZX4471" matches in "ZX4471-old", "old-ZX4471", "ZX4471/old", "<Ref:ZX4471-9>" and "a@ZX4471.com", and not in "ZX4471old" or "ZX4471_old". "Smith" matches in "Smith-Jones". Firefox does the same. The rule is one for Find, Find and Redact, and the bridge.
1. **Letters nobody can see do not make a word longer** (`word-ends-unseen-letters`) - Letters the reader cannot see do not count when deciding where a word ends: letters that are hidden, covered, cut off or outside the visible page (rows 3, 5, 6 and 7). So a word that stands alone on the page matches, whatever the file holds beside it. A search for the whole text in the file matches too. For example, where the page shows "natural" and the file holds "supernatural", both searches match, each with one result.
1. **A word split at the end of a line is found** (`split-words`) - A word with a hyphen at the end of one line and the rest on the next is found with the hyphen and without it. So a split "auto-mobile" is found by "automobile" and by "auto-mobile", and a split "Smith-Jones" by "Smith-Jones" and by "SmithJones". The page does not say whether the hyphen belongs to the word, and a search that knew only one of the two would leave a name in a redacted file. A hyphen inside a line is matched as it is: "parttime" does not find "part-time". A word split over two pages is not found.
1. **Straight quotes and curly ones match each other** (`quotes`) - A straight quote, as the keyboard types it, finds a curly one, and a curly one finds a straight one. The same goes for the apostrophe, which is also the single quote. So "Company's" typed on a keyboard finds "Company’s". A single quote does not find a double one, and no quote is skipped: "bakers" does not find "baker's". Chrome and Firefox do the same.
1. **Accents make no difference** (`accents`) - "Jose" finds "José", and "José" finds "Jose", with Match case on too. Some files store an accent as a character of its own, after its letter, and a redaction mark covers it with its letter. A letter that only looks like another one is not matched: "Strauss" does not find "Strauß", and "Lucja" does not find "Łucja". Firefox does the same.
1. **A hyphen also finds the dash of "2024–2029" and a minus sign** (`dashes`) - The keyboard has only the hyphen. The list of characters read as another one stays this short on purpose, so that the search stays fast and simple. A long dash, as in "board—after", is matched as it is.
1. **A heading with its letters spaced out is found as a word** (`spaced-out-headings`) - "STATEMENT" finds "S T A T E M E N T". This holds for three letters or more, each on its own. Two letters on their own are often words, and digits on their own are often the cells of a table. In such a heading, two letters can stand closer together than the others: "PAYMENTS" finds "P AY M E N T S".
1. **A word that starts with a letter several lines tall is one word** (`large-first-letter`) - "Harkness" finds a large "H" with "arkness" beside it. This holds where the rest of the word starts right where the letter ends, and the file has no space between them. So the large "A" of "A slice of" is a word of its own. The size of the letter makes no difference. A letter drawn as a picture is found only when the file says which letter it is (`actualtext`).
1. **A word printed twice to look bold is one match** (`printed-twice`) - Some programs print a word, and then the same word again a little to the right, so that its letters look thicker. The reader sees one word, so Find gives one match, and finds a sentence with that word in it. Copying gives the word once. A redaction mark on the match covers both copies, and applying it removes both. Two copies clearly apart, like a shadow, do not have to be one match.
1. **A letter of a symbol font reads as the sign it shows** (`signs-read-as-shown`) - Some fonts draw a sign in place of each letter. ZapfDingbats, which most forms use for their ticks, draws a tick for "3". So a tick reads as "✓", and not as "3". This holds for Selection, Find and the bridge's extract_text.

### Still open

None.

## The table

### Page content

#### 1. Visible text

- **Name:** `visible-text`
- **Selection:** Yes
- **Find:** Match
- **Find and Redact:** Match
- **Redact (in the area):** Remove
- **Flatten:** —
- **Sanitize:** —

#### 2. Invisible OCR text over a scan (render mode 3)

- **Name:** `ocr-text`
- **Selection:** Yes
- **Find:** Match
- **Find and Redact:** Match. Without it, a scan cannot be redacted by search. It gets a redaction mark like any other match, with no label, because the user sees the same words in the scan.
- **Redact (in the area):** Remove the text and blank the scan's pixels
- **Flatten:** —
- **Sanitize:** Keep by default. It is the searchable copy of the scan. Removal is an option.
- **Notes:** A file can also lay an OCR layer over its own drawn text, as SpaceX's EU prospectus does. A search then gives two results for one place, one from the drawn letters and one from the OCR text, and neither has a label: the words are on the screen, only twice. This is accepted. Most readers do the same, and KlarPDF is not built around every unusual file.

#### 3. Text that cannot be seen because of how it is drawn. Examples: white text on a white page; text in a 0.1 pt font; text at font size 0, or squeezed to zero width; text drawn fully transparent (opacity 0).

- **Name:** `hidden-text`
- **Selection:** Yes
- **Find:** Match, labelled "Hidden text", even if only some of its letters are hidden. If none is: Match, with no label. Example: the page shows "ZX4471", and white text "old" follows it at once. A search for "ZX4471" matches, with no label. A search for "ZX4471old" matches, labelled "Hidden text". The results are the same with Whole words on, because hidden letters do not count when deciding where a word ends. A search for "old" matches, labelled "Hidden text", but not with Whole words on, because the letters before it show.
- **Find and Redact:** Match, labelled "Hidden text"
- **Redact (in the area):** Remove. A matched letter is removed as a letter, whatever its size. A letter with no width has a box with no width, which an area can miss.
- **Flatten:** —
- **Sanitize:** Remove. Acrobat calls this "hidden text". The answer of a form field goes too, when no letter of it shows (row 24).
- **Notes:** Nothing covers this text. It is hidden by its own colour, size or transparency.

#### 4. Invisible characters inside text, such as the zero-width space. Example: a zero-width space between "Sm" and "ith" in "Smith".

- **Name:** `invisible-characters`
- **Selection:** Yes. They are selected and copied with the word around them.
- **Find:** Ignored when matching, so a search for "Smith" matches the word with one inside it.
- **Find and Redact:** Ignored when matching, as in Find.
- **Redact (in the area):** Removed with the matched word.
- **Flatten:** —
- **Sanitize:** List how many there are, with an option to remove them, off by default.
- **Notes:** Unicode has characters that take no space, such as the zero-width space, the zero-width joiner and non-joiner, and the word joiner. Inside a word they break search: without this rule, Find and Redact would miss a word that the page shows. A sender can also put a different pattern of them in each copy, to trace a leak. Removing them everywhere is not safe: Arabic, Indian scripts and emoji need some of them to join letters correctly.

#### 5. Anything covered by another object drawn on top of it. Examples: text under a black box drawn as a fake redaction; a signature image under a white rectangle; an old chart under a newer picture pasted over it.

- **Name:** `covered-content`
- **Selection:** Yes, if it is text
- **Find:** Match if it is text, labelled "Covered text", even if only some of its letters are covered. If none is: Match, with no label. Example: the file holds "HALFWORD", and a white box covers "WORD". A search for "HALF" matches, with no label. A search for "HALFWORD" matches, labelled "Covered text". The results are the same with Whole words on, because covered letters do not count when deciding where a word ends. A search for "WORD" matches, labelled "Covered text", but not with Whole words on, because the letters before it show.
- **Find and Redact:** Match if it is text, labelled "Covered text"
- **Redact (in the area):** Remove
- **Flatten:** —
- **Sanitize:** Remove the covered object. Acrobat calls this "overlapping objects". It must also catch text covered by an object in another layer, when both layers are on. When only a part is covered: of text, the covered letters go; of a picture, the covered part is blanked; a drawing stays, because a drawn shape cannot be cut (row 10). A drawn shape (row 10) counts as covered only when a filled area or a picture is drawn over it. A shape that only other lines hide stays. To find the covered shapes, KlarPDF draws a page at most 1,000 times. When a page needs more, KlarPDF does not look for covered shapes on it, and they stay. It names the page before and after it writes the new file. Covered text and pictures on that page still go. A text box, a stamp or a form field goes only when all of it is covered. The icon of a sticky note and the sign of an attached file, such as a paperclip, do not count as something on top. They can lie over words that are meant to be read.
- **Notes:** The object underneath would show if the top one were taken away. The object on top can also be an annotation, such as a filled box (row 21) or a filled redaction mark that was never applied (row 22).

#### 6. Text cut off by a clipping path. Examples: a long entry cut off at the edge of a table cell; overflow text in a text box from a design program; text cut away by a tool that "hides" words this way.

- **Name:** `clipped-text`
- **Selection:** No. Viewers differ for a word that is only partly cut off.
- **Find:** No match where no letter of the match lies in the visible area. If any letter does, even a sliver: Match, labelled "Partly cut off". The highlight covers the whole match. If every letter does: Match, with no label. Example: the page shows "natural", and the file holds "supernatural". A search for "natural" matches, with no label. A search for "supernatural" matches, labelled "Partly cut off". A search for "super" does not match. The results are the same with Whole words on, because cut-off letters do not count when deciding where a word ends.
- **Find and Redact:** Report where no letter of the match lies in the visible area. The message advises Sanitize. If any letter does: Match, labelled "Partly cut off". The redaction mark covers the whole match, cut-off letters included.
- **Redact (in the area):** Remove. Text with no letter in the visible area: region only.
- **Flatten:** —
- **Sanitize:** Remove
- **Notes:** A clipping path works like a stencil: only what is inside it is painted. The file still holds every letter, each with its own place, so the search reads the cut-off letters as surely as any others. Covered text (row 5) is painted, then hidden by something on top. Example: a table cell shows "natural", and the file holds "supernatural".

  1. A search for "supernatural" puts a redaction mark on the whole word. The part that shows and the part cut off both go.
  1. A search for "natural" puts a redaction mark on "natural", which says that this is part of a longer word. "super" stays in the file. It is the same with Whole words on.
  1. A search for "super" is a report, because no letter of it shows.

  Cut-off text often lies under other text, such as the next table cell. Applying a redaction mark over it, from a search or from a drawn region, removes that text too. So KlarPDF names that text before it redacts. To redact text with no letter in the visible area, draw a region over the outline shown for its report. Clipped text outside the visible page area cannot be reached this way (row 7).

#### 7. Content outside the visible page area (CropBox): text, images and drawings

- **Name:** `outside-visible-area`
- **Selection:** No
- **Find:** No match where no letter of the match lies in the visible area. If any letter does, even a sliver: Match, labelled "Partly cut off", as in row 6. The highlight covers the whole match. With Whole words on, the letters outside the visible area do not count when deciding where a word ends, as in row 6.
- **Find and Redact:** Report for text where no letter of the match lies in the visible area. The message advises Sanitize. If any letter does: Match, labelled "Partly cut off". The redaction mark covers the whole match, the letters outside the visible area included.
- **Redact (in the area):** A redaction mark on a partly shown match removes its letters outside the visible area too. Otherwise — (this content is not on the page as shown, so no region can cover it)
- **Flatten:** —
- **Sanitize:** Remove. Acrobat calls this "cropped content".
- **Notes:** Only text is searched and reported. Images and drawings outside the visible area are not searched, but Sanitize removes them with the text. Example: a line runs off the right edge of the page. The page shows "Account 220885-10", and "63303" lies beyond the edge. A search for "220885-1063303" is one match, labelled "Partly cut off", and its redaction mark removes both parts. If it were only reported, "220885-10" would still show after the redaction.

#### 8. Text inside a shared drawing (Form XObject), such as a header on every page

- **Name:** `shared-drawing`
- **Selection:** Yes
- **Find:** Match
- **Find and Redact:** Match
- **Redact (in the area):** Remove. Give this page its own copy first, so other pages stay unchanged. If every use of the drawing is redacted at the same spot, change the shared drawing once instead.
- **Flatten:** —
- **Sanitize:** —

#### 9. Images

- **Name:** `images`
- **Selection:** No. Some viewers, such as macOS Preview (Live Text), read text from an image as you look at it. That text is not stored in the file.
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** Region only. Blank the pixels inside the area. The rest of the picture stays. A text redaction also blanks pixels this way, inside each line of matched text that lies over a picture (Notes, point 1). Also:

  1. Write the changed picture without the old picture's metadata.
  1. Replace the picture's Alt text with "Picture, partly redacted" (row 16). Alt text is kept apart from the picture, in the document's tags, so removing the metadata does not change it.
  1. Give the page its own copy of the picture, unless every use is redacted at the same spot, as row 8 does for shared drawings.
  1. Blank the same area in every alternate version of the picture and in its mask.
  1. If other pages show the same stored picture and no redaction mark touches it there, KlarPDF names those pages before it redacts. It looks only at where the file uses that one stored picture. It does not look for a second copy stored apart, or for a similar picture.
  1. If the area covers the whole picture, remove the picture, with its metadata, mask and alternate versions, unless another page still uses it. Only the black box is left. The figure's tag goes too (row 17).
- **Flatten:** —
- **Sanitize:** Cut each picture down to the part that shows on the page. A picture that shows in several places is cut down to what shows in any of them. Remove a second version of a picture, such as one for printing.
- **Notes:** 1. A picture overlaps text that is redacted. Only the picture's pixels inside the area are blanked, and the rest of the picture stays. For text redaction, the area is the box of each line of matched text.
  1. The text is part of the picture itself, such as a photo of a sign or a scan with no OCR text layer. Find cannot read it, so only a region can redact it, for now. With OCR support later, Find and Redact could match it too. A scan with an OCR text layer is row 2.
  1. A picture cropped or clipped on the page still holds the whole picture in the file. The part that does not show is hidden data, so Sanitize cuts it away.
  1. A picture can carry its own metadata: camera details, GPS location and date, and in a JPEG a small preview of the original. It can also carry a second version, such as a high-resolution copy for printing, and a mask, a separate picture that says which parts are see-through. Each of these can still show what was blanked.

#### 10. Vector graphics

- **Name:** `vector-graphics`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** Remove each shape the area covers completely. A shape that crosses the edge of the area stays whole, and the message after the redaction names it. A plain background that lies behind the whole area, such as the colour of a table's row, stays too, and is not named.
- **Flatten:** —
- **Sanitize:** —
- **Notes:** Vector graphics are lines and shapes stored as drawing instructions: table borders, chart bars, logos, a signature drawn with a pen tool. MuPDF cannot trim a shape at the edge of the area. Removing every shape the area touches was rejected: it would also remove table borders and background colours that fill the whole page. Text converted to outlines is vector graphics too. It looks like text, but it cannot be selected or searched, so only a region can redact it. Text redaction uses the same rule. Its area is the box of each line of matched text, not the outline of the whole paragraph. So a drawing beside the text or between its lines is outside the area and stays.

#### 11. Page thumbnail stored in the file (/Thumb)

- **Name:** `page-thumbnail`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** Remove this page's stored thumbnail. It shows the page as it was before the redaction.
- **Flatten:** —
- **Sanitize:** Remove the stored thumbnails of every page
- **Notes:** A stored thumbnail is an optional small picture of the page, saved inside the file. Few programs write one today. Removing it loses nothing the reader sees: when a file has none, the viewer draws each thumbnail from the page itself, every time it opens the file. So after a redaction, the sidebar shows the redacted page.

### Layers (OCG)

#### 12. Content in a layer that is on. Example: a map with a "Street names" layer turned on.

- **Name:** `layer-on`
- **Selection:** As its kind in Page content
- **Find:** As its kind in Page content
- **Find and Redact:** As its kind in Page content
- **Redact (in the area):** As its kind in Page content
- **Flatten:** What Flatten draws for a form field, a text box, a stamp, a highlight or a shape in this layer stays in the layer. A comment in this layer: as row 18, so it is removed and nothing is drawn. Nothing else in the layer changes.
- **Sanitize:** As its kind in Page content
- **Notes:** A layer is a named group of page content that a viewer can show or hide. The content in it has its own font, size, colour and position. The layer only decides whether it is shown, so turning a layer on can change how the page looks. A layer can be on for the screen and off for printing, or the other way round. A viewer can also let the reader switch layers on and off. So "on" means on as the file opens on screen. Annotations and form fields can belong to a layer too, so a layer holds more than page content. They follow their own rows in this table while the layer is on.

#### 13. Content in a layer that is off

- **Name:** `layer-off`
- **Selection:** No
- **Find:** No match
- **Find and Redact:** Report, comments and form fields there included. Out of scope for text redaction. The message advises Sanitize.
- **Redact (in the area):** Region only. Remove
- **Flatten:** Leave it as it is. Sanitize removes it.
- **Sanitize:** Remove, and take the layer out of the list of layers that a viewer shows. A layer for paper only is off on the screen, so what is in it goes too, and is no longer printed.
- **Notes:** A comment or form field in a layer that is off is hidden like any other content in that layer. How region only works here: a region removes everything under it, in every layer, so content in a layer that is off goes too, even if the user never knew it was there. To aim at it, the user draws over the outline Find and Redact shows for its report.

### Screen-reader layer

#### 14. ActualText

- **Name:** `actualtext`
- **Selection:** Yes, together with the letters or the drawing it is attached to. ActualText is the text of whatever it is attached to. Copying gives all of it, once, in place of what is drawn, and does not judge whether it makes sense. For example, a page that draws "No. US" with ActualText "Number United States" copies as "Number United States". What it is attached to is selected as one piece, because the file does not say which part of the text belongs to which letter. Where the ActualText says the same as the drawn letters, the text is selected word by word, as usual. A drawing with ActualText is selected like a word: dragging over a signature highlights all of it, and copies its text.
- **Find:** Match, both the drawn letters and the ActualText. One result per place, with the drawn letters highlighted. For example, letters that say "Smith" with ActualText "John Smith" give one result for "Smith" and one for "John Smith", and "Smith" is highlighted both times. A match found only in the ActualText is labelled "Screen-reader text".
- **Find and Redact:** As Find. What the redaction mark covers: see Notes.
- **Redact (in the area):** Remove the ActualText of every tag whose content a redaction mark touches, even in part. Copy and screen readers then read the letters left on the page.
- **Flatten:** —
- **Sanitize:** Keep. Removing it breaks accessibility.
- **Notes:** Sanitize keeps this text, so Find and Redact must reach matches in it. Example: a signature drawn as shapes, with ActualText "Signed: John Smith". A search for "Smith" puts a redaction mark on the whole drawing, and applying it removes the drawing and its ActualText. Running Find and Redact again on the finished file searches the ActualText again. What the redaction mark covers:

  1. The drawn letters say the same thing, as with a ligature. The redaction mark of the match on the page covers it.
  1. The drawing says it differently, such as a signature drawn as shapes. The redaction mark covers the drawing's whole area, labelled "Screen-reader text". The user can remove it. A large drawing, such as a whole chart, is blacked out in full, so the redaction mark shows the whole area before it is applied.
  1. The tag points at nothing on the page, so there is no place for a redaction mark. Find does not match it, and Find and Redact reports it (row 17).

#### 15. The spelled-out form of an abbreviation

- **Name:** `abbreviation`
- **Selection:** No. Copying gives what the page shows. For example, the page shows "Dr. Lee", and the file gives "Doctor Lee" as its spelled-out form. Copying gives "Dr. Lee".
- **Find:** Match, labelled "Screen-reader text", with the abbreviation highlighted. For example, a search for "Doctor" highlights "Dr. Lee". A place gives one result, as with ActualText (row 14).
- **Find and Redact:** As Find. The redaction mark covers the whole abbreviation.
- **Redact (in the area):** Remove the spelled-out form when a redaction mark touches any part of the abbreviation. Screen readers then read the letters left on the page.
- **Flatten:** —
- **Sanitize:** Keep. Removing it breaks accessibility.
- **Notes:** A PDF keeps this text and ActualText in two separate fields. ActualText takes the place of what the page shows. The spelled-out form does not: it tells a screen reader how to read an abbreviation aloud. Sanitize keeps it, so Find and Redact must reach matches in it.

#### 16. Alt text on figures

- **Name:** `alt-text`
- **Selection:** No
- **Find:** No match
- **Find and Redact:** Report. The advice is to draw a region over the picture.
- **Redact (in the area):** Any redaction that touches the picture replaces its Alt text with "Picture, partly redacted".
- **Flatten:** —
- **Sanitize:** Keep
- **Notes:** The program cannot tell which part of a picture the Alt text describes, so it decides by position: any overlap replaces it. Before redacting, KlarPDF lists each Alt text that it will replace, with its text. A match in the Alt text itself is only reported, because personal and confidential data rarely ends up there. Sanitize keeps Alt text, so a region over the picture is the way to remove it. Example: the Alt text "Photo of John Smith signing" is reported, and the outline of the photo is shown. A region over the photo replaces the Alt text with "Picture, partly redacted".

#### 17. Tags that point at removed content

- **Name:** `tags-to-nothing`
- **Selection:** No
- **Find:** No match. A match in such a tag's ActualText or Alt text has no place to show.
- **Find and Redact:** Report. The message advises Sanitize.
- **Redact (in the area):** Remove
- **Flatten:** Point the tags of each form field or annotation that Flatten draws, such as a text box, at the page content it draws for it. Remove the tags of anything it removes without drawing, such as a comment (row 18).
- **Sanitize:** Remove the tags of everything it removed, and every tag that points at nothing on the page. Such a tag helps no screen reader.
- **Notes:** Any operation that removes content must also remove the tags that point at it. Otherwise the screen-reader layer points at nothing, and its ActualText and Alt text can still hold the removed words. Some editors delete content and leave its tags behind. Example: a signature drawn on page 3 has a tag with the ActualText "Signed: John Smith". Someone deletes the drawing in such an editor. The page shows no signature, but the tag still holds the name, and tools that read tags still find it.

### Annotations

#### 18. Comments and sticky notes, with their pop-ups

- **Name:** `comments`
- **Selection:** No
- **Find:** Match, labelled "Comment". In the app, going to the match shows the note's icon and opens the note, with the match highlighted in it.
- **Find and Redact:** Report, labelled "Comment". The note's text does not show on the page, so there is no place for a redaction mark. The advice is to edit or delete the comment.

  Also a report, with the advice to run Sanitize:

  1. the author's name, on a comment or on any other annotation, once for each name;
  1. the text of a comment that is set not to show.
- **Redact (in the area):** If a redaction mark overlaps it: remove the note and its icon first, after a warning the user confirms. Then redact the area as page content.
- **Flatten:** Remove the note and its icon. Nothing is drawn into the page.
- **Sanitize:** Delete all, with their icons. Nothing is drawn into the page. No sign is left there, because an icon with no note only tells the reader that a note was there. Ticked by default.
- **Notes:** A comment that is kept still holds its author's name and the dates it was made and last changed.

#### 19. Text boxes (FreeText) and stamps

- **Name:** `text-boxes-and-stamps`
- **Selection:** No
- **Find:** Match, labelled "Text box" or "Stamp"
- **Find and Redact:** Match, labelled "Text box" or "Stamp". If the plain copy of a text box's text holds a match that the box does not show: a report. The advice is Sanitize.
- **Redact (in the area):** If the area overlaps it or its text holds a match: draw it into the page first, after a warning the user confirms. Its text becomes page text. Then redact the area as page content.
- **Flatten:** Draw into the page. Its text becomes page text. Its attached note: as row 18, so it is lost.
- **Sanitize:** Keep them. What they show is what the reader sees. Remove their attached notes and replies, their author names and their dates. Make the plain copy of a text box's text match what shows. One that shows nothing goes, in the category that says why: Covered text and pictures, Cut-off text and pictures, or Hidden text. One that is set not to show goes with Comments and author names. One that is cut off in part stays as it is, because cutting it would change what the user wrote. The summary names it, with the advice to run Flatten.
- **Notes:** A text box keeps its text twice: once with its formatting, and once as plain text. Only one copy shows, and the two can differ.

#### 20. Highlights, underlines and strike-outs

- **Name:** `highlight-marks`
- **Selection:** In this row, "highlight" stands for all three. The highlight itself has no text to select. The words under it are page content, so they can be selected, as in row 1.
- **Find:** Note text: as row 18
- **Find and Redact:** Note text: as row 18
- **Redact (in the area):** If a redaction mark touches any of the highlighted words, remove the highlight and its note. If none touches them, keep both. Before redacting, KlarPDF lists each note that will be removed, with its text.
- **Flatten:** Draw the highlight into the page. Note text: as row 18, so it is lost.
- **Sanitize:** Keep the highlights. Remove their notes, author names and dates. One that shows nothing goes, as in row 19.
- **Notes:** The note text attached to a highlight behaves exactly like a comment (row 18). This row covers what differs: the highlight itself, which lies over page text. Many programs copy the highlighted words into the note, so a match there often repeats a match on the page.

#### 21. Drawn shapes added as annotations: lines, boxes, rings and freehand drawings

- **Name:** `drawn-shapes`
- **Selection:** No. A shape has no text. The words under it are page content, as in row 1, or as in row 5 where the shape covers them.
- **Find:** Note text: as row 18
- **Find and Redact:** Note text: as row 18
- **Redact (in the area):** If the area overlaps it: draw it into the page first, after a warning the user confirms. Then redact the area as page content, so the shape goes or stays as in row 10.
- **Flatten:** Draw the shape into the page. Note text: as row 18, so it is lost.
- **Sanitize:** Keep the shapes. Remove their notes, author names and dates. One that shows nothing goes, as in row 19.

#### 22. Redaction marks from another tool that were never applied

- **Name:** `unapplied-redactions`
- **Selection:** The redaction mark itself has no text to select. The text under it is page content, so it can be selected, and Find matches it. Most viewers draw an unapplied redaction mark as an outline, so the text still shows, as in row 1. Where it is drawn filled, the text is covered, as in row 5, and a match there is labelled "Covered text".
- **Find:** —
- **Find and Redact:** Report a match in the words that a redaction mark asks for as a comment. Applying the redaction mark prints these words on the page.
- **Redact (in the area):** Apply them, with the redaction marks that Find and Redact made. In the bridge, apply_redactions applies every redaction mark in the file. Before redacting, KlarPDF says how many the file held before. Each redaction mark is painted in the colour it asks for. The words it asks for, such as "Exemption 6", are printed on it, as large as it asks for, or smaller when there is no room. A redaction mark that asks for no colour is black, so that a reader sees where something is gone, and its words are white. When a redaction mark holds a drawing to put in its place, that is drawn, and not the words.
- **Flatten:** Not while the file has one. The user applies or removes it first (`export-while-marks-wait`, `bridge-marks-first`).
- **Sanitize:** Not while the file has one. The user applies or removes it first (`export-while-marks-wait`, `bridge-marks-first`).
- **Notes:** Drawing one into the page as it is would show its black box but leave the text under it in the file. It would look redacted and not be. A redaction mark is an annotation of a kind of its own, whichever program made it, so KlarPDF always tells it from a solid box. Text under a solid box is covered text (row 5), which Sanitize removes.

#### 23. Embedded media: video, sound and 3D models

- **Name:** `media`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** Remove it if the area overlaps it. Its content cannot be redacted in part.
- **Flatten:** Draw its still picture into the page, then remove it.
- **Sanitize:** Remove
- **Notes:** These are stored in their own kind of annotation, not as attached files, so the attachments row does not catch them.

### Form fields

#### 24. Visible field, filled

- **Name:** `field-filled`
- **Selection:** No
- **Find:** Match, labelled "Form field". It matches what the field shows, not a stored value that differs.
- **Find and Redact:** Match, labelled "Form field", on what the field shows. The redaction mark covers the matched words in the field, and applying it makes the field part of the page first.

  What the field holds but does not show is reported, with the advice "Flatten the field":

  1. a stored value that differs from what shows;
  1. a choice that is not selected;
  1. an export value;
  1. a default value.

  The name of a field and its tip are not reported. They say what the form asks for, not what somebody entered.
- **Redact (in the area):** If a redaction mark overlaps it: draw every copy of the field into its page first, on every page, after a warning the user confirms. Its value becomes page text. Then redact the area as page content. Any part of the value that does not show in the field is not drawn, so it goes.
- **Flatten:** Draw what the field shows into the page, then remove the field. It becomes page text. The same goes for every button: what it shows stays on the page, and pressing it does nothing. Everything stored in the field goes with it:

  1. the stored value and any formatted copy of it;
  1. the choice list and the export values;
  1. the field name, the tooltip and the default value;
  1. the pictures for other states, such as a checkbox's unticked picture;
  1. the scripts attached to the field.
- **Sanitize:** One checkbox, off by default: "Remove form data that never shows. The fields stay fillable."

  Off: nothing changes. The fields stay fillable, and everything stored in them stays, for example to send a form on to be filled in.

  Ticked: the fields stay fillable, and the filled value, the choices, the tooltips and the field names stay. Sanitize then:

  1. clears the default values;
  1. replaces export values with the labels the reader sees;
  1. clears the text stored in a password field;
  1. makes a formatted copy of a value match the value;
  1. lists each field whose picture is out of date, and advises Flatten.

  An answer of which no letter shows, such as white letters on white paper, is in Hidden text, which is ticked by default (row 3). Only the answer goes. The field stays, empty.
- **Notes:** A dropdown shows only its selected choice. A list box shows several rows of its list. Rows scrolled out of view do not show, like text scrolled out of a text field. The choices that are not selected stay in the file until the field becomes part of the page. An export value is what the form saves for a choice, for example "D-07" for the label "Diabetes". It never shows on the page.

  A field keeps its value in two places: the stored value, and the picture drawn on the page. They can differ:

  1. The value was changed, but the picture was not redrawn. The page shows the old answer.
  1. A script formats the value for display, for example "$1,000" for a stored "1000.4375".
  1. A password field shows dots, but some programs store the real text.
  1. A text field can keep a second, formatted copy of its value, as a text box does (row 19).

#### 25. Visible field, blank

- **Name:** `field-blank`
- **Selection:** No
- **Find:** —
- **Find and Redact:** If a choice, an export value or a default value holds a match: a report, as row 24. A blank dropdown still holds its whole choice list.
- **Redact (in the area):** If the area overlaps it: draw it into the page first, after a warning the user confirms. Then redact the area as page content.
- **Flatten:** Draw the empty box into the page, then remove the field
- **Sanitize:** As row 24.

#### 26. Hidden field: hidden flag, zero size, or off the page

- **Name:** `field-hidden`
- **Selection:** No
- **Find:** No match
- **Find and Redact:** Report. The message advises Sanitize.
- **Redact (in the area):** Region only. Remove if it is in the area
- **Flatten:** Remove. It is not shown, so nothing is drawn into the page.
- **Sanitize:** Remove

#### 27. XFA form data, an older form format stored apart from the page

- **Name:** `xfa-data`
- **Selection:** No
- **Find:** —
- **Find and Redact:** Report. The message advises Sanitize.
- **Redact (in the area):** Leave it as it is. If redaction makes a field of this form part of the page, whether the redaction mark comes from a text match or a drawn region, warn that the form keeps a second copy of its answers, and advise Sanitize.
- **Flatten:** Remove
- **Sanitize:** Remove
- **Notes:** Some forms hold every answer twice: in the ordinary fields, and in this older format. A redaction that makes a field part of the page leaves the XFA copy as it is, so the redacted answer can still be there. Sanitize and Flatten remove it. The warning is needed as well as the report: a region drawn over a field has no words to search for, but the XFA copy still holds the field's answer.

#### 28. Digital signatures and Reader extensions

- **Name:** `signatures`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** Any redaction in a signed file breaks the signature. Warn first, then remove the signatures and Reader extensions. Draw each signature's visible picture into the page, as for other form fields.
- **Flatten:** Breaks the signature too: warn first, then as Redact.
- **Sanitize:** Remove, after a warning like Acrobat's. What the signature shows becomes part of the page, as with Flatten.
- **Notes:** A digital signature seals the exact bytes of the file and holds the signer's certificate, often with a name and an email address. Any change to the file makes it invalid, and viewers then show it as broken. Reader extensions let the free Adobe Reader fill in or save a form. They are sealed the same way and break the same way.

### Navigation

#### 29. Bookmarks

- **Name:** `bookmarks`
- **Selection:** No
- **Find:** No match
- **Find and Redact:** Report. A bookmark has no area on the page, so Redact cannot remove it. The message names the bookmark and advises Sanitize, which removes all bookmarks. The same goes for a match in the name of a place in the document (a named destination). A match in a page label is not reported.
- **Redact (in the area):** —
- **Flatten:** —
- **Sanitize:** Remove, or keep as an option
- **Notes:** Find does not look here, and has no setting for it. Named destinations (the names that links and bookmarks use for a place in the document) and page labels (the names shown in place of page numbers) can also hold words, such as a person's name. They belong to the bookmarks category in Sanitize. Some page-layout programs copy a paragraph's text into the name of a place, so a word redacted on the page can stay there. Links inside the document stay (row 30), and some of them use these names. So when Sanitize removes the names, it first points each such link straight at its page.

#### 30. Links, and references to other files

- **Name:** `links`
- **Selection:** No. The link's words on the page can be selected, but not its web address.
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** Remove if it overlaps the area. The web address can reveal the text.
- **Flatten:** Keep all links. A link draws nothing, so there is nothing to fix into the page.
- **Sanitize:** By kind of link:

  1. Internal links, such as a table of contents entry that jumps to a page: keep.
  1. Web links: a checkbox of their own, off by default. Sanitize lists every web address, so the user can see them before choosing.
  1. Links to a file or program on the computer, and references to images kept outside the PDF: remove, ticked by default.
- **Notes:** A web link's address can differ from the words on the page. A link that says "click here" can point to an internal server, or to an address with a user name or a login token in it. A link to another file, an action that opens a program, and a reference to an image kept outside the PDF all store a path on the author's computer. A path can show folder and user names, and it does not work on anyone else's machine.

#### 31. JavaScript and actions, such as an action when the file opens

- **Name:** `javascript`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** —
- **Flatten:** Scripts on a field go with the field. Others stay.
- **Sanitize:** In two categories:

  1. Scripts and actions, such as a script that runs when the file opens or when a button is pressed: remove, ticked by default.
  1. The scripts that check, format or calculate what a field holds: a category of their own, not ticked by default. Without them, the fields can still be filled in, but a date is no longer checked and a total is no longer added up. A script of the whole file is in this category when a field's script uses something that it defines, such as a way to add up.
- **Notes:** Somebody who sends a form on to be filled in would break it without noticing, if the scripts of its fields went with the others.

### File level

#### 32. Embedded files and attachments, including attachment annotations

- **Name:** `attachments`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** —
- **Flatten:** An attachment annotation: draw into the page whatever showed the attachment, such as its paperclip icon or its file name. What is drawn can no longer be clicked. Move the file to the document's own attachments, so it stays in the PDF and still opens from the Attachments panel. Files attached to the whole document stay. When two files have the same name, both stay.
- **Sanitize:** Remove, with the sign that shows an attached file on a page, such as a paperclip

#### 33. Metadata: document info (title, author, subject), XMP, and metadata attached to pages, images and fonts

- **Name:** `metadata`
- **Selection:** No
- **Find:** No match
- **Find and Redact:** Report. The message advises Sanitize, which removes the metadata.
- **Redact (in the area):** —
- **Flatten:** —
- **Sanitize:** Remove
- **Notes:** Pages, images and fonts can carry metadata of their own. A JPEG photo can carry camera data, including the GPS position where it was taken. Sanitize removes it from each of them, not only from the document.

#### 34. Embedded search index

- **Name:** `search-index`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** —
- **Flatten:** —
- **Sanitize:** Remove

#### 35. Private data other apps store (PieceInfo), and review and forms workflow data

- **Name:** `app-private-data`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** —
- **Flatten:** —
- **Sanitize:** Remove
- **Notes:** Review and forms workflow data tracks a shared review, or a form sent out to be filled in and collected. Acrobat removes it together with signatures.

#### 36. Earlier versions kept by incremental saves, and data after the end of the file

- **Name:** `earlier-versions`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** Always write a full new file. Never save incrementally.
- **Flatten:** Write a full new file, so the old comments and fields do not stay in earlier versions
- **Sanitize:** Same as Redact
- **Notes:** Some programs leave bytes after the file's last line. A full new file does not copy them.

#### 37. Unused objects left in the file

- **Name:** `unused-objects`
- **Selection:** No
- **Find:** —
- **Find and Redact:** —
- **Redact (in the area):** Remove them when saving (garbage collection)
- **Flatten:** Same as Redact
- **Sanitize:** Same as Redact
