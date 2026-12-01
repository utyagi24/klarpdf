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

Each hit carries `invisible`. When true, the text is in the file but is not drawn on the
page — white-on-white, transparent, or painted over — so it will not appear in
`render_page` and the reader cannot see it. Tell the user: it is where sensitive values
hide, and it is invisible to every check they could run themselves.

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

# Reference

## Feeding hits straight to `redact_regions`

`boxes` is normally a single rectangle. A phrase that wraps a line break occupies one on **each**
line, the way a find bar highlights a wrapped match, and all of them come back under the one hit —
so `count` counts occurrences, not fragments. Redact every box of a hit: clearing only the first
leaves the tail of the phrase legible. Passing the whole hit to `redact_regions` as
`{"page": hit["page"], "boxes": hit["boxes"]}` does that for you.

## Why `whole_words: false` is usually right for an identifier

A one-word query makes the two modes differ only in the boundary rule, so `whole_words: false`
cannot over-match it — while `true` will miss the value entirely whenever it is embedded in a longer
unbroken run. Machine tags, filenames, URLs and `key:value` pairs are all that shape.
