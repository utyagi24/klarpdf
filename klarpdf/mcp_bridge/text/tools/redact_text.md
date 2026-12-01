# Summary

Destructively remove matching text, verified.

# Description

**Destructively** remove every occurrence of `query` and write a verified copy: the text
is removed, not covered by a black box.

Pass **either** `query` (one string) **or** `queries` (a list) — not both. Use `queries` for
several values in one document: one verified pass, **one** file, no partially-redacted
intermediates.

**Run `search` with the same `query`, `match_case` and `whole_words` first and show the
caller the snippets** — this tool deletes what it finds.

`whole_words` chooses **what the query is**, not just how strictly it matches:

* `true` — **one phrase**, matched whole, neither end inside a longer word.
* `false` (default) — a **list of words**, any matching on its own and each still matching
  inside longer words: "Smith" also matches "Smithsonian", and "regular expression" removes
  every "regular" and every "expression" separately.

**A "word" ends at a space**, so `whole_words: true` cannot see a value inside a longer
unbroken run: `220885-1063303` within `<AccountNumber:220885-1063303>` is not a match, the
tag being one word. For a single token with no spaces — an account number, a reference, an
ID — prefer `whole_words: false`; it cannot over-match a one-word query.

The output is verified by a second engine and by re-running the search; if either fails, or
nothing matched, the output is **deleted** and the call fails.

**Read the reply; do not just check that it succeeded.** `residual_literal`,
`residual_normalized`, `invisible_matches` and `query_terms` each name a way this call can
be correct and still not what you meant, and `warnings` names any that fired.
`residual_normalized: null` means that scan did **not** run — "unchecked", never "clean".

**The full field contract** — `matches` vs `boxes_redacted`, `residual_scope`, the
per-query shape, the text-layer limit — is `klarpdf://docs/redact_text`.

# Parameters

- `path` (string, required): the PDF to redact. It is never changed.
- `out` (string, required): where to write the redacted copy.
- `query` (string or null, default null): the text to remove. Pass this or `queries`, not both.
- `queries` (array of strings or null, default null): several texts to remove in one pass, into one
  file. Pass this or `query`, not both.
- `match_case` (boolean, default false): remove only text whose capital letters match the query.
- `whole_words` (boolean, default false): treat each query as one phrase, with neither end inside a
  longer word. When it is off, each word of a query is removed on its own, even inside longer words.
- `pages` (array of integers or null, default null): the pages to redact, numbered from 1. Leave it
  out for every page.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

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

## The residual fields

* **`residual_literal`** counts **occurrences** — how many times the query still appears
  *literally* in a spelling the `whole_words` setting does not match. `residual_literal_forms`
  breaks that down, one entry per spelling with its own `count` and `pages`, and `warnings` names
  them. It is not automatically a leak — redacting whole-word "Smith" leaves "Smithsonian" and says
  so — but if a named survivor is the value you meant to remove, re-run with `whole_words: false`.
  This is the check that catches the matcher being wrong, so it is the one worth reading. Read the
  integer as "how much is still there" and the forms list as "what it is": on a long document a
  single spelling can account for a dozen occurrences.
* **`residual_normalized`** names spellings of the query still in the file that differ from it only
  in separators — `6073474692031` against a query of `607347469 203 1`, or `08/24/1970` against
  `08-24-1970`, or a number broken by a line wrap. Nothing was deleted for these: whether two
  spellings are one value is a fact about the document that only you have. If they are, redact those
  forms too. Its `count` is occurrences as well, not pages — several variants on one page count
  severally. **An empty list and `null` are different answers.** `[]` means the scan ran and found
  none; `null` means it did not run — a short unpunctuated query like `000000` cannot be checked
  this way, because matching it across separators finds coincidence rather than spellings. A `null`
  says so in `warnings`, and means "unchecked", never "clean".
* **`invisible_matches`** counts removals that were never visible on the page. They are gone, but
  their presence means this document hides data where a reader cannot see it.
* **`query_terms`** breaks the match count down per term when `whole_words` is off and the query has
  several words. If one term did most of the deleting and the phrase itself is rare, `warnings` says
  so — that is the over-redaction signal, and it is the only one you get, because destroyed content
  leaves no trace in the output to check afterwards.

## `matches` and `boxes_redacted` are different numbers and both are right

`matches` is the sum of each query's own hit count, so text that two queries both matched counts
twice; `boxes_redacted` counts the distinct rectangles actually applied to the page. With a single
`query` they are usually equal, which is why the difference only shows up with `queries`. Neither is
"how many identifiers did I remove" — a short query whose match sits inside a longer query's match
produces two real boxes over one piece of text.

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

## What the guarantee excludes

It covers the **text layer**. Text that is part of a scanned image has no text to verify;
`verified_text` will be empty and `cross_engine_verified` tells you whether the second engine ran at
all.
