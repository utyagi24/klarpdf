# Summary

Extract, delete, copy or reorder pages into a new PDF.

# Description

Extract, delete, copy or reorder pages: write a new PDF with the pages you list, in that order.

`pages` says what the new file holds. List a page twice to copy it. Leave a page out to delete it. One
call can do all of these, and every number is the page's number in the input. For a file of six pages:

- Extract pages 2 to 4: `["2-4"]`
- Move page 6 to the front: `[6, "1-5"]`
- Copy page 2: `[1, 2, 2, "3-6"]`
- Delete page 3: `["1-2", "4-"]`
- Turn the order round: `["6-1"]`

The reply's `copied` and `left_out` name the pages that were copied and left out: check them.

To remove a few pages from a long file, `delete_pages` is shorter. To cut a file into several files, use
`split`.

Text, form fields, annotations and replies come with their pages, and each layer stays on or off. Bookmarks and
internal links are re-pointed at the pages' new places, and one to a copied page goes to the first copy.
A form field on a copy gets a name of its own, such as `status [43]`: `get_form_fields` lists it. The
new file keeps the input's passwords and limits, but not its accessibility tags if any page was moved,
copied or left out.

# Parameters

- `path` (string, required): the PDF to copy. It is never changed.
- `pages` (array of integers or strings, required): the pages the new file holds, in order. Each is a
  page number, from 1, or a range as text: `"4-6"`, `"5-"` for page 5 to the end, `"6-4"` for pages 6, 5
  and 4, or `"1-3, 7"`. A page the input does not have is an error.
- `out` (string, required): where to write the new PDF.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the new PDF.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `copied` (array of strings): the input's pages the new PDF holds more than once, as ranges such as
  `"2"` or `"4-6"`.
- `left_out` (array of strings): the input's pages the new PDF does not hold, as ranges.
