# Summary

Every picture on a page: its exact place, and the other pages that show it.

# Description

Say where each picture is, as `pictures`: the `page` it is on, its `box`, and
`same_picture_on`, the other places of the same picture.

Use it to redact a picture. **A region removes a picture only when it covers all of it.**
Then the picture goes, with what the file says about it, such as where a photograph was
taken. With a smaller region, the rest of the picture stays, and a strip of it can still
show. You cannot read a picture's exact edges off the image that `render_page` returns.
So give an entry of this reply to `mark_regions` just as it is.

**A logo or a photograph can be on many pages.** Then each place needs a mark of its own.
`same_picture_on` names the pages. It is only about one stored picture that the file shows
again. A second copy that the file stores apart is an entry like any other.

It does not say what a picture shows. Look with `render_page`, and give the entry's `box`
as its `clip`.

These are not pictures here: a chart or a logo that is drawn with lines and shapes, and a
page's background colour. A region removes those too, as far as it covers them. The picture
in a stamp or in a signature field is not here either. `get_annotations` has the place of a
stamp, and `get_form_fields` that of a field.

A box is in unrotated page points from the top-left, as in `search`. It is rounded outward,
so no strip of the picture stays outside.

The reply **paginates**: when `more_available` is `true`, call again with `offset` set to
this reply's `offset + count`.

# Parameters

- `path` (string, required): the PDF to read.
- `pages` (array of integers or null, default null): the pages to read, numbered from 1. Leave it
  out for every page.
- `password` (string or null, default null): the password, if the file needs one to open.
- `offset` (integer, default 0): where this reply starts in the full list. For the next part of a
  long reply, pass that reply's `offset + count`.

# Reply

- `count` (integer): how many pictures this reply holds.
- `total_pictures` (integer): how many there are on the pages that were read.
- `offset` (integer): where this reply starts in the full list, counted from 0.
- `pictures` (array of objects): the pictures, page by page, in the order each page draws them. A
  picture that is on a page twice is two entries. Each one has:
  - `page` (integer): the page, numbered from 1.
  - `box` (array of numbers): `[x0, y0, x1, y1]`, the box around the whole picture. See *What the box
    goes around* below.
  - `outlines` (array of arrays of arrays of numbers, sometimes): the exact shape of the picture, as
    its four corners in order around it. Only when the picture is at an angle. `mark_regions` then
    follows the angle.
  - `same_picture_on` (array of integers): the pages of the picture's other places. The entry's own
    page is there only when the picture is on it twice. Pages that you did not ask for are there too.
- `more_available` (boolean): `true` when the full list has more than this reply holds. Call again
  with `offset` set to this reply's `offset + count`, until it is `false`.
- `outside_the_page` (integer, sometimes): how many more pictures are wholly outside the part of the
  page that shows. They are not listed, because no region can remove them. Only when there are some.

# Reference

## What the box goes around

The box is around the whole picture, as the file places it. It can be larger than what you see:

- A page can show only a part of a picture, and cut off the rest. The file still holds all of it. A
  region over the part that shows leaves the rest in the file.
- A picture can reach past the edge of the page. The box does too. `mark_regions` takes such a box.
- A picture can lie under another one, or under a filled box.

A picture in a layer that is off is listed too. Nobody sees it, but the file holds it, and a region
over it removes it.
