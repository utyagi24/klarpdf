# STAMP: Stamps and signatures

Stamps, watermarks, signatures and images put on a page. In the app, a stamp or a watermark is added with
Tools ▸ Stamp / Watermark…. The bridge has no tool for them.

This group has one case so far, written for [M220](../../docs/milestones/M220.md). The rest is written later.

The case uses [`six-pages.pdf`](../pdfs/README.md#six-pagespdf).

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
