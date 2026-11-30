# KlarPDF — Build Progress

## About this file

This file shows where the project stands. It is written for the owner and for AI agents working on
the project. An agent starts each session knowing nothing of earlier ones, so it reads this file to
learn what is done, what is open, and what waits for the owner's decision.

It has four sections:

1. **Current release**: the notes for the version that shipped last. At the next release they move
   to [`docs/releases.md`](docs/releases.md).
2. **Roadmap items**: every roadmap, newest first, each with its status.
3. **1.0 release readiness**: what still has to happen before version 1.0.
4. **Open follow-ups**: questions that still wait for a decision. Closed ones are in
   [`docs/closed-follow-ups.md`](docs/closed-follow-ups.md).

Each milestone's design and record is in its own file in [`docs/milestones/`](docs/milestones/).
The design that holds across milestones is in `PLAN.md`. Bugs are GitHub issues. How to update this
file: `CLAUDE.md` §How we work → *Where things live*.

## Contents

- [Current release](#current-release)
- [Roadmap items](#roadmap-items)
  - [GUI feature tranche R1–R5](#gui-feature-tranche-r1-r5), a roadmap of five releases
- [1.0 release readiness](#10-release-readiness)
- [Open follow-ups](#open-follow-ups)

---

## Current release

**Status:** ✅ **v0.21.0 shipped** — **files that open, text boxes that keep their look, and
checks that keep the code clean** (M158–M169). Nothing here is a new feature, so `RELEASE.md` §3's
SemVer rule would make it a patch; the owner chose a **minor** for the amount of change since
v0.20.0. Release: <https://github.com/utyagi24/klarpdf/releases/tag/v0.21.0>.

**(1) Fixes in the core, so in the app and the bridge alike.** An encrypted file with no `/ID` in
its trailer could be saved into a copy that asked for a password nobody had set (**M161**). The key
of an RC4 or AES-128 file is made from its `/ID`, and MuPDF wrote a new one on every save. Every
route now writes a file that opens, keeping its encryption and restrictions. Text boxes: a box moved
in Microsoft Edge kept KlarPDF's tag and came back as a solid black box (**M163**); a box's text
saved 4.5 pt higher than KlarPDF showed it, and now saves where it shows (**M164**); and a box Edge
had shrunk lost its last word below the edge, as did a long line typed near the page edge and a word
wider than a fixed-width box (**M166**).

**(2) In the app.** Toggling the sidebar on a one-page document could hang the window, because each
fit showed or hid the scrollbar that set off the next fit (**M160**). Dragging a text box's handle
while its editor was open lost the drag (**M165**).

**(3) Dependencies.** In the bridge's lock, and so in the wheel on PyPI, which pins them exactly:
`mcp` 2.0.0 → 2.3.0, `pyjwt` 2.14.0 → 2.15.1 and `opentelemetry-api` 1.44.0 → 1.45.2 (**M158**,
**M162**). Since `mcp` 2.1 the SDK passes on only a `ToolError`'s text, so the bridge now raises one,
and an agent reads the same refusal text it did on v0.20.0. The weekly `audit` job audits every lock
again; it had stopped at the first lock with a finding (**M162**). The dev lock and the bridge's lock
now pin the same versions, and a test keeps them so (**M159**).

**(4) Checks on the code itself** (M167–M169). Ruff runs on every change as the required `lint`
check, and the project's written rules are checks now: no OS call outside `platform_integration.py`,
no `print` in `klarpdf/`, Python 3.11 syntax everywhere, and a reason on every suppression. A dead-code
test removed what only the tests used, among it a view rotation no release ever let a user reach.
No behaviour a user could reach changed; the owner hand-checked M169.

**1.0 is still deliberately not taken**: the clean-machine install and the flaky
`test_single_instance` remain (§1.0 release readiness, below).

3,261 headless tests green on Windows (9 expected skips under PowerShell — see `RELEASE.md` §3).

**Verified at release (2026-11-09).** The draft's four checksums match, `install.py` and the `.mcpb`
both carry 0.21.0, and the tag's `audit` run is green. The owner smoke-tested the installer and ran
`RELEASE.md` §4 row 9 in Claude Desktop through the one-click `.mcpb`: 23 tools, `get_info`,
`redact_text` leaving its input byte-identical, and a refusal arriving as readable text on `mcp` 2.3.
**Row 9's config-file route (Option B) was not checked this time.** Row 8's stdio check had failed
since v0.20.0, because it expected 19 tools; it was fixed in the release PR and passed 13 of 13. The
PyPI upload succeeded. Also found: `SHA256SUMS` has Windows line endings, so `sha256sum -c` fails on
Linux and macOS, and v0.20.0's did too
([#446](https://github.com/utyagi24/klarpdf/issues/446)).

Older release notes: [`docs/releases.md`](docs/releases.md).

---

## Roadmap items

A roadmap is one milestone, or a range of milestones planned together. Every roadmap has a heading
in this form:

`### <date planned> · <milestones> · <title> · <status>`

- **The date** is the day the roadmap was planned. A milestone built without a plan has a heading of
  its own, dated the day it was first written down, which is usually the day it was built.
- **The status** is one of four:
  - **Done**: every milestone in it is merged.
  - **In progress**: some of its work is merged, and some is not.
  - **Not started**: planned, and nothing merged yet. The text says if it waits for other work.
  - **Put off**: the owner chose to postpone it.

  When a roadmap's milestones differ, the heading says so after the status, as in
  "Done · M142 put off".
- **The order** is newest first.
- **Inside a roadmap**, each open milestone has one line that starts with its number and its status,
  such as `- **M179** · Not started · …`. Finished milestones are listed on its `Done:` line, each
  linked to its file.

To list every roadmap with its status in one step: `grep '^### ' PROGRESS.md`.

### 2026-11-28 · M192 · A signature image stored at the size it prints · Not started

**Planned 2026-11-28**, from the owner's answer to an open follow-up found in M188: store a
signature image smaller, at a size chosen for printing on A4, Letter and Legal paper. The design,
the measurements, the owner's decisions and the options not chosen are in
[`docs/milestones/M192.md`](docs/milestones/M192.md), and are **not restated here**. One PR. It
does not depend on M189 or M190. It comes after M191, which fixes the colour of a signature's soft
edges: both change the same drawing code, and M192 checks that soft edges come out as before.
Planned as M191, renumbered M192 on 2026-11-28 when the owner put the #477 fix first.

- **M192** · Not started · **Store a signature image at the size it prints** — a placed image is stored at 600
  pixels per inch of its size on the page, never larger than the image itself. A 12-megapixel
  photo signature makes the saved file several times smaller, and editing a page with several of
  them quicker. *The engine's image drawing, which the app uses and the bridge does not reach.*

### 2026-11-28 · M191 · A signature's soft edges keep their colour · Done

**Planned 2026-11-28**, from [#477](https://github.com/utyagi24/klarpdf/issues/477) and the worse
case the owner found while reproducing it. The design is in
[`docs/milestones/M191.md`](docs/milestones/M191.md), and is **not restated here**. One PR. The
owner chose to build it first: before M189 and M190, and before M192, which changes the same
drawing code.

Done: [M191](docs/milestones/M191.md).

### 2026-11-28 · M189–M190 · Editing and saving signatures and stamps · Not started

**Planned 2026-11-28**, from two of the owner's requests: to change a placed signature without
deleting it and starting over, and to save signatures and stamps under names. The designs, the
owner's decisions, the questions still open and the options not chosen are in
[`docs/milestones/M189.md`](docs/milestones/M189.md) and
[`docs/milestones/M190.md`](docs/milestones/M190.md), and are **not restated here**. One PR for
each. M189 comes first, because it is smaller.

- **M189** · Not started · **Edit a placed signature or stamp** — double-click it, or right-click and choose
  Edit…, and its window opens on the mark. OK changes the mark where it is, in one undo step.
  *App only.*
- **M190** · Not started · **Saved signatures and stamps, under names you choose** — Save as… in the Signature
  / Image window and in the Stamp window. Saved entries are listed by name in those windows and
  stay until deleted. A saved signature keeps its own copy of the image. *App only.*

### 2026-11-27 · M188 · The ink colour of a signature image · Done

**Planned 2026-11-27**, from the owner's request to change the ink colour of a signature image after
removing its background. The design, the measurements, the owner's decisions and the options not
chosen are in [`docs/milestones/M188.md`](docs/milestones/M188.md), and are **not restated here**.
One PR.

Done: [M188](docs/milestones/M188.md).

### 2026-11-25 · M187 · The bridge offers skills, as a trial · Not started

**Planned 2026-11-25**, from the owner's question: what is "Skills over MCP", and could it help the
bridge? What a skill is, which clients support it, the four parts, the order and what was rejected
are in [`docs/milestones/M187.md`](docs/milestones/M187.md), and are **not restated here**. One PR
per part. M187.1 waits for a release of the MCP library with skills support. M187.2 needs M179.

- **M187** · Not started · **The bridge offers skills, as a trial** — four parts: update the MCP library to
  the first release with skills support; serve one skill, on reading a long PDF without wasting
  steps; try it by hand in Claude Code and record whether Claude loads and follows it; and, only if
  it does, a second skill on making several edits in one call. *Bridge only.*

### 2026-11-25 · M186 · Files as tabs in one window · Not started

**Planned 2026-11-25**, from the owner's request to open several files in one window. The design,
the measurements, the owner's decisions and the options not chosen are in
[`docs/milestones/M186.md`](docs/milestones/M186.md), and are **not restated here**. Four parts, one
PR each, built in order.

- **M186** · Not started · **Files as tabs in one window** — four parts: an outer window around today's window,
  with nothing changed on screen; KlarPDF's own title bar, with the file's tab in place of its name;
  several tabs in one window, with a double-click in File Explorer opening a new tab in the front
  window; and pulling a tab out into its own window and putting it back. Each tab keeps its own
  menus and toolbars. *App only.*

### 2026-11-24 · M182–M185 · OCR, and correcting what it reads · Not started

**Planned 2026-11-24**, from the owner's question: should the app and the bridge read scanned
pages? The measurements, the owner's decisions and the questions left for each milestone are in
[`docs/milestones/M182-M185.md`](docs/milestones/M182-M185.md), and are **not restated here**. One
PR per milestone. Build in number order.

- **M182** · Not started · **Read a scan's words** — the engine reads a page's words with OCR, each with its
  box, and a bridge tool returns them without writing a file. While the English file is not
  chosen, the caller picks one from a folder. *Core and bridge.*
- **M183** · Not started · **Make a searchable copy, with corrections** — write the words as hidden text to a
  new file, from OCR or from a caller's corrections. *Core and bridge.*
- **M184** · Not started · **"Make Searchable" in the app** — read the pages that have no text, with progress
  and a cancel button. *App.*
- **M185** · Not started · **Correct words in the app** — retype a word, add one the OCR missed, delete junk.
  *App.*

### 2026-11-23 · M181 · Several edits to one document in one call · Not started

**Planned 2026-11-23**, from the owner's question: how can a caller make several edits without
leaving a file behind after each one? The design, the owner's decisions and what was rejected are in
[`docs/milestones/M181.md`](docs/milestones/M181.md), and are **not restated here**. One PR. Build
in number order, after M179 and M180. Only M179 must come first.

- **M181** · Not started · **Several edits to one document in one call** — a new write tool takes a list of
  steps and writes one file. Each step is a call to `fill_form`, `annotate`, `redact_text`,
  `redact_regions`, `set_outline`, `rotate` or `flatten`. No step may delete or reorder pages.
  *Bridge only.*

### 2026-11-22 · M179 · The bridge's text in one folder · Not started

**Planned 2026-11-22**, from the owner's review of the `annotate` tool's text. Every word the bridge
shows agents and people about its tools comes from Markdown files in one folder, one file per tool.
The decisions, the four parts, the order with M180 and what was rejected are in
[`docs/milestones/M179.md`](docs/milestones/M179.md), and are **not restated here**. One PR per
part. Build in number order, and all of it before M180.

- **M179** · Not started · **All the bridge's text in one folder, one file per tool** — four parts: move each
  tool's description and reference into its file; move the text that is not about one tool; take
  Claude Desktop's text from the files; list each tool's parameters in its file. *Bridge only.*

### 2026-11-20 · M178 · `annotate`'s description says how to search for a phrase · Done

Done: [M178](docs/milestones/M178.md).

### 2026-11-17 · M180 · The bridge's cost to every session · Not started

**Planned 2026-11-17**, from the owner's question: how much context does the bridge take in a
session that never works on a PDF? The measurements, the six parts, what was rejected and the
owner's open questions are in [`docs/milestones/M180.md`](docs/milestones/M180.md), and are **not
restated here**. One PR per part. Build in number order, after M179.

- **M180** · Not started · **The bridge takes less room in sessions that do not use it** — six parts: measure
  what each client loads and pin the sizes; move "what survives a write" out of the instructions;
  remove the parameter titles, and decide whether to drop "or nothing" from optional parameters;
  shorter descriptions; say the cost in the install guides; and, only
  if a client needs it, a switch to offer fewer tools. *Bridge only.*

### 2026-11-12 · M177 · A SHA256SUMS a user can check · Done

Done: [M177](docs/milestones/M177.md).

### 2026-11-12 · M176 · The bridge says which version it is · Done

Done: [M176](docs/milestones/M176.md).

### 2026-11-12 · M175 · The pointer changes before a click · Done

Done: [M175](docs/milestones/M175.md).

### 2026-11-08 · M167–M174 · Linting, dead code and type checking · Done

**Planned 2026-11-08.** The owner answered the proposal's three questions the same day: no formatter
for now, mypy for types, and `lint` and `typecheck` as required status checks. The strategy, the
measurements, the rules for each surface, how the checks run in CI, and the decisions with their
reasons are in `PLAN.md` §*Linting, dead code and type checking*, and are **not restated here**.
Same conventions as the other roadmaps: one PR per milestone, or per part where a milestone has
parts. Build in number order, except that M172 needs only M167.

M174 was added to this roadmap on 2026-11-11.

Done: [M167](docs/milestones/M167.md), [M168](docs/milestones/M168.md), [M169](docs/milestones/M169.md), [M170](docs/milestones/M170.md), [M171](docs/milestones/M171.md), [M172](docs/milestones/M172.md), [M172.1](docs/milestones/M172.md), [M172.2](docs/milestones/M172.md), [M173](docs/milestones/M173.md), [M173.1](docs/milestones/M173.md), [M173.2](docs/milestones/M173.md), [M174](docs/milestones/M174.md), [M174.1](docs/milestones/M174.md), [M174.2](docs/milestones/M174.md), [M174.3](docs/milestones/M174.md).

### 2026-11-06 · M166 · A text box keeps all of its text, in KlarPDF and in the file · Done

Done: [M166](docs/milestones/M166.md).

### 2026-11-06 · M165 · A drag survives what the page does around it · Done

Done: [M165](docs/milestones/M165.md).

### 2026-11-04 · M164 · A text box looks even, and its text is saved where KlarPDF shows it · Done

Done: [M164](docs/milestones/M164.md).

### 2026-11-04 · M163 · A text box another program moved keeps its look · Done

Done: [M163](docs/milestones/M163.md).

### 2026-11-02 · M162 · The weekly audit passes again, and the bridge keeps its error messages on `mcp` 2.3 · Done

Done: [M162](docs/milestones/M162.md).

### 2026-11-02 · M161 · An encrypted file with no `/ID` still opens after a save · Done

Done: [M161](docs/milestones/M161.md).

### 2026-11-02 · M160 · A fit never chases its own scrollbar · Done

Done: [M160](docs/milestones/M160.md).

### 2026-10-02 · M159 · The dev lock and the bridge's lock pin the same versions · Done

Done: [M159](docs/milestones/M159.md).

### 2026-10-02 · M158 · `pyjwt` 2.14.0 → 2.15.1 and `pypdf` 6.17.0 → 6.19.0: crafted-input DoS advisories · Done

Done: [M158](docs/milestones/M158.md).

### 2026-09-29 · M157 · `pyjwt` 2.13.0 → 2.14.0: a malformed key aborts a JWK Set · Done

Done: [M157](docs/milestones/M157.md).

### 2026-09-26 · M156 · pypdf leaves the installer; the fallback engine it served is removed · Done

Done: [M156](docs/milestones/M156.md).

### 2026-09-25 · M155 · Shapes without a border · Done

Done: [M155](docs/milestones/M155.md).

### 2026-09-24 · M154 · A style change on several shapes changes only that setting · Done

Done: [M154](docs/milestones/M154.md).

### 2026-09-24 · M153 · Lists and menus leave the desktop on WSL · Done

Done: [M153](docs/milestones/M153.md).

### 2026-09-19 · M149–M152 · The open issues · Done

Grouping and order in `PLAN.md` §*The open issues, grouped* — **not restated here**. Every open
GitHub issue except [#352](https://github.com/utyagi24/klarpdf/issues/352) and
[#370](https://github.com/utyagi24/klarpdf/issues/370) (owner, 2026-09-19). Each milestone's
diagnosis and design happen in the session that builds it, and its open questions are settled with
the owner then. Same conventions: **one PR per milestone, or per part** where a milestone has parts;
record it as done in its file on merge (`CLAUDE.md` §*Where things live*). Build in number order.

Fixes for issues filed after this plan are listed under their own dates.

Done: [M149](docs/milestones/M149.md), [M150](docs/milestones/M150.md), [M150.1](docs/milestones/M150.md), [M150.2](docs/milestones/M150.md), [M151](docs/milestones/M151.md), [M152](docs/milestones/M152.md), [M152.1](docs/milestones/M152.md), [M152.2](docs/milestones/M152.md).

### 2026-09-18 · M147 · The core's folders hold only the core · Done

Done: [M147](docs/milestones/M147.md).

### 2026-09-18 · M146 · The shared core is what the bridge loads, and a test pins it · Done

Done: [M146](docs/milestones/M146.md).

### 2026-09-16 · M144 · `httpx2` 2.10.0 → 2.12.0: three advisories in the bridge's HTTP client · Done

Done: [M144](docs/milestones/M144.md).

### 2026-09-09 · M143 · The installer stops guessing which scope you meant · Done

Done: [M143](docs/milestones/M143.md), [M143.1](docs/milestones/M143.md).

### 2026-09-07 · M138–M142, M145 and M148 · Document structure for agents · Done · M142 put off

Design in `PLAN.md` §M138–M140 — **not restated here**. Same conventions: **one PR per milestone**,
record it as done in its file on merge (`CLAUDE.md` §*Where things live*). Scoped **2026-09-07** from a session comparing the bridge against a
competing multi-format document MCP server, and then against the owner's own three goals: structural information for agents when a PDF has no bookmarks; *enriching* PDFs by writing
that structure back as real bookmarks; and a Markdown rendering. The third is **not** scheduled —
it is carried in §Open follow-ups.

The session's finding is what set the order. On the owner's `WH-1000XM6.pdf` — 146 pages, **zero
bookmarks**, RC4-encrypted — the printed contents page is built from **591 named-destination link
annotations**, and those links carry title, target page **and** indent-derived level. A throwaway
script recovered **65 entries spanning pages 13–140** and wrote them with `set_toc`: encryption and
permissions intact, **+14.7 KB appended** to a 2.7 MB file. So structure does not have to be
inferred for a large class of documents — it is already in the file, and the bridge had no way to
read it. **M138 + M139 + agent judgement is the shippable feature**; M140 is the fallback for what
is left over.

**Amended 2026-09-10, after M139 shipped. The build order is `M141 → M140 → M142`** — decided by
the owner that day, and it is deliberately *not* numeric. Two findings moved it, one about value and
one about correctness.

**Value: "the fallback for what is left over" undersells M140.** The owner's question found the gap
— a document with only high-level bookmarks, whose caller wants second-level ones inserted, is
served by **nothing the bridge has**. `get_outline` gives the existing tree but not what is inside a
section; `get_links` does not help, because a document that already ships bookmarks usually has no
printed linked contents page; and `extract_text` returns plain strings with no weight, which is the
one signal separating an unnumbered subheading from body text set at the same size (measured:
Helvetica-Bold 10 pt against a 10 pt body reads identically through it). **Enrichment is the other
half of M139, not a leftover.**

**Correctness: M142 was scheduled ahead of a milestone it declares a dependency on.** Its own entry
says *"Depends on M140 + M141"* and `PLAN.md` §M142 says it *"depends on M140 and M141 landing
first"*, while it sat above M140 in this list. That sequence could not be executed as written, and
it was the one unambiguous error here.

**But M141 stays ahead of M140, and the first proposal to make the order numeric was wrong.** M140's
`in_table` flag needs table detection, and M141 is where that machinery lands together with the
decision M141 settles about how to call it (as rebuilt 2026-09-13: a drawn grid, or ruled and shaded
rows, else a decline — `PLAN.md` §M141). Building M140 first would mean making that call independently and probably differently. The
1→2 demotion of M140 encoded real engineering reasoning; only M142's placement did not. So M142
moves to the end and nothing else does. Argument and measurements in `PLAN.md` §M140 → *Ordering*.

**Amended 2026-09-17: the build order is `M141 → M140 → M145 → M142`.** The owner asked whether the
bridge should also list a document's charts and tables with their titles. Measured and decided the
same day: **no chart list**, because a PDF has no chart object and a prototype chart finder was
wrong on half the chart pages it was checked on. **Table titles get fixed first (M145)**, because
`get_tables` already titles every table but not reliably, and M142 prints what it returns. Both
arguments are in `PLAN.md` §M145.

**Amended 2026-09-18: M142 is deferred** (owner: *"I want to put off export to markdown for now"*).
The roadmap ends at M145. M142's design and its prototype stand unchanged, and when it is picked up
it still comes after M145, for the reason above.

Done: [M138](docs/milestones/M138.md), [M138.1](docs/milestones/M138.md), [M138.2](docs/milestones/M138.md), [M138.3](docs/milestones/M138.md), [M138.4](docs/milestones/M138.md), [M138.5](docs/milestones/M138.md), [M139](docs/milestones/M139.md), [M139.1](docs/milestones/M139.md), [M140](docs/milestones/M140.md), [M141](docs/milestones/M141.md), [M145](docs/milestones/M145.md), [M148](docs/milestones/M148.md).

- **M142** · Put off · **`extract_markdown`** — ***deferred by the owner, 2026-09-18; not scheduled.*** A Markdown rendering of a page range, built on M140 and M141
  with **no new dependency**. Prototyped before being scheduled: headings by weight/size, ruled
  tables exactly, and **multi-column reading order** all work; a partially-ruled financial table, a
  structured side panel, a drop cap and justified single-word lines are the known holes. **Binding
  rule: a table that cannot be reconstructed is emitted as-is with a note, never as a mangled grid**
  — the third application of *report the uncertainty, never paper over it*, after M140's `in_table`
  and M141's `continues_from`. A **separate tool**, not a `format` flag on `extract_text`, because
  the cost differs by two orders of magnitude (~930 pages/s against 6.9). Depends on M140 + M141,
  and on M145 (added 2026-09-17), so that it does not print a chart read as a table.
  Design, and why `pymupdf4llm` is rejected, in `PLAN.md` §M142.

### 2026-09-05 · M137 · The dev lock is compiled off Windows, and the runbook said otherwise · Done

Done: [M137](docs/milestones/M137.md).

### 2026-09-04 · M133–M136 · How the bridge is installed · Done

**Scoped 2026-09-04** — a four-milestone sequence changing how the bridge is shipped, from the
owner's question *"I am thinking of changing how we ship our MCP and how the end user can install/
configure it easily."* Each milestone depends on the one before it. Every decision, every
rejection and every measurement behind them is in
`PLAN.md` §M133–M136 — **not restated here**. The headline: the install goes from nine commands to
`python install.py`, or to `uvx --from klarpdf klarpdf-mcp` for anyone who already has `uv`.

Done: [M133](docs/milestones/M133-M136.md), [M134](docs/milestones/M133-M136.md), [M135](docs/milestones/M133-M136.md), [M136](docs/milestones/M133-M136.md).

### 2026-08-31 · M132 · The bridge installs on the Python people have · Done

Done: [M132](docs/milestones/M132.md).

### 2026-08-28 · M131 · The release ships the bundle it is named after · Done

Done: [M131](docs/milestones/M131.md).

### 2026-08-28 · M130 · A test that could not be run in the environment it was written for · Done

Done: [M130](docs/milestones/M130.md).

### 2026-08-27 · M129 · The bundle ships the lock it installs from · Done

Done: [M129](docs/milestones/M129.md).

### 2026-08-27 · M128 · The bundle declared a Python requirement no Python could satisfy · Done

Done: [M128](docs/milestones/M128.md).

### 2026-08-27 · M127 · The bundle could not be built on the platform that ships it · Done

Done: [M127](docs/milestones/M127.md).

### 2026-08-27 · M126 · The release check that was written down but never run · Done

Done: [M126](docs/milestones/M126.md).

### 2026-08-27 · M125 · A skip says its own name and its own reason · Done

Done: [M125](docs/milestones/M125.md).

### 2026-08-27 · M124 · A sandbox refusal is not a failure to open a file · Done

Done: [M124](docs/milestones/M124.md).

### 2026-08-27 · M123 · The Windows half of the suite, which nothing had ever run · Done

Done: [M123](docs/milestones/M123.md).

### 2026-08-27 · M122 · The no-socket guard stops catching asyncio instead of us · Done

Done: [M122](docs/milestones/M122.md).

### 2026-08-26 · M121 · Insert Blank Page leaves you looking at the page you made · Done

Done: [M121](docs/milestones/M121.md).

### 2026-08-26 · M120 · A shape stops resizing itself on every save · Done

Done: [M120](docs/milestones/M120.md).

### 2026-08-26 · M119 · The same mistake, a different exception on each platform · Done

Done: [M119](docs/milestones/M119.md).

### 2026-08-26 · M118 · The boundaries M113 stopped one step short of · Done

Done: [M118](docs/milestones/M118.md).

### 2026-08-25 · M117 · An append should write the mark you added, not the two hundred already there · Done

Done: [M117](docs/milestones/M117.md).

### 2026-08-24 · M116 · Adding a highlight appends 1,865 bytes instead of rewriting 8.8 MB · Done

Done: [M116](docs/milestones/M116.md).

### 2026-08-23 · M115 · The app and the bridge were writing PDFs with different engines · Done

Done: [M115](docs/milestones/M115.md), [M115.1](docs/milestones/M115.md).

### 2026-08-22 · M114 · A mark on one page rewrites all 572 · Done

Done: [M114](docs/milestones/M114.md).

### 2026-08-21 · M113 · What TC-012 and TC-013 found in M101 · Done

Done: [M113](docs/milestones/M113.md).

### 2026-08-21 · M112 · The bridge can edit an annotation, not only add one · Not started

- **M112** · Not started · *(unplanned)* **The bridge can *edit* an annotation, not only add one** — owner-asked
  2026-08-21, correcting an earlier framing in the same session. The app handles other tools' marks
  **well**: M66 deletes a foreign annotation, M67 moves one with its appearance intact, M68 **adopts**
  one on double-click into an ordinary editable KlarPDF mark, M90.4 shows its note — after which
  recolouring, re-noting and merging all work. The gap is that the **bridge has none of it**: after
  M101 an agent can read a colleague's marks and add beside them, and that is all. M101 scoped this
  out correctly for that milestone, but an undated exclusion is how a decision becomes a permanent
  gap. **Why it matters:** M101's review loop assumes the person reviews *in KlarPDF*, and reviewers
  use whatever their employer installed — so a real round trip comes back carrying Acrobat or Edge
  marks, against which the bridge can only stack. Adoption is the principled answer and already
  exists. **Naming a mark is this milestone's hard part, and it is unsolved** — an earlier draft of
  this entry said `fingerprint()` already provided one and scheduled it into the M101 fix PR;
  measurement withdrew that. For our own marks the identifier **silently rebinds**: PyMuPDF names
  annotations by *position* (`fitz-A0`, `fitz-A1`, …) and our marks are re-created from descriptors
  on every save, so after one mark absorbs another, an id that meant one highlight resolves to a
  different one — an edit sent to it hits the wrong mark with no error. Whether foreign marks carry
  a better name is **unverified**: both corpus files checked turned out to have been annotated by
  this app under its old codename. Design in `PLAN.md` §M112 — *WSL*

### 2026-08-21 · M111 · The export paths never followed M93, and one of them reports a number it does not write · Done

Done: [M111](docs/milestones/M111.md).

### 2026-08-21 · M110 · The save's cleanup level must follow the route, not the file · Done

Done: [M110](docs/milestones/M110.md).

### 2026-08-19 · M109 · A redaction that re-encodes an image says so · Done

Done: [M109](docs/milestones/M109.md).

### 2026-08-19 · M108 · The residual counts said spellings and meant places · Done

Done: [M108](docs/milestones/M108.md).

### 2026-08-19 · M107 · A redaction that lands inside a longer word · Done

Done: [M107](docs/milestones/M107.md).

### 2026-08-18 · M106 · Unknown parameters are dropped in silence · Done

Done: [M106](docs/milestones/M106.md).

### 2026-08-18 · M105 · The tool descriptions are truncated in transit · Done

Done: [M105](docs/milestones/M105.md).

### 2026-08-18 · M103 · What the reply says about what it never looked at · Done

Done: [M103](docs/milestones/M103.md).

### 2026-08-17 · M102 · The safety net crashed instead of firing · Done

Done: [M102](docs/milestones/M102.md).

### 2026-08-16 · M99–M101 · MCP capability milestones · Done

Three bridge milestones the hands-on test sessions asked for. Design: `PLAN.md` §Planned next — MCP
capability milestones (M99–M101). M101 was re-scoped on 2026-08-20; its file says why.

Done: [M99](docs/milestones/M99.md), [M100](docs/milestones/M100.md), [M101](docs/milestones/M101.md).

### 2026-08-16 · M98 · The two silent failures redaction had no counterweight for · Done

Done: [M98](docs/milestones/M98.md).

### 2026-08-16 · M97 · A region box may cover more than one line · Done

Done: [M97](docs/milestones/M97.md).

### 2026-08-16 · M96 · A neighbouring line vetoed a whole-word match · Done

Done: [M96](docs/milestones/M96.md).

### 2026-08-15 · M95 · A verification that can fail · Done

Done: [M95](docs/milestones/M95.md).

### 2026-08-13 · M94 · What the bridge would not tell a caller · Done

Done: [M94](docs/milestones/M94.md).

### 2026-08-13 · M93 · A save no longer throws away the document it was given · Done

Done: [M93](docs/milestones/M93.md).

### 2026-07-30 · M92 · Mouse-wheel scrolling · Done

Done: [M92](docs/milestones/M92.md), [M92.1](docs/milestones/M92.md), [M92.2](docs/milestones/M92.md), [M92.3](docs/milestones/M92.md), [M92.4](docs/milestones/M92.md), [M92.5](docs/milestones/M92.md), [M92.6](docs/milestones/M92.md).

### 2026-07-29 · M91 · Whitespace fidelity, glyph legibility, reading position · Done

Done: [M91](docs/milestones/M91.md), [M91.1](docs/milestones/M91.md), [M91.2](docs/milestones/M91.md), [M91.3](docs/milestones/M91.md), [M91.4](docs/milestones/M91.md).

### 2026-07-27 · M90 · Notes: the interface · Done

Done: [M90](docs/milestones/M90.md), [M90.1](docs/milestones/M90.md), [M90.2](docs/milestones/M90.md), [M90.3](docs/milestones/M90.md), [M90.4](docs/milestones/M90.md).

### 2026-07-27 · M89 · The rest of the reading-input conventions · Done

Done: [M89](docs/milestones/M89.md), [M89.4](docs/milestones/M89.md), [M89.5](docs/milestones/M89.md), [M89.6](docs/milestones/M89.md).

### 2026-07-27 · M88 · DPI correctness: what "100%" means · Done

Done: [M88](docs/milestones/M88.md), [M88.5](docs/milestones/M88.md), [M88.6](docs/milestones/M88.md).

### 2026-07-27 · M87 · Render-resource discipline · Done

Done: [M87](docs/milestones/M87.md), [M87.1](docs/milestones/M87.md), [M87.2](docs/milestones/M87.md), [M87.3](docs/milestones/M87.md).

### 2026-07-27 · M86 · The two cheap zoom fixes · Done

Done: [M86](docs/milestones/M86.md), [M86.1](docs/milestones/M86.md), [M86.2](docs/milestones/M86.md).

Two notes written on 2026-07-27, with this milestone's plan:

- **Corner-case document analysis** (`PLAN.md` §The corner-case document) — `IAS_CaseStudy.pdf`,
  owner-supplied: 75.6 MB, 18 pages of 1920×1080 pt, **no text layer**, 95 MB of embedded images.
  Opens in **11.19 s**, of which **10.0 s is `fz_run_display_list`** — decoding imagery, not our
  overhead. Corrects two planning assumptions: such documents are **decode-bound, so render cost is
  flat across scale** (M83 costs them ~3× memory but no extra time — an earlier estimate of ~3× slower
  was wrong), and **every distinct zoom re-decodes every visible page** (47–126 ms at the same zoom,
  1976–4831 ms at a new one), which is the reported zoom lag.
- **Deferred, with the condition to revisit** (`PLAN.md` §Deferred): **C** pixmap preview during the
  gesture — only if M86 + M87.1 leave zoom sluggish; **independent of E**, and E would make C *more*
  valuable, not redundant (owner correction). **D** quantised zoom ladder — argued against, recorded
  so it isn't re-proposed as a free win. **E** background rendering — the only item that answers "the
  app must not appear blocked on a heavy document"; all rendering is synchronous today (verified: zero
  threading in the codebase). Owner call was **F now, E only if still needed after M86 + M87.1** — and the
  corner-case measurement above **has met that gate**: 1–3 s per page per new zoom is irreducible
  decode work, so A/B/F reduce how often we pay it but only E stops the freeze. Now a scheduling
  question, not a justification one.

### 2026-07-27 · M85 · Current-page tracking is wrong for short pages · Done

Done: [M85](docs/milestones/M85.md), [M85.1](docs/milestones/M85.md), [M85.2](docs/milestones/M85.md).

### 2026-07-27 · M84 · Highlights render dull because the preview alpha-blends what the file multiplies · Done

Done: [M84](docs/milestones/M84.md), [M84.1](docs/milestones/M84.md), [M84.2](docs/milestones/M84.md).

### 2026-07-27 · M83 · The annotations tuple is heterogeneous, and only four of five hit-tests know it · Done

Done: [M83](docs/milestones/M83.md), [M83.1](docs/milestones/M83.md), [M83.2](docs/milestones/M83.md).

### 2026-07-27 · M82 · Foreign text markup is draggable, and it steals the press from text selection · Done

Done: [M82](docs/milestones/M82.md), [M82.1](docs/milestones/M82.md), [M82.2](docs/milestones/M82.md).

### 2026-07-27 · M81 · Notes: the model, the round-trip, and the data loss it cures · Done

Done: [M81](docs/milestones/M81.md), [M81.1](docs/milestones/M81.md), [M81.2](docs/milestones/M81.md), [M81.3](docs/milestones/M81.md).

### 2026-07-27 · M80 · Ctrl+wheel pointer zoom, and the input-conventions audit · Done

Done: [M80](docs/milestones/M80.md).

### 2026-07-22 · M71–M79 · GUI tranche R6, "Simplify & Read" · Done

Added to the GUI feature tranche (R1–R5, below) on 2026-07-22, from the macOS-Preview UI comparison
session. Spec and the decided-against list: `PLAN.md` §GUI feature roadmap → R6. Shipped in v0.16.1.

Done: [M71](docs/milestones/M71.md), [M71.1](docs/milestones/M71.md), [M72](docs/milestones/M72.md), [M73](docs/milestones/M73.md), [M74](docs/milestones/M74.md), [M75](docs/milestones/M75.md), [M75.1](docs/milestones/M75.md), [M76](docs/milestones/M76.md), [M76.1](docs/milestones/M76.md), [M76.2](docs/milestones/M76.md), [M77](docs/milestones/M77.md), [M77.1](docs/milestones/M77.md), [M78](docs/milestones/M78.md), [M78.1](docs/milestones/M78.md), [M78.2](docs/milestones/M78.md), [M78.3](docs/milestones/M78.md), [M78.4](docs/milestones/M78.md), [M78.5](docs/milestones/M78.md), [M78.6](docs/milestones/M78.md), [M78.7](docs/milestones/M78.md), [M78.8](docs/milestones/M78.md), [M79](docs/milestones/M79.md), [M79.1](docs/milestones/M79.md), [M79.2](docs/milestones/M79.md), [M79.3](docs/milestones/M79.md).

Also done in R6, without a milestone number:

- **Dashed stroke style** (owner request while testing R6; extends M74's "line ends as style").
  `Line` / `Shape` / `InkStroke` gain a `dashed` bool: PyMuPDF bakes it as a PDF `/BS /D` border on
  line/square/circle/ink and reads it back on reopen, so the solid/dashed choice round-trips with no
  extra model state (the array is re-derived from the width at bake, scaled so a thick line dashes
  boldly). The style picker's **"Width" sub-menu becomes "Line Style"** — the three thicknesses plus
  a Solid/Dashed radio group (independent groups); `_drawn_pen` dashes the preview to match the bake;
  draw + restyle-in-place carry it like colour. **Trap fixed**: PyMuPDF silently writes no `/D` for
  *float* dash values, so `_dash_array` returns ints (the round-trip test catches it). Both renders
  verified to match (overlay + baked PDF). — *Windows (headless + offscreen GUI)* — 16 new tests,
  1178 green ([#169](https://github.com/utyagi24/klarpdf/pull/169))

<a id="gui-feature-tranche-r1-r5"></a>

### 2026-07-18 · M45–M70 · GUI feature tranche R1–R5 · Done

Spec, per-milestone scope, and the binding **design budgets** (UI / lightness / honesty) in
`PLAN.md` §GUI feature roadmap. Owner-decided **2026-07-18** (23 features approved; radio-button
groups rejected → §Future enhancements); **R6 added 2026-07-22** from the macOS-Preview UI
comparison session (spec + the decided-against list in `PLAN.md` §GUI feature roadmap → R6). Same
conventions: **one PR per milestone**;
⭐ = keystone. **Zero new dependencies** across the tranche. Versions provisional
(v0.12.0 → v0.16.0 if the MCP bridge ships v0.11.0 first; assigned at tag time). (**R#** = release —
**G#** already belongs to the Public-Release Readiness milestones below.)

**R1 — "Navigate & Polish"** (prov. v0.12.0)

Done: [M45](docs/milestones/M45.md), [M46](docs/milestones/M46.md), [M47](docs/milestones/M47.md), [M48](docs/milestones/M48.md), [M49](docs/milestones/M49.md), [M50](docs/milestones/M50.md).

Also done in R1, without a milestone number:

- **R1 polish — the Tools menu** ([#123](https://github.com/utyagi24/klarpdf/pull/123); owner-decided during the stack review): the tranche's one
  budgeted top-level menu (`PLAN.md` §Design budgets) lands with the tools it was reserved for —
  Select/Grab and the armed one-shots (Text Box · Highlight · Redact ×2 · Crop + Remove Crop) move
  out of View into **Tools**; **Rotate Left/Right moves to Edit** beside the other page operations
  (it is a real, saved edit — the View placement implied a view-only spin). Shortcuts and the
  toolbar are unchanged; R3's Markup/Draw and R4's Stamp land straight into Tools.

**R2 — "Document Hygiene"**

Done: [M51](docs/milestones/M51.md), [M52](docs/milestones/M52.md), [M53](docs/milestones/M53.md), [M54](docs/milestones/M54.md), [M55](docs/milestones/M55.md).

**R3 — "Markup Tools"**

Done: [M56](docs/milestones/M56.md), [M57](docs/milestones/M57.md), [M58](docs/milestones/M58.md), [M59](docs/milestones/M59.md), [M59.5](docs/milestones/M59.md), [M59.6](docs/milestones/M59.md), [M59.7](docs/milestones/M59.md), [M59.8](docs/milestones/M59.md), [M59.9](docs/milestones/M59.md), [M59.10](docs/milestones/M59.md), [M59.11](docs/milestones/M59.md), [M59.12](docs/milestones/M59.md), [M59.13](docs/milestones/M59.md), [M60](docs/milestones/M60.md).

**R4 — "Stamp, Sign & Watermark"**

Done: [M61](docs/milestones/M61.md), [M62](docs/milestones/M62.md), [M63](docs/milestones/M63.md), [M63.1](docs/milestones/M63.md), [M63.2](docs/milestones/M63.md), [M64](docs/milestones/M64.md).

Skipped: ~~**M65** Verify + release → tag~~ — **skipped by owner call (2026-07-20)**; R4's features
ship with the next published release. Work continues at **R5 (M66)**.

**R5 — "Foreign Annotations & Form Fields"**

Done: [M66](docs/milestones/M66.md), [M67](docs/milestones/M67.md), [M68](docs/milestones/M68.md), [M69](docs/milestones/M69.md), [M69.1](docs/milestones/M69.md), [M69.2](docs/milestones/M69.md), [M69.3](docs/milestones/M69.md), [M69.4](docs/milestones/M69.md), [M69.5](docs/milestones/M69.md), [M69.6](docs/milestones/M69.md), [M69.7](docs/milestones/M69.md), [M69.8](docs/milestones/M69.md), [M69.9](docs/milestones/M69.md), [M69.10](docs/milestones/M69.md), [M69.11](docs/milestones/M69.md), [M69.12](docs/milestones/M69.md), [M69.13](docs/milestones/M69.md), [M69.14](docs/milestones/M69.md), [M69.15](docs/milestones/M69.md), [M69.16](docs/milestones/M69.md), [M70](docs/milestones/M70.md).

### 2026-06-28 · G1–G8 · Public-release readiness: go open source under AGPL-3.0 · In progress

**The repo is public** as of **2026-07-17**, as an `AGPL-3.0-or-later` project — the flip (G8) is done.
**G1–G5, G7 and G8 are complete, and so is `G6 Part 2` (enrol in GitHub Sponsors, 2026-09-24).**
All that is left is to confirm the repository page shows its Sponsor button, and nothing depends
on it. Independent of the v0.11.0 MCP roadmap — this track landed first. Full
execution detail in `PLAN.md` §Public-release readiness (plan introduced in
[#83](https://github.com/utyagi24/pdfproj/pull/83)). **One PR per item**; record it as done in its file on merge (`CLAUDE.md` §*Where things live*). Steps were ordered — **G1 ran first, while the repo was still private**, and the
flip itself was a manual GitHub action, not a PR. The pre-public hygiene scan was clean (no secrets in
tree or history; `.gitignore` excludes build artifacts/wheels/`report.json`; CI uses `${{ secrets.* }}`).

Done: [G1](docs/milestones/G1.md), [G2](docs/milestones/G2.md), [G3](docs/milestones/G3.md), [G4](docs/milestones/G4.md), [G5](docs/milestones/G5.md), [G5.1](docs/milestones/G5.md), [G7](docs/milestones/G7.md), [G8](docs/milestones/G8.md).

- **G6** · In progress · Donations — repo + product — let users support the project. **Platform: GitHub Sponsors**
  (decision gate closed) — same host as the source link, so supporting the project introduces no
  third-party domain into the app or the repo. Open-source + donations is fully AGPL-compatible.
  - Done: **Part 1 — the code** — `.github/FUNDING.yml` (`github: utyagi24`); README **Support** section
    + Sponsor badge; **Help ▸ Donate…** (extends the G4 Help menu, grouped with *View Source* — the
    separator splits "opens a dialog" from "hands a URL to the browser") + an About-dialog link, both
    via `QDesktopServices.openUrl` on **user click only, so the offline / no-telemetry guarantee holds**
    (the app opens no socket itself). A test asserts `FUNDING.yml` and `ui/about.py` name the *same*
    account — see the trap below. — *WSL + WSLg* — [#107](https://github.com/utyagi24/klarpdf/pull/107)
  - Done: **Part 2 — enrol the account in GitHub Sponsors (manual; the actual gate)** — Stripe +
    identity + GitHub review, so it takes **days**, not minutes: start it early. Verify with
    `gh api graphql -f query='{user(login:"utyagi24"){hasSponsorsListing}}'` → currently **`false`**.
    **The trap:** `https://github.com/sponsors/utyagi24` does **not** 404 without a listing — GitHub
    silently **redirects it to the plain profile page**, so a dead Donate link is indistinguishable
    from a working one, in the app and in CI. Nothing automated can catch this; hence the one-time
    gate in `RELEASE.md` §3, to be checked before the first release that ships the menu item.
    **This is now the only thing standing between the project and a finished public-release track**
    (G1–G5, G7, G8 all done). Two consequences of that ordering, both live today:
    - the in-app **Help ▸ Donate…** and About link **already shipped** in v0.10.0, so they currently
      lead to a silent redirect to the plain profile — harmless, but wrong;
    - the repo **Sponsor button** (the check moved here from G8) needs the repo public — ✅ since
      2026-07-17 — *and* the listing. So the listing is now the sole remaining blocker for it.
    Verify both once enrolled: `hasSponsorsListing` → `true`, and the Sponsor button renders on the
    repo page. — *GitHub account*
    **Enrolled** (owner, 2026-09-24). `hasSponsorsListing` is now `true`, the listing is public, and
    `https://github.com/sponsors/utyagi24` answers 200 with no redirect, so the in-app link works.
    **The Sponsor button is not confirmed yet.** The repository page as GitHub served it on
    2026-09-24 had no Sponsor button, only the README's own links. GitHub may add the button after
    the page loads, so the owner confirms it on the page. If it is missing, it is the repository's
    *Sponsorships* setting (Settings ▸ General ▸ Features).

### 2026-06-22 · M38.5 and M39–M44 · The MCP / Agent Bridge · Done

Spec + architecture in `PLAN.md` §MCP / Agent Bridge roadmap. Same conventions: **one PR per
milestone**, record it as done in its file on merge (`CLAUDE.md` §*Where things live*). ⭐ marks the keystone (GUI-free, fully headless-testable).
A new MCP server surface (`klarpdf/mcp_bridge/` package) that reuses the GUI-free `klarpdf/model/` core **without PySide6**
and ships as a separate optional component — the `klarpdf-setup-x64.exe` audit surface is untouched.

**Scheduled 2026-08-12** after a premise review (the roadmap was written 2026-06-22 and sat while
R1–R6 shipped). The eight decisions it settled, and the premises that died with it, are in
`PLAN.md` §MCP / Agent Bridge roadmap → Revision note (2026-08-12) — **not restated here**. Two
status facts that belong here: the reserved **v0.11.0 is spent** (v0.12.0 → v0.17.1 shipped past it),
so M44 assigns a version at tag time; and the bridge goes **before** the three remaining 1.0 gate
items, which are independent of it.

Done: [M38.5](docs/milestones/M38.md), [M39](docs/milestones/M39.md), [M40](docs/milestones/M40.md), [M41](docs/milestones/M41.md), [M42](docs/milestones/M42.md), [M43](docs/milestones/M43.md), [M43.1](docs/milestones/M43.md), [M43.2](docs/milestones/M43.md), [M43.3](docs/milestones/M43.md), [M44](docs/milestones/M44.md).

### 2026-06-20 · M32, M33 and M38 · v0.9.0, "Encrypted & Links" · Done

Spec: `PLAN.md` §Next roadmap (v0.5–v0.9). Re-scoped out of v0.7.0 on 2026-06-20.

Done: [M32](docs/milestones/M32.md), [M33](docs/milestones/M33.md), [M38](docs/milestones/M38.md).

### 2026-06-19 · M35–M37 · v0.8.0, "Images" · Done

Spec: `PLAN.md` §Next roadmap (v0.5–v0.9).

Done: [M35](docs/milestones/M35.md), [M36](docs/milestones/M36.md), [M37](docs/milestones/M37.md).

> Pre-release polish (owner, 2026-06-20): clearer multi-page selection in the sidebar + vertically
> centred fitting page ([#52](https://github.com/utyagi24/pdfproj/pull/52)) and vertically centred
> text-box text ([#53](https://github.com/utyagi24/pdfproj/pull/53)).

### 2026-06-18 · M31 and M34 · v0.7.0, "Round-trip & Export" · Done

Spec: `PLAN.md` §Next roadmap (v0.5–v0.9).

Done: [M31](docs/milestones/M31.md), [M31.5](docs/milestones/M31.md), [M34](docs/milestones/M34.md).

> Re-scope (owner, 2026-06-20): encrypted-PDF (M32) + internal-link remap (M33) moved **out of
> v0.7.0** to a new **v0.9.0**, so the image work (v0.8.0) ships next.

### 2026-06-18 · M27–M30 · v0.6.0, "Rich Text & Live Preview" · Done

Spec: `PLAN.md` §Next roadmap (v0.5–v0.9).

Done: [M27](docs/milestones/M27.md), [M28](docs/milestones/M28.md), [M29](docs/milestones/M29.md), [M30](docs/milestones/M30.md).

### 2026-06-18 · M23–M26 · v0.5.0, "File Safety & Output" · Done

Spec: `PLAN.md` §Next roadmap (v0.5–v0.9).

Done: [M23](docs/milestones/M23.md), [M24](docs/milestones/M24.md), [M25](docs/milestones/M25.md), [M26](docs/milestones/M26.md).

### 2026-06-17 · M16–M19 · v0.3.0, "Interaction & Drag-and-Drop" · Done

Spec: `PLAN.md` §Shipped roadmap (v0.2–v0.4).

Done: [M16](docs/milestones/M16.md), [M17](docs/milestones/M17.md), [M18](docs/milestones/M18.md), [M19](docs/milestones/M19.md).

### 2026-06-16 · M20–M22 · v0.4.0, "Annotate & Redact" · Done

Spec: `PLAN.md` §Shipped roadmap (v0.2–v0.4). The keystone release. Planned on 2026-06-16 as v0.3.0, and moved to v0.4.0 the next day.

Done: [M20](docs/milestones/M20.md), [M21](docs/milestones/M21.md), [M22](docs/milestones/M22.md).

### 2026-06-16 · M10–M15 · v0.2.0, "Polish, Print & Forms" · Done

Spec: `PLAN.md` §Shipped roadmap (v0.2–v0.4).

Done: [M10](docs/milestones/M10.md), [M11](docs/milestones/M11.md), [M12](docs/milestones/M12.md), [M13](docs/milestones/M13.md), [M14](docs/milestones/M14.md), [M15](docs/milestones/M15.md).

### 2026-06-15 · M0–M9 · v0.1.0, the first build · Done

The original build order: `PLAN.md` §Build order and §Execution.
⭐ M1 is the keystone — most correctness risk, GUI-free, fully testable in WSL/CI.

Done: [M0](docs/milestones/M0.md), [M1](docs/milestones/M1.md), [M2](docs/milestones/M2.md), [M3](docs/milestones/M3.md), [M4](docs/milestones/M4.md), [M5](docs/milestones/M5.md), [M6](docs/milestones/M6.md), [M7](docs/milestones/M7.md), [M8](docs/milestones/M8.md), [M9](docs/milestones/M9.md).

---

## 1.0 release readiness

**Toward 1.0 (owner call, 2026-08-01).** The feature roadmap is complete, and **1.0 was deliberately
not taken here**: on a public repo it is a claim about readiness for *other people*, and what remains
open is almost entirely in that category. The gate, all small and all concrete:

- Not started: **Clean-machine install** — the one deferred M9 item: `klarpdf-setup-x64.exe` on Windows with
  **no Python and networking disabled**. It is the first thing a stranger does and has never been
  watched. (Win10 Home has no Sandbox → VirtualBox / spare machine / fresh local user.)
- Done: **The Donate link points at a Sponsors listing that does not exist** — and it *redirects*
  rather than 404s, so no test can catch it. A dead link inside the app. **Fixed** (owner,
  2026-09-24): the account now has a public Sponsors listing, so the app's link lands on it.
  Checked the same day: `hasSponsorsListing` is `true`, and `https://github.com/sponsors/utyagi24`
  answers 200 with no redirect. Nothing in the app changed (G6 Part 2).
- Taken off the list (owner, 2026-11-14): **One known flaky test** (`test_single_instance`) — down from two. **Re-measured
  2026-08-12 and the stakes were overstated:** both were only ever seen on *local Windows* runs,
  while the required `pytest` check runs on `ubuntu-latest` — and across 200 recorded `test.yml` runs
  neither has failed it (191 green; all 9 failures trace to the 2026-07-29 widget-leak episode, the
  2026-07-25 reading-bar PR, and the workflow's own first run). So this is a release-prep annoyance,
  not the merge blocker described. Split accordingly: **the save path's `os.replace` was fixed in
  M38.5** ([#239](https://github.com/utyagi24/klarpdf/pull/239)); **`test_single_instance` is
  left alone** — one failure, never reproduced, no fix plan, nothing actionable to write.
  **Correction, 2026-08-28: "one known flaky test" was wrong, and the word doing the damage was
  *known*.** Preparing the v0.18.0 release surfaced a second, unrecorded one — `test_atomic_replace.py`
  failing **4 runs in 20**, in two different tests, with the reported one moving between runs. It had
  presumably been failing at that rate for a while and was absorbed as noise, because a re-run cleared
  it. Fixed as **M130**; the inventory is honest again. The lesson is about the *counting*, not the
  bug: a flake that a re-run hides is not observed, so "we have one" only ever meant "we have written
  one down." `test_single_instance` remains the sole item here. **2026-09-19: a second one, seen on
  CI** — `test_incremental_save.py::test_saving_twice_from_one_model_does_not_stack_revisions`, once on
  the `windows` job (§Open follow-ups).
  **Taken off the 1.0 list** (owner, 2026-11-14). It has not been seen to fail since the one local
  failure written down on 2026-07-09. CI runs it on Linux and on Windows. Since the `windows` job
  started on 2026-08-27, 14 of 385 CI runs failed, and none of them failed on this test. Logs from
  before mid-August have expired, so the July failures could not be checked again. The second
  flaky test was fixed on 2026-09-20. A new failure of either goes to GitHub Issues.
- Done: **Item E — background rendering** (`PLAN.md` §Deferred): 1–3 s of frozen UI per page per zoom
  on image-heavy documents. Its gate is already met; this is scheduling, not justification. **Scheduled as
  M152.2** (2026-09-19). Revised 2026-09-24: M152.2 now draws slow pages in pieces on the window's
  thread, not off it. The owner's call (2026-09-24): M152.2 is recorded as a potential fix for
  Item E. **M152.2 merged** ([#387](https://github.com/utyagi24/klarpdf/pull/387), 2026-09-24).
  **Done** (owner, 2026-09-24: *"I am happy with the fix and so lets use #389 to call Item E as
  done"*). M152 closes it: a slow page no longer freezes the window, because it is drawn in pieces
  on the window's own thread rather than off it, as E first proposed. Two pauses remain, accepted
  with it (`PLAN.md` §M152, *M152.2 as built*, *Its limits*). A page no bigger than the window is
  drawn whole the first time it is met: 0.6–1.7 s on the NADA cover. And a page's photos are
  unpacked in one step the first time at a new level of detail: 2.3 s on `IAS_CaseStudy.pdf`
  page 6. If either ever needs removing, the helper program from M152's plan is the fallback.
- Put off: **Code signing** stays deferred (needs a certificate) — it is the one gate item that may never be
  purchasable, so it is explicitly *not* a blocker for 1.0.

---

## Open follow-ups

Carried items — none block work.

**Scope, since 2026-08-25:** this section holds what still needs a **decision** — deferred design
questions and trade-offs measured but not settled. A known defect in the
released build or in the code on `main` that is unambiguous and readily reproducible goes to
[**GitHub Issues**](https://github.com/utyagi24/klarpdf/issues) instead, where it can be closed by
the PR that fixes it. See `CLAUDE.md` §How we work for the split and why. Items already carried here
were not migrated wholesale: each is listed because a decision is outstanding, which is what keeps
it on this side of the line.

**Closed follow-ups** are in [`docs/closed-follow-ups.md`](docs/closed-follow-ups.md): those decided,
rejected, fixed, or turned into a milestone or an issue, each with its reason. When a follow-up here
closes, move it there. Search that file before raising a question again.

- **A comment points at a follow-up that is gone** (noticed 2026-11-29, while splitting this
  section). `klarpdf/model/content_marks.py` says *"See PROGRESS.md Open follow-ups for making
  `under` itself honest."* That follow-up left this file on 2026-07-21, when M69.6 removed "Behind
  the page content" from the app (`docs/milestones/M69.md`). **Open question:** does any caller,
  such as the bridge, still reach `under`, so that the question is still open? If not, the comment
  should point at M69.6 instead.

- **Tell clients that the bridge's tool list never changes?** — not decided (2026-11-17, found
  while planning M180). Protocol revision 2026-07-28 lets a server say how long a client may keep
  a list it was sent, such as the tool list (`ttlMs` and `cacheScope`). The bridge says nothing,
  although its tool list never changes while it runs. The MCP library has a server-wide setting
  for it (`cache_hints`, in `mcp/server/caching.py`; seen in 2.0.0, not checked in the pinned
  2.3.0). It does not change what Claude sees, so it is not part of M180. **Open question:**
  does any client the bridge supports use the hint, and is it worth setting?

- **Move PLAN.md's old roadmap sections out too?** — not decided (2026-11-13, PR #464). After
  the milestone files moved, `PLAN.md` is still about 226,000 characters. Most of it is design
  still in use: packaging, the bridge's architecture and safety model, and the linting strategy.
  About 78,000 characters are the roadmap sections for v0.2–v0.9 and R1–R6. Those record the plans
  the milestones were built from, and could move to `docs/` as well. It needs a decision first:
  some of them, such as R1–R6's design budgets, may still bind new work.

- **Move a text box up at the bottom of the page, as Edge does?** (M166, deferred by the owner
  2026-11-07). When a box gains lines at the bottom of the page, by narrowing it, typing or a
  bigger font, it now grows only to the page edge, and lines that still do not fit are cut off,
  in KlarPDF and in the file alike. Microsoft Edge moves the box up instead, so text is cut only
  once the box is as tall as the page. That would lose no text in any realistic case, but moves a
  box from where it was put, can cover what is above it, and would also move boxes in older files
  when they are redrawn. Spilling onto the next page was ruled out: an annotation belongs to one
  page, so the text would become two unrelated boxes. **The owner kept cutting off for now and will
  revisit if it proves unacceptable in use.** The work would go in `fitted_to_its_lines` (move the
  top up by the overflow, no higher than the page top), the editor's `reposition_editor` and the
  width handle's `_reflow_textbox_rect` (`PLAN.md` §M166).

- **Report MuPDF's new `/ID` upstream?** (M161, found 2026-11-02). MuPDF writes a fresh `/ID` on
  every save, even when `PDF_ENCRYPT_KEEP` keeps a key that was made from the file's missing one.
  So any program saving such a file through MuPDF writes a copy nobody can open. `pin_file_id`
  works around it here. **Open question:** report it to Artifex, and if they fix it, drop the pin
  or keep it, since it costs nothing. The pin has to stay until whatever PyMuPDF build we pin
  carries the fix. `PLAN.md` §M161.

- **With several shapes selected, the style buttons show one style, not the group's** (M154, found
  2026-09-24). They show the first shape's style after Ctrl+click, or the style they already held
  after a box selection. So the opacity slider can show 100% while both shapes are at 60%. A change
  still sets only that setting on each shape (M154). But choosing the value the slider already
  shows does nothing, because the slider reports only a move. **Open question:** should the
  buttons show that the shapes differ, and what should the slider show then? `PLAN.md` §M154.

- **Going back to a zoom already drawn redraws a slow page's pieces** (M152.2, found 2026-09-24).
  A page drawn in pieces is kept whole in the store only once every tile is drawn, which needs the
  page to fit across the window. So on the NADA cover, 375% back to 300% was instant before and now
  takes 3.3 s to sharpen, with the window responsive throughout. **Open question:** keep the
  pieces of the last size or two, for their memory (about 16 MB for the cover's window at 400%),
  or accept the redraw. `PLAN.md` §M152, *M152.2 as built*.

- **No test pins the 2 px margin around each piece** (M152.2, 2026-09-24). Without it, MuPDF
  smoothed one row of a shape's edge on the NADA cover differently where a piece's clip cut
  through it. A test page of slanted shapes, solid or see-through, did not show the flaw, so the
  margin is backed only by the measurement on the cover. **To do:** find a small page that shows
  it, and make it a test.

- **Whole-page redraws could keep a display list too** (M152.2, measured 2026-09-24). `Page.get_pixmap`
  reads the page on every call. On some corpus pages that reading is most of the cost: page 14 of
  `Patina-at-RiverSound-Brochure (reduced).pdf` took 217 ms to read and 190 ms to draw at 100%. M152.2 keeps a display list
  only for pages drawn in pieces. **Open question:** keep one for every page in the band, so a
  zoom or a resize redraws such pages in about half the time, for the memory the lists take, which
  PyMuPDF does not report.

- **A resize with a zoom you chose yourself (no fit on) does not keep the top line at the end of
  the document** (M151, found 2026-09-21). With a fit on, a resize keeps the line at the top of the
  window where it is (owner's rule, `PLAN.md` §M151). With no fit, the view stays wherever Qt
  leaves it. That keeps the top line everywhere except at the end of the document: there a taller
  window has to show more above, which pushes the line down, and making it shorter again does not
  bring the line back. Not reported by anyone. **Open question:** should the owner's rule cover a
  zoom you chose as well? The same code would do it (`PdfView.resizeEvent` returns early when no
  fit is on).

- **The WSLg window-minimum snap-back is platform-motivated code sitting in cross-platform code**
  (M149 / [#358](https://github.com/utyagi24/klarpdf/issues/358); raised **2026-09-20** by the owner,
  who asked how it honours `CLAUDE.md` §*Keep OS-specific code quarantined*). **Kept for now**, owner's
  call the same day (*"keep the workaround for now"*) — recorded so the argument is not re-run.

  The facts. `MainWindow.resizeEvent`'s snap-back contains **no OS branch** — nothing in
  `platform_integration.py`, no `sys.platform`, and the only mentions of WSLg are comments. But it can
  only ever *fire* where the window system ignores Qt's minimum-size hint: on Windows the window
  manager enforces the floor, so `resizeEvent` never sees a sub-floor size and the timer never starts.
  It is dead code on the platform that ships. So it is platform-motivated code in a platform-neutral
  shape, which is how OS-specific behaviour gets *past* that rule rather than through it. The issue's
  own note — *"This is a size set on `MainWindow`, not OS-specific code"* — was written about
  `setMinimumSize`, which genuinely is neutral, and does not cover the snap-back; it was carried over
  without being re-tested against the new code.

  **What is undecided:** whether the guard should move behind a named predicate in
  `platform_integration.py` (say `window_minimum_is_advisory()`), so the seam is visible and the dead
  Windows path is provable; or be dropped entirely, since WSL is a development environment and not a
  product surface (`CLAUDE.md` §*Two consumers share one core*, closing paragraph), leaving #358 fixed
  by `setMinimumSize` alone as it already is on Windows. The counter-argument for leaving it as a
  general invariant: *"a window must never end up below its floor"* is true on any platform, and a
  future one could behave like WSLg.

  **One cheap experiment is outstanding and would settle it:** measured 2026-09-20, Qt declares the
  minimum correctly on both paths — `xdg_toplevel.set_min_size(400, 300)` is sent under Wayland (seen
  in a protocol trace; the compositor replies `configure(0, 0)` and does not enforce it), and
  `WM_NORMAL_HINTS` carries `PMinSize = 400 x 300` under **xcb** (read back with
  `XGetWMNormalHints`). Nobody has yet dragged an edge with `QT_QPA_PLATFORM=xcb`. If XWayland's window
  manager honours the hint, the whole workaround becomes one environment variable in the dev docs. The
  caveat to weigh if xcb were adopted as the standing WSLg default: the Qt xcb and Wayland plugins
  differ in DPI handling and in the wheel/touchpad event stream, which is the most heavily tuned part
  of this app (M91.4's coast-mute, M92's scroll distances).

- **Several tables in one ruled region: solved where the region fails, open where it succeeds** (M141;
  raised 2026-09-13, half-closed 2026-09-16 by TC-039's fixes). A region that declines is now read in
  the parts its prose divides it into, which returned Apple p14's three notes, p10's and p20's two
  each, and two statement pages. What is left is the pages that read *successfully* as one table with
  a caption and its lead-in sentence inside a cell — the SpaceX prospectus p274 ("Note 8 — Financial
  Instruments" and its sentence in one cell) and LLY's proxy p56. M140's measurement (2026-09-17) found
  three more, each with a note's *heading* and its paragraph in one cell: NVIDIA's annual report p151
  (`Note 4 - Net Income Per Share`) and p167 (`Note 17 - Leases`), and Apple's 10-Q p13 (`Note 6 –
  Debt`). That now matters outside `get_tables`: `get_heading_candidates` with `tables: true` reports
  those headings as table text. Recovery never sees them, because it
  only runs on failures, and that is deliberate: the rule that would catch them ("a lone line crossing
  more than one column is prose") also matches a legitimate spanning group header, so applying it to
  tables that read would risk cutting one below its header. Decision owed: extend the split to
  successful reads behind a stricter signal, or treat it as the title problem the owner reads it as
  (2026-09-16) and let the caption machinery claim those lines.
  **That risk is now measured** (2026-09-19, M148, as the second fix #369 proposed). Applied to
  every band of every ruled page in the corpus, the rule changed what 214 pages return and **lost
  the only table on 49 of them**. Spanning headings, units lines and wrapped labels are lone lines
  across a gap too: Broadcom p84's `(In millions)`, `Total Reportable` over `Segments` in both
  SpaceX prospectuses, and a 54-row table on the SpaceX prospectus's p291. So the stricter signal is
  still owed. The same round added cases. On Cisco's 10-K p46, p48 and p74 and salesforce p19,
  the prose between two tables is split into rows by underlined run-in headings. And the SpaceX
  prospectus, a browser print, shows the shape at a table's edge: its page frames are full-width
  lines, so the biographies after p196's table stay in its last rows.

- **Columns from what the page draws, not only from whitespace** (M141, measured 2026-09-16; owner's
  proposal). Where a table draws segments, the narrowest mark a column and a wider one with a heading
  above it marks a group — so Cisco p32's `$ 17,252` is one cell rather than two, and AMZN p7 is five
  columns with two groups. Measured across the corpus: joining collinear pieces within `_SNAP` is what
  separates a dashed full-width rule (1.1 pt gaps) from real column gaps (3.7–5.4 pt), but adopting
  marks as the column source changes the shape of **35 of 36** ruled tables (every `$` joins its
  figure), and "text spilling past its mark means decline" would decline Cisco p61 — whose free-text
  first column carries an underline under "Years Ended" only — unless such a column is exempt. The
  narrow form, splitting a line at a word gap that sits on a drawn boundary, was prototyped and
  rejected: it splits ~20 legitimate spanning headers and prose lines to fix 9 glued cells (`(3,027) $
  132,420`), and AMZN p10's trailing `$` needs its column *divided*, not its line split. Sized as its
  own milestone: it rewrites most expectations and needs its own blackbox round.

- **A small ruled table on a page with little other text is not found at all** (M141). PyMuPDF's
  row-ruled finder needs ten words lined up down the page before it locates a region, so a four-row
  table alone on a page reports no table (`tests/test_mcp_tables.py` uses twelve-row fixtures for this
  reason). Reading ruled blocks straight from the drawn edges would reach it, but that is new
  region-finding with failure modes of its own — a page's header and footer rules make a "block" too —
  so it waits for a document that needs it.

- **`find_tables` switches a process-wide PyMuPDF setting while it runs** (M141). It turns
  `set_small_glyph_heights` on for the duration, and the MCP SDK runs tool calls concurrently in worker
  threads, so a `search` or `redact_text` executing at that moment would measure glyph boxes tighter than
  usual. `get_tables` serialises itself (`tables._READ_LOCK`) but cannot serialise other tools;
  redaction re-reads what it wrote before reporting success, so a miss would surface as a failed call
  rather than a leak. Decision owed: serialise every tool call in `server.guarded` — one lock, changing
  nothing but concurrency — or accept the window.

- **Text under 1 pt: `get_tables` skips it, `extract_text` and `search` do not** (M141; the owner asked
  where such text comes from, 2026-09-13). A market report's page carries a regular-weight copy of a
  table's Total row at 0.1 pt, drawn just before the bold row a reader sees, so `extract_text` returns
  the figures twice and `search` finds a second hit of 0.56 × 0.12 pt. Whether the text tools should
  flag or skip it is a change to those tools; TC-033 separately notes `search`'s `invisible` flag does
  not cover text that is invisible by size. Decision owed.

- **A table border drawn in white takes the title in as the first row** (M141; found 2026-09-17
  while measuring M145). On Tesla's Q2 2026 update p7, `get_tables` returns *Installed Annual
  Capacity* as the table's first row and `header`, with `title: null`. (Since M145 the `title` comes
  back too, read from that row as the table's banner; the row itself is still there.) A reader sees a title above the
  grey header band (title at y 135–157, band from y 162). But the file draws the table's border as
  **white** lines on the page's white background, and the top edge is at y 130, above the title. By
  the lines the page draws, the title is inside the table; by what a reader sees, it is not. The
  same kind of problem as the hidden text in [#352](https://github.com/utyagi24/klarpdf/issues/352):
  something a reader cannot see changes what is read. Decision owed: whether an edge drawn in the
  colour of what lies beneath it counts as a table edge. The check compares two colours the page
  states, but the background can be an image or a gradient, and the answer changes which regions
  every drawn grid finds. Not a title rule, so it stays out of M145.
  **A second case** (found 2026-09-19, during M148): Broadcom's 10-K p63 draws each line of the
  paragraphs under its purchase-price table on a white-filled rectangle. The reader takes those as
  shaded bands, so three paragraphs come back as the table's last rows.

- **A region whose table does not read without the band keeps its old reading** (M148,
  2026-09-19). M148 reads a region without a top or bottom band that is not the table's only when
  what remains gives a table; otherwise it reads the region as it did before. That protects declined
  tables whose text would otherwise leave the declined box (Cisco's annual report p57), but it
  also keeps one wrong reading. The IPO prospectus's p428 returns its lease table with a paragraph
  in row 0, because without that band the table declines as stacked. Decision owed: decline such a
  region over its whole located box, so no text leaves it, instead of returning the old reading. It
  is one page of the corpus (found in two copies of the same document).

- **A declined region can reach over a table that was returned** (noticed 2026-09-19, during M145).
  On the survey report's p16 (`Research Doc2_Market Research Report_6.25.19.pdf`), `get_tables`
  returns two grids starting at y 311 and declines a region as `stacked` that runs from y 191, over
  the infographic above them, down to y 694, across the first grid. Its box covers the paragraph
  between the infographic and the grids, and part of a table that was returned. Not diagnosed:
  whether the ruled pass should have seen the grids' claim first, and whether an unread region may
  overlap a returned table at all. Decision owed after the diagnosis.

- **Text with no usable character map comes back as control characters** (noticed 2026-09-19). GE's
  refrigerator guide sets whole lines in a font whose codes are its letters shifted by a fixed amount
  (`6\VWqPH` for `Système`), with a control character for each space. `extract_text`, `search` and
  `get_tables`' cells return it as it is, and nothing tells the caller it is unreadable; `title`
  declines such a line (M145). Decision owed: whether the text tools should flag text that no reader
  can read.

- **`table_pages` roughly doubles what `extract_text` costs** (M141, measured 2026-09-13). Counting a
  page's ruled lines and shaded bands took 1.0–1.6× as long as reading its text on the table corpus,
  at most 17 ms on any page — not the half that #348's docstring stated. It stays a small fraction of
  `get_tables`, which took 72× the text. Untried: `get_cdrawings()`, which skips building a Python
  object for every path and might give the same count for less. Decision owed only if a caller finds
  `extract_text` slow.

- **`set_outline` is untested on four shapes TC-025 names** (2026-09-10). An outline **deeper than
  two levels** written by this tool — NVIDIA's 8-level outline read back correctly through `merge`
  in TC-024, but nothing has *written* more than two; `set_outline` on a real **encrypted** document
  (`WH-1000XM6.pdf`, `Cisco_FORM10-K.pdf`) and on a real **tagged** one; and **empty-string / very
  long titles**. The encryption and tagging promises are asserted at unit scale in
  `tests/test_mcp_set_outline.py` and an empty title is refused, so this is not an open defect — it
  is that the claims have not met a document of that shape. Needs a decision only in the sense of
  scheduling: fold into the next manual round, or write fixtures for the depth case, which is the
  one a unit test can actually cover.

- **An authored outline is pinned to the page numbers it was written against** (M139, 2026-09-10).
  `VirtualDocument._outline_override` holds `[level, title, page]` in *output* page numbers and is
  validated against the page count as it stands when it is set. Nothing re-points it afterwards the
  way `remap_toc` re-points a document's own outline, so a page moved or deleted between authoring
  and saving would leave the entries aimed at the old positions. **Not reachable today and not a
  defect**: the only writer is the bridge's `set_outline`, which authors and materialises in one
  call with no page edit in between, which is also why the override is left out of `subset()` and of
  the undo snapshot. The decision is owed by whoever builds the **GUI** outline editor this
  capability was deliberately placed in the core to enable — re-point the override on every page
  edit (a second `remap_toc` caller), or drop it and make the user re-author. Worth settling before
  that editor exists rather than during it.

- **`install.py --client X` exits 0 when X is not installed** — noticed 2026-09-09, asked by the
  owner while reviewing M143. `configure_client` checks `shutil.which(argv[0])`; when the client is
  absent it prints `` `gemini` is not on your PATH — skipping, the command is printed below. ``,
  falls back to the printed commands, and **returns success**. The same soft landing covers a client
  that *is* installed but whose `mcp add` fails — an stderr excerpt, then the fallback, then exit 0.
  **The argument for it:** the install genuinely succeeded, registration is opt-in convenience, and
  a provisioning run should not fail because a client is not on that machine yet. **The argument
  against:** a script doing `install.py --client claude-code && echo configured` is told the wrong
  thing, and the one line saying otherwise scrolls past inside a wall of successful output. Options
  are (a) leave it and document the exit code, (b) a distinct non-zero exit for "installed but not
  registered" — which a caller must then learn, and which breaks anyone treating non-zero as fatal,
  or (c) a `--require-client` flag that opts into strictness. Not decided; nothing is silently
  wrong, since the message is printed and the manual commands follow it.
  `packaging/mcp/installer/install.py`.

- **The `.mcpb` carries `QUICKSTART.md` but deliberately drops `README.md`** — noticed 2026-09-05
  while verifying M134's staged bundle. `build_mcpb.py`'s payload copy passes
  `ignore_patterns("__pycache__", "*.pyc", "README.md")`, so the bridge README is excluded on
  purpose while `QUICKSTART.md` — added to `klarpdf/mcp_bridge/` by #320, after that ignore list was
  written — rides into every bundle at ~2.4 KB. **The fix is one string in a tuple**, which is
  exactly why it is here rather than done silently: it changes what a shipped artifact contains, and
  the question underneath it is whether the ignore list should name documents individually at all or
  filter `*.md`, which would also cover the next doc someone adds. Not decided. Harmless either way
  — nothing reads it at runtime and the bundle is 239 KiB.
  `packaging/mcp/mcpb/build_mcpb.py`.

- **Does an unreachable advisory in a published bridge pin earn a patch release?** — open since
  M158 (2026-10-02). v0.20.0 on PyPI and its `.mcpb` pin `pyjwt` 2.14.0, which
  GHSA-42vr-xj54-vc7v (Medium) flags. The bridge never loads `jwt`, so no user is exposed, and
  `main` is fixed. M157 bumped *before* a release so that a flagged pin would not be published. No
  rule yet says whether a flag found *after* the release is worth a patch of its own or can wait
  for the next minor. Owner's call. **M162 (2026-11-02) adds five more to the same question.**
  v0.20.0 also pins `mcp` 2.0.0 (four Medium, none reachable) and `opentelemetry-api` 1.44.0
  (GHSA-xcq7-p3pf-p88h, Medium), which is on the bridge's path but can only be triggered by the
  client that launched it (`PLAN.md` §M162). **Decided for these pins** (owner, 2026-11-02): no
  patch release of their own. They ship with the next release of the app and the bridge, which is
  due soon. The general rule is still open.

- **GitHub's dependency graph still lists `packaging/mcpb/uv.lock`, a file that no longer exists** —
  found 2026-09-17 after M144 merged. M133 (2026-09-05) moved the bundle to `packaging/mcp/mcpb/`,
  but the graph (`dependencyGraphManifests` in the GraphQL API) still reports the old path as a
  file on `main`. So Dependabot raises alerts against it that no commit can close, because there is
  no file left to change: M144's three advisories did exactly that, as #31–#33, which were
  dismissed by hand. **Until the entry goes, every future advisory against a bridge dependency will
  do the same**; `RELEASE.md` §2 says how to recognise and dismiss those alerts. Check whether the
  entry is still there:
  `gh api graphql -f query='{repository(owner:"utyagi24",name:"klarpdf"){dependencyGraphManifests(first:50){nodes{filename}}}}'`

  **Cause, found 2026-09-30: an orphaned Dependabot snapshot.** A `uv.lock` does not reach the
  graph by GitHub reading the file. Dependabot scans it in a "Dependency Graph" run (trigger
  `dynamic`, on each push to `main`) and submits a snapshot. GitHub keeps only the newest snapshot
  for each pair of **correlator** and **detector**, and the correlator is built from the directory:
  today's is `dependabot-uv-packaging-mcp-mcpb` for `/packaging/mcp/mcpb` (read from run
  36651550197's log). The snapshot from before M133 sits under the old directory's correlator,
  presumably `dependabot-uv-packaging-mcpb`. Nothing scans that directory any more, so nothing
  replaces it, and GitHub treats its `uv.lock` as current, frozen at whatever it held on
  2026-09-05. The root files are unaffected: they share one correlator, `dependabot-pip`, which
  every run refreshes.

  **The fix that does not work:** replacing it with an empty snapshot under the old correlator,
  through the dependency-submission API. GitHub refuses (HTTP 422, *"detector name 'dependabot' is
  reserved for internal services"*), so only Dependabot can write that key. Nothing was changed.
  **Waiting on GitHub Support** to drop the snapshot: that is the only fix that sticks. Until then,
  dismiss as *inaccurate*. Done for #31–#33 (M144), #35 and #39–#47 (M157, 2026-09-30), #49–#51
  (M158, 2026-10-02), #92–#98 (M162, 2026-11-04). M162's arrived two minutes *after* the merge
  that fixed the real files, not with the advisories, so check for new alerts once such a merge
  lands.
  Turning the dependency graph off and on stays the last resort, since it may discard the alert
  history. How to avoid a repeat is in `CLAUDE.md` §Gotchas.

- **The release version is restated in five files and only three of them are generated** —
  found 2026-09-06 while cutting v0.19.0, by `test_the_manifest_version_tracks_the_app_version`
  going red. `klarpdf/version.py` is the source; `packaging/mcp/mcpb/pyproject.toml` and
  `packaging/mcp/installer/install.py` are regenerated by a command each;
  `packaging/mcp/mcpb/uv.lock` records it too and is refreshed by `uv lock` — the one v0.19.0
  missed, found 2026-09-16 by M144 and now caught by a test; and
  `packaging/mcp/mcpb/manifest.json` is **hand-edited**, because `build_mcpb.py` sets its version
  inside `stage()` — which writes the staged copy under `dist/`, not the committed input.
  M136's runbook line said `--validate` covered the manifest. It does not, and that was corrected
  in the same commit. **The decision is whether to consolidate**, and it is not free either way: one
  `sync_version.py` would end the hand edit and the ordering it implies, but it also becomes a
  fourth generator to keep in step with `sync_pins.py` and `sync_installer.py`, all three doing
  nearly the same thing to different files. A cheaper shape, if consolidation is wanted: teach
  `build_mcpb.py` a `--sync-version` flag, since it already owns the manifest. What makes this
  low-urgency rather than ignorable: the test catches it every time, loudly, before a tag exists.
  `RELEASE.md` §3 step 1.

- **The tool count is hand-maintained in four places and nothing checks it** — noticed 2026-08-31
  while rewriting `klarpdf/mcp_bridge/README.md`. "Nineteen tools" appears twice in that file, once in the
  root `README.md`, and once in the repo's GitHub **About** text; `tests/test_mcp_docs.py` pins the
  1,900-character description budget over the live server but asserts nothing about how many tools
  it registers. All four are correct today — verified against `create_server`, which yields 19 with
  writes on and 7 under `--read-only`. **The decision is whether pinning it is worth it**, and it
  cuts both ways: a test that fails the day tool 20 lands is exactly the reminder the four prose
  copies need, but it is also one more file to edit in the PR that adds a tool, and a test whose
  only job is to be updated teaches people to update it without reading it. A cheaper shape, if the
  count is the thing that matters: assert the *read-only* set is a strict subset of the full set and
  print both counts on failure, so the numbers stay discoverable without being pinned. Not decided.
  (The same drift already bit once in the other direction: `--read-only`'s own `--help` text said
  "six query tools" from before `get_annotations` was added until the same session fixed it.)

- **`klarpdf/mcp_bridge/README.md` is still shaped for someone who already knows the tools** — noticed
  2026-08-31 in the review that produced the visitor-first rewrite, and deliberately left out of that
  PR because the owner scoped it to the four missing subjects. Three things stayed: **no table of
  contents** on a 489-line file with eighteen headings; **no worked example** — the root `README.md`
  has its "What that looks like in practice" block, this file has not one call with its reply; and
  **lopsided proportions**, where redaction gets ~110 lines and `split`'s print-dialog range syntax
  (`"1-3"`, `"5-"`) gets half a table cell, which is a thing a caller has to get right on the first
  try. **The decision is how much more the file should carry before it wants splitting** — a
  reference this long is arguably two documents (a setup guide and a tool reference), and adding a
  TOC is the cheap move that also makes the length feel deliberate rather than accidental.

- **The app and the bridge name a 1 pt different box for the same shape** — noticed 2026-08-26 while
  fixing [#292](https://github.com/utyagi24/klarpdf/issues/292) (M120), and *not* part of it. M120
  makes `parse_annotation` recover a shape's **authored** rect, which is what the app draws and
  edits; `get_annotations` reads the raw annotation `/Rect` for any non-quad type, so for a shape it
  reports the stored box — **1 pt larger on every side**, that being PyMuPDF's baked-in growth.
  Measured: a 6 pt rectangle authored at `[100, 100, 300, 200]` reports `[99, 99, 301, 201]`.
  **Neither is obviously wrong**, which is exactly why this is here rather than in an issue. The
  bridge's boxes are documented to feed `redact_regions`, and a box that covers the *drawn stroke*
  is arguably the right thing to clear; the app's is the geometry the user actually placed. So the
  question is what a reported box is *for* — the mark's footprint on the page, or the shape as
  authored — and it should be answered once, for every non-quad type, rather than patched for
  shapes. Text markup is unaffected: it is read from quads, which carry no such padding (§M101).
  `klarpdf/mcp_bridge/annotations.py:_describe`, `klarpdf/model/page_edits.py:parse_annotation`.

- **`pipx install .` still resolves PyMuPDF to the newest release rather than ours** — the gap M115
  left open on purpose. That milestone pinned the *lock* (`requirements-mcp.txt`) to the app's
  `1.27.2.3` and added a test holding the two locks together, but `pyproject.toml` keeps a **floor**
  (raised to `>=1.27.2.3`), because an exact pin in package metadata conflicts with whatever a user
  co-installs. So a bridge user following the README's `pipx install .` gets *at least* our engine
  and possibly a newer one — which is the ordinary library convention, and still a way for the two
  surfaces to diverge in a user's hands. The options if it is ever worth closing: a compatible-release
  ceiling (`>=1.27.2.3,<1.28`), or telling README readers to install from the lock. Not decided —
  recorded so the argument starts from here. See `PLAN.md` §M115.

- **The two exports still pay M110's quadratic cleanup, so an object-heavy document takes minutes**
  — measured 2026-08-22 on `dhariwal_ipo.pdf` (572 pp, **48,877 objects**) after M110/M111, when the
  owner asked what the fix does *not* cover. Every Save path on that file is now ~1.9 s and every
  structural edit ~2.0 s, but **Export ▸ Flattened PDF takes 287 s and Export ▸ Reduced Size PDF
  248 s**, because M111 keeps `GARBAGE_DEDUP` in both — correctly, since `bake()` and
  `rewrite_images` create the duplicates themselves, but the design assumed the scan was affordable
  and on this graph it is not. The bridge's `flatten` tool has the same cost; every other bridge
  write goes through `materialize` and is fast. **What it buys, measured:** flatten at level 4 is
  8,851,615 B against 9,311,219 at level 2 — **250 s for 4.9%**. That is a poor trade for flatten,
  where nobody asked for a smaller file, and a harsh one even for Reduced-Size, where they did but
  get no progress bar and no way to cancel. The fix is the object-count guard that was **rejected
  for Save** (§M110) — and the asymmetry is the point: on a Save it would buy size nobody asked for,
  while here it withholds an optimisation whose cost the caller cannot see. So it needs disclosure
  rather than silence ("the duplicate scan was skipped on a very large document"), which makes it a
  milestone rather than a constant. **Workaround meanwhile:** any structural edit collapses the
  graph through `insert_pdf` — one page deleted takes that file from 48,877 objects to **2,178**,
  after which flatten costs 1.19 s. `klarpdf/model/export.py`.

- **The Flattened-PDF export drops the document's encryption in silence** — noticed 2026-08-21 while
  building M111, not a regression from it: `export_flattened_pdf` has never passed encryption
  keywords, so flattening an owner-password-restricted form yields an unrestricted copy. It is the
  export half of what TC-002 found in the *save* path (M93), and the same argument applies — an
  advisory restriction that disappears without a word is worse than one that was never there. Not
  folded into M111, whose scope is the cleanup options and the reported baseline, and not obviously
  a bug either: an export is a derived artifact and a locked-content copy may legitimately want its
  own protection settings. Needs a decision (carry through / drop with a warning / offer the
  choice), then a milestone. `klarpdf/model/export.py:export_flattened_pdf`.

- **The over-redaction guard covers the query-split case only, not a single term matching inside a
  longer word** — TC-007 addendum, 2026-08-16, severity medium. M98's `query_terms` warns when
  word-list mode silently splits a multi-word query; nothing warns when one term matches *inside*
  another word, which is the older half of the same hazard. Measured on the policy document:
  `redact_text "Male"` with `whole_words` omitted took three boxes on page 6, one of them inside
  `Female`, leaving the driver table reading `Fe` — with `residual_matches: 0` and no warning at
  all. There **is** a tell: `verified_text` lists `"male"` in lowercase beside `"Male"`, and a
  lowercase fragment under a capitalised query means the match landed inside a longer word. It is
  easy to miss and nothing says it out loud. The information needed is already computed — `search`
  returns `Female` as that hit's snippet, so the write path can see the enclosing word too. Closing
  it symmetrically ("your query was split" / "your term matched inside something else") is the
  natural shape. Not scheduled. — *WSL*

- **An XFA form's `datasets` packet is still not written, by choice.** M94 reports the mismatch —
  `fill_form` returns `xfa: {present, dynamic, datasets_updated: false}` and a warning — because the
  owner chose reporting over resolving (2026-08-15). The two stronger answers remain available and
  neither is scheduled:
  - **Write the values into `datasets` too.** Highest fidelity: the file stops asserting two
    different things. The work is the AcroForm-name → XFA-node mapping, where a wrong write is
    worse than no write, and it needs a real dynamic form to test against.
  - **Drop `/XFA` on write.** The conventional fix (pdftk's `drop_xfa`) — the output degrades to a
    plain AcroForm every viewer agrees on. Safe for a static form; for a **dynamic** one it removes
    the only thing that renders it, so it would have to be conditional or opt-in.
  A synthetic dynamic-XFA fixture now exists (`tests/conftest.py:dynamic_xfa_pdf`), but a **real**
  dynamic form is still untested and remains the likeliest hard failure — TC-002's own assessment,
  unchanged.

- **A reorder still loses the accessibility structure tree** (M93). The unchanged-page-set route
  keeps it; the grafting route cannot, because a structure tree is a tree of references into page
  content and moving pages means **rewriting** it rather than copying it. So reorder / delete / merge
  remain lossless for *content* and lossy for *document structure* — stated in `PLAN.md` §Key design
  idea rather than rounded up to "lossless". Worth doing if tagged PDFs become a real workflow; the
  same pass would need to carry `/Perms` and the `/Names` tree. Not scheduled. — *WSL*

- **A search is still one uninterruptible pass over every page.** M78.7 made the pass ~400× cheaper
  and stopped typing from launching one per keystroke, but the shape is unchanged: `search()` walks
  the whole document synchronously on the UI thread and cannot be cancelled. On the 320-page
  `spaceX_prospectus.pdf` a one-letter query is **2.3 s** (4.1 s with Match case) of frozen UI —
  fine once debounced, since it only happens when the user genuinely pauses after one letter, but it
  grows with page count and it is now the whole remaining cost. The fix is to **chunk the scan**: a
  page-at-a-time generator driven from a zero-delay timer, painting hits as they arrive and
  abandoning the run when the query changes. That also buys incremental results and a live count on
  any document size. Deferred because it changes `search()` from a function that returns a count
  into something asynchronous, which every caller (find bar, results panel, Find-and-Redact dialog)
  would have to follow — its own milestone, not a bug-fix branch. A hit **cap** was considered and
  rejected: "72 097 matches, showing the first 1 000" is a different feature with a worse answer,
  and Find-and-Redact must see every hit to be trustworthy.

- **The thumbnail sidebar bakes the *whole document* on every edit.** `ThumbnailPanel._edited_render`
  calls `PyMuPDFEngine.render_output(vdoc)` — a full materialise of every page — so the panel can
  rasterise the handful of thumbnails actually on screen. On a 320-page document that is **~0.69s per
  edit** (measured at M69.4 on `spaceX_prospectus.pdf`, after the mark-rendering fixes took the rest
  of the edit cost from 10.7s to 0.89s); it is now the single largest remaining O(document) cost per
  edit, and it grows with page count on *every* edit, not just marks. The fix is a **per-page bake**:
  an engine entry point that materialises only the pages asked for, which the panel would call for
  its visible rows the same way `_render_visible_thumbs` already scopes rasterising. Deferred because
  it touches the shared `render_output` path that print and save also use, so it wants its own
  milestone and its own verification rather than riding a bug-fix branch. Not a blocker: 0.89s per
  edit on a 320-page document is responsive, and small documents are unaffected.

- **Upstream PyMuPDF bug: URI links with an unbalanced paren are dropped by `insert_pdf` /
  `insert_link`** (unescaped re-serialisation of the URI text; console shows "skipping bad link /
  annot item N"; seen in the wild in a novaPDF-produced file whose URI is `http://www.adobe.com)`).
  Worked around in `klarpdf/model/links_remap.py`: the materialise link pass re-adds any URI link
  `insert_pdf` dropped, with the text pre-escaped (round-trips correctly). Consider reporting
  upstream to PyMuPDF; if fixed there, the restore pass simply finds nothing missing.

- **A stale `vendor/wheels/` silently shadows the lock in `-Offline` builds.** Found while building
  v0.10.0: the local cache still held `pypdf-6.13.2` (the wheel the v0.9.4 security bump replaced), so
  `build.ps1 -Offline` failed with *"Could not find a version that satisfies pypdf==6.13.3"*. The repo
  was correct (`requirements-win.txt`, `vendor/wheels-sources.md` both say 6.13.3); `vendor/wheels/` is
  **gitignored**, so it drifts per-machine and never gets re-vendored by a `git pull`. CI is unaffected
  (it fetches fresh). Fix by re-running `build.ps1` **without** `-Offline` once, then re-running with
  it. Worth a guard in `build.ps1` that diffs the cache against the lock before an offline build.

- **Clean-machine install** — the one deferred M9 verification item: run `klarpdf-setup-x64.exe` on a
  Windows VM with **no Python and networking disabled** (Win10 Home has no Sandbox → VirtualBox /
  spare machine / fresh local user). Everything else in the Verification matrix is green.

- **Code signing** — deferred Authenticode step (removes the SmartScreen prompt); needs a cert, so
  it stays deferred (still unsigned through v0.4.0); slots into `release.yml` before packaging
  (PLAN.md §Packaging §5). Carry to a future release once a cert is available.
