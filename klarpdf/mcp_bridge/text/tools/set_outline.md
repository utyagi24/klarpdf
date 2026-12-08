# Summary

Give a document bookmarks: write a table of contents into a copy.

# Description

Give a document bookmarks: write `entries` as its outline, into a new file.

`entries` is `[{level, title, page, top}]` — the exact shape `get_outline` returns, so an
outline can be read, edited and written back unchanged in between. `level` is 1 for a
top-level heading, 2 for a subsection; `page` is 1-based.

**`top` is optional and says where on the page to land**: how far down it, in points from
the top of the page — the same measurement `get_heading_candidates` and `search` give in a
`bbox`. Pass a heading's `bbox[1]` straight through and the bookmark opens at that heading
rather than at the top of the page, which matters when a page holds several sections. Leave
it out and you get exactly what this tool wrote before. Bookmarks never scroll sideways, so
there is no `left`.

**Where the entries come from.** A document with no bookmarks usually still carries its
structure: a printed contents page is built from real link annotations, so `get_links` on
those pages gives title, target page, `target_top` and — from `rect` x0 — the indent
implying the level. Without one, `get_heading_candidates` lists the lines set like
headings.

**A page the document does not have is an error and nothing is written**, because the PDF
layer does not refuse one: it silently moves the bookmark to the nearest real page, so a
miscount would come back as success. Levels are the opposite — they are repaired.

**If the document already has an outline, this refuses** unless you pass
`replace_outline: true`: writing yours would discard all of it, and this tool never merges.
To *enrich* one, call `get_outline`, weave your entries into the list it returns — the
shapes are identical — and send the whole tree. Carry `top` through, or those bookmarks
lose their positions.

Read the reply and `klarpdf://docs/set_outline` for the rest.

# Parameters

- `path` (string, required): the PDF to add bookmarks to. It is never changed.
- `entries` (array of objects, required): the bookmarks, in order, each `{level, title, page, top}`
  as `get_outline` returns them. `top` may be left out.
- `out` (string, required): where to write the new PDF.
- `replace_outline` (boolean, default false): replace the outline the document already has. Without
  it, a document that has an outline is refused.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the new PDF.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `entries` (integer): how many bookmarks were written.
- `replaced` (integer): how many bookmarks the document had before. They are gone. 0 when it had
  none.
- `positions_discarded` (integer, sometimes): how many of the replaced bookmarks opened at a spot on
  their page that the new ones lose, because they carry no `top`. Only when there were some. See
  *Replacing an outline that had positions* below.
- `tops_outside_the_page` (array of objects, sometimes): each entry whose `top` is outside its page.
  It is written as asked. Only when there were some. See *`top` — where on the page the bookmark
  lands* below. Each one has:
  - `index` (integer): the entry's position in `entries`, counted from 0.
  - `title` (any): its title, as passed.
  - `top` (number): its `top`, as passed.
  - `page` (any): its page, as passed.
  - `page_height` (number): the page's height, in points.
- `levels_normalised` (array of objects, sometimes): each entry whose level was changed to make an
  outline a PDF can hold. Only when there were some. See *Pages are checked; levels are repaired*
  below. Each one has:
  - `index` (integer): the entry's position in `entries`, counted from 0.
  - `title` (string): its title.
  - `from` (integer): the level passed.
  - `to` (integer): the level written.
- `warnings` (array of strings, sometimes): what was repaired or lost. Only when there is something.

# Reference

## The entry shape, and why it is the one `get_outline` returns

An entry is `{"level": 1, "title": "Introduction", "page": 12}`, optionally with `"top": 84.5`,
and nothing else — an unknown key is an error, not an ignored extra, because an agent writing
`text` instead of `title` from memory would otherwise get an outline of empty rows and a success
report counting them.

`level` is 1 for a top-level heading and 2 for a subsection under the entry above it. `page` is
1-based, and it is the page the bookmark *lands on*, not the page the heading is printed on if
those differ. Order matters: the outline is read top to bottom, and an entry's parent is the
nearest preceding entry with a lower level.

Because the shape is `get_outline`'s, a document's own outline round-trips through this tool
unchanged, and the two compose: read, splice, write.

## `top` — where on the page the bookmark lands

Without it, a bookmark opens at the top of its page. That is fine for a chapter that starts a page
and poor for anything denser: a 23-page agreement in one report carried 104 bookmarks, and 103 of
them shared a page with another — one page held twelve. Every one of those twelve opened at the
same place.

`top` is **how far down the page**, in points, measured from the top of the page — the same
measurement `search` and `get_heading_candidates` report in a `bbox`. So a heading's `bbox[1]`
goes in as-is:

```
for h in get_heading_candidates(path)["candidates"]:
    entries.append({"level": h["level"], "title": h["text"],
                    "page": h["page"], "top": h["bbox"][1]})
```

Four things worth knowing.

**Leaving it out writes exactly what this tool wrote before `top` existed.** Nothing about an
existing caller changes, and a mixed list is fine — each entry is independent.

**There is no `left`.** A bookmark moves the page up and down only; it never scrolls sideways.
A PDF can express a sideways position, and this tool deliberately does not write one.

