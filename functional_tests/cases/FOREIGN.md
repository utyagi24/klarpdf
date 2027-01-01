# FOREIGN: Marks from other programs

Comments, shapes, text boxes and stamps that another program put in the file. KlarPDF can move and delete them. It can also
make some of them its own, with a double-click, so that they can be changed. The bridge lists them with `get_annotations`,
and deletes them with `edit_annotations`.

This group has four cases so far: FOREIGN-01, written for [M238](../../docs/milestones/M238.md), FOREIGN-02 and FOREIGN-03,
written for [M239](../../docs/milestones/M239.md), and FOREIGN-04, written for [M244](../../docs/milestones/M244.md). The rest
is written later.

FOREIGN-01 uses [`edge-marks.pdf`](../pdfs/README.md#edge-markspdf). Its marks are by N. Lindqvist: a red rectangle at the left
edge of the page, and a blue pen stroke at its foot.

## FOREIGN-01: Move a mark away from the edge of the page (app)

Open `edge-marks.pdf`.

1. Drag the red rectangle to the right, by about 2 inches.
2. Drag the blue pen stroke up, by about 2 inches.
3. Save, close the window, and open the file again. Each mark is where you let it go, and has the same width and height as
   before. Neither is stretched.

## FOREIGN-02: Merge a file in which two pages share one mark (bridge)

A file can list the same highlight on two pages. [`shared-mark.pdf`](../pdfs/README.md#shared-markpdf) does so. It has two
pages, and the highlight's `id` is "shared-by-both".

1. Call `merge` with `six-pages.pdf` and `shared-mark.pdf`. `get_annotations` on the new file lists the highlight on pages 7
   and 8, both times with the `id` "shared-by-both".
2. Call `merge` with `shared-mark.pdf` twice. The highlight is on all four pages. On pages 1 and 2 it has its old `id`. On
   pages 3 and 4 it has a new one, the same on both.

## FOREIGN-03: Delete a mark on a page with hidden text (app)

Page 1 of [`settlement.pdf`](../pdfs/README.md#settlementpdf) has a lawyer's remark in a layer that is off, so it does not show:
"Harkness will take 18,000 if we …". At the foot of the page is a text box of another program, "Copy for Ms Harkness".

1. Right-click the text box, and choose Delete FreeText. The text box is gone, and the rest of the page looks as it did. The
   remark does not show. The icons of the notes are all there.
2. Choose Edit ▸ Undo. The page looks as it did at the start.

## FOREIGN-04: Marks that are written inside the page (app and bridge)

In most files, a mark is a part of its own, and the page points to it. A program can also write a mark inside the page.
[`marks-in-page.pdf`](../pdfs/README.md#marks-in-pagepdf) has two such marks by Priya: a sticky note, "Ask which cutter is
meant.", and a redaction mark on the words "berth 12". Nothing about them should be different from other marks.

1. Search for "cutter", and click List All. You should see 2 matches: one in the line about the Ashdown Rose, with no label,
   and "Ask which cutter is meant.", with the label "Comment". In the bridge, call `search`, and `get_annotations`. The
   second lists both marks.
2. The app: open Find and Redact. The section Marks lists 1 mark, "berth 12", under "Marks that were there before". Click the ×
   in its row. Choose File ▸ Export ▸ Image…. KlarPDF writes the picture, and says nothing about marks.
   The bridge: call `apply_redactions`. "berth 12" is not in the new file, and "cutter" is.
3. Delete the note. In the app, right-click its icon, choose Delete Text by Priya, save, and open the file again. In the
   bridge, call `edit_annotations`. The note is not in the file. In the app, the redaction mark is not there either, and you
   can read "berth 12".
