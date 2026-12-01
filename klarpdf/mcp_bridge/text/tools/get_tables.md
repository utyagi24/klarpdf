# Summary

Tables on named pages as rows; names what it cannot read.

# Description

Read the tables on specific pages as `tables` — each with `rows`, `header`, `title`,
`page` and `bbox` — plus `unread_regions`, naming every region that could not be read with its
`bbox`, a `reason` and what to try.

`pages` is **required**: reading tables is tens of times slower than reading text. Narrow
with `get_outline`, `search`, or `extract_text`'s `table_pages`.

**Rows come only from what the page draws** — a drawn grid, or ruled lines or shaded bands
for the rows, with the columns taken from the whitespace no text crosses. Each cell holds
whole lines of the page's text; nothing is cut or reconstructed. Every table is checked
against its page before it is returned — each word inside `bbox` in exactly one cell, no text
across a line that separates cells, no cell holding two separately printed pieces — and a
table that fails is **declined** into `unread_regions`, never returned as a plausible guess.

So **every page you ask about comes back in `tables`, `unread_regions`, or both**. Read the
regions even when tables came back: text level with a ruled or shaded table's rows but beside
it — a chart, a second table, or labels the table needs — is named there.

`header` is the first row of a drawn grid and null otherwise; a ruled table's header lines,
when they could be read, are its first rows. `title` is the caption set over the table, or in
a first row drawn across it, and null where the page does not say. `continues_from` flags a
table that *may* continue one on the page before — **flagged, never merged** — and
`continuation_checked` says whether that page was looked at. Figures are what the page
prints: a sign shown only as a coloured arrow is not in the text.

The reply paginates: when `more_available` is true, call again with `offset` set to
`offset + count`. Field contract and known limits in `klarpdf://docs/get_tables`.

# Parameters

- `path` (string, required): the PDF to read.
- `pages` (array of integers, required): the pages to read tables from, numbered from 1.
- `password` (string or null, default null): the password, if the file needs one to open.
- `offset` (integer, default 0): where this reply starts in the full list. For the next part of a
  long reply, pass that reply's `offset + count`.

# Reply

- `count` (integer): how many tables this reply holds.
- `total_tables` (integer): how many tables were read on the pages asked for.
- `offset` (integer): where this reply starts in the full list, counted from 0.
- `tables` (array of objects): the tables read, in page order. Each one has:
  - `page` (integer): the page, numbered from 1.
  - `bbox` (array of numbers): where the table is, `[x0, y0, x1, y1]` in unrotated page points from
    the top-left.
  - `rows` (array of arrays of strings): the cells, row by row. Each cell holds whole lines of the
    page's text.
  - `header` (array of strings or null): the first row of a drawn grid, or `null` for any other
    table. A ruled table's header lines, when they could be read, are its first rows.
  - `title` (string or null): the caption set over the table, or in a first row drawn across it, or
    `null` where the page does not say.
  - `title_from_previous_page` (boolean): `true` when `title` was printed at the foot of the page
    before, apart from its table.
  - `row_count` (integer): how many rows `rows` holds.
  - `col_count` (integer): how many columns the table has.
  - `continues_from` (integer or null): the page of a table this one may continue, or `null`. It is
    flagged, never merged. See *Continuation is flagged, never applied* below.
  - `continuation_checked` (boolean): whether the page before was looked at to decide
    `continues_from`.
- `unread_regions` (array of objects): each region that could not be read as a table, and why. Every
  page asked about comes back in `tables`, here, or both. See *What `unread_regions` means* below.
  Each one has:
  - `page` (integer): the page, numbered from 1.
  - `bbox` (array of numbers): the region, `[x0, y0, x1, y1]` in unrotated page points from the
    top-left.
  - `reason` (string): why it was not read, in plain words.
  - `suggestion` (string): what to try instead.
