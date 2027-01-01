# EXPORT: Export and print

Pages written to a file of another kind, and pages printed. In the app, these are in File ▸ Export and in File ▸ Print. The
bridge has `export_images`.

This group has six cases so far. EXPORT-01 and EXPORT-02 are for [M232](../../docs/milestones/M232.md), EXPORT-03 and
EXPORT-04 for [M218](../../docs/milestones/M218.md), and EXPORT-05 and EXPORT-06 for [M240](../../docs/milestones/M240.md). The
rest is written later. REDACT-39 has the rule that no
export starts while the document has redaction marks.

The first two use [`harbour-chart.pdf`](../pdfs/README.md#harbour-chartpdf). Its page 2 is a chart, 200 inches wide and 200 inches
high.

## EXPORT-01: A picture that would be too large (bridge)

Call `export_images` with `harbour-chart.pdf`, an empty folder as `out_dir`, `pages` [1, 2] and `dpi` 150. The bridge
refuses. It says that the picture of page 2 would be 30,000 × 30,000 pixels, and that 59 dpi is the most for it. The folder
is still empty, so page 1 was not written either.

Call `render_page` with page 2 and `dpi` 150. The bridge refuses with the same words.

Call `export_images` with page 2, `dpi` 59 and `fmt` "jpg". The bridge refuses, and says that 50 dpi is the most. A JPEG
takes more memory than a PNG, so it can have fewer pixels.

These work, because the pictures are smaller:

1. `export_images` with `pages` [1, 2] and `dpi` 20. The folder has two pictures: 170 × 220 pixels, and 4,000 × 4,000.
2. `render_page` with page 2, `dpi` 600 and `clip` [7200, 7200, 7272, 7272], which is one inch of the chart. The picture is
   600 pixels wide and high, or 601.

## EXPORT-02: A page 200 inches wide as a picture (app)

KlarPDF asks for two things: first where to save the picture and as which kind of file, and then for the resolution.

1. Open `harbour-chart.pdf`, go to page 2, and choose File ▸ Export ▸ Image…. Save the picture as `chart.png`. The next window
   asks for the resolution, and says "at most 59 for a page this large". It suggests 59. Type 36, and click OK. The picture is
   7,200 × 7,200 pixels.
2. Do the same, and save the picture as `chart.jpg`. Now the window says "at most 50 for a page this large", and suggests 50. A
   JPEG takes more memory than a PNG, so it can have fewer pixels. Type 36, and click OK. The picture is 7,200 × 7,200 pixels.
3. Go to page 1, choose File ▸ Export ▸ Image… again, and save the picture as `cover.jpg`. The window names no limit. Leave
   150, and click OK. The picture is 1,275 × 1,650 pixels.
4. Go to page 2, and choose View ▸ Fit Page. Choose Tools ▸ Crop Pages, drag over a part of the chart about 10 inches wide and
   10 inches high, and choose This Page. Then choose File ▸ Export ▸ Image…, and save the picture as `part.png`. The window
   names no limit. Leave 150, and click OK. The picture is about 1,500 × 1,500 pixels.
5. Choose File ▸ Export ▸ Image… once more, and save the picture as `none.png`. In the window that asks for the resolution,
   choose Cancel. No file is written.

## EXPORT-03: An export replaces the file that is open (app)

Scope table: `export-open-document`

1. Open `settlement.pdf`. Choose Tools ▸ Note, drag over "mend the rail" on page 1, and type "Ask about the rail". Do not
   save.
2. Choose File ▸ Export ▸ Reduced Size PDF…. Choose settlement.pdf itself, and say that it may be replaced. KlarPDF asks about
   that once more, because the detail of the pictures is lost for good. Say yes. A message gives the two sizes.
3. KlarPDF then says that the file on the disk has changed, and asks whether to load it again. It does not say that another
   program changed it. Choose Keep My Version. The note is still there, and still not saved.
4. Select pages 2 and 3 in the Pages tab, and choose File ▸ Export ▸ Selected Pages as PDF…. Choose settlement.pdf again, and
   say that it may be replaced. KlarPDF asks as in step 3. Choose Reload. The window shows the new file: 2 pages, and no
   note.

## EXPORT-04: Pictures of a file with redaction marks (bridge)

Scope table: `bridge-marks-first`

1. Call `mark_text` with "Harkness" on `settlement.pdf`. Call `export_images` with the marked copy and an empty folder as
   `out_dir`. It is refused. The message says that the file has 12 redaction marks, and to call `apply_redactions` first. The
   folder is still empty.
2. Call `render_page` with page 1 of the marked copy. It works, because the agent has to see where the marks are. The picture
   has 5 red outlines, and the words in them can be read.
3. Call `apply_redactions` on the marked copy, and `export_images` again. The folder has 4 pictures. The first has 5 black
   shapes and no red outline.

## EXPORT-05: Two exports at the same time (app, not built yet)

Reduced Size opens three windows, one after the other: how much to reduce, the name, and a message with the sizes. Each locks
only its own document.

1. Open `settlement.pdf` and `six-pages.pdf`. In `settlement.pdf`, choose File ▸ Export ▸ Reduced Size PDF…, and click OK. The
   window for the name opens. Leave it.
2. In `six-pages.pdf`, click pages 2 and 3 in the Pages tab, and choose File ▸ Export ▸ Selected Pages as PDF…. Leave that
   window for the name too.
3. In `settlement.pdf`, type small.pdf, and click Save. The message with the two sizes appears at once, and small.pdf is there.
   Leave the message open.
4. In `six-pages.pdf`, type two.pdf, and click Save. The file is there at once. It has pages 2 and 3 of `six-pages.pdf`.
5. Click OK in the message. Both documents can be used, and neither file has changed.

## EXPORT-06: Print one document, while you use others (app, by hand, not built yet)

The window for printing is the system's own, so a test cannot work it.

1. Open A.pdf and B.pdf, two copies of `six-pages.pdf`. In A.pdf, choose File ▸ Print…. Leave the window open.
2. In B.pdf, delete page 1, and choose File ▸ Save As…. Type B2.pdf, and click Save. The file is there at once. A.pdf cannot be
   used.
3. In B2.pdf, choose File ▸ Print…. KlarPDF says that the window for printing is open in A.pdf, and that only one can be open
   at a time. Click OK.
4. Choose Cancel in the window for printing. A.pdf can be used again.
5. Choose File ▸ Print… in B2.pdf again, and print to a PDF. The new PDF has the five pages of B2.pdf.
