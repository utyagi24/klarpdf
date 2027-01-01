# PAGES: Organizing pages

Moving, deleting, rotating, inserting, copying, cropping, extracting and merging whole pages. In the
app, this is done in the **Pages** tab of the sidebar, and with the Edit menu. The sidebar is hidden
when the app starts for the first time: View ▸ Sidebar shows it. In the bridge, it is done with
`organize_pages`, `delete_pages`, `rotate`, `split` and `merge`.

The cases use [`six-pages.pdf`](../pdfs/README.md#six-pagespdf). Each page shows its number in large
letters at the top, from "Page 1" to "Page 6", so a person can check the order by eye. Page 4 is wider
than it is tall. Page 6 looks upright, but the file stores it turned a quarter turn, as a scanner
often does. Each page has a bookmark with its name, such as "Page 3".

A page's **turn** is how far it is rotated clockwise from how its content was drawn: 0, 90, 180 or
270 degrees. Page 6 starts with a turn of 90.

**Other PDF programs.** PAGES-09 has its saved file read by two programs that KlarPDF does not write
with: PDFium, the PDF engine of Chrome, and pypdf, a Python library that reads PDFs. They show whether
another reader sees the same file.

Organizing pages has been in the app and the bridge for a long time, so these cases start with hard
ones (decision 12 in [M212](../../docs/milestones/M212.md)). They were written for M212. The rest of
the group is written later, in an order the owner chooses.

PAGES-10 to PAGES-14 are for `organize_pages` ([M220](../../docs/milestones/M220.md)). It takes the list of
pages the new file should hold, in order. These cases also use `long-report.pdf`, `annotations.pdf` and
`form-fields.pdf`, described in the same place.

PAGES-25 and PAGES-26 are for [M239](../../docs/milestones/M239.md): what a file keeps, and what it must not keep, after its
pages were moved or deleted. PAGES-27 is for [M240](../../docs/milestones/M240.md), PAGES-28 for
[M241](../../docs/milestones/M241.md), PAGES-29 for [M242](../../docs/milestones/M242.md), and PAGES-30 for
[M243](../../docs/milestones/M243.md).

## PAGES-01: Turns add up, and four quarter turns are none (app)

Open `six-pages.pdf`. Choose View ▸ Sidebar. In the Pages tab, click page 2, then Ctrl+click page 6.
Choose Edit ▸ Rotate Right twice, then Edit ▸ Rotate Left once. Click page 3, and choose Edit ▸ Rotate
Right four times. Save with Ctrl+S.

You should see pages 2 and 6 turned a quarter turn to the right of how they looked, on the page and in
the Pages tab. Page 3 looks as it did. In the saved file, page 2's turn is 90 and page 6's is 180. Page
3's turn is 0, not 360. The other pages are as they were.

## PAGES-02: Large and odd angles (bridge)

Call `rotate` on `six-pages.pdf` five times, each time with a new file as `out`. Each call starts
from the original `six-pages.pdf`, so page 6 starts with its turn of 90 every time. `rotate` adds
the angle to the turn a page already has.

1. Page 2 by 450 degrees. You should see page 2 with a turn of 90 in the new file. The file stores 90,
   not 450.
2. Page 6 by -90 degrees. Page 6's turn is 0 in the new file: 90 - 90 = 0.
3. Pages 2 and 6 by 720 degrees. No page turns: page 2's turn is 0 and page 6's is 90.
4. Every page by 270 degrees, with `pages` left out. Each page's turn is 270, except page 6, whose
   turn is 0: 90 + 270 = 360, a full turn, which is stored as 0.
5. Page 2 by 749 degrees. You should get an error that says the angle must be a multiple of 90. No
   file is written at `out`.

The file you gave is unchanged after all five.

## PAGES-03: Rotate a page, then drag it with another (app)

Open `six-pages.pdf`. Choose View ▸ Sidebar. In the Pages tab, click page 3, and choose Edit ▸ Rotate
Right. Click page 2, then Ctrl+click page 3. Drag the two pages down, and drop them below page 5.

You should see the pages in this order: 1, 4, 5, 2, 3, 6. Page 3 keeps its turn: it is still turned a
quarter turn to the right. Press Ctrl+Z: the order is 1 to 6 again, and page 3 is still turned. Press
Ctrl+Z again: page 3 is upright. Choose Edit ▸ Redo twice: the order is 1, 4, 5, 2, 3, 6 again, with
page 3 turned.

Save with Ctrl+S. The saved file has the pages in that order. Page 3's turn is 90, and page 6 keeps
its turn of 90. Each bookmark goes to the page with its name: "Page 3" goes to the fifth page.

## PAGES-04: Drag pages into another window, and they keep their turn (app)

Make a copy of `six-pages.pdf` called `other.pdf`. Open both. Show the sidebar in both. In
`six-pages.pdf`, click page 2 and choose Edit ▸ Rotate Left. Click page 2, then Ctrl+click page 4.
Drag the two pages into the Pages tab of `other.pdf`, and drop them above its page 1.

You should see eight pages in `other.pdf`, in this order: 2, 4, 1, 2, 3, 4, 5, 6. Its first page is
turned a quarter turn to the left. Its second page is page 4, still wider than it is tall.
`six-pages.pdf` still has its six pages, with page 2 turned to the left.

Save `other.pdf` with Ctrl+S. The saved file has the eight pages in that order. The first page's turn
is 270. The last page keeps its turn of 90. `six-pages.pdf` is unchanged on disk, because it was not
saved.

## PAGES-05: Undo a delete that came before other edits (app)

Open `six-pages.pdf`. Choose View ▸ Sidebar. In the Pages tab, click page 2, then Ctrl+click page 4.
Press Delete. Click the page that shows "Page 5", and choose Edit ▸ Rotate Right. Press Ctrl+Z twice.

You should see the six pages again, as they were when the file opened. The document shows no unsaved
changes: Revert to Saved, in the File menu, cannot be chosen.

Choose Edit ▸ Redo once. You should see four pages: 1, 3, 5 and 6, with page 5 upright. Save with
Ctrl+S. The saved file has those four pages, in that order. Page 6 keeps its turn of 90. The bookmarks
"Page 2" and "Page 4" are gone. Each of the others goes to the page with its name.

## PAGES-06: Deleting pages keeps the other bookmarks (bridge)

Call `delete_pages` on `six-pages.pdf` with `pages` [2, 6] and a new file as `out`. The reply says the new file
has 4 pages. They are pages 1, 3, 4 and 5, in that order. The bookmarks "Page 2" and "Page 6" are gone. Each of
the others goes to the page with its name.

The file you gave is unchanged.

## PAGES-07: Page lists `delete_pages` refuses (bridge)

Call `delete_pages` on `six-pages.pdf` with each of these as `pages`, each time with a new file as `out`. Each
one should give an error that says what is wrong, and write no file at `out`:

1. [1, 2, 3, 4, 5, 6]. The error says it will not delete every page.
2. [0]. The error says there is no page 0.

The file you gave is unchanged after both.

## PAGES-08: How a drag looks (app)

Open `six-pages.pdf`. Choose View ▸ Sidebar. In the Pages tab, click page 2, then Ctrl+click page 3.
Drag the two pages down the Pages tab, and hold them between pages 5 and 6. Do not let go yet.

You should see a picture of the pages under the pointer, with a round blue badge in its top corner.
A blue line between pages 5 and 6 shows where the pages will land. Let go: the order is 1, 4, 5, 2,
3, 6.

Until 2026-12-22 a person ran this case, and opened the saved file in Edge. The program now checks
the picture and the line. PAGES-09 checks what other programs read in a saved file.

## PAGES-09: Other PDF programs read the file after many page edits (app)

Make a copy of `six-pages.pdf` called `other.pdf`. Open both, and show the sidebar in both. In
`six-pages.pdf`:

1. Click page 3, and choose Edit ▸ Rotate Right.
2. Click page 2, then Ctrl+click page 3. Drag them, and drop them below page 5. The order is now
   1, 4, 5, 2, 3, 6.
3. Click the page that shows "Page 4", and choose Edit ▸ Delete Pages. The order is now 1, 5, 2, 3, 6.
4. In `other.pdf`, click page 4, which is wider than it is tall. Drag it into the Pages tab of
   `six-pages.pdf`, and drop it below the last page. The order is now 1, 5, 2, 3, 6, 4.
5. Save `six-pages.pdf` with Ctrl+S.

You should see the saved file read the same way by KlarPDF, PDFium and pypdf:

* The pages in this order: 1, 5, 2, 3, 6, 4.
* The turns: 0, 0, 0, 90, 90, 0. Page 3 keeps the turn you gave it, and page 6 keeps its own.
* The last page, page 4, is wider than it is tall.
* The bookmarks "Page 1", "Page 2", "Page 3", "Page 5" and "Page 6" are there, and each goes to the
  page with its name.

## PAGES-10: Move, copy and delete pages in one call (bridge)

Call `organize_pages` on `six-pages.pdf` with `pages` [6, 1, 2, 2, 4, 5] and a new file as `out`. This moves
page 6 to the front, copies page 2 and leaves out page 3.

You should see six pages in the new file: Page 6, Page 1, Page 2, Page 2, Page 4, Page 5. The first page keeps
its turn of 90. The fifth page is page 4, still wider than it is tall.

The bookmark "Page 3" is gone. Each of the others goes to the page with its name. "Page 2" goes to the first of
the two copies, which is the third page.

The reply says the new file has 6 pages. Its `copied` is ["2"], and its `left_out` is ["3"].

The file you gave is unchanged.

## PAGES-11: Extract pages, with ranges (bridge)

Call `organize_pages` on `long-report.pdf`, which has 30 pages, three times. Each time, use a new file as `out`.

1. `pages` ["10-12", 3, "28-"]. You should see seven pages: Page 10, Page 11, Page 12, Page 3, Page 28, Page 29
   and Page 30. The new file has seven bookmarks, and each goes to the page with its name. The reply's `copied`
   is empty. Its `left_out` is ["1-2", "4-9", "13-27"].
2. `pages` ["3-1"]. A range written backwards gives the pages backwards: Page 3, Page 2, Page 1.
3. `pages` ["1-3, 2"]. You should see Page 1, Page 2, Page 3 and Page 2 again. The reply's `copied` is ["2"].

The file you gave is unchanged after all three.

## PAGES-12: Each copy of a page has marks and answers of its own (bridge)

1. Call `organize_pages` on `annotations.pdf`, which has one page, with `pages` [1, 1] and a new file as `out`.
   Call `get_annotations` on the new file. You should see the same marks on both pages, and no two marks with
   the same `id`.
2. Open that new file in another PDF program. On page 2, change the note of the highlight to "changed on page
   2", and save. The highlight on page 1 should still say "Check the REMARKWORD here." The test uses pypdf for
   this step.
3. Call `organize_pages` on `form-fields.pdf` with `pages` [1, 1, 2] and a new file as `out`. Call
   `get_form_fields` on the new file. Page 2 has a field for each field on page 1, each with a name of its own.
   The name of the copy starts with the first one's name, such as "status". Call `fill_form` to write "Second
   answer" in page 2's copy of "status". In that file, page 1's "status" still stores "STOREDWORD".

Until M220, `reorder` copied a page and failed steps 1 and 2. Both copies' marks had the same `id`, and a change
to one in another program changed both.

## PAGES-13: Page lists `organize_pages` refuses (bridge)

Call `organize_pages` on `long-report.pdf`, which has 30 pages, with each of these as `pages`. Use a new file as
`out` each time. Each call should give an error that says what is wrong, and write no file at `out`.

Pages that are not there:

1. [1, 2, 31]. The error says there is no page 31.
2. ["28-33"]. The error says there is no page 33.
3. [0]. The error says there is no page 0.
4. [-1]. The error says there is no page -1. It does not mean the last page.
5. []. The error says the list is empty.

Text that is not a page number or a range:

6. [1, "two"]. The error says "two" is not a page number.
7. ["4 9"], ["4..9"] and ["1_2"], which have no hyphen. The error says the text is not a page number or a range.
   "1_2" is not read as page 12.
8. ["4–9"] and ["4—9"], with a long dash in place of the hyphen. The error says to write "4-9", with an ordinary
   hyphen.
9. ["-3"]. It could mean page 1 to page 3, or the third page from the end. The error says to write "1-3" for the
   first three pages.
10. ["-"]. The error says the text is not a page number or a range. It does not mean every page.

Text in place of the list:

11. "4-9" and "[4-9]", each sent as text. The error says `pages` must be a list.

The file you gave is unchanged after all of them.

An agent cannot send [4-9] with no quotes at all, because a call written that way is not valid JSON. If a script
works it out first, 4 minus 9 gives [-5], which is refused as in step 4.

## PAGES-14: An agent finds the tool from an ordinary request (bridge, by hand)

Start Claude Code with the bridge connected. Give it each of these requests in a new session, with the path of
`six-pages.pdf`. Do not name a tool.

1. "Give me pages 2 to 4 of this PDF as a separate file."
2. "Move the last page of this PDF to the front."
3. "Make a copy of page 2 of this PDF, right after it."
4. "Remove page 3 from this PDF, and put page 5 first."

You should see one call to `organize_pages` for each request, and no other program used to change the PDF. The
new file has the pages you asked for.

## PAGES-15: `split` refuses ranges it cannot read (bridge)

Call `split` on `long-report.pdf` with each of these as `ranges`, each time with an empty folder as `out_dir`.
Each one should give an error that says what is wrong, and write no file in the folder:

1. ["1-2", "-"]. The error says "-" is not a page number or a range. It does not mean every page.
2. ["1_2"]. The error says "1_2" is not a page number or a range. It is not read as page 12.
3. ["4–9"], with a long dash. The error says to write "4-9", with an ordinary hyphen.

Then call it with ["-3"]. `split` still reads that as page 1 to page 3, so it writes one file with those three
pages.

## PAGES-16: Stay on a page that is short (app)

1. Open `long-report.pdf`, choose View ▸ Sidebar, and go to page 4. Choose Tools ▸ Crop Pages, drag over the lower half,
   and choose This Page. Page 4 is at the top of the window, and more of page 5 is on screen than of page 4. The page
   box in the toolbar still shows 4, and page 4 is the one marked in the Pages tab.
2. Go to page 2, and then to page 4. The page box shows 4 again.
3. Choose Edit ▸ Undo. The whole page 4 shows, and the page box shows 4.

## PAGES-17: Marks stay on their words when you crop a page, and when you remove the crop (app)

1. Open `long-report.pdf`, and go to page 4. In the lower half, highlight "The harbourmaster compared the older charts".
   Choose Tools ▸ Add Text Box, click in the left margin a little above the foot of the page, and type "Check".
2. Choose Tools ▸ Crop Pages, drag over the lower half, and choose This Page. The highlight is on the same words, and the
   text box is where it was. Save, close the file, and open it again. Both are still there.
3. Choose View ▸ Sidebar. In the Pages tab, click page 4, and choose Tools ▸ Remove Crop. Choose View ▸ Fit Page to see
   all of it. The whole page shows, and both are where they were. In the upper half, highlight "A heron stood on the
   slipway." Save. The saved page is whole, and has both highlights.
4. Choose Edit ▸ Rotate Right. Choose Tools ▸ Crop Pages, drag over the half with the heading "Page 4", and choose This
   Page. Save. Page 4 shows only that half, on its side. "A heron stood on the slipway." is highlighted.
5. Choose Tools ▸ Remove Crop again. The whole page shows, still on its side. Save. Both highlights are on their words, and
   the text box is in the margin.

## PAGES-18: Start to crop on a word (app)

A quick click comes just before each drag, at the same place. A worn mouse button does this too: it lets go for an
instant just after you press it.

1. Open `long-report.pdf`, and go to page 4. Choose Tools ▸ Crop Pages. Click on "heron" in "A heron stood on the
   slipway.", press there again at once, and drag to the right and down, over a quarter of the page. The area you drag
   over is marked, and no word is selected. Choose This Page. The page shows only that area.
2. Choose Edit ▸ Undo. Choose Tools ▸ Rectangle. Click and drag in the same way, from the same word. Save. The page has
   one rectangle.
3. Choose Tools ▸ Redact. Click and drag in the same way, but start in the margin. One black area covers what you
   dragged over.

## PAGES-19: Start to crop on what you are typing (app)

1. Open `long-report.pdf`, and go to page 4. Choose Tools ▸ Add Text Box, click in the left margin, and type "Check". Do
   not click anywhere else. Choose Tools ▸ Crop Pages, start on the word you typed, and drag to the right and down.
   Choose This Page. The page shows only that area. Save. The saved page has the text box, with "Check".
2. Open `berth-form.pdf`. In the field "Boat", type "Meridian Dawn". Do not press Enter. Choose Tools ▸ Crop Pages,
   start on that field, and drag to the right and down. Choose This Page. The page shows only that area. Choose
   Edit ▸ Undo. The field shows "Meridian Dawn".
3. In the list "Service wanted", click "Water". Crop from that list in the same way. The page shows only that area.
   Choose Edit ▸ Undo. "Water" is still marked.

## PAGES-20: What a crop cuts off does not show, and is not copied (app)

1. Open `long-report.pdf`, and go to page 4. The paragraph that starts with "The harbourmaster compared the older charts"
   has six lines. Select all of it, and press Ctrl+H to highlight it. Select it again, and press Ctrl+U to underline it.
   Choose Tools ▸ Rectangle, and draw around it. Choose Tools ▸ Line, and draw across it from corner to corner. Choose
   Tools ▸ Add Text Box, click on its third line, and type three lines of text.
2. Choose Tools ▸ Crop Pages. Drag so that the left edge and the lower edge both go through the paragraph, and choose This
   Page. Everything ends at the edges of the page. Nothing of it lies on the grey around the pages, or on page 5.
3. Press Ctrl+A, and then Ctrl+C. The blue ends at the edges of the page too. Paste into a text editor. Of page 4, you get
   what shows of the page's own words, and not one that you cropped away.
4. Save, close the file, open it again, and copy everything in the same way. You get the same text.

## PAGES-21: Work on a page that you have just cropped (app)

1. Open `long-report.pdf`. On page 3, draw a rectangle near the top left corner, and copy it with Ctrl+C.
2. Go to page 4. Choose Tools ▸ Crop Pages, drag over the lower right part, and choose This Page. Do not save.
3. Press Ctrl+V. The rectangle is on the part of page 4 that shows.
4. Choose Tools ▸ Rectangle, and draw one near the lower right corner. It is where you draw it.
5. Choose Tools ▸ Add Text Box, click near the right edge, and type "Check the depth of the water here". The box ends at the
   edge of the page, and shows all the words.
6. Choose Tools ▸ Stamp / Watermark…, choose "Confidential", and click in the middle of the page. The stamp is there. Add
   the watermark "Draft" to this page. It lies over the part that shows.
7. Save. In the saved file, everything is in the same place.

## PAGES-22: Change a mark that a crop goes through (app)

1. Open `long-report.pdf`, and go to page 4. Choose Tools ▸ Rectangle, and draw one near the foot of the page. Choose Tools ▸
   Add Text Box, click to the left of it, and type five short lines. Choose Tools ▸ Stamp / Watermark…, choose
   "Confidential", and click near the left edge.
2. Choose Tools ▸ Crop Pages. Drag so that the lower edge goes through the rectangle and the text box, and the left edge
   through the stamp. Choose This Page. The stamp ends at the edge of the page.
3. Click the rectangle. Its blue outline ends at the lower edge, and is not on page 5. Drag it a little to the right. It
   moves to the right, and not up. Press the Up key. It moves up a little.
4. Drag its upper right corner. Only that corner moves.
5. Double-click the text box, and type one more word at the end of the first line. Click somewhere else.
6. Choose Tools ▸ Remove Crop. The rectangle has its lower part, and the text box has all five lines. Save. The saved
   page has them too.

## PAGES-23: A form field that a crop goes through (app)

1. Open `berth-form.pdf`. Choose Tools ▸ Crop Pages. Drag so that the left edge goes through the fields, and choose This
   Page. The fields end at the edge of the page. Nothing of them lies on the grey.
2. Click on the grey, where the left half of "Boat" was. Nothing opens.
3. Click on the half of "Boat" that shows, and type "Meridian Dawn". Save. The saved form has that answer.

## PAGES-24: The sidebar stays as you left it (app)

1. Open `settlement.pdf`, and choose View ▸ Sidebar. Click the small arrow beside the Sidebar button in the toolbar, and
   choose Outline. The sidebar has the tabs Pages and Outline, and Pages is open.
2. Click the tab Outline. "Settlement agreement" has one entry below it. Click the arrow before it, to close it.
3. Highlight a line on page 1. Click the small arrow beside the Sidebar button again, and choose Annotations. The sidebar
   has a third tab. Outline is still open, and "Settlement agreement" is still closed.
4. Click the tab Pages. Choose Tools ▸ Redact, drag over an empty place on page 4, and save. The window now has the new
   file. Pages is still open in the sidebar, with page 4 marked.
5. Click the tab Outline. "Settlement agreement" is still closed. Rotate the page, and choose File ▸ Revert to Saved.
   Outline is still open.

## PAGES-25: A deleted page is gone from the file (app and bridge)

[`mooring-permit.pdf`](../pdfs/README.md#mooring-permitpdf) is a form of three pages, made with this case. Its fields are in groups, one for each page, as in the
forms of many public offices: "permit.page1.name", "permit.page2.boat" and "permit.page3.reason". The field "permit.number"
is on all three pages, and it is one field. Page 1 has a button that jumps to page 3. Page 3 has the word KESTREL in its
text, and "Unpaid fines" is its answer to "Reason".

1. Delete page 3. In the app, click it in the Pages tab, choose Edit ▸ Delete Pages, and save under a new name. In the
   bridge, call `delete_pages` with `pages` [3].
2. Make a file of page 1 alone. In the app, click it in the Pages tab, and choose File ▸ Export ▸ Selected Pages as PDF…. In
   the bridge, call `split` with `ranges` ["1"].
3. Put page 1 into another document. In the app, open `six-pages.pdf` too, and drag page 1 of the form into its Pages tab.
   Save `six-pages.pdf`. In the bridge, call `merge` with `six-pages.pdf` and the file from step 2.

No new file has KESTREL or "Unpaid fines" anywhere. The page does not show them, and no part of the file holds them. The test
reads every part of the file for this, because a person cannot see it. The file has no page besides the ones it shows.

The pages that stay have all their fields, with their names and answers. In the file from step 1, the button is still on page
1. A click on it does nothing.

Until M239.1, KESTREL and "Unpaid fines" were in all of these files.

## PAGES-26: Text in a layer that is off stays hidden (app and bridge)

A PDF can hold text in a layer. A layer that is off does not show. In `settlement.pdf`, page 1 has a lawyer's remark in such
a layer: "Harkness will take 18,000 if we …".

1. Delete page 4 of `settlement.pdf`, and save under a new name. In the bridge, call `delete_pages` with `pages` [4]. Page 1
   of the new file looks as it did before. The remark does not show.
2. Copy the page of [`layers.pdf`](../pdfs/README.md#layerspdf). In the app, choose Edit ▸ Duplicate Pages, and save. In the
   bridge, call `organize_pages` with `pages` [1, 1]. Both pages look like the one before.
3. Put `layers.pdf` after `settlement.pdf`. In the app, choose Edit ▸ Insert Pages from File…, and save. In the bridge, call
   `merge` with both. Every page looks as it does in its own file. The layers of one file do not change what the other shows.

The new file of step 3 has the layers of both files, each on or off as before.

## PAGES-27: No page lands in a document that asks something (app, by hand)

KlarPDF must not change the pages of a document while it asks about them. The system decides where a drag can land, so a test
cannot show this.

1. Open A.pdf and B.pdf, two copies of `six-pages.pdf`, with the Pages tab open in both. Place the windows side by side.
2. In A.pdf, choose Tools ▸ Crop Pages, and drag over a part of page 4. KlarPDF asks which pages to crop. Do not answer yet.
3. Drag page 1 of B.pdf onto the Pages tab of A.pdf, above page 1. The pointer shows that it cannot land there. Let go.
   A.pdf still has six pages.
4. Drag a PDF from File Explorer onto the same place. It cannot land there either.
5. Choose This Page. Page 4 is cropped, and no other page.
6. Drag page 1 of B.pdf once more. Now it lands, and A.pdf has seven pages.

## PAGES-28: Change the pages while you are still typing (app)

What you type on a page belongs to that page. So do not click after you type, in any step below. Start each step with
`six-pages.pdf` as it is on the disk, and with the Pages tab open.

1. Choose Tools ▸ Add Text Box, click page 2, and type "For the council". Choose Edit ▸ Delete Pages. Page 2 is gone, and the
   text with it: no other page has it. Choose Edit ▸ Undo. Page 2 is back, with the text.
2. Do the same on page 6, the last page.
3. Type the text on page 3, and choose Edit ▸ Duplicate Pages. Both copies of page 3 have it.
4. Type the text on page 3, and choose Edit ▸ Copy Pages and then Edit ▸ Paste Pages. Both copies have it. Do the same with Cut
   Pages: the text is on the page that was cut and pasted.
5. Click page 1 in the Pages tab, and Ctrl+click page 2. Type the text on page 5. Choose Edit ▸ Insert Blank Page, which puts a
   page after page 2. The text is still on "Page 5". Do the same with Edit ▸ Insert Pages from File…, and with Edit ▸ Paste
   Pages after you copied page 1.
6. Click page 1, and choose Edit ▸ Insert Blank Page. Type the text on "Page 5". Choose Edit ▸ Undo. It takes back the text, as
   that is what you did last. Choose Undo again: it takes back the blank page. Type the text on "Page 5" once more, and
   choose Edit ▸ Redo. The blank page does not come back, as after any new change, and the text is on "Page 5".
7. Crop page 3 to its upper half. Save, close the window, and open the file again. Type the text on page 3, and choose Tools ▸
   Remove Crop. The text is still where you typed it, beside the same words of the page.

Until M241, the text stayed open, and went to the page that was in that place afterwards. In step 2, KlarPDF failed with an error.

## PAGES-29: Add pages again from a file that has changed since (app)

A file can change after you took pages from it. Another program writes it, or you redact it and save. The pages that you add
after that are those of the file as it is now. The pages that you added before stay as they are.

Open B.pdf, a copy of `six-pages.pdf`, with the Pages tab open. Put every page after the last one.

1. D.pdf is a copy of `settlement.pdf`. Drag it from File Explorer into B.pdf, which has ten pages now. In File Explorer, copy
   `six-pages.pdf` over D.pdf. Drag D.pdf into B.pdf again. Six pages come, "Page 1" to "Page 6".
2. photo.png is a picture that is wider than it is tall. Drag it from File Explorer into B.pdf. Copy a tall picture over it, and
   drag it once more. The new page is tall, and the one before is still wide.
3. Open A.pdf, a copy of `settlement.pdf`, with the Pages tab open. Drag its page 1 into B.pdf. Choose Edit ▸ Copy Pages in
   A.pdf, and do not paste yet.
4. In A.pdf, redact the name "Imogen" on page 1, save, and choose Apply and Save. Drag page 1 into B.pdf again. The name is not
   on the new page.
5. In B.pdf, choose Edit ▸ Paste Pages. The name is not on that page either, though you copied the page before you redacted it.

Save B.pdf. In the file, the name is on the two pages that came before the redaction, and not on the two after it.

Until M242, the old pages came each time, also those with the name.

## PAGES-30: Add pages from a file that cannot be opened (app)

notes.pdf and photo.png are two text files that you have renamed. KlarPDF cannot open them, and it has to say so. Open
`six-pages.pdf`, with the Pages tab open.

1. Choose Edit ▸ Insert Pages from File…, and choose notes.pdf. A message says that “notes.pdf” can't be opened, because it is
   damaged or is not a PDF. Choose OK. The document still has six pages, and there is nothing to save.
2. Drag notes.pdf, photo.png and `settlement.pdf` together from File Explorer, and drop them below page 6. The same message comes
   for notes.pdf. Then one comes for photo.png, which is damaged or is not a picture. Choose OK in both. The four pages of
   `settlement.pdf` are added all the same.

Until M243, KlarPDF said nothing in step 1. In step 2, it gave reasons such as "code=7: unknown image file format".
