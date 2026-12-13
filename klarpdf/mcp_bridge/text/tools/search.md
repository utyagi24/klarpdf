# Summary

Find text; returns pages, snippets and boxes.

# Description

Find text across the whole document. Returns a `count` and `hits` — one entry per
occurrence with `page`, a `snippet` of the surrounding text, and `boxes`, the rectangles it
occupies in page points.

Use this to locate content before extracting it, and to check what a phrase actually
matches before acting on it — the snippet is what tells you a search for "Smith" also
caught "Smithsonian". Always run it before `redact_text`.

With `whole_words` off (the default) the query is a list of words and any one of them
matches, including inside longer words. With it on, the query is a single phrase and
neither end may sit inside a longer word. `match_case` filters the text under each hit.

**"Word" means a run of characters between spaces**, so `whole_words: true` will not find a
query buried inside a longer unbroken run: `220885-1063303` misses
`<AccountNumber:220885-1063303>` entirely, because that whole tag is one word — as are
machine tags, filenames, URLs and `key:value` pairs. For a single token with no spaces — an
account number, a reference, an ID — `whole_words: false` is usually right and cannot
over-match.

Each hit carries `invisible`. When true, the text is in the file but the reader cannot see
it, and it will not appear in `render_page`. `invisible_reason` says why: outside the part
of the page a viewer shows, cut off, drawn so nothing shows (white on white, covered), or
not drawn (a tag's replacement text, an invisible copy). Tell the user why: sensitive
values hide there, and other programs still read it.

`boxes` is normally one rectangle. A phrase that wraps a line break occupies one on
**each** line, and all of them come back under the one hit, so `count` counts occurrences
rather than fragments. Redact every box of a hit: clearing only the first leaves the tail
of the phrase legible. Handing hits to `redact_regions` is covered in
`klarpdf://docs/search`.

# Parameters

- `path` (string, required): the PDF to search.
- `query` (string, required): the text to find. With `whole_words` off, each of its words is found
  on its own.
- `match_case` (boolean, default false): find only text whose capital letters match `query`.
- `whole_words` (boolean, default false): find `query` as one phrase, with neither end inside a
  longer word.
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
    white, dark on dark, transparent, or covered. `not_drawn`: the page does not draw it: a tag's
    replacement text, or an invisible copy of drawn text. See *Text the reader cannot see* below.
  - `partly_shown` (boolean): `true` when part of the match shows and the rest does not. The match
    crosses the edge of the part of the page a viewer shows, the page cuts part of it off, part of
    it is drawn with no visible ink, or part of it is an invisible copy. Only with
    `invisible: true`.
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
  `partly_shown: true`. It cannot see text under a cover of more than one colour, such as a
  photograph: the cover shows where the text is.

- `not_drawn`: the page does not draw the text. Either it is a tag's replacement text: a file
  tagged for screen readers can give letters the page shows a text to read instead, such as
  `Number United States` for `No. US`. Or it is an invisible copy of drawn text: a file can draw a
  line and hold a copy of it set to draw nothing at the same place. A match only the replacement
  text holds can have a box with no width, and its `snippet` is its line as the page shows it.
  Text set to draw nothing is a copy only where it repeats the same letters at the same place. A
  scan's recognised text is not, even under a stamp or next to a footer: it is the only text
  there.

`extract_text` keeps the first two apart from a page's `text`, in `hidden_text`. It leaves the
fourth out of `text` and does not list it.

## Which letters `search` reads

`search` reads the letters the page shows, as a viewer such as Edge does, not a tag's
replacement text for them. Two exceptions, where the replacement text reads better: a letter
whose font does not say what it is, which a file can give the right letter as replacement text,
and a letter drawn as a look-alike symbol (`⾳` for `音`) whose replacement text is the plain
letter. A shape that joins two letters, such as `ﬁ`, is read as its letters, so `specified` is
found where the page draws `speciﬁed`. `extract_text` reads the same letters.

Redacting such text draws a black box where it was, as every redaction does. For text that is cut
off or drawn with no visible ink, that box shows on the page where nothing showed before. For text
outside the part of the page a viewer shows, it falls outside what a viewer shows.

## Why `whole_words: false` is usually right for an identifier

A one-word query makes the two modes differ only in the boundary rule, so `whole_words: false`
cannot over-match it — while `true` will miss the value entirely whenever it is embedded in a longer
unbroken run. Machine tags, filenames, URLs and `key:value` pairs are all that shape.
