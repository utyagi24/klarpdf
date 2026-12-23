# Summary

Destructively remove matching text, verified.

# Description

**Destructively** remove every occurrence of `query` and write a verified copy: the text
is removed, not covered by a black box.

Pass **either** `query` (one string) **or** `queries` (a list) — not both. Use `queries` for
several values in one document: one verified pass, **one** file, no partially-redacted
intermediates.

**Run `search` with the same `query`, `match_case` and `whole_words` first and show the
caller the snippets** — this tool deletes what it finds. It leaves a hit labelled `Comment`:
delete that mark with `edit_annotations`.

A query of several words is **one phrase**: "John Smith" removes the two words together, not
every "John" and every "Smith". To remove each word wherever it appears, pass them as
`queries`.

`whole_words` says whether a match may start or end inside a longer word:

* `true` — it may not.
* `false` (default) — it may: "Smith" also matches inside "Smithsonian", and leaves "sonian".

**A word is letters, digits and underscores together**, so `whole_words: true` finds `4471`
in `<Ref:4471-old>`, and misses it in `ID4471` and `invoice_4471`. For an account number, a
reference or an ID, prefer `whole_words: false`.

The output is verified by a second engine and by re-running the search; if either fails, or
nothing matched, the output is **deleted** and the call fails.

**Read the reply; do not just check that it succeeded.** `residual_literal`,
`residual_normalized`, `invisible_matches` and `partial_word_matches` each name a way this
call can be correct and still not what you meant, and `warnings` names any that fired.
`residual_normalized: null` means that scan did **not** run — "unchecked", never "clean".

**The full field contract** — `matches` vs `boxes_redacted`, `residual_scope`, the
per-query shape, the text-layer limit — is `klarpdf://docs/redact_text`.

# Parameters

- `path` (string, required): the PDF to redact. It is never changed.
- `out` (string, required): where to write the redacted copy.
- `query` (string or null, default null): the text to remove. Several words are one phrase. Pass
  this or `queries`, not both.
- `queries` (array of strings or null, default null): several texts to remove in one pass, into one
  file. Pass this or `query`, not both.
- `match_case` (boolean, default false): remove only text whose capital letters match the query.
- `whole_words` (boolean, default false): remove only matches with neither end inside a longer word.
- `pages` (array of integers or null, default null): the pages to redact, numbered from 1. Leave it
  out for every page.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the redacted copy.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `verified_text` (object of arrays of strings): for each page that had boxes, the text the boxes
  covered, now checked to be gone. The page number is the key, as text. It is empty for a scanned
  page, which has no text to check. See *What the verification actually proves* below.
- `verified_with` (array of strings): the engines that checked the output: PyMuPDF, and Poppler when
  it is installed.
- `cross_engine_verified` (boolean): `true` when Poppler, a second engine, also checked the output.
- `verification_note` (string): what the check covered, in a sentence.
- `matches` (integer): how many matches the queries had, added up over the queries. See *`matches`
  and `boxes_redacted` are different numbers and both are right* below.
- `boxes_redacted` (integer): how many rectangles were removed from the pages.
- `pages_redacted` (array of integers): the pages where boxes landed, numbered from 1.
- `residual_scope` (array of integers): the pages the residual scans read: every page, unless the
  call set `pages`. See *`residual_scope` names the pages the residual scans read* below.
- `query` (string, sometimes): the query, as passed. Only when the call passed `query`. The fields
  from here to `partial_word_matches` are its results. With `queries`, each entry of `queries` holds
  them instead.
- `residual_matches` (integer, sometimes): how many matches of the query the output still has. It is
  always 0, because a match left in the output fails the call. Only when the call passed `query`.
- `residual_literal` (integer, sometimes): counts **occurrences** — how many times the query still
  appears *literally* in a spelling the `whole_words` setting does not match.
  `residual_literal_forms` breaks that down, one entry per spelling with its own `count` and
  `pages`, and `warnings` names them. It is not automatically a leak — redacting whole-word "Smith"
  leaves "Smithsonian" and says so — but if a named survivor is the value you meant to remove,
  re-run with `whole_words: false`. This is the check that catches the matcher being wrong, so it is
  the one worth reading. Read the integer as "how much is still there" and the forms list as "what
  it is": on a long document a single spelling can account for a dozen occurrences. Only when the
  call passed `query`.