**A `top` outside the page is written as asked, not refused.** Real documents do this constantly —
51 bookmarks and 232 links across a 123-file corpus name a spot their own page does not contain —
so refusing would break the read-edit-write round trip on documents that already work. The reply
carries `tops_outside_the_page` naming each one, and a warning. A viewer pulls such a spot back
onto the page, so the bookmark opens at the page's edge rather than where you asked.

**A `top` that is not a number is an error and nothing is written**, like a bad `page`.

**One thing to expect on the way back.** A bookmark written *without* a `top` reads back from
`get_outline` with `top: 36.0`, not `null`. That is honest: the PDF layer writes a real position
36 points below the top edge for a bookmark that names only a page, so the file genuinely says 36.

## Replacing an outline that had positions

If the bookmarks you are replacing landed on spots within their pages and your entries carry no
`top`, every one of those positions is lost — the new bookmarks open at the tops of their pages.
The reply says so: `positions_discarded` counts them, with a warning. It is not an error, because
it is sometimes what you meant; it is counted because the old reply said `replaced: 104` and
nothing else, and one report had 85 distinct positions collapse to 1 without a word.

Carrying them through is sending back the key that arrived: `get_outline` returns `top`, so an
entry you are keeping unchanged needs no thought, and one you are renaming keeps its `top` beside
the new title.

## Pages are checked; levels are repaired

The two arguments are treated differently on purpose, and the difference is about what can be
recovered from a mistake.

**A page outside the document is an error and nothing is written.** The PDF layer will not refuse
one: measured against a 6-page document, `page: 99` writes a bookmark to page 6, `page: 0` writes
one to page 1, and `page: -1` writes a bookmark with no destination at all — one that appears in
the sidebar and navigates nowhere. All three report success. There is no way to tell afterwards
that a number was wrong, so it is checked before anything is written.

**A level sequence that a PDF cannot express is repaired.** An outline must begin at level 1 and
may not skip a level, which a contents page derived from indents does not satisfy on its own — one
that opens at the second indent is ordinary. So levels are normalised, relative nesting is kept,
and the reply carries `levels_normalised` listing every entry whose level moved, plus a `warnings`
line. Read it: it is also how a genuine mistake shows up, since a level that jumps from 1 to 4 is
repaired to 2 and named.

## What the write costs, and what it keeps

The page set does not change, so this is the preserving route — the accessibility structure tree,
the Reader Extensions signature (`/Perms`), the `/Names` tree, encryption and permissions all come
through. A restricted published
manual comes back restricted, which is the point: the reason to add navigation to one is to hand
back the same document with bookmarks.

On a document with **no outline**, the write is an incremental append: the original bytes are left
exactly where they are and the new objects go on the end. Measured, +772 bytes on a 40-page file
with the first 16,925 byte-identical.

On a document that **already has** an outline, the file is rewritten instead. That is deliberate.
An append cannot take anything away — the entries being replaced would survive in the revision
underneath, and measured, the old bookmark titles are still readable in the output's bytes. If the
titles you are replacing are the sensitive part, this is the case to know about, and the rewrite is
what makes replacing them mean it.

## Enriching an outline the document already has

If the document has bookmarks, this **refuses** unless you pass `replace_outline: true`. That is
not an obstacle to work around — it is the fork in the road, and the two ways past it are different
operations.

**To enrich** (the usual intent — the document has chapters, you want sections under them):

```
existing = get_outline(path)["entries"]     # [{level, title, page}], the same shape
merged   = ...                              # weave yours in; keeping one is one `+`
set_outline(path, merged, out, replace_outline=True)
```

You send the **whole tree**, not a delta. There is no "insert into" operation, because deciding
where a new entry belongs is a judgement about meaning: whether a derived *Revenue by quarter*
duplicates an existing *Q3 Revenue*, parents it, or sits beside it cannot be settled by rule. That
onus is yours, and this tool will not pretend to take it — it never merges.

**To discard** the existing bookmarks deliberately, pass `replace_outline: true` and send only your
own entries. The reply's `replaced` count tells you how many went.

Where the sub-entries come from is the open part. `get_links` is exact when the document has a
printed contents page, but a document that already ships bookmarks usually does not have one —
the bookmarks *are* its navigation. So call `get_heading_candidates` with the chapter's pages: it
returns the lines set to stand out from the body text, with their styles, and you decide which are
the sections. `extract_text` is not a substitute here — it returns plain strings with no font or
weight, and weight is usually the only thing separating an unnumbered subheading from the body text
around it.

## What it does not do

It **replaces**; it does not merge. An outline is a single tree and interleaving two of them has no
right answer — see above.

It does not **remove** an outline: `entries: []` is refused. An empty list is far more often a
filter that matched nothing than a request to strip a document's navigation, and the destructive
reading of an ambiguous argument is not the one to take. (`replace_outline: true` is the same
principle said the other way: the destructive reading is available, but only when you ask for it.)

It does not write **destination points within a page** (a bookmark to a heading halfway down),
colours, or open/collapsed state. Each entry lands at the top of its page, which is what a
contents-page link resolves to for a reader anyway.
