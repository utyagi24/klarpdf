# FOREIGN: Marks from other programs

Comments, shapes, text boxes and stamps that another program put in the file. KlarPDF can move and delete them. It can also
make some of them its own, with a double-click, so that they can be changed. The bridge lists them with `get_annotations`,
and deletes them with `edit_annotations`.

This group has one case so far, written for [M238](../../docs/milestones/M238.md). The rest is written later.

The case uses [`edge-marks.pdf`](../pdfs/README.md#edge-markspdf). Its marks are by N. Lindqvist: a red rectangle at the left
edge of the page, and a blue pen stroke at its foot.

## FOREIGN-01: Move a mark away from the edge of the page (app)

Open `edge-marks.pdf`.

1. Drag the red rectangle to the right, by about 2 inches.
2. Drag the blue pen stroke up, by about 2 inches.
3. Save, close the window, and open the file again. Each mark is where you let it go, and has the same width and height as
   before. Neither is stretched.
