# DRAW: Drawing and text boxes

Pen strokes, lines, shapes and text boxes: adding, moving, resizing and restyling them. In the bridge, `get_annotations`
lists them, and `edit_annotations` deletes them.

This group has two cases so far, written for [M238](../../docs/milestones/M238.md). The rest is written later.

The cases use [`six-pages.pdf`](../pdfs/README.md#six-pagespdf). Its page 6 looks upright, but the file stores it turned a
quarter turn.

## DRAW-01: Type in a text box on a page that is turned (app)

Open `six-pages.pdf`. Go to page 2, and choose Edit ▸ Rotate Right. The page now lies on its side.

1. Choose Tools ▸ Add Text Box, click in the middle of page 2, and type "Check the depth here". While you type, all the words
   show, upright and on one line. Click beside the box. The words are still upright.
2. Do the same on page 6. It gives the same.
3. Choose Edit ▸ Rotate Right on page 6. The text box turns with the page, so its words now read from top to bottom, as the
   page's own do.
4. Double-click the text box on page 6. All of its words show, upright and on one line. Type "twice" at their end, and click
   beside the box. The words read from top to bottom again.
5. Save, close the window, and open the file again. The words on page 2 are upright. Those on page 6 read from top to bottom.
   Both boxes are where they were, and show all of their words.

## DRAW-02: Copy a text box to a page that is turned in another way (app)

Open `six-pages.pdf`. On page 2, add a text box that says "Check the depth here". Click it once, and press Ctrl+C. Go to page
6, and press Ctrl+V. The copy is upright there, and as wide and as high as the first one. It is in the same place on the page,
or a little below it to the right. Save, and open the file again. It still is so.