- `pages_scanned` (array of integers): the pages read, numbered from 1, each once.
- `source` (string): the full path of the PDF that was read.
- `more_available` (boolean): `true` when the full list has more than this reply holds. Call again
  with `offset` set to this reply's `offset + count`, until it is `false`.
- `warnings` (array of strings, sometimes): a reminder to call again for the rest. Only when
  `more_available` is `true`.

# Reference

## How a table is read

**A drawn grid.** Lines box every cell, so the drawn cells are the cells, and each word goes to the
cell its letters sit in. `header` is the grid's first row.

**Ruled or shaded rows.** Most financial statements draw a rule or a shaded band for each row and
nothing between the columns. The rows come from those drawn edges; the columns come from the page's
whitespace — the vertical gaps that no line of text crosses. A cell holds whole lines of the page's
text, so a long label is never split across two cells and `(1,234)` keeps both brackets. `header` is
null: the header lines, when they sit in or just above the ruled rows and fit the columns, are
simply the first rows, often one row per printed line (`June 27,` over `2026`).

Narrow marks come back as the page prints them. A `$` printed apart from its figure is a column of
its own, mostly empty; a `$` printed against the figure stays in the figure's cell (`"$ 109,417"`).
A two-line cell keeps its line break (`"Total R&D, sales and marketing, general\nand administrative"`).

## How far a table reaches

A table is taken to be larger than where the finder first located it only on evidence the page
states, and whatever is added passes the same checks as the rest:

* a line of text crossing the table's edge — an outdented total, a bracket overhanging the last column
* text inside the table's own ruled or shaded rows, where those drawn edges run on under it — a label
  column the finder left out
* a row just above or below that fits the table's columns, either inside a ruled band or no further
  away than the table's own rows are spaced — a first row above the first rule, a total set apart below
* text level with **every** row of the table, beside it — the two halves of a list printed two-up,
  which comes back as one wider table

A line alone on its row just outside the table — a centred title, a footnote — is not taken in,
unless its letters touch the table.

## What `unread_regions` means

Each entry names a `page`, a `bbox` (unrotated, like the boxes `search` returns), a `reason` and a
`suggestion`. A decline means reading the region as rows would have required guessing something the
page does not state. `extract_text` still returns every value in reading order; `render_page` shows
the layout. The reasons, in plain terms:

| `reason` begins | what the page showed |
|---|---|
| "this page has no text layer" | an image of a page — only `render_page` can read it |
| "nothing on this page marks where rows are" | no drawn grid, no rules, no bands |
| "this page has ruled lines or shaded bands, but…" | the drawn lines enclose nothing table-shaped |
| "the ruled rows here each hold a single run of text" | columns exist only as spaces inside lines (a line-printer layout) |
| "text here runs across the drawn cell borders" | a chart, or a form whose entries overflow their boxes |
| "the lines drawn here box in areas that overlap" | a bar chart: its bars are drawn over its gridlines |
| "a ruled line runs through text here" | lines that are not row separators — a chart's gridlines, or ruling that belongs to the text |
| "two separate pieces of text share one column here" | a column boundary the page does not state; also text printed twice to simulate bold |
| "several rows of text share one ruled band here" | the drawn lines do not say which line belongs to which row |
| "text here sits level with the rows of a table read on this page" | something beside a table that *was* returned — labels it needs, a second table, or a chart |
| "text inside this region is set at an angle" | rotated text inside the region |
| "the text here runs into a table already read" | two regions that cannot be separated |

**An entry beside a returned table is worth reading.** When a ruled or shaded table's labels sit
outside it and the page gives no drawn evidence that they belong to it, the table is returned *and*
the labels are named here — so such a table never arrives without saying there is text level with
its rows. Text beside a drawn grid is not reported.

`pages_scanned` lists the pages actually read, with duplicates dropped, so asking for the same page
twice reads it once.

## Known limits

