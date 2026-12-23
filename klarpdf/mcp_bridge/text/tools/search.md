# Summary

Find text; returns pages, snippets and boxes.

# Description

Find text across the whole document. Returns a `count` and `hits` — one entry per
occurrence with `page`, a `snippet` of the surrounding text, and `boxes`, the rectangles it
occupies in page points.

Use this to locate content before extracting it, and to check what a phrase actually
matches before acting on it — the snippet is what tells you a search for "Smith" also
caught "Smithsonian". Always run it before `redact_text`.

The query is one phrase: its words together, in order. "fast car" does not match "fast" or
"car" alone. With `whole_words` off (the default), either end may sit inside a longer word:
"superfast cars" matches too. With it on, neither may. `match_case` keeps the hits with the
same capitals.

**A word is letters, digits and underscores together.** Anything else ends it, so with
`whole_words: true`, `4471` matches in `<Ref:4471-old>`, and not in `ID4471` or `id_4471`.
For an ID, `whole_words: false` is usually right.

A word split by a hyphen at a line's end is found with the hyphen and without it. Words a
tag gives screen readers are searched too, so a snippet may not hold the query.

Each hit carries `invisible`. When true, the text is in the file but the reader cannot see
it, and it will not appear in `render_page`. `invisible_reason` says why: the text is
outside the part of the page a viewer shows, cut off on the page, or drawn so nothing shows
(white on white, transparent, covered). Tell the user, with the reason: it is where
sensitive values hide, and other programs still read it.

`boxes` is normally one rectangle. A phrase that wraps a line break occupies one on
**each** line, and all of them come back under the one hit, so `count` counts occurrences
rather than fragments. Redact every box of a hit: clearing only the first leaves the tail
of the phrase legible. Handing hits to `redact_regions` is covered in
`klarpdf://docs/search`.

# Parameters

- `path` (string, required): the PDF to search.
- `query` (string, required): the text to find. Several words are one phrase: they match only
  together, in order.
- `match_case` (boolean, default false): find only text whose capital letters match `query`.
- `whole_words` (boolean, default false): find `query` only where neither end is inside a longer
  word.
- `password` (string or null, default null): the password, if the file needs one to open.

# Reply

- `count` (integer): how many hits this reply holds.
- `hits` (array of objects): one entry for each place the query matched. Each one has:
  - `page` (integer): the page, numbered from 1.
  - `snippet` (string): the text around the match. It shows what the query actually caught.
  - `boxes` (array of arrays of numbers): the rectangles the match covers, `[x0, y0, x1, y1]` in
    unrotated page points from the top-left. A match that wraps a line has a box on each line. See
    *Feeding hits straight to `redact_regions`* below.
  - `invisible` (boolean): `true` when the text is in the file but the reader cannot see it. Tell the
    user.
  - `invisible_reason` (string or null): why the reader cannot see it, or `null` when they can.
    `outside_visible_area`: the text lies outside the part of the page a viewer shows.
    `clipped`: the page cuts it off. `no_visible_ink`: nothing shows where it is drawn: white on
    white, dark on dark, transparent, or covered. See *Text the reader cannot see* below.
  - `partly_shown` (boolean): `true` when part of the match shows and the rest does not. The match
    crosses the edge of the part of the page a viewer shows, the page cuts part of it off, or part
    of it is drawn with no visible ink. Only with `invisible: true`.
  - `outlines` (array of arrays of arrays of numbers, sometimes): the shape the match covers, when
    it is drawn at an angle. A box is upright, so the box of a word drawn at an angle also covers
    text around the word. One entry for each box: four corners `[x, y]`, in order around the shape,
    starting at the top-left of the text as it reads. Only on a match drawn at an angle.
- `truncated` (boolean, sometimes): `true` when there were more matches than one reply holds. Only
  then.
- `total_matches` (integer, sometimes): how many matches there were in all. Only when `truncated` is
  `true`.
- `note` (string, sometimes): how to narrow the search. Only when `truncated` is `true`.

# Reference

## Feeding hits straight to `redact_regions`

`boxes` is normally a single rectangle. A phrase that wraps a line break occupies one on **each**
line, the way a find bar highlights a wrapped match, and all of them come back under the one hit —
so `count` counts occurrences, not fragments. Redact every box of a hit: clearing only the first
leaves the tail of the phrase legible. Passing the whole hit to `redact_regions` as
`{"page": hit["page"], "boxes": hit["boxes"]}` does that for you.

## Text the reader cannot see

A PDF can hold text that no viewer shows. Other programs read it: copy and paste, an indexer,
another PDF library. So `search` finds it, and says why it cannot be seen:

- `outside_visible_area`: a page can show only part of itself. Text in the rest is still in the
  file. Its boxes lie outside the page's width and height, and can be negative. `render_page`
  refuses a `clip` there, because nothing there is drawn. `redact_regions` and `redact_text`
  remove it. A match that crosses the edge has `partly_shown: true`.
- `clipped`: the page draws the text inside a region that cuts it off. A table cell narrower than
  its words is the usual case: the page shows `sh equivalents` and the file holds
  `Cash equivalents`. A search for `Cash` there has `partly_shown: true`, because `sh` shows.
- `no_visible_ink`: the text is drawn, but nothing shows where it is: white on white, transparent,
  under a box or picture drawn over it, or dark on a dark ground. Each letter is judged by what the
  page draws where it is, so a match part black and part white, or half under a box, has
  `partly_shown: true`. The text layer of a scan is not reported: the reader sees the same words in
  the picture.

`extract_text` keeps the first two apart from a page's `text`, in `hidden_text`.

Redacting such text draws a black box where it was, as every redaction does. For text that is cut
off or drawn with no visible ink, that box shows on the page where nothing showed before. For text
outside the part of the page a viewer shows, it falls outside what a viewer shows.

## Words a tag gives screen readers

A tag can give screen readers other words than the page draws: `Doctor` for a drawn `Dr.`, or
`Signed: John Smith` for a signature drawn as a line. `search` finds the drawn letters and the tag's
words. A hit in the tag's words covers what the page draws in their place, and its `snippet` is the
line as the page shows it, so it does not hold the query. A place that matches both ways is one hit.

## Characters that match each other

Accents make no difference: `Jose` finds `José`, and `José` finds `Jose`. A straight quote and a curly one
match. A hyphen finds the dash of `2024–2029` and a minus sign. A heading with its letters spaced out, such as
`S T A T E M E N T`, is found by `statement`. All of this holds with `match_case` on too, except that the capitals
must then match. The `snippet` keeps the characters of the page. A letter that only looks like another one
is not matched: `Strauss` does not find `Strauß`.

## A phrase over a line break or a page break

A phrase that wraps onto the next line is found, with a box on each line. So is a word split by a
hyphen: `auto-` and `mobile` on two lines match both `automobile` and `auto-mobile`. A phrase that
starts at the bottom of one page and ends at the top of the next is not found: each page is searched
on its own. Search for a shorter part of it.

## Why `whole_words: false` is usually right for an identifier

`whole_words: true` misses the value when a letter, a digit or an underscore touches it: `ID4471`,
`invoice_4471.pdf`. A letter the reader cannot see does not count, unless the end of the match beside it
cannot be seen either.
