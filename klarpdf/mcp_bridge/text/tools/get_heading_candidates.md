# Summary

Lines set like headings, with their styles, to build bookmarks from.

# Description

Lines set to look like headings — larger than the document's body text, bold where it
is not, or italic — as `candidates` with `page`, `bbox`, `text` and a `style` id, for **you**
to judge. Nothing is decided for you: table headers, bold labels and captions come back too,
because a heading missed here is lost, while a wrong candidate costs a glance.

Use it when `get_outline` is empty and `get_links` finds no linked contents page, or to add
sub-bookmarks under existing chapters by naming a chapter's `pages`. Pick the headings, give
each a level, and send `[{level, title, page}]` to `set_outline`.

`styles` describes each candidate style once — `font`, `size`, `bold`, `italic`, `count`,
`distinct`, `examples` — and `body` is the style most of the document is set in. Decide
from that which styles are heading levels, then call again with `styles: ["s2", "s5"]` for
just those. Ids stay the same for a document across page ranges.

`run_in: true` marks a heading that opens a paragraph ("Plan Information: Following…"); its
`text` is the opening phrase alone. A heading that wraps is consecutive entries in one style.
Text a reader cannot see (a hidden OCR or duplicate layer) is ignored;
`pages_without_visible_text` names pages with nothing drawn — look at them with
`render_page`.

`tables: true` adds `in_table`: whether the line sits inside a table `get_tables` returns.
It needs `pages` and reads each page's tables, which is slow; `get_tables` can also swallow
a heading into a cell, so do not discard on it alone.

The reply paginates: when `more_available` is true, call again with `offset` set to
`offset + count`. Field contract in `klarpdf://docs/get_heading_candidates`.

# Parameters

- `path` (string, required): the PDF to read.
- `pages` (array of integers or null, default null): the pages to read, numbered from 1. Leave it
  out for the whole document. `tables: true` needs it.
- `styles` (array of strings or null, default null): the styles to return, by the ids an earlier
  reply gave in `styles`, such as `["s2", "s5"]`. Leave it out for every style.
- `tables` (boolean, default false): add `in_table` to each candidate: whether the line is inside a
  table that `get_tables` returns. It needs `pages`, and it is slow.
- `password` (string or null, default null): the password, if the file needs one to open.
- `offset` (integer, default 0): where this reply starts in the full list. For the next part of a
  long reply, pass that reply's `offset + count`.

# Reply

- `count` (integer): how many candidates this reply holds.
- `total_candidates` (integer): how many candidates there are after the `styles` filter.
- `offset` (integer): where this reply starts in the full list, counted from 0.
- `candidates` (array of objects): in page order, top to bottom within a page. Each one has:
  - `page` (integer): 1-based.
  - `bbox` (array of numbers): `[x0, y0, x1, y1]`, unrotated, top-left origin — the space `search`
    reports and `render_page`'s `clip` takes.
  - `text` (string): the line's text, whitespace collapsed (for a run-in heading, the opening
    phrase).
  - `style` (string): an id from `styles`.
  - `run_in` (boolean): the entry is a paragraph's opening phrase, not a whole line.
  - `in_table` (boolean, sometimes): present only with `tables: true`: the entry's centre lies
    inside a table `get_tables` returns for that page.
- `body` (object or null): the document's body style, or `null` when nothing in it is drawn. It has:
  - `font` (string): the font.
  - `size` (number): the size, in points.
  - `bold` (boolean): `true` when it is bold.
  - `italic` (boolean): `true` when it is italic.
- `styles` (array of objects): one row per style the candidates **in scope** use, counted before the
  `styles` filter is applied, loudest first (larger before smaller; at one size, bold before
  regular, then italic). Each one has:
  - `style` (string): the id candidates refer to.

    **Style ids belong to the document**, not to the call: every style in the file is ranked once,
    so an id means the same style whatever `pages` you ask for, and ids from one call can be used in
    the next. An id that is not a style of this document is an error; a real id with no candidates
    on these pages returns nothing.
  - `font` (string): the style's font.
  - `size` (number): the style's size, in points.
  - `bold` (boolean): `true` when the style is bold.
  - `italic` (boolean): `true` when the style is italic.
  - `count` (integer): candidates in this style.
  - `distinct` (integer): how many different texts they hold — far below `count` means repetition,
    such as a running head.
  - `pages` (integer): how many pages they sit on.
  - `examples` (array of strings): up to two texts, preferring ones that occur only once; longer
    ones are cut with `…`.
  - `in_table` (integer, sometimes): present only with `tables: true`: how many of `count` are
    inside a returned table.