* **Several tables in one ruled region** are read separately where prose divides them: each comes
  back with its own box and its own caption, and a part that cannot be read is named on its own.
  Table text between the parts is never dropped: it is inside a returned table or a named region,
  and a table whose own heading its rows could not take in is declined rather than returned with
  part of that heading. Where only a rule separates the tables, they can still come back as one
  table whose middle rows hold the heading or paragraph between them. Every value is then still in
  the right row and column, so read each row against the header row nearest above it.
* **A paragraph can arrive as a table's first or last row** where the page draws a line the table's
  full width just above or below it that is not the table's own: a filing printed from a web
  browser draws one at every page break. A row that holds sentences is the page's prose, not table
  data.
* **Two values printed as one run stay in one cell.** The check for two pieces sharing a cell sees
  pieces the page prints apart; it cannot see values the page prints as a single run of text. A total
  row set tighter than the rows above it can come back with `"(3,027) $ 132,420"` in one cell and the
  column beside it empty, and a `$` printed hard against the figure before it can end that figure's
  cell (`"86,810 $"`) instead of starting the next. Every value is still there; read a total row
  against the rows above it.
* **A drawn cell holds every line printed inside it.** Where a grid draws no line between the rows it
  prints — a month of daily figures under one box, a block of labels beside a block of values — each
  cell comes back as many lines joined by newlines, and the cell beside it need not hold the same
  number: a value that wraps onto a second line, or a field that lists two dates, adds a line to its
  own cell only. Pair such lines by what they say, not by counting them.
* **Dot leaders are not read.** A run of dots joining a label to its figure is typesetting rather
  than content, so it is dropped instead of filling a cell — the same treatment as text under a
  point.
* **A small table on a page with little other text may not be found at all.** The finder needs a
  handful of words lined up down the page before it locates a region; such a page reports no table.
* **`title` is the caption the page sets over the table, or `null`.** It is the nearest line above
  the table set to stand out from the page's text (larger, or bold or italic where the rest is not),
  stepping over what qualifies a table rather than naming it (a line in brackets such as "(in
  millions)", a column heading left above the table) and over one paragraph introducing it. A title
  printed on two lines comes back whole, with the company's name when the page prints the two in one
  heading. Where nothing above names a drawn grid, its title can be its own first row, when the page
  draws that row as one cell across the whole table ("Table 1 - Announcement XML"); the row stays in
  `rows` as well. It is `null` rather than a guess wherever the page does not say: nothing stands out
  above the table, a second paragraph or another table lies between, the line is a sentence (a form's
  instruction), or it is a chart's caption set under the chart. Two titles a reader would see come
  back `null` too: a heading set in the page's own type (a slide deck's letter-spaced headings, on a
  page set mostly in that type), and a title the page before prints word for word in the same place,
  which reads as a running header, so a statement continued under a repeated title is titled on its
  first page only. Show it to a user as a label; never use it as a key.
* **Signs are what the text says.** A negative printed as `(1,234)` comes back as `(1,234)`. A
  direction shown only as a red or green arrow — common in market-share and KPI tables — is not in
  the text at all, and the magnitude comes back unsigned. Where sign matters, check `render_page`.
* Text set smaller than 1 pt is not read: at least one document carries invisible duplicate rows at
  a tenth of a point, which `extract_text` and `search` do return.

## Continuation is flagged, never applied

Two tables on consecutive pages can share a header and every column position and still be different
tables. So `continues_from` is a hint for you to judge, and a table that received a title stranded at
the foot of the previous page (`title_from_previous_page`) is never marked as a continuation, because
that title says it starts something new.

`continues_from` can only be answered when the page before is in the same request.
`continuation_checked: false` means it was not — `null` then says nothing; ask for both pages. Only
the first table on a page can continue anything, so a second table on the same page reports `true`:
two tables in one reply can legitimately differ here.

## Cost

Reading tables is tens of times slower than reading text, which is why `pages` is required. Narrow
first with `get_outline`, `search`, or `extract_text`'s `table_pages`, which names the pages
carrying ruled lines or shaded bands for a small fraction of what reading their tables costs.
