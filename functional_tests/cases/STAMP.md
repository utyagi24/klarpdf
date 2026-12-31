# STAMP: Stamps and signatures

Stamps, watermarks, signatures and images put on a page. In the app, a stamp or a watermark is added with
Tools ▸ Stamp / Watermark…. The bridge has no tool for them.

This group has three cases so far: STAMP-01, written for [M220](../../docs/milestones/M220.md), and STAMP-02 and STAMP-03,
written for [M238](../../docs/milestones/M238.md). The rest is written later.

The cases use [`six-pages.pdf`](../pdfs/README.md#six-pagespdf). Its page 6 looks upright, but the file stores it turned a
quarter turn.

## STAMP-01: A page range the window cannot read adds nothing (app)

Open `six-pages.pdf`. Choose Tools ▸ Stamp / Watermark…. In the window that opens, choose "Confidential" for
Preset and "Watermark (whole page)" for Place. For Apply to, choose "Pages…", and type a hyphen with nothing
else: "-". Click OK.

You should see a message that says "-" is not a page number or a range. Click OK in it. No page has a watermark,
and File ▸ Revert to Saved cannot be chosen, because nothing changed.

Do the same with each of these:

1. "1_2". The message says "1_2" is not a page number or a range.
2. "2–4", with a long dash. The message says to write "2-4", with an ordinary hyphen.

Then do the same with "2-4". No message appears. Save with Ctrl+S. KlarPDF says that a saved watermark can no
longer be moved or removed: click Save. In the saved file, pages 2, 3 and 4 have the watermark, and pages 1, 5
and 6 do not.

## STAMP-02: Stamp a page that the file stores cropped and turned (app)

1. Open `six-pages.pdf` and go to page 6. Choose Tools ▸ Crop Pages, drag over the middle of the page, so that all four
   sides are cut off, and choose This Page. Save, and close the window.
2. Open the file again and go to page 6. It shows only the part you kept.
3. Choose Tools ▸ Stamp / Watermark…, choose "Confidential", and click near the lower left corner of the page. The stamp is
   centred where you clicked.
4. Save, close the window, and open the file again. The stamp is centred on the same place. How it looks there is STAMP-03.

## STAMP-03: A stamp looks the same on a page that is turned (app, known defect #718)

Open `six-pages.pdf`. Choose Tools ▸ Stamp / Watermark…, choose "Confidential", and click in the middle of page 2. Do the same
on page 6. The two stamps look the same: upright, and as large as each other. Save, close the window, and open the file again.
Both still look as they did.

Today, the stamp on page 6 is small in the window. In the saved file it is as large as on page 2, and reads from top to bottom.
