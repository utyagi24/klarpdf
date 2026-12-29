# Summary

Rasterise pages to image files.

# Description

Rasterise `pages` (1-based; omit for all) to image files in `out_dir`, as png or jpg.

Use `render_page` instead when you want to *look* at a page — that hands the image back
inline. This one is for when the image files are the deliverable. A picture has at most 140
million pixels. Past that, nothing is written, and the error names the dpi that works.

`clip` crops every exported page to the same `[x0, y0, x1, y1]` region in page points — for
cutting one card, figure or signature out as a file. It is checked against each page
separately, so a region that overhangs any page in the set is an error rather than one file
that came out short. On a rotated page `clip` is in the unrotated coordinates `search`
reports, same as `render_page`.

**Filenames always carry the page number**, zero-padded to the document's page count —
`<stem>-03.png` from a 20-page file, `<stem>-003.png` from a 572-page one, whether you
export one page or twenty. The width comes from the document, not from the pages you asked
for, so two exports from one file into one directory agree and sort correctly. Pass `name`
to choose the stem: cutting two regions out of page 3 needs
`name: "card_front"` then `name: "card_back"`, or the two calls want the same filename and
the second is refused. `name` is a plain filename stem, not a path — no separators, no
`..`, no extension (the format comes from `fmt`).

`files` lists at most the first 25 paths; every file is written regardless, and a capped
reply carries `truncated: true`, the total `count`, and `out_dir`. List the directory for
the rest.

The rendered pixel size rounds **outward** to whole device pixels:
`ceil(x1 x dpi/72) - floor(x0 x dpi/72)`, so a 100 pt square at 150 dpi is 209 px, not the
208.33 the naive formula gives. That is deliberate — no partial pixel of the region you
asked for is dropped — but do not assert on `(x1-x0) x dpi/72`.

# Parameters

- `path` (string, required): the PDF to read.
- `out_dir` (string, required): the folder to write the image files into. It must already exist.
- `pages` (array of integers or null, default null): the pages to export, numbered from 1. Leave it
  out for every page.
- `dpi` (integer, default 150): the resolution, in dots per inch.
- `fmt` (string, default "png"): the image format, `png` or `jpg`.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace an image file that already exists in `out_dir`. The
  input is never replaced.
- `clip` (array of numbers or null, default null): crop every page to this region,
  `[x0, y0, x1, y1]` in page points. Leave it out for whole pages.
- `name` (string or null, default null): the start of each file's name, in place of the PDF's own
  name. A plain name, with no folder and no extension.

# Reply

- `files` (array of strings): the full paths of the files written, at most the first 25. Every file
  is written either way.
- `count` (integer): how many files were written.
- `out_dir` (string): the full path of the folder they were written to.
- `dpi` (integer): the resolution used, in dots per inch.
- `clip` (array of numbers or null): the region each page was cropped to, or `null` for whole pages.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `truncated` (boolean, sometimes): `true` when `files` lists only the first 25. Only then.
- `note` (string, sometimes): how to find the rest: list `out_dir`. Only when `truncated` is `true`.
