# EXPORT: Export and print

Pages written to a file of another kind, and pages printed. In the app, these are in File ▸ Export and in File ▸ Print. The
bridge has `export_images`.

This group has two cases so far, written for [M232](../../docs/milestones/M232.md). The rest is written later.

They use [`harbour-chart.pdf`](../pdfs/README.md#harbour-chartpdf). Its page 2 is a chart, 200 inches wide and 200 inches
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