- `tables_checked` (boolean): whether `in_table` was computed.
- `pages_without_visible_text` (array of integers): pages with nothing drawn on them. Look at them
  with `render_page`.
- `pages_scanned` (array of integers): the pages that were read, numbered from 1.
- `source` (string): the full path of the PDF that was read.
- `more_available` (boolean): `true` when the full list has more than this reply holds. Call again
  with `offset` set to this reply's `offset + count`, until it is `false`.
- `warnings` (array of strings, sometimes): a reminder to call again for the rest. Only when
  `more_available` is `true`.

# Reference

## What makes a line a candidate

Everything is compared with `body`: the style that carries the most characters in the **whole
document**, whatever `pages` names. A section made mostly of tables would otherwise make its table
text the yardstick, and every ordinary paragraph would then count as "larger".

Text **stands out** when its style is:

* **larger** than the body (sizes are compared to a tenth of a point), or
* **bold** where the body is not, at any size, or
* **italic** where the body is not, at the body's size or larger.

A line that **opens** with text that stands out and then continues in ordinary text is a run-in
heading, such as `Plan Information: Following the amendment…`, however long the opening is. Only the
opening phrase is the candidate: the entry has `run_in: true`, and its `text` and `bbox` cover that
phrase. The phrase may mix styles that stand out (a bold number before a bold-italic title). It is not
taken when the line before it, in the same text block, is ordinary text ending in that same style —
that is a bold phrase wrapping onto the next line, not a heading starting one. A heading line
directly above does not count.

Any other line is a candidate when the style most of its characters are set in stands out.

Bold is read from the font's flags and from the weight in its name (`-Bold`, `-Black`, `-Heavy`,
`-Demi`…), italic from its flags and from `Italic` or `Oblique` in its name.

Candidate lines side by side **in the same text block** are one entry, so a numbered heading printed
as `2.8.1` and its title comes back as `2.8.1 Issues and challenges`. Lines in different blocks are
never joined: on a two-column page that would weld a heading to whatever is level with it in the
other column. A heading that wraps onto a second line is two consecutive entries in the same style.

A line with no letter or digit in it (a bullet, a row of dashes) is never a candidate.

## What is not read

* **Text a reader cannot see.** A span painted with neither fill nor stroke is skipped: a hidden
  OCR layer under a scanned image, or a hidden copy of the visible text, which some converters add
  and which would otherwise double every line. `pages_without_visible_text` names the pages in scope
  where nothing at all is drawn; their typography says nothing, so look at them with `render_page`.
* Text set smaller than 1 pt.
* Text set at an angle as the page is displayed (a rotated label, a vertical margin note).

## From candidates to an outline

1. Name the pages you care about — a chapter from `get_outline` when enriching — or none for the
   whole document.
2. Read `styles` against `body`. A heading style is usually used a modest number of times, with
   `distinct` close to `count`, across many pages. A style whose `distinct` is far below `count` is a
   running head or a repeated label; bold smaller than `body` is usually table text.
3. Call again with `styles` set to the styles you judged to be headings, and page through them.
4. Give levels: larger before smaller, then bold before regular; where styles tie, the numbering in
   the text (`2.8` over `2.8.1`) and the indent (`bbox[0]`) decide.
5. Join a heading that wraps (consecutive entries, same style, same page) and drop what is not a
   heading: running heads, table headers, labels such as `Telephone:`.
6. Send `[{level, title, page}]` to `set_outline`. To enrich an existing outline, weave your entries
   into what `get_outline` returned and send the whole tree.

## Known limits

* **A heading set exactly like the body text is not found** — one marked only by the space around
  it, or only by its number. Documents that do this are usually plain typescript; `search` for the
  numbering, or read the pages.
* **Where most of a document is bold (or italic), bold (or italic) stops counting**, because it is
  what the body is set in. Size still counts.
* **A run-in heading ends where its style changes**, so one with an italic word inside it comes back
  cut at that word.
* **`in_table` follows `get_tables`, misreadings included.** Where two tables are separated only by
  a rule, `get_tables` can return them as one, with the heading between them inside a cell; that
  heading then reports `in_table: true`. Treat the flag as a hint, never as a reason to drop an entry
  unseen.
* **Text in a broken encoding** comes back as the characters the file maps it to, the same as
  `extract_text` returns.

## Cost

The body style comes from a pass over the whole document on every call, whatever `pages` names.
`tables: true` also reads the tables of every page that has a candidate, which is tens of times
slower than reading text — that is why it needs `pages`.