- `residual_literal_forms` (array of objects, sometimes): one entry for each spelling
  `residual_literal` counts. Only when there are some. Each one has:
  - `as_written` (string): the spelling, as the file has it.
  - `count` (integer): how many times it appears.
  - `pages` (array of integers): the pages it is on, numbered from 1.
- `residual_normalized` (array of objects or null, sometimes): names spellings of the query still in
  the file that differ from it only in separators — `6073474692031` against a query of
  `607347469 203 1`, or `08/24/1970` against `08-24-1970`, or a number broken by a line wrap.
  Nothing was deleted for these: whether two spellings are one value is a fact about the document
  that only you have. If they are, redact those forms too. Its `count` is occurrences as well, not
  pages — several variants on one page count severally. **An empty list and `null` are different
  answers.** `[]` means the scan ran and found none; `null` means it did not run — a short
  unpunctuated query like `000000` cannot be checked this way, because matching it across separators
  finds coincidence rather than spellings. A `null` says so in `warnings`, and means "unchecked",
  never "clean". Only when the call passed `query`. Each one has:
  - `as_written` (string): the spelling, as the file has it.
  - `count` (integer): how many times it appears.
  - `pages` (array of integers): the pages it is on, numbered from 1.
- `partial_word_matches` (array of objects, sometimes): each place the query matched inside a longer
  word, damaging text that was never queried. A phrase can do so at either end: "fast car" in
  "superfast cars" leaves "super s". Only when `whole_words` is off and it happened. Each one has:
  - `term` (string): the query.
  - `inside` (string): the longer word it matched inside. For a phrase, all the words it touched.
  - `leaves` (string): what is left of `inside` now.
  - `pages` (array of integers): the pages, numbered from 1.
  - `count` (integer): how many times it happened.
- `queries` (array of objects, sometimes): one entry for each query, when the call passed `queries`.
  Each holds that query's own results, as the fields from `query` to `partial_word_matches` do for a
  single `query`. See *Per-query reporting* below. Each one has:
  - `query` (string): the query.
  - `matches` (integer): how many matches it had.
  - `residual_matches` (integer): as `residual_matches` above, for this query.
  - `residual_literal` (integer): as `residual_literal` above, for this query.
  - `residual_literal_forms` (array of objects, sometimes): as `residual_literal_forms` above, for
    this query. Only when there are some. Each one has:
    - `as_written` (string): as above.
    - `count` (integer): as above.
    - `pages` (array of integers): as above.
  - `residual_normalized` (array of objects or null): as `residual_normalized` above, for this
    query. Each one has:
    - `as_written` (string): as above.
    - `count` (integer): as above.
    - `pages` (array of integers): as above.
  - `partial_word_matches` (array of objects, sometimes): as `partial_word_matches` above, for this
    query. Only when it happened. Each one has:
    - `term` (string): as above.
    - `inside` (string): as above.
    - `leaves` (string): as above.
    - `pages` (array of integers): as above.
    - `count` (integer): as above.
- `invisible_matches` (integer, sometimes): counts removals that a reader could not see, or not all
  of: outside the part a viewer shows, cut off on the page, or drawn so nothing shows. `warnings`
  says which, and which were partly shown. They are gone, but their presence means this document
  hides data where a reader cannot see it. Only when there were some.
- `images_recoded` (array of objects, sometimes): each image under a box that had to be stored
  again, losslessly. It can make the file larger. Only when it happened. See *When the output is
  larger than the input* below. Each one has:
  - `page` (integer): the page, numbered from 1.
  - `from` (string): how the image was stored before, as a PDF filter name such as `DCTDecode`.
  - `to` (string): how it is stored now, such as `FlateDecode`.
  - `bytes_before` (integer): the image's size before, in bytes.
  - `bytes_after` (integer): its size now, in bytes.
- `warnings` (array of strings, sometimes): what you should read before using the output: survivors,
  over-redaction, checks that did not run, hidden text, a larger file. Only when there is something.
  Relay them.

# Reference

## Why one pass beats chained calls

`queries` removes several values in a single verified pass and writes one file. Chaining separate
calls leaves an intermediate file per step, each a partially-redacted copy still holding the live
values you have not got to yet, and every one of them is yours to remember and delete. One pass
also removes an ordering trap: chained calls had to run the longest query first, or a shorter one
ate part of a longer match and left fragments behind. Each query is verified separately and to the
same standard.

