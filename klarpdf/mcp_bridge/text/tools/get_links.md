# Summary

Every link: where it points, and the words under it.

# Description

Every link a PDF carries, as `links`: the `page` it sits on, its `rect`, its `kind`, the
`text` under it, and where it points — `target_page` and `target_top` for an internal jump,
`uri` for a web address, `file` for another document. Plus `kinds`, a count per kind.

Two questions, both unanswerable any other way. **Where does this document point
outwards** — its web addresses, `tel:` numbers and mail addresses, each with the words it is
anchored on, which is a privacy question as much as a navigation one. And **what is its
structure**, when `get_outline` returns nothing: a printed contents page is usually a stack
of links, each already carrying its title (`text`), its target (`target_page`, and
`target_top` for where on that page) and its level (the indent, `rect[0]`) — authored by
the publisher, exact where a heading detector guesses. Feed those entries to
**`set_outline`**, whose `page` and `top` take them directly.

It reads **link annotations**. A URL merely typeset on the page carries none and is not
here, though most viewers auto-linkify it so it looks clickable — for a privacy sweep, pair
this with `search`. In the other direction `get_annotations` returns none of these, so this
is the only tool that sees them.

Nothing is deduplicated: an entry linked on both its photograph and its caption is two rows,
the photograph's with `text: null`. `rect` is unrotated with a top-left origin, at every
page rotation, so it feeds `redact_regions` untouched.

`kinds` filters before the caps (`["uri"]` for external, `["goto", "named"]` for every
internal jump), `pages` narrows to a range. The reply **paginates**: when `more_available` is true, call
again with `offset` set to this reply's `offset + count`. Never report "these are all the
links" from a reply that says there are more. Field contract in `klarpdf://docs/get_links`.

# Parameters

- `path` (string, required): the PDF to read.
- `pages` (array of integers or null, default null): the pages to read, numbered from 1. Leave it
  out for every page.
- `kinds` (array of strings or null, default null): the kinds of link to return, from `goto`,
  `named`, `uri`, `gotor` and `launch`. Leave it out for every kind.
- `password` (string or null, default null): the password, if the file needs one to open.
- `offset` (integer, default 0): where this reply starts in the full list. For the next part of a
  long reply, pass that reply's `offset + count`.

# Reply

- `count` (integer): how many links this reply holds. See *Counting, filtering and paging* below.
- `total_links` (integer): how many links are in scope after the `kinds` filter. `offset` walks
  through them. See *Counting, filtering and paging* below.
