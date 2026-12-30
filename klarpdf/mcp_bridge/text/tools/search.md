# Summary

Find text; returns pages, snippets and boxes.

# Description

Find text across the whole document. Returns a `count` and `hits` — one entry per
occurrence with `page`, a `snippet` of the surrounding text, and `boxes`, the rectangles it
occupies in page points.

Use this to locate content before extracting it, and to check what a phrase matches before
acting on it: the snippet tells you a search for "Smith" also caught "Smithsonian". To redact,
use `mark_text`: it searches the same way, and also in places this tool does not look.

The query is one phrase: its words together, in order. "fast car" does not match "fast" or
"car" alone. With `whole_words` off (the default), either end may sit inside a longer word:
"superfast cars" matches too. With it on, neither may. `match_case` keeps the hits with the
same capitals.

**A word is letters, digits and underscores together.** Anything else ends it, so with
`whole_words: true`, `4471` matches in `<Ref:4471-old>`, and not in `ID4471` or `id_4471`.
For an ID, `whole_words: false` is usually right.

A word split by a hyphen at a line's end is found with the hyphen and without it. Words a
tag gives screen readers are searched too, so a snippet may not hold the query.

Each hit has `labels`: none for ordinary text the reader sees. `Hidden text`, `Covered text`
and `Partly cut off` do not show, or not all of them, though other programs read them. Tell
the user, because sensitive values hide there. `Comment`, `Text box`, `Stamp`, `Form field`
and `Screen-reader text` say where else a hit is. Text wholly cut off or outside the page is
not found. `mark_text` reports it.

`boxes` is normally one rectangle. A phrase that wraps a line break occupies one on
**each** line, and all of them come back under the one hit, so `count` counts occurrences
rather than fragments. A hit can go into `mark_regions` or `annotate` just as it is.
`klarpdf://docs/search` has the details.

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
    *Feeding hits straight to `mark_regions`* below.
  - `labels` (array of strings): where the match is, when it is not ordinary text the reader sees:
    `Hidden text`, `Covered text`, `Partly cut off`, `Screen-reader text`, `Comment`, `Text box`,
    `Stamp` or `Form field`. Empty for ordinary text. See *What each label means* below.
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

## Feeding hits straight to `mark_regions`

`boxes` is normally a single rectangle. A phrase that wraps a line break occupies one on **each**
line, the way a find bar highlights a wrapped match, and all of them come back under the one hit —
so `count` counts occurrences, not fragments. Mark every box of a hit: with only the first, the tail
of the phrase stays legible. Passing the whole hit to `mark_regions`, just as it is, does that for you.

## What each label means

`search` finds what the app's find bar finds, and gives a match the same labels.

Three labels say the reader cannot see the words, or not all of them. Other programs still read them: copy
and paste, an indexer, another PDF library. `render_page` does not show them.

- `Hidden text`: nothing shows where the words are drawn: white on white, transparent, too small to see. The
  text layer of a scan has no label, because the reader sees the same words in the picture.
- `Covered text`: a box, a picture or a mark drawn over the words hides them. A black box over words that are
  still in the file is a redaction done wrong.
- `Partly cut off`: part of the match shows, and the page cuts off the rest. A table cell narrower than its
  words is the usual case: the page shows `sh equivalents` and the file holds `Cash equivalents`.

The others say what the match is in:

- `Comment`: the text of a sticky note, or of a note on a highlight or another mark. The page does not show
  it. Its boxes are the note's icon, or the words the mark is on. `mark_text` puts no mark on it, and reports
  it. To remove only the comment, delete it with `edit_annotations`. A region on its boxes removes the
  comment and all else that is under it.
- `Text box`, `Stamp`, `Form field`: words that a mark or a field draws, and not the page. The reader sees them,
  unless the hit has one of the three labels above too.
- `Screen-reader text`: words a tag gives in place of what the page draws. See the next part.

A hit can have more than one label. What it is in comes first: a covered word in a stamp has `Stamp` and then
`Covered text`.

**Text wholly cut off or outside the page is not found here**, and neither is text in a layer that is off.
`mark_text` reports both, because they stay in the file. `extract_text` lists the first in `hidden_text`,
apart from the page's `text`.

Redacting text that does not show leaves a black shape where it was, as every redaction does. So a shape shows
on the page where nothing showed before.

## Words a tag gives screen readers

A tag can give screen readers other words than the page draws: `Doctor` for a drawn `Dr.`, or
`Signed: John Smith` for a signature drawn as a line. `search` finds the drawn letters and the tag's
words, also where a match runs from one into the other: `Once` for a capital O drawn as a picture and
the letters after it. A hit in the tag's words covers what the page draws in their place, and its
`snippet` is the line as the page shows it, so it does not hold the query. A place that matches both
ways is one hit.

## A word printed twice

Some programs print a word, and then print it again a little to the side, so that it looks bold. The reader sees one
word, so it is one hit, and its boxes cover both prints.

## Characters that match each other

Accents make no difference: `Jose` finds `José`, and `José` finds `Jose`. A straight quote and a curly one
match. A hyphen finds the dash of `2024–2029` and a minus sign. A heading with its letters spaced out, such as
`S T A T E M E N T`, is found by `statement`. A word that starts with a letter several lines tall is found whole, and
the hit has a box for the large letter and one for the rest. All of this holds with `match_case` on too, except that
the capitals must then match. The `snippet` keeps the characters of the page. A letter that only looks like another one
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
