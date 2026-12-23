# PAGES: Organizing pages

Moving, deleting, rotating, inserting, copying, cropping, extracting and merging whole pages. In the
app, this is done in the **Pages** tab of the sidebar, and with the Edit menu. The sidebar is hidden
when the app starts for the first time: View ▸ Sidebar shows it. In the bridge, it is done with
`reorder`, `delete_pages`, `rotate`, `extract_pages`, `split` and `merge`.

The cases use [`six-pages.pdf`](../pdfs/README.md#six-pagespdf). Each page shows its number in large
letters at the top, from "Page 1" to "Page 6", so a person can check the order by eye. Page 4 is wider
than it is tall. Page 6 looks upright, but the file stores it turned a quarter turn, as a scanner
often does. Each page has a bookmark with its name, such as "Page 3".

A page's **turn** is how far it is rotated clockwise from how its content was drawn: 0, 90, 180 or
270 degrees. Page 6 starts with a turn of 90.

**Other PDF programs.** PAGES-09 has its saved file read by two programs that share no PDF code
with KlarPDF: Poppler, the PDF code behind most Linux PDF readers, and pypdf, a Python library that
reads PDFs. They show whether another reader sees the same file. Where Poppler is not installed, as
on Windows, only pypdf reads the file, and the run says so.

Organizing pages has been in the app and the bridge for a long time, so these cases start with hard
ones (decision 12 in [M212](../../docs/milestones/M212.md)). They were written for M212. The rest of
the group is written later, in an order the owner chooses.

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

## PAGES-06: Moving and deleting keep the bookmarks and the turns (bridge)

1. Call `reorder` on `six-pages.pdf` with `order` [6, 5, 4, 3, 2, 1] and a new file as `out`. You
   should see "Page 6" on the first page of the new file, with its turn of 90. The third page is page
   4, still wider than it is tall. Each bookmark goes to the page with its name.
2. Call `delete_pages` on `six-pages.pdf` with `pages` [2, 6] and a new file as `out`. The reply says
   the new file has 4 pages. They are pages 1, 3, 4 and 5, in that order. The bookmarks "Page 2" and
   "Page 6" are gone. Each of the others goes to the page with its name.

The file you gave is unchanged after both.

## PAGES-07: Page lists the bridge refuses (bridge)

Call each of these on `six-pages.pdf`, each time with a new file as `out`. Each one should give an
error that says what is wrong, and write no file at `out`:

1. `reorder` with `order` [1, 2, 3, 4, 5]. The error says page 6 is missing.
2. `reorder` with `order` [1, 2, 2, 3, 4, 5, 6]. The error says page 2 is listed twice. Today
   `reorder` writes the page twice instead
   ([#596](https://github.com/utyagi24/klarpdf/issues/596)).
3. `reorder` with `order` [1, 2, 3, 4, 5, 6, 7]. The error says there is no page 7.
4. `delete_pages` with `pages` [1, 2, 3, 4, 5, 6]. The error says it will not delete every page.
5. `delete_pages` with `pages` [0]. The error says there is no page 0.

The file you gave is unchanged after all five.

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

You should see the saved file read the same way by KlarPDF, Poppler and pypdf:

* The pages in this order: 1, 5, 2, 3, 6, 4.
* The turns: 0, 0, 0, 90, 90, 0. Page 3 keeps the turn you gave it, and page 6 keeps its own.
* The last page, page 4, is wider than it is tall.
* The bookmarks "Page 1", "Page 2", "Page 3", "Page 5" and "Page 6" are there, and each goes to the
  page with its name.