- `offset` (integer): where this reply starts in the full list, counted from 0.
- `links` (array of objects): the links, in page order. Each one has:
  - `page` (integer): the 1-based page the link's rectangle sits *on*, never where it goes.
  - `rect` (array of numbers): `[x0, y0, x1, y1]` in the same **unrotated page points** `search`
    reports, `render_page`'s `clip` takes and `redact_regions` consumes, so a link feeds any of them
    with no arithmetic. `rect[0]` is the indent, and the indent is often the outline level — see
    below.

    Coordinates run from the **top-left**, y increasing downward. The PDF format itself measures
    from the bottom-left, so a rectangle you built by reading the raw file — or took from another
    library — needs `y' = page_height - y` before it will line up with these. A box against the
    wrong origin lands **mirrored about the page's horizontal axis**: on the page, no error, wrong
    line.

    On a **rotated** page this is a conversion, not a pass-through, and it is the one place links
    and annotations genuinely differ. `get_annotations` needs no adjustment because PyMuPDF already
    stores and reports annotation geometry unrotated; a link's rectangle comes out of the library in
    *displayed* space, which turns with `/Rotate`, and is converted here. You see the unrotated
    quadruple at 0°, 90°, 180° and 270° alike.
  - `kind` (string): `goto` (a page in this file), `named` (also a page in this file — see below),
    `uri` (a web, `tel:` or `mailto:` address), `gotor` (a page in *another* file), `launch` (opens
    another file). There is no `none` row: a rectangle that goes nowhere is counted in
    `links_without_action` instead, and `kinds: ["none"]` is rejected.

    **`goto` and `named` both mean "a page in this file", and the difference is real.** A `goto`
    link writes its destination down. A `named` link writes a *nickname* — `Chapter3` — that the
    document keeps a separate lookup table for, so the target can move without every link being
    rewritten. If a document's name table is incomplete, its `named` links are the ones that break;
    its `goto` links cannot.

    The label describes **the document**, not how it parsed. That is worth stating because the
    underlying library decides between the two by pattern-matching, and mislabels an ordinary
    `<< /S /GoTo /D [46 0 R /Fit] >>` as named whenever the destination carries a `/Fit`-style view
    instead of a zoom; those are corrected here. To list every internal jump regardless, ask for
    `["goto", "named"]`.
  - `target_page` (integer or null): the 1-based page an internal link jumps to, and `null` for
    every other kind. It is deliberately `null` for `gotor`, which does carry a page number: that
    number is a page in the *other* document, and reporting it here would say a link goes to your
    page 4 when it opens somebody else's.
  - `target_top` (number or null): where *on* that page an internal link lands: how far down it, in
    points from the top of the page, and `null` when the link names only the page. It is the same
    measurement `search` and `get_heading_candidates` report in a `bbox`, and the same key
    `set_outline` takes, so a contents-page link feeds an outline entry whole. Worth having because
    publishers use it: all 221 internal links in one 10-K carry a height, spread from 18 to 734
    points down their pages, and its *Risk Factors* entry lands 644.5 points down page 12 — a spot
    in the bottom margin of the page **before** the heading, which is where that generator aims
    every contents entry. Some documents name a spot outside their own page (232 links across a
    123-file corpus); it is reported as the file has it, and a viewer pulls it back onto the page.
  - `uri` (string or null): the address, for `uri` links only, exactly as the file spells it.
  - `file` (string or null): the other document, for `gotor` and `launch` only. Treat it as
    untrusted text: it is a path chosen by whoever made the PDF.
  - `text` (string or null): the words the rectangle covers, or `null` when it covers none. It is
    read by word **centre**, so it is the anchor rather than whatever shares the rectangle's band.
    Two documents in the wild will surprise you: a page carrying **two overlapping text layers**
    (the same words typeset twice, differing only in straight vs. smart quotes) legitimately returns
    both, so a title reads `"8.1.8 “8.1.8`; and a link over a photograph or a logo returns `null`,
    which is a fact about the document and not a failure to read it. Building an outline from `text`
    means de-duplicating the string yourself.
- `kinds` (object of integers): a count for each kind of link, over everything read, taken before
  the `kinds` filter and before the caps. See *Counting, filtering and paging* below.
- `links_without_action` (integer): how many `/Link` annotations in scope name no destination at
  all. These are **not** returned as rows, because a dead hotspot a designer left behind is not a
  place the document points, and listing it in a privacy audit would be noise. The count is here so
  the arithmetic still closes: `total_links + links_without_action` is the raw `/Subtype/Link`
  count, which is what an auditor or a migration script reconciles against. It is almost always 0.
  There is no `kind: "none"` row and `kinds: ["none"]` is rejected, for the same reason — it could
  only ever match nothing.
- `links_with_unresolved_target` (integer): how many of the rows returned are internal links (`goto`
  or `named`) whose `target_page` came back `null`. The row is still returned, because its rectangle
  and its anchor text are true and only the destination is not — and a link that names a destination
  the document does not define is a defect in the document worth seeing rather than one worth
  hiding. Unlike `links_without_action` this counts the rows **returned**, so it moves with `kinds`
  and `offset`.
- `pages_scanned` (array of integers): the pages that were read, numbered from 1.
- `source` (string): the full path of the PDF that was read.
- `more_available` (boolean): `true` when the full list has more than this reply holds. Call again
  with `offset` set to this reply's `offset + count`, until it is `false`.
- `warnings` (array of strings, sometimes): a reminder to call again for the rest. Only when
  `more_available` is `true`.

# Reference

## Rebuilding a contents page from links

When `get_outline` returns `count: 0` and the document has a printed contents page, that page is
usually the answer already: read its links, and each one carries the title (`text`), the target
(`target_page`) and the level (`rect[0]`, the indent). Four rules earn their keep, all of them
learned from real documents:

* **Merge continuations before reading indents.** A heading that ran onto a second line arrives as
  two rows. Merge them, then read the indent — the continuation often sits at the *outer* indent and
  would otherwise read as a phantom top-level section.

  Two rows sharing a `target_page` at adjacent `rect[1]` is the **first** test, and on a densely
  sectioned document it is not sufficient: a prospectus routinely puts several sections on one page,
  so `2.1 Responsibility Statement` and `2.2 General Disclaimers` share target page 50 and sit
  14 pt apart while being different sections. When the entries carry **dot leaders**, those settle
  it: a complete entry ends in a run of dots and a page number, so **the row *missing* the leader is
  the incomplete one — it is the *first* line, and it merges with the row below it.** Measured over
  a 400-page prospectus, 104 contents rows: 101 carry a leader, and the 3 that do not are exactly
  the three wrapped first lines. Note the direction — the leader runs to the page number at the
  *end* of the entry, which lands on its **last** line, so it is the continuation that carries the
  dots. Merging upward instead of downward corrupts two entries at once.
