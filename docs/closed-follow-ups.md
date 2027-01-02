# Closed follow-ups

Follow-ups that need nothing more: decided, rejected, fixed, or turned into a milestone or an issue.
Each keeps its reason, so that a settled question is not argued again. They moved here from
`PROGRESS.md` §Open follow-ups on 2026-11-29. Add a newly closed follow-up at the top. The entries
below keep the order and the wording they had in `PROGRESS.md`: a mention of a roadmap "above"
means `PROGRESS.md` §Roadmap items.

- **Should Sanitize pass over dots that lie on dots of the same shape?** (M248, 2027-01-01) — no. The owner chose a limit instead, on
  2027-01-01: a page that needs more than 1,000 drawings is not looked through for covered shapes, and KlarPDF says so. It becomes
  [M249](milestones/M249.md). The idea is in a comment on [#749](https://github.com/utyagi24/klarpdf/issues/749), and was not tried.
- **Should a link that does something other than go to a page or an address stay when its page is moved?** (M239.2,
  2026-12-31) — no change (the owner, the same day). **Do not report it again.** A link can turn a layer on or off, run a
  script, hide a field or empty a form. When pages are moved, copied, deleted or added, and the document is saved, such a link
  is gone. Its words stay on the page. A button that does the same things stays. Links to pages, to web addresses and to other
  PDFs stay too. A link that opens another kind of file, such as a Word document, is written as a link to a PDF. It is rare:
  the 473 real PDFs of [M239](milestones/M239.md) have 10,265 links. None is of the lost kinds, and 6 open a file.
- **The Save As window fills the whole screen, and cannot be moved or made smaller** (the owner, 2026-12-31, M240.1) — nothing
  to change. The window was maximized. Windows remembers that for each program, and gives this window no button to undo it. A
  double click on its title bar makes it small again, and Windows remembers that too. Windows keeps it in the registry, under
  `CurrentVersion\Explorer\ComDlg32\CIDSizeMRU`: the last number for the program is -1 when the window is maximized, and 0 when
  not. On Windows, KlarPDF was started maximized, without a file, and with its own window maximized. The window opened at its
  normal size each time. How it became maximized on the owner's laptop is not known.
- **Links and bookmarks in the second copy of a page or a file** ([#514](https://github.com/utyagi24/klarpdf/issues/514),
  [#551](https://github.com/utyagi24/klarpdf/issues/551)) — decided on 2026-12-31 (the owner): this is how KlarPDF works, and
  not a defect. **Do not report it again.** A link or a bookmark goes to its page. If that page is in the document more than
  once, it goes to the first one, also from a copied page and in a file that is added to itself. If the page is not in the
  document, the link or the bookmark is removed, also when one page is copied to another file. The owner asked for "one
  consistent rule" and did not want to "overengineer it". Links that stay within each copy would need a second rule. Examples:
  [M239](milestones/M239.md) §5.
- **Should Sanitize be a panel beside the page, like Find and Redact?** (M219.5, 2026-12-31) — yes (the owner, the same day):
  a panel that locks nothing, and notices changes. It becomes M219.6, `docs/milestones/M219.md`.
- **Should every question lock only its own document?** (M219.5, 2026-12-31) — yes (the owner, the same day). Became M240,
  `docs/milestones/M240.md`.
- **Should the bridge remember what `sanitize` found, too?** (M219.4, 2026-12-31) — no (the owner, the same day): "bridge is
  stateless". The second call reads the pages again.
- **What should Sanitize do with a form field whose answer cannot be seen?** (M219.2, 2026-12-31) — decided the same day (the
  owner): it is listed as Hidden text, and only the answer goes. The field stays, and is empty. `docs/milestones/M219.md`
  §M219.2.
- **The Flattened PDF export drops the file's password and limits** (M111, 2026-08-21) — it keeps them since M202.1
  ([#539](https://github.com/utyagi24/klarpdf/issues/539)). Checked again on 2026-12-27, in the core and in the bridge.
  `tests/test_lock_kept.py` has a test for it, and FLATTEN-13 is its case.
- **`redact_text`'s warning names one word per page** (TC-051, note 1, 2026-12-06) — the tool and its warning are gone
  since M217.3, 2026-12-27. `mark_text` lists every match with its page and its label, such as `Covered text`.
- **TC-050's first note: a thin black strip where text outside the page was removed** (2026-12-06) — cannot happen since
  M217.3, 2026-12-27. Text wholly outside the visible page gets no mark. It is a report.
- **A thin white edge around a redaction's black bar** (the owner, 2026-12-26) — not built. On a black page the bar does
  not show. The owner wanted the edge only if it was neither risky nor complex. The simple way covers part of the text
  beside 12% of the bars, and 0.9% of words are on dark ground. `docs/milestones/M215.md` §M215.7.
- **Words that another tool's redaction mark asks for** (M215.4, 2026-12-25) — printed since M215.7, the same day (the
  owner). Such a mark can hold words for the bar, such as "Exemption 6". `docs/milestones/M215.md`.
- **`get_form_fields` does not say that a field is hidden** (M227.3, 2026-12-25) — it does since M227.5, 2026-12-26 (the
  owner: "lets do this if it is a small change"). `docs/milestones/M227.md`.
- **Find misses most words where a page draws its letters out of order** (M214.4, 2026-12-24) — became
  [#629](https://github.com/utyagi24/klarpdf/issues/629) the same day. The session that works on M224 takes it (the
  owner).
- **`extract_text` gives a word printed twice two times** (M224.2, 2026-12-24) — decided the same day (the owner):
  "extract_text should return what copying and pasting manually from the document would return." The rule is in
  `docs/redaction-scope.md`. The places where the two differ are
  [#626](https://github.com/utyagi24/klarpdf/issues/626).
- **Redacting a line that is printed twice can be refused** (M224.2, 2026-12-24) — part of M217 since the same day (the
  owner agreed that it belongs to the redaction roadmap). M217 replaces the check that refuses it.
  `docs/milestones/M217.md`.
- **Nothing reads the document's note that it has changed** (M222, 2026-12-23) — removed as M223 the same day (the
  owner). The app asks the undo stack, which is also right after a save and an undo, where the note was wrong.
  `docs/milestones/M223.md`.
- **Functional tests in CI, and the unit tests they repeat** (M212, 2026-12-22) — became M222 on
  2026-12-23. They run on every pull request and on every push to `main`, on Linux and on Windows. A
  failure blocks the merge. The unit tests they repeat are removed. `docs/milestones/M222.md`.
- **A typo unticks Hidden text** (the owner's retest TC-054, note 2, 2026-12-09) — closed by M213.3 on
  2026-12-23. The find bar has no Hidden text box any more: hidden text is always found, and labelled.
  `docs/milestones/M213.md`.
- **What the app calls dark text on a dark ground** (noticed 2026-12-06, while building M201) — closed by
  M213.3 on 2026-12-23. The label is "Hidden text", and the row's tooltip says that the text has the
  colour of what is behind it. `docs/milestones/M213.md`.
- **When the cases run by hand are run** (M212, 2026-12-22) — decided the same day: they are
  advisory. The owner: "We cannot reliably track "by hand" runs after every change. So it can remain
  advisory." Nothing requires a person to run one after a change. The run lists them.
  `docs/milestones/M212.md`, decision 15.
- **Search and redaction against the scope table** (the owner, 2026-12-17) — decided on 2026-12-22.
  The open search and redaction PRs #570 and #581, and the plan for functional tests #593 (M212),
  were archived: closed without being merged, their branches kept. The code is written fresh, and
  what they found is kept in `CLAUDE.md`'s gotchas and `docs/why-the-rules.md` §Layers that are off
  and §Replacement text. M209 is Replaced. The roadmap M213–M219 builds the table; #564 and #579,
  the issues #570 and #581 were for, are in it, with their Expected rewritten to the table. M212
  comes back, built first: it makes functional tests part of how every milestone is built, and each
  milestone starts with its own cases. `docs/milestones/M213.md`.
- **Ticking a find option goes back to match 1** (TC-054, note 3, 2026-12-09) — built as M206.1
  (owner, 2026-12-19: fix it "only if its not a big change"). The match the reader is on stays
  current when it is still found. `docs/milestones/M206.md`.
- **Whole words, with a space at the end of the query, misses some matches** — left as it is (owner,
  2026-12-19). With Whole words on, "fast car " does not find "fast car,", because the space has to
  match too. With Whole words off, the spaces are dropped. `docs/milestones/M211.md` §Left as it is.
- **The over-redaction guard covers the query-split case only, not a single term matching inside a
  longer word** — built in M107 (`docs/milestones/M107.md`), which reports such a match in
  `partial_word_matches`. M211 made a query of several words one phrase, so a query is no longer
  split, and the guard for that case went with it (`docs/milestones/M211.md`).
- **TC-056 note 2: after the file is read again, the reopened find bar has no current match** —
  kept (owner, 2026-12-10). It searches again as after any edit that changes the matches (#553),
  so the view stays where the reader is and Next starts from the page in view. `main` jumped to the
  first match. `docs/milestones/M205.md` §M205.4.
- **TC-056 note 3: List All does not come back when the find bar reopens** — left as it is
  (owner, 2026-12-10). Older than M205, and deliberate: a test checks that reopening starts without
  the list.
- **TC-056 note 6: a search test sometimes fails on Windows** — became
  [#566](https://github.com/utyagi24/klarpdf/issues/566) (owner, 2026-12-10).
- **TC-056 note 7: the dead-code test does not run on Windows** — left as it is (owner,
  2026-12-10). The Windows `.venv` lacks `vulture`, and CI runs the test on Linux.
- **Rows found after Select None arrive ticked** — decided (owner, 2026-12-10), after the owner's
  black-box test TC-056 P1 marked 22,060 matches when the reader had clicked Select None during the
  search: Select All and Select None are greyed out until the search ends, and Mark for Redaction
  is greyed out while no row is ticked. Built in M205.3, `docs/milestones/M205.md`.
- **TC-055 note 3: text in a layer that is switched off is not found by search** — became
  [#564](https://github.com/utyagi24/klarpdf/issues/564) (owner, 2026-12-10). pypdf reads such
  text, so a redaction leaves it in the file.
- **TC-055 note 2: a page with `/UserUnit 10` takes 14 s and 2.4 GB to search** — not recorded as
  an issue (owner, 2026-12-10): such pages are too rare to matter. Measured on `main` (61f81ce): a
  page 144,000 points square, 14.0 s and 2,414 MB for two matches. Older than M205.
- **A search is still one uninterruptible pass over every page** — became M205.3 (owner,
  2026-12-09), when #558 found Find and Redact slow and freezing the window. The search will read
  one page at a time on the window's own thread, as this follow-up proposed. Its rejection of a cap
  on the number of matches is kept in `docs/milestones/M205.md`.
- **Should the app say when pages lose their file's limits?** — no (owner, 2026-12-07): "We dont
  need to show warning in the app when pages lose only their limits." Raised by the owner's
  black-box test TC-052, note B: the app says nothing when pages from a file that opens freely but
  has limits are saved without them, while `merge` warns about the same thing. The app's message
  stays for pages that lose a password. `docs/milestones/M202.md` §Pages from other files.
- **Say when pages lose their file's protection?** — yes (owner, 2026-12-07: "Yes to both"),
  built in M202.1. The app says so when pages from a file that needs a password go into one that
  does not, and `merge`'s reply warns when a later file's limits are not kept. Raised by the
  owner's black-box test TC-052, note 1. `docs/milestones/M202.md` §Pages from other files.
- **Should `merge` take passwords?** — no (owner, 2026-12-07): "on second thoughts I think we
  should not support password protected files to merge using bridge. User needs to bring files
  which could open password free." Raised while building M202.1, when `merge`'s advice to make an
  unlocked copy with `extract_pages` stopped working. Its error now says to remove the password in
  the app first. The owner's other decisions of the same day are in `docs/milestones/M202.md`.
- **TC-049 N1: a match partly drawn in white is reported as wholly hidden** — became
  [#536](https://github.com/utyagi24/klarpdf/issues/536) (owner, 2026-12-04).
- **TC-049 N3: clearing the find box with Whole words or Match case ticked raises an error** —
  became [#537](https://github.com/utyagi24/klarpdf/issues/537) (owner, 2026-12-04).
- **TC-048 N6: removing text the page did not show leaves a black box** — left as it is (owner,
  2026-12-04). For text that is cut off or has no visible ink, the box shows on the page where
  nothing showed before. The owner chose to keep it: the page shows where something was removed,
  as it always has for white-on-white text. `search`'s and `redact_text`'s text say so (M200).
- **TC-048 N2: `search` says text under an opaque box or a picture is visible** — became
  [#533](https://github.com/utyagi24/klarpdf/issues/533) (owner, 2026-12-04).
- **TC-048 N3: a redacted copy of a locked file no longer accepts its owner password** — became
  [#534](https://github.com/utyagi24/klarpdf/issues/534) (owner, 2026-12-04).
- **`get_info` counts only the text a page shows** (written down in M200's PR, confirmed by TC-048
  N4) — became [#535](https://github.com/utyagi24/klarpdf/issues/535) (owner, 2026-12-04).

- **TC-047 N1: one `set_outline` reply counts an entry two ways** — left as it is (owner,
  2026-12-04). The warning about a `top` outside its page says "entry 2", counted from 1 since
  M199 (#527), and `tops_outside_the_page` gives the same entry `index: 1`. The tool's text says
  `index` counts from 0, so changing it would break a caller who followed the text. Each item
  also carries the entry's title.
- **TC-047 N2: a list item that is not an object gets the MCP library's message** — left as it is
  (owner, 2026-12-04). `entries.1 … Input should be a valid dictionary` counts from 0 and is
  written for programmers, in every tool that takes a list. The library checks the arguments
  before KlarPDF's own checks run. Rewriting its messages would be a larger change for a rare
  mistake, and an agent can read the message as it is.
- **TC-046 N1: `redact_regions` accepts `color` on a region written by hand, and ignores it** —
  left as it is (owner, 2026-12-04). `get_annotations`' text says its entries go into
  `redact_regions` whole, and an entry has `color`, `note`, `type` and `id`. So a region accepts
  those keys (M199, #524). Refusing them on a hand-written region would mean telling it apart from
  an entry. Nothing is lost: the box is redacted as asked.
- **TC-045 N1: `fill_form` with no values writes an unchanged copy** — left as it is (owner,
  2026-12-04). The reply says `filled: []`, which is true, so it misleads nobody. The empty lists
  refused in M199 (#503, #521) gave a reply that looked like success.
- **TC-045 N3: `split` with `"3-1"` gives pages 1, 2 and 3 in that order** — left as it is
  (owner, 2026-12-04). The part holds the pages asked for; only their order differs from the
  range as written. `split` reads ranges with the reader the app's page-range boxes use, which
  takes a backward range as the same span on purpose (`klarpdf/util/page_range.py`).
- **TC-045 N6: `merge` gives no warning when a file asks not to have its pages put into another
  document** — left as it is (owner, 2026-12-04). The bridge's instructions already tell agents
  that a tool that moves pages does not keep a file's protection. The file's request is advice
  that only its own encryption enforces.

- **TC-044: `split` names a part `…-p4-.pdf` for the range `"4-"`** — kept as it is (2026-12-03).
  A part's file name repeats the range as it was given, with spaces taken out and commas turned
  into underscores (`split` in `klarpdf/mcp_bridge/transforms.py`). The name says what was asked
  for, and the reply's `source_pages` lists each part's pages. Writing the last page number into
  the name instead would make it change with the length of the file.

- **TC-043 N2: a text box's drawing in a test file is cut short** — not a KlarPDF defect, as far
  as the file can show (2026-12-03). Poppler warns `Bad block header in flate stream` on a test
  file that holds a text box added in Edge. The text box's drawing is compressed, and its
  compressed data has no end marker. MuPDF writes that marker whenever it compresses data, so
  the short data most likely came unchanged from Edge. The file cannot prove it. Its last full
  write was by MuPDF 1.27.2 (KlarPDF), so Edge's own copy is gone. KlarPDF and Poppler both
  still show the text box. After `flatten`, Poppler instead warns about the text box's font
  (`Save (q) operator before d0/d1 in Type 3 glyph`), and a file Brave never saved gives the
  same warning. Look again only if an Edge-saved file with a complete drawing loses its end
  after a KlarPDF save.

- **TC-041 F11: thin orange edges where a new colour splits a highlight** — left as it is (owner,
  2026-12-02). After a yellow highlight splits a pink one, the pink pieces' rounded ends lie over the
  yellow and leave a thin edge on each side. It is cosmetic, and the app splits marks the same way.
- **TC-041: a highlight Brave drew into the page is not listed** — not a defect (owner,
  2026-12-02). Brave saved its highlight as part of the page's drawing, not as a mark, so
  `get_annotations` cannot list it and `edit_annotations` cannot change it. A line saying so on
  `get_annotations`' page was optional and was not added.

- **Clean-machine install** and **Code signing** — closed on 2026-11-29, because both are items on
  `PROGRESS.md` §1.0 release readiness, and keeping them in both places repeated them. Their text
  as it was:

  - **Clean-machine install** — the one deferred M9 verification item: run `klarpdf-setup-x64.exe`
    on a Windows VM with **no Python and networking disabled** (Win10 Home has no Sandbox →
    VirtualBox / spare machine / fresh local user). Everything else in the Verification matrix is
    green.
  - **Code signing** — deferred Authenticode step (removes the SmartScreen prompt); needs a cert, so
    it stays deferred (still unsigned through v0.4.0); slots into `release.yml` before packaging
    (PLAN.md §Packaging §5). Carry to a future release once a cert is available.

- **Store a large signature photo smaller?** — graduated to **M192** (owner, 2026-11-28: store it
  smaller, sized for printing on A4, Letter and Legal paper).
  The design is in [`docs/milestones/M192.md`](docs/milestones/M192.md).

- **Reopen OCR, for the app and the bridge?** — graduated to **M182–M185** (owner, 2026-11-24).
  The measurements are in [`docs/milestones/M182-M185.md`](docs/milestones/M182-M185.md).

- **Replace the CRLF `SHA256SUMS` on the published releases?** — no (owner, 2026-11-13). The 11
  from v0.12.0 on are immutable releases and cannot be changed, and the 18 older ones stay as they
  are too. Reasons in `PLAN.md` §M177.

- **Say what a bare `tuple`, `dict` or `list` holds?** — graduated to **M174** (owner, 2026-11-11:
  all 445, as a new milestone).

- **Dead code and coverage** (found 2026-09-26) — graduated. The coverage gate was rejected and a
  static dead-code check chosen instead, with today's findings to triage, in
  [#409](https://github.com/utyagi24/klarpdf/issues/409). `PyPdfEngine` became M156
  ([#407](https://github.com/utyagi24/klarpdf/pull/407)). #409 is planned as M169 in
  §*Roadmap — linting, dead code and type checking* (2026-11-08).

- **Two TC-039 findings are the documents, not the reader — no change** (M141, 2026-09-16). AMZN's
  Q2 release p9 prints `%` only on the first row of each block (*North America*); the other rows print
  bare numbers, and the tool returns exactly that — confirmed on a render. The 2021 rental statement
  p1 prints *Amount* to the left of its amounts, sharing no x-range with them, so heading and figures
  fall in separate columns; putting them together would mean deciding that a heading belongs to the
  column beside it, which the page does not state. Recorded so a later round does not re-derive
  either; the tester has been told both (`TC-039-RESPONSE-fixed-and-deferred.md`).

- **A grid with no lines between its printed rows returns each column as one multi-line cell —
  documented, not split** (M141, TC-040, decided 2026-09-16). A Treasury TIPS index-ratio report
  (`CPI_20260911.pdf`, 14 pages) boxes a month of daily figures under one drawn row and a block of
  labels beside a block of values under another. The daily cells line up one for one on every page;
  the only short column is a matured security's, and it holds the first 15 dates. The label block
  does not: a wrapped name or a second additional-issue date adds a line to one cell only — 29 cells
  on 13 pages — and on p1 the line counts still match, so pairing lines by position is wrong there
  without any sign of it. The owner gave the tool's output to several AI agents with a one-line prompt
  and every one rebuilt the rows correctly, pairing by content. Splitting a drawn row wherever its
  lines align across cells was measured as the alternative: it changes 25 of 67 grid tables — 11 of
  the corpus's 53, NADA p5 and dhariwal p76 among them — and leaves 8 with rows it cannot split
  safely, forms included. So `klarpdf://docs/get_tables` says to pair such lines by what they say.
  Revisit if a caller that pairs by position turns up. TC-040 also found the tool description
  promising a check the reader cannot make — "no cell holding two separate pieces" cannot see two
  values printed as one run — so it now says "separately printed" and the known limits name the case;
  the fix itself stays with columns from drawn segments (above).

- ~~**`title` misses a statement heading that shares a text block with the company name**~~ —
  **graduated 2026-09-17 into M145, and settled there** (2026-09-19): the statement's name comes back,
  with the company's name when the page prints the two in one block.

- **PR #348, the first M141 attempt, is superseded** by the rewrite and left open for the owner to
  close; its description and the tester's reports hold the history, and nothing in it is needed now.
  **Closed: PR #348 was closed unmerged on 2026-09-17.**

- **Expectations about private documents live outside the repository** (M141).
  `tools/table_corpus_check.py` runs from a plan file, and the committed plan names public filings and
  reports only. The plan for the owner's statements, payslips and forms was written to the local test
  folder beside `check-row-words.py`.

- ~~**A `get_tables` tool on `find_tables()` plus a shape filter**~~ — **graduated 2026-09-09 into
  M141** (see the roadmap above; design in `PLAN.md` §M141). All three open questions were decided
  by the owner: the strategy is chosen per page and **not** reported (*"I see no value in disclosing
  the strategy unless we expect the calling agents to perform some post processing based on it"*);
  the parenthesis repair is a rule with the residue documented (*"we are not aiming to be 100%
  accurate… don't over compensate for the corner cases"*); and the title/continuation gap was
  rejected as a gap at all (*"we can't expect tables to be present as a whole on a single page"*) —
  it is in scope. The finding worth keeping out of the verification that preceded it: the first
  round's conclusions were reached by comparing PyMuPDF's table output against PyMuPDF's text output
  and reading **consistency as correctness**, and were wrong. Redone against hand-read values from
  the rendered page, `strategy="text"` matched **18 of 18** rows on the Assets & Liabilities
  statement. Nothing carried. *Superseded 2026-09-13 by the rewrite:* a page with neither a drawn
  grid nor ruled rows is declined rather than read with `strategy="text"`, and no parentheses are
  repaired, because cells are built from whole words — `PLAN.md` §M141.

- ~~**Should the bridge offer a Markdown rendering of a PDF, and if so through `pymupdf4llm` or our
  own code**~~ — **graduated 2026-09-09 into M142** (roadmap above; design in `PLAN.md` §M142).
  Decided *"I want markdown, lets do it"* after a prototype answered the capability question with
  evidence. Ours, not rented: the deciding measurement is that **importing `pymupdf4llm` changes
  plain PyMuPDF's results globally** — 24 data rows to 3 on an identical call — which in a
  one-process server means an import for Markdown degrading `get_tables` beside it. Nothing carried.

- ~~**Classifying headings in code, with no agent in the loop — and whether `pymupdf_layout` ever
  earns its place**~~ — **rejected by the owner 2026-09-09.** Raised 2026-09-07 as the third rung of
  M140's split: **1a** candidate extraction (ours, mechanical — M140), **1b** classification by the
  calling agent (no algorithm needed), **1c** classification *in code*. 1c existed for one reason
  only — **the GUI has no LLM in it**, so a "generate bookmarks" menu item in the viewer could not
  use the agent-in-the-loop form.

  **The owner's answer removes the premise:** *"No 1c needed. I expect users to use MCP bridge
  services to close the gap where app is unable to do it."* The app and the bridge share a core but
  are **not** expected to reach capability parity; where the viewer cannot do something, the answer
  is the bridge, not a second implementation in the core to serve a consumer that has no agent. That
  is a standing architectural position, recorded in `PLAN.md` §M138–M140, and it settles more than
  this item.

  **It closes the `pymupdf_layout` question outright.** 1c was the only remaining place a layout
  model could have earned its ~11 pins and ≈100 MB — every other use (heading detection, tables,
  the side panels in `kasaragodhr.pdf`) is either served by what we already pin or answerable by an
  agent reading a `render_page` image. Nothing carried. Two things are worth keeping so they are not
  re-derived: `pymupdf4llm` **1.28.x remains rejected** on its own separate grounds (`PLAN.md`
  §M138–M140), and the entry's original claim that *"an LLM is a better classifier than any
  typographic rule"* was later sharpened by the prospectus — bold-at-body-size is a strong, cheap
  signal that a size-based rule misses entirely — so a code-side classifier was less hopeless than
  this item implied. That does not revive it; it only means the rejection rests on the architecture,
  not on 1c being infeasible.

- ~~**`install.py --client claude-code` registers at the client's default scope — `local`**~~ —
  **closed 2026-09-09**, graduated into **M143** above: `--client-scope` is now mandatory with
  `--client`. Worth keeping the correction that changed the fix, so it is not re-derived: this was
  first written up here as an *inconsistency* between the printed hints (`--scope user`) and the
  automation, which makes "default to `user`" look obvious. It is not one — `install.py` has no
  scope policy to contradict, and deferring to each client's own default is coherent and uniform.
  The real objection is that a directory-scoped default assumes you invoked it from the directory
  you care about, and a wrapper run from a download directory breaks that assumption rather than
  disagreeing with anything. Hence neither default, and a required flag.

- ~~**Four CI/verification defects across M133–M136, none of them found locally**~~ — **closed
  2026-09-06** by a rule in `CLAUDE.md` §How we work: *the thing that verifies the code needs
  verifying too — break it and watch it fail*. Raised by the owner after a third round of red checks,
  this time on the release PR: *"I thought we had tested all paths leading to a release. did we not
  run the failed tests locally first?"* The suite **was** run locally and **was** green before every
  push — that is the finding rather than the excuse. All four lived in a context a local run
  structurally excludes: Windows `CreateProcess` (`WinError 193` on `#!/bin/sh` fixtures), a macOS
  path with a space, a point in the release cycle where the version is not yet published, and a
  runbook line nobody had executed. The discipline of reverting a fix to watch the guard fail was
  applied to *product* code every time and not once to test fixtures, CI jobs or runbook prose,
  whose only evidence was "it passed" — which for a CI job proves that it passed, not that it tests
  what it claims. Nothing reached a user; each was caught by machinery already in the repo. Nothing
  carried.

- ~~**Should the bridge stop the SDK logging a refused call's text?**~~ — decided 2026-11-02
  (owner), in M162: yes. The bridge runs the SDK at WARNING, so its stderr stays as empty as on
  2.0.0 (`PLAN.md` §M162).

- ~~**No audit scans the three platform-only packages in the bundle's `uv.lock`**~~ — decided
  2026-11-02 (owner): kept as the limit `PLAN.md` §M129 already accepted. Dependabot watches those
  pins in that file, and only `pywin32` and `colorama` can reach a desktop.

- ~~**The dev lock and the bridge lock disagree on `typing-inspection`**~~ — decided 2026-10-02:
  resynced, with a test that keeps them in step. Graduated to **M159**.

- **The dev lock and the bridge lock pin different `typing-inspection` versions** (0.4.3 vs 0.4.4) —
  noticed 2026-09-16 while doing M144, and already true on `main` before it. It is the only package
  the two locks share at different versions. It is harmless as it stands, because CI's `bridge` job
  installs `requirements-mcp.txt` and so tests the bridge against the version users get. **The
  decision is whether the two locks should be kept in step for shared packages**, as M115 did for
  PyMuPDF through `requirements-core.in`. Doing that for one pydantic helper would mean a constraint
  file or a second recompile on every bump; leaving it means the headless suite runs the bridge on a
  version no user installs. It was left out of M144 so the security fix stayed a two-package diff.
  **Closed: M159 (2026-10-02) put the two locks on the same versions, with a test that keeps them so.**

- **`test_saving_twice_from_one_model_does_not_stack_revisions` failed once in CI and has not been
  reproduced** — 2026-09-06, on [#328](https://github.com/utyagi24/klarpdf/pull/328), whose changes
  are confined to `packaging/mcp/installer/`, the workflows and docs and cannot reach the save path.
  The assertion is that two saves of the same edits produce files of equal length; it saw
  `2517 == 2518`. **What is measured so far:** locally the length is **always 2518** — 40 runs of the
  test, then 100+ direct save-pairs, under both `Asia/Kolkata` and `UTC`, with and without a second
  boundary between the two saves. So the anomaly is CI's **first** save at 2517, not the second.
  Test ordering was ruled out: `test_incremental_save.py` sorts before the new `test_installer.py`,
  so the latter's `monkeypatch` of `sys.platform`/`sys.version_info` (which patches the real module,
  restored per test) runs afterwards and cannot reach it.
  **The decision this needs** is whether the assertion is right. The test's own docstring accepts
  that the two files legitimately differ — an annotation carries a modification date and MuPDF
  writes a fresh trailer `/ID` — and asserts only that neither grows. If some field in that set can
  vary in *length* rather than only in content, equal-length is too strong a claim and the check
  should be "no third `%%EOF`, and the second is not larger". If nothing can, this is a real
  nondeterminism in the append path and belongs in an issue with a reproduction. Not decided, and
  deliberately not filed as a bug yet: the repo's rule is that an issue asserts a defect someone can
  reproduce, and nobody has. `tests/test_incremental_save.py:189`, `PLAN.md` §M116–M117.
  **Closed: diagnosed and fixed on 2026-09-20 ([#381](https://github.com/utyagi24/klarpdf/pull/381)); see the flaky-test entry below.**

- ~~**Nothing we ship has ever been tested on macOS**~~ — **closed 2026-09-05 by M136**, which adds an `installer` CI job running `install.py` for real on `macos-latest` alongside Ubuntu and Windows. The cheap middle the entry itself proposed — one macOS leg on the installer rather than the whole suite — is what shipped, because that is where the claim is actually made. Original entry:

- **Nothing we ship has ever been tested on macOS** — noticed 2026-09-04 while scoping M133–M136.
  There is **no macOS runner anywhere in `.github/workflows/`**: the bridge's coverage is `bridge`
  (Ubuntu 3.12), `bridge-windows`, and `bridge-pyver` (3.11/3.13/3.14 on Ubuntu). Yet
  `klarpdf/mcp_bridge/README.md` says the bridge "runs on macOS, Linux and Windows", the `.mcpb` manifest
  declares `darwin` in `compatibility.platforms`, and **M136's `install.py` will print a macOS
  install path** (`~/Library/Application Support/klarpdf-mcp`) with macOS-specific behaviour behind
  it — the `/bin/sh` exec-trick shebang that a space in that path forces, measured on Linux and
  merely *assumed* to behave the same on Darwin. **The decision is whether to buy the runner or
  narrow the claim**, and it is genuinely two-sided: a `macos-latest` leg is one more job on every
  PR for a platform nobody has reported a bug on, while an installer that names a path we have never
  executed is a claim about someone else's machine made without evidence — which is the exact thing
  `PLAN.md` §M133–M136's closing paragraph says not to do. A cheap middle exists: one macOS leg on
  the *installer's* integration test only, not the whole suite, so the claim is backed where it is
  actually made. Not decided. `.github/workflows/test.yml`.

- **The bundle now ships a lock that no audit step examines** — created by **M129** and noticed
  2026-08-28 while checking the release gate. The `.mcpb` carries `packaging/mcp/mcpb/uv.lock`, and since
  M129 that file is what a Desktop install actually resolves from — 139 hashed packages. `pip-audit`
  runs against `requirements*.txt` only, and `audit.yml`'s `pull_request` **paths filter names
  `requirements*.txt` / `requirements*.in` and not `packaging/mcp/mcpb/uv.lock`**, so a change to the
  shipped lock triggers no audit and its contents are never scanned. Most of it is the audited set
  arriving by another route — the lock is generated from those pins, and a test holds the two in step
  — so the genuinely uncovered part is small: the platform-specific transitive packages a
  deliberately marker-free `requirements-mcp.txt` structurally cannot name (`colorama`, `pywin32`).
  **The decision is what to do about that residue**, and there are three shapes: teach the audit to
  read `uv.lock` (`uv export` to a requirements file, then the existing `pip-audit` step); add the
  lock to the paths filter so at least a *change* to it is gated; or accept it and say so, which is
  what `klarpdf/mcp_bridge/README.md` already does. Not obviously worth the machinery for two packages —
  which is exactly why it needs a call rather than a silent default. `.github/workflows/audit.yml`,
  `packaging/mcp/mcpb/uv.lock`.
  **Closed: decided on 2026-11-02, see "No audit scans the three platform-only packages" above. Since M162 the weekly audit checks every lock.**

- ~~**The MCP no-socket/no-Qt invariant tests can't run on native Windows**~~ — **decided and fixed
  2026-08-27 as M122** ([#301](https://github.com/utyagi24/klarpdf/issues/301); see the milestone
  above, design in `PLAN.md` §M122). Carried for two days as three competing options; the choice was
  settled by asking what each one *costs on the platform that ships*. Pre-building the loop keeps the
  guard armed for every tool call on both platforms, where skipping on `win32` would have surrendered
  the coverage exactly where the app runs. Nothing carried. The sibling finding from the same run,
  `get_info` reporting a raw `PermissionError` for a directory, went to
  [#294](https://github.com/utyagi24/klarpdf/issues/294) and is fixed as M119.

- **Redaction's Poppler-gated tests skip locally on Windows — by design, and the design holds** —
  noticed 2026-08-27 while reconciling a skip count (7 on the owner's PowerShell run, 3 on the
  assistant's Git Bash run, same 2,391 collected). The difference is four tests gated on
  `shutil.which("pdftotext")`: two in `tests/test_mcp_redaction.py` plus one each in
  `tests/test_redaction.py` and `tests/test_search_redact.py`. They run under Git Bash only because
  Git for Windows ships a `pdftotext` at `/mingw64/bin`, which is not on PowerShell's `PATH`.
  **This is not a missing local configuration**, and the first draft of this entry wrongly implied it
  might be: `.github/workflows/test.yml` says so in its header — the Linux job installs
  `poppler-utils` *precisely* so the cross-engine check runs "instead of skipping the way it does on
  a stock Windows/WSL shell" — and a post-run assertion (step *Assert the Poppler cross-engine
  redaction test ran (did not skip)*, `test.yml:82`) **fails the build** if
  `test_redaction_leak_check_poppler_cross_engine` comes back skipped.
  So the enforcement point is CI, deliberately, and it is guarded against silently becoming a no-op.
  Poppler is a *second* engine: redaction always verifies with PyMuPDF, and `pdftotext` is the
  independent cross-check that the text is really gone (`klarpdf/mcp_bridge/redaction.py`), so a developer
  without it loses corroboration, not the check.
  ~~What is left, and it is much smaller than first written: the CI assertion names **one** of the
  four tests, so the other three could start skipping in CI without failing anything.~~ **Fixed
  2026-08-27 in the same PR as M122** — the step now matches the skip *reason* rather than a list of
  names, so it covers all four and any Poppler-gated test added later, plus a named canary so the
  scan cannot pass by there being nothing left to skip. Nothing carried; no decision outstanding
  about local `PATH`, which was never the problem.

- ~~**An append re-writes every mark the file already carried, not just the new one**~~ —
  **scheduled and shipped 2026-08-25 as M117** (see the milestone above; design in `PLAN.md` §M117).
  It was
  carried for a day and stopped being a follow-up the moment it had a number. Two things moved it
  there, both from the owner's questions: the first framing could answer neither *what a sitting is*
  nor *whether the cost multiplies per mark added*, and re-measuring against **front-heavy editing**
  — heavy markup in one sitting, then repeated reopens adding a few more — showed a 30-page document
  going **239,494 → 932,836 B for six highlights worth 4,800**. The earlier "low priority, do it
  when someone is next in that code" was reasoned from a 9-mark example and did not survive the
  200-mark one. Nothing carried.

- **`get_info` reports *displayed* page sizes while `clip` and `redact_regions` consume *unrotated*
  ones** — TC-008, 2026-08-18, severity low. `search`, `redact_regions` and (since M99.1) `clip` all
  work in the unrotated space; `page_sizes` alone reports post-rotation dimensions, and there is no
  `rotation` key anywhere in the response. **M99.1 made this more visible, not less**: before it,
  `get_info` and `clip` at least agreed with each other, so the fix turned a 2-v-2 split into 3-v-1.
  The consequence is that a natively-portrait page and a rotated-landscape one are *indistinguishable*
  — reproduced on a two-page fixture where both land in one `612x792` group and
  `clip=[0,0,700,400]` is refused on page 1 and renders on page 2. Dimensions swap for 90°/270° and
  not for 0°/180°, so the distinction is unrecoverable from the call. A sharper way to put it: **the
  rect `clip` validates against is currently obtainable only by deliberately triggering an error**,
  since the M99.1 message is the one place it is printed.
  **Why it stays low.** A caller who sources boxes from `search` — the documented path — never needs
  any of this, and M99.1's error names the rotation and the convention at the moment they trip. It
  bites only when *constructing* a clip from scratch ("crop the top-right quadrant"), which is how
  TC-008's own card clips were built, so it is not hypothetical.
  ~~**Not yet designed**, deliberately~~ — **closed by M107.1** (2026-08-20). It took the first of
  the three options this entry listed: `get_info` now reports each page's `rotation` and *groups* on
  it, so a native-portrait page and a rotated-landscape one are no longer one indistinguishable row,
  and `get_info`'s docstring names the convention the box-taking tools use. The entry above was left
  standing after the fix and was read as open by the M101 session two days later, which is the
  ordinary cost of a follow-up that outlives its defect. M101 confirmed the rest of the convention
  from the other end: annotation geometry is unrotated at every `/Rotate`, measured and pinned, so
  `get_annotations` → `redact_regions` needs no adjustment. Nothing pending. — *WSL*

- **Does the residual check cover pages that were never redacted?** — TC-003's open question,
  **answered in part by M103**. The scans are scoped to the pages the call was asked to redact, and
  M103 added `residual_scope` plus a warning so the scope is stated rather than implied. What that
  does *not* settle is whether the two **advisory** scans should widen to the whole document, which
  was examined and **rejected** on 2026-08-18: a reply must not mix page-scoped and document-wide
  results, so consistency won over reach. Recorded here because the rejection is a decision, not an
  oversight — a later session finding the scoped `[]` surprising should read `PLAN.md` §M103 before
  re-opening it. No action pending. — *WSL*

- ~~**TC-007's two input-shape items and the annotation round trip**~~ — **scheduled 2026-08-16 as
  M99–M101** (see the milestones above; design in `PLAN.md` §Planned next). They stopped being
  carried follow-ups the moment they had numbers.

- ~~**TC-002 — three MCP-side defects still open**~~ — **closed 2026-08-15 by M94** (see the
  milestone above). From the second hands-on session (2026-08-13, report at
  `/mnt/c/Users/umesh/Downloads/pdfs/klarpdf-tests/TC-002-fill_form-ssa-3.md`): filling an SSA-3
  through `fill_form` worked, but the write degraded the document seven ways. Four were the app's
  save engine (**M93**, [#253](https://github.com/utyagi24/klarpdf/pull/253)); the three bridge-side
  ones — `get_info` misreporting encryption (ISSUE 5), `get_form_fields` hiding a checkbox's
  on-state and the field flags (ISSUE 6), and the stale XFA data island (ISSUE 3) — are M94, along
  with the overstated "lossless" wording in the tool docs. **What M94 deliberately did not do**
  carries on below. `klarpdf-tests/inspect_pdf.py` (beside the report) dumps the document-level
  properties a save can drop, and diffs two files; it takes `--password` or prompts.

- **A GUI launched from WSL always opens on the primary monitor, whatever screen you typed the
  command on** — owner report 2026-08-22, diagnosed the same day; **WSLg only, and not a KlarPDF
  bug**. `MainWindow._place_window` deliberately opens on the screen under the cursor
  (`QGuiApplication.screenAt(QCursor.pos())`), which is why this works on Windows. Under WSLg the
  app runs on the **Wayland** platform, where two separate things defeat it: `QCursor.pos()` returns
  `(0, 0)` — Wayland gives a client no way to ask where the global pointer is — which lands outside
  every screen rect, so `screenAt` returns `None` and the code falls back to the primary screen; and
  Wayland's `xdg-shell` gives a client no way to position its own top-level window at all. Measured:
  a probe window asking for (3080, 200) on the external monitor landed at (0, 348) on the laptop
  under `wayland`, and at (3086, 227) on the **external monitor** under `xcb`. Qt sees both screens
  either way (`rdp-0` 2880×1800, `rdp-11` 2560×1440), so nothing is hidden — the placement is simply
  not the client's to make. **Workaround:** `QT_QPA_PLATFORM=xcb python launcher.py file.pdf` routes
  through XWayland, where both calls work; the caveat is that XWayland only learns the pointer
  position while the cursor is over an X client, and the launching terminal is a *Windows* window,
  so the position can be stale. Deliberately not fixed in the app: WSLg is the dev environment and
  the product ships native Windows. It becomes real work only if Linux desktop is ever a target, and
  then the answer is an explicit screen choice (a `--screen` flag / `KLARPDF_SCREEN`) rather than a
  cursor heuristic. `main_window.py:3082`.

- ~~**`_render_visible` is O(document length), not O(visible band)**~~ — **fixed 2026-07-28 as
  M87.3** (see the M87 entry above). It was worse than filed: a *third* walk, the annotation
  overlay re-deriving the band once per page, made the pass **quadratic** rather than linear —
  127 ms at 1000 pages against the ~6 ms/pass on 320 that the follow-up recorded. Nothing carried.

- ~~**On open, no thumbnail is marked at all**~~ — **fixed 2026-07-28 with M89.4** (owner-reported
  during the M86 verification pass: "reopening the document lands me at the last page but in the
  thumbnail bar the page is not selected"). `ThumbnailPanel.mark_open_page()` seeds the marker from
  the open path. The same fix uncovered a bigger one sitting underneath it — reopening had never
  restored the remembered page at all — see the M89.4 entry above. Nothing carried.

- ~~**Search is blind to the live edit model**~~ — **fixed 2026-07-24 (PR #190, Direction A)**. The
  three symptoms (a new text box unfindable until save+reopen, a moved one still matching its old
  spot, results clearing on any edit) shared one cause: `search()` scanned the raw source, decoupled
  from the model, and `search_for` surfaced FreeText / form-field text. Search now returns the page's
  printed content-stream text only (matching Preview/Edge — text boxes, foreign FreeText and field
  values excluded; highlights still findable; redaction/crop findable while unsaved), and results
  survive a content-only edit. Design + rationale in `PLAN.md` §Future enhancements.

- ~~**The Annotations panel reads each row's snippet with `page.get_textbox`**~~ — **fixed in M78.8**
  (wrong snippets *and* 15.7 s of per-edit lag at 200 highlights; `PageText` moved to
  `klarpdf/model/page_text.py` and shared). Nothing carried.

- ~~**Flaky test: `test_incremental_save.py::test_saving_twice_from_one_model_does_not_stack_revisions`**~~
  — **diagnosed and fixed 2026-09-20**, on its second firing (the first was 2026-09-19 on
  [#367](https://github.com/utyagi24/klarpdf/pull/367); it fired again on the `pytest` job of
  [#380](https://github.com/utyagi24/klarpdf/pull/380), with the same 2,518 vs 2,517 bytes).

  **The cause is the document identifier in the trailer, not the save.** Every PDF carries a pair
  of them, and MuPDF draws a fresh second one on every save, writing it as hexadecimal or as a
  quoted string — whichever is shorter for the random bytes it drew. So two saves of the very same
  edits differ by a few bytes at random. Measured over 2,000 pairs: 32 of them, **1.6%**, differ in
  length, by −4 to +4 bytes and **in both directions**. About one run in 62. The earlier guess, a
  timestamp compressing differently, was wrong.

  `assert len(first) == len(second)` could therefore never have been made reliable. It is now the
  assertion that carries the meaning instead: both files are **byte-identical up to the start of
  the appended revision**, and both hold exactly two revisions. Stacking a revision moves that
  offset and adds a third `%%EOF`; a fresh identifier cannot touch either, because it is written
  after the offset. Held 2,000 of 2,000 pairs, the 32 with differing lengths included, and a
  deliberately stacked second save makes it fail. — [#381](https://github.com/utyagi24/klarpdf/pull/381)

- ~~**Flaky test: `test_single_instance.py::test_handoff_opens_window_in_resident_instance`.**~~
  **Closed 2026-11-14 (owner): taken off the 1.0 list, with no failure seen since (§Toward 1.0).**
  Failed
  once, passed on rerun (timing-sensitive Windows IPC: a race between the resident instance binding its
  socket and the forwarding launch connecting). **Could not reproduce** — 5 isolated runs + several
  full suites all green. **Stakes rose twice at G8** and this is now the most actionable follow-up:
  the repo is public, so a flake is a red X on a stranger's first CI run — *and* `pytest` is now a
  **required status check**, so a flake no longer merely looks bad, it **blocks the merge** until
  someone re-runs the job. (The bypass list is empty by design, so there is no override; the escape is
  re-running the check, or flipping `enforcement` to `disabled` and back.) Note the check runs on
  `ubuntu-latest` while the observed flake was on Windows. → **Reassessed 2026-08-12: not the most
  actionable follow-up, and deliberately left alone.** That parenthetical turns out to be the whole
  story — the required check has never failed on this in 200 recorded runs, so the merge-blocking
  risk is theoretical. With one unreproduced failure and no fix plan, there is nothing to write;
  reopen it if it ever fires on `ubuntu-latest`, which would be new information.

- **Dependency vuln: pypdf → 6.13.3** → ✅ fixed in **v0.9.4**: bumped `pypdf` 6.13.2 → 6.13.3
  (**GHSA-jm82-fx9c-mx94**, Moderate memory-DoS in the `pypdf` fallback edit engine), recompiled the
  locks + regenerated `vendor/wheels-sources.md`, and removed the audit-gate ignore.

- **Dependency vuln: pypdf → 6.15.0** → ✅ fixed in **v0.17.1**. Bumped `pypdf`
  6.14.2 → 6.15.0, clearing **two** Moderate advisories — **GHSA-fwg2-594c-jp42** (CVE-2026-71852,
  unusually large CID font width ranges) and **GHSA-fp3f-mc75-235c** (CVE-2026-71870, unusually large
  `/ToUnicode` streams). Both are CPU/memory-DoS on **parse**, reached through `PyPdfEngine`'s
  `PdfReader` in `klarpdf/model/edit_engine.py`, so a crafted PDF is the attack surface. The weekly `audit`
  job caught it first — the 2026-08-10 scheduled run went **red** (`pip-audit`: "Found 2 known
  vulnerabilities in 1 package"). Bumped via `RELEASE.md` §2 → §1: floor pin in `requirements.in`,
  `invoke lock --package pypdf==6.15.0`, `invoke vendor`; all three locks audit clean and the
  `audit` run on `main` went red → green. All four Dependabot alerts (#6–#9, two advisories × two
  manifests) auto-closed as `fixed` once the graph re-scanned.

- ~~**Dependabot security-update PRs are ON, but `RELEASE.md` §2 says they are OFF**~~ — **settled
  2026-08-11: turned off**, so the documented policy is now the true one. Worth keeping the story,
  because a *doc asserting a setting, with nothing checking it* is the failure mode. §2 records
  Dependabot as **detection-only** ("alerts are on … security-update PRs and version-update PRs are
  both disabled"), because Dependabot compiles on **Linux** and would write the wrong lock — but G8
  above had enabled `automated-security-fixes` a month earlier, and nothing reconciled the two. So
  Dependabot opened [#234](https://github.com/utyagi24/klarpdf/pull/234) for the pypdf 6.15.0 bump and
  `close-external-prs.yml` closed it automatically, Dependabot's `author_association` being neither
  OWNER, COLLABORATOR nor MEMBER. That auto-close was the **right outcome for the wrong reason** —
  nobody read the diff, and the diff dropped `colorama` from `requirements-dev.txt` (pytest's
  win32-only dep), precisely the wrong-platform compile §2 warns about. (Its pypdf *hashes* were in
  fact fine — pypdf ships one pure-Python wheel, so the hash hazard §2 names is real only for the
  native deps. `colorama` was the actual defect.) Closing it unmerged also made Dependabot stop
  offering 6.15.0, so the bump was done by hand as [#235](https://github.com/utyagi24/klarpdf/pull/235)
  regardless. The rejected alternative was keeping the setting on and exempting Dependabot in the
  closer — declined because it makes every future lock diff a Windows-recompile chore, and §2's
  reasoning had just been vindicated. §2 now carries the `gh api` verification line, so the next
  drift is one command away from being caught. Nothing carried.

- **CI action versions** → ✅ done in M15: `actions/checkout@v6`, `setup-python@v6`,
  `upload-artifact@v7`, `softprops/action-gh-release@v3` (all Node-24).

- **App icon** → ✅ shipped in **M10** (v0.2.0).

- **Product features** → view/print/annotate/redact/round-trip/flatten-export all shipped (M0–M31.5).
  The next tranche is **scheduled** in §Next roadmap above: image import/export (v0.8.0, M35–M37);
  encrypted PDFs + GoTo-link remap (v0.9.0, M32/M33, re-scoped out of v0.7.0).
  Still **deferred beyond** the roadmap (PLAN.md §Future enhancements): new-field form designer,
  drop-to-open in the main view, re-encryption on save, cross-app annotation editing (M31 round-trip
  edits only KlarPDF's own author-tagged marks; foreign annotations are shown but not editable — a
  deliberate fidelity-safety boundary, see PLAN.md).
  **Closed: this note dates from v0.7.0. Everything it lists as next has shipped.**

- ~~**Help ▸ Donate… points at a GitHub Sponsors listing that does not exist.**~~ — **closed
  2026-09-24**: the owner enrolled the account in GitHub Sponsors. `hasSponsorsListing` is `true`,
  the link answers 200 with no redirect, and the gate block is deleted from `RELEASE.md`.
  `gh api graphql -f query='{user(login:"utyagi24"){hasSponsorsListing}}'` returns **false**, and
  `/sponsors/utyagi24` **redirects to the plain profile** rather than 404ing — so the dead link is
  indistinguishable from a working one and no test can catch it. This is exactly the one-time gate
  in `RELEASE.md` §3, which was **not** satisfied before v0.12.0 shipped the menu item, nor before
  v0.14.0. Owner call at v0.14.0: **ship as-is, fix separately.** Clearing it is a GitHub account
  step (enable the Sponsors listing), after which the gate check returns true and the gate block can
  be deleted from `RELEASE.md`.

- **Flaky test: the save path's `os.replace` hits `[WinError 5] Access is denied`.** Seen twice
  while preparing v0.14.0, both times in `tests/test_external_change.py` (different tests each
  time: `test_save_no_external_change_does_not_prompt`, then `test_save_overwrite_proceeds`), and
  only in **full-suite** runs — the file passed 4/4 in isolation, and a clean full re-run was green
  both times. `_write_to` writes a temp file next to the target then `os.replace`s it, so a
  transient lock on the freshly written temp (real-time antivirus is the usual suspect on this
  machine) fails the rename; the resulting "Save failed" modal is what the conftest guard reports.
  Environmental rather than a code defect, but it is a **release-gate** annoyance and shares the
  "red X on a stranger's CI run" stakes with the single-instance flake above. Worth a bounded
  retry around the `os.replace` before declaring the save failed. → **Scheduled 2026-08-12 as M38.5**,
  the prerequisite PR before the MCP bridge. Note the framing above overstated the CI stakes: this
  was only ever seen on local Windows runs, and the required check runs on `ubuntu-latest` (see the
  1.0 gate entry). The retry is worth doing on its own merits — any user with real-time antivirus can
  hit the same transient lock and get a spurious "Save failed" modal.
  → **CLOSED 2026-08-12 by M38.5** ([#239](https://github.com/utyagi24/klarpdf/pull/239)):
  `klarpdf/util/atomic.py:atomic_replace` retries `PermissionError` (WinError 5 / 32) four times over ~0.75 s
  before giving up, and both write sites — `_write_to` (Save / Save As) and `_export_pdf` (every
  Export) — go through it. Only lock contention is retried; `FileNotFoundError` and a cross-device
  `OSError` still fail on the first attempt. Kept here rather than deleted because the *diagnosis* is
  the durable part: if a "Save failed" ever returns, it is no longer this.

- **`MarkupStyleButton.style()` shadows `QWidget.style()`** (it returns the `MarkupStyle`
  dataclass). Harmless in paint — Qt calls the C++ method — but any Python-level `button.style()`
  gets the wrong object, and it already cost one debugging detour in M59.13 (workaround:
  `QWidget.style(btn)`). Rename to `markup_style()` when that file is next touched.
  **Closed: M173 renamed the method to `chosen_style()`.**