## What the verification actually proves

The written file is checked twice: that the redacted regions really lost their text (PyMuPDF, plus
Poppler when installed — a different engine from the one that did the removing), and that
re-running this same search against the output finds zero remaining matches in the pages redacted.
If either check fails the output is deleted and the call fails, so a path coming back always points
at a file where the query no longer matches. `residual_matches` reports the count that was verified.

## `matches` and `boxes_redacted` are different numbers and both are right

`matches` is the sum of each query's own hit count, so text that two queries both matched counts
twice; `boxes_redacted` counts the distinct rectangles actually applied to the page. With a single
`query` they are usually equal, which is why the difference only shows up with `queries`. Neither is
"how many identifiers did I remove" — a short query whose match sits inside a longer query's match
produces two real boxes over one piece of text.

## Characters that match each other

They are the same as for `search`. Accents make no difference, so `resume` also removes `résumé`. A straight
quote matches a curly one, and a hyphen matches the dash of `2024–2029`.

## A phrase over a line break or a page break

A phrase that wraps onto the next line is removed whole. So is a word split by a hyphen: `auto-` and
`mobile` on two lines match both `automobile` and `auto-mobile`. A phrase that starts at the bottom of
one page and ends at the top of the next is not found, and no check reports it: each page is searched
on its own. Remove the two parts with `queries` or `redact_regions`.

## Words a tag gives screen readers

A tag can give screen readers other words than the page draws, such as `Doctor` for a drawn `Dr.`. A
match in those words removes what the page draws in their place, and the words. For a tag over a drawing,
a signature for example, and for a tag that holds other tags, the words cannot be removed. The call then
fails, and says so.

## `residual_scope` names the pages the residual scans read

It is every page unless you passed `pages`, in which case the scans — like the redaction — cover
only those, and `residual_literal` / `residual_normalized` describe that slice rather than the
document. A warning says so. It is not the same as `pages_redacted`, which lists only where boxes
landed and is a smaller set.

## Per-query reporting

With `queries`, each field above is reported per query inside `queries`, alongside that query's own
`matches`, rather than at the top level — six queries' counts flattened into one set would report
the last one's results as the whole call's. A query that matches nothing does **not** fail the call
when another matched: it comes back as `matches: 0` with a warning, because failing would delete an
output that correctly removed the others.

## When the output is larger than the input

Redacting text that sits **on top of an image** means erasing pixels inside that image, which means
decoding it. Re-compressing lossily would degrade exactly the area being redacted, so the image is
stored losslessly instead — and a photograph held losslessly is far larger than the same photograph
as JPEG. A redaction touching a handful of images can therefore multiply the file size.

`images_recoded` lists each one (`page`, `from`, `to`, `bytes_before`, `bytes_after`) and a warning
states the total change. `from` and `to` are the **PDF filter names** the output actually carries —
typically `DCTDecode` (JPEG) to `FlateDecode` — and the byte counts are the embedded stream
lengths, so they reconcile against the file itself rather than a re-encoded copy of it.

Nothing is duplicated and no untouched page is altered; only placements a
redaction box actually overlaps are re-encoded, so a page that draws the same image twice keeps the
untouched copy in its original encoding.

## Text the reader cannot see

`redact_text` finds and removes text the page does not show: outside the part of the page a viewer
shows, cut off on the page, or drawn with no visible ink. `search` leaves out text that is wholly
outside or cut off, so the reply can count more matches than `search` gave. Each box is black, as
for any redaction. For text that is cut off or has no visible ink, the box shows on the page where
nothing showed before. For text outside the part a viewer shows, it falls outside what a viewer
shows. `warnings` says how many occurrences could not be seen, why, and which were partly shown.

## What the guarantee excludes

It does not cover the text of comments. A sticky note, or the note on a highlight, is not on the page, so
this tool leaves it and does not say so. `search` finds it and labels it `Comment`. Delete the mark that holds
it with `edit_annotations`.

It covers the **text layer**. Text that is part of a scanned image has no text to verify;
`verified_text` will be empty and `cross_engine_verified` tells you whether the second engine ran at
all.