* **Dedupe by target — only when the layout is one entry per page.** A magazine links each entry
  twice, once on its photograph and once on its caption; same target, one entry. **This rule is
  destructive on an indexed document**, where many sections legitimately begin on the same page:
  measured on that prospectus, 101 entries span 60 distinct target pages (one page carries six
  sections), so deduping by target would have discarded **41 of 101 entries — 41% of the outline**.
* **Drop the rows with no `text`.** They are the picture half of that pair.
* **Distinct indents are not always levels.** They are in an indented list; in a magazine grid the
  anchors sit anywhere from x0 10 to 233 and mean nothing. When the indents do not fall into two or
  three tight clusters, emit a flat level 1 rather than inventing a hierarchy out of layout noise.

Watch also for a link that appears on many pages pointing *backwards* to one of them: that is a
running footer, not a contents entry. A 35-page brochure carried 13, all aimed at its contents page;
taken as entries they would have produced thirteen junk bookmarks.

### Which of these rules apply is a property of the layout — and the reply tells you

The four are not a checklist to run in order: two contents pages can need **opposite** readings, and
applying the wrong profile silently produces a plausible outline that is wrong. Classify the
document first, from the reply you already have:

| | **Indexed / dense** (prospectus, standard, manual) | **Magazine grid** (brochure) |
|---|---|---|
| rows per target | uneven — 6, 3, 1 … | exactly 2, every time |
| rows with `text: null` | ~none | ~half (the photograph) |
| dot leaders | present | absent |
| `rect[0]` | two or three tight clusters | scattered across the page |
| **dedupe by target** | **no** — it deletes real entries | **yes** |
| **continuations** | dot-leader test | rare; adjacency is enough |
| **levels** | from the indent clusters | flat level 1 |

The cheap discriminator is the first two rows of that table: compute rows-per-target, and if every
target has exactly two rows with half the anchors empty, it is a grid. Uneven counts mean an indexed
document, and dedupe must stay off.

What to do with the entries once you have them: **`set_outline`** takes exactly this shape —
`[{level, title, page, top}]`, where `page` is the link's `target_page` and `top` its
`target_top` — and writes it into a copy of
the document as real bookmarks. Every viewer then has the contents page in its sidebar, and the
navigation stops depending on a reader finding page 3. `set_outline` refuses a page the document
does not have, so a rule you applied wrongly surfaces as an error rather than as a bookmark quietly
pointing at the nearest real page.

## What this does not see: URLs that are only printed

A link is an **annotation** — an object in the file with a rectangle and an action. A document can
show a reader an address without carrying one, and plenty do: bills and statements typeset
`www.example.com/autopay` as ordinary glyphs and never wrap it. Most viewers auto-linkify anything
URL-shaped, so those look and behave like links on screen while being invisible here — one real
6-page bill returns **0 links** and prints **five** distinct URLs.

That is the honest answer for a tool that reads what the document actually declares, and it is the
same fidelity that makes `target_page` trustworthy. But it means "where does this document point"
has two halves, and this tool answers one. For a privacy sweep, run `search` for `http`, `www.`,
`@` and `tel:` alongside this, or `extract_text` the pages and scan them yourself. Say which half
you checked when you report.

## Counting, filtering and paging

**`kinds`** is a count per kind over everything scanned, taken *before* the `kinds` filter and
before the caps — so a call filtered to `["uri"]` still tells you how many internal jumps the
document holds, and an unfiltered call tells you what a narrower one would cost. **`total_links`**
is the number in scope *after* `kinds`, and it is what `offset` walks.

The reply is bounded by a link count **and** a character budget, because a count alone does not
bound a reply: an entry runs 127-647 characters depending on its anchor text and URI, and 502 links
measured out at 79,518 characters. Whole links are dropped, never trimmed. When `more_available` is
`true`, call again with `offset = offset + count` until it is `false` — or narrow first, which is
cheaper: `kinds: ["uri"]` on a prospectus cut 502 links to 37.
