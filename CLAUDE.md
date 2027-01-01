# CLAUDE.md — KlarPDF

KlarPDF is a local, offline PDF toolkit in Python, built on PyMuPDF. It has three parts:

- **The core** (`klarpdf/model/`, `klarpdf/util/`) is the PDF engine. It reads, edits, saves and
  redacts documents. It has no user interface. The other two parts both use it.
- **The desktop app** is a **native-Windows** PDF viewer and page editor in PySide6. It was inspired
  by macOS Preview: the aim was to bring Preview's way of reading PDFs and moving, splitting and
  joining their pages to Windows. It ships as a pinned, auditable, offline Windows installer. Its code is the top-level modules (`app.py`, `main_window.py` and others) and the
  folders `viewer/`, `organize/`, `ui/` and `store/`.
- **The MCP bridge** (`klarpdf/mcp_bridge/`) is a local MCP server. It gives Claude Code, Claude
  Desktop and other agents tools that run on the core. It loads no Qt and does not use the
  network. It is published on PyPI as `klarpdf`.

The wheel holds only `klarpdf/`: the core and the bridge. The app is built **Windows-first** with
Linux-ready seams. The bridge runs on Windows, macOS and Linux. What this means for a change:
*Two consumers share one core*, below.

## Start here, in order
1. **`PROGRESS.md`** — what is shipped, what is open, the 1.0 list and the open follow-ups. Read it
   first. Its first section says what it holds. `grep '^### ' PROGRESS.md` lists the current
   release and every roadmap with its status.
2. **`PLAN.md`** — the design that holds across milestones: product spec, architecture, dependencies
   & packaging, portability, the phased **Build order**, the **Execution** section, the
   **Verification** matrix and the roadmaps.
3. **`docs/milestones/<id>.md`** — one milestone's design and its record, such as
   `docs/milestones/M152.md`. Open the one you need. Search the folder; do not read it whole.

## How we work (conventions — follow these)
- **Hybrid dev (WSL + Windows).** The cross-platform code (`klarpdf/model/`, `viewer/`, `organize/`) and the
  headless tests run in **WSL**; the GUI iterates via **WSLg**. Only **packaging + Windows
  shell-integration** (PyInstaller, Inno Setup, file-association, single-instance/focus *validation*)
  run on **Windows**. See PLAN.md §Development environment.
- **git is the only bridge** between the WSL checkout (`~/pdfproj`) and the Windows checkout
  (`C:\Users\<you>\pdfproj`). **Never** edit one across `\\wsl$` or `/mnt/c`. (The **directory** names
  keep the old codename by choice — the GitHub repo is `klarpdf`; git doesn't care, and renaming a
  live working directory buys nothing.)
- **Branch + commit + PR for every change — never leave edits uncommitted or on `main`.** This
  applies to **planning/docs** (`PLAN.md`, `PROGRESS.md`, `CLAUDE.md`), not just code. The moment a
  change is ready, create a branch (`plan/…`, `feat/m39-…`, `fix/…`, `docs/…`), commit, push, and
  open a PR with `gh` — **proactively, without being asked**. This is standing authorization; it
  overrides the default of committing only on request. The only exceptions: a throwaway the user said
  not to keep, or when the user explicitly says to hold off. (Local `gh`/`git` quirks live in memory.)
- **The standing authorization stops at *opening* the PR — merging needs an explicit go-ahead.**
  Branch, commit, push, open: yes, always. `gh pr merge`: **only when the owner says so**, for that
  PR or that batch ("merge all open PRs" covers what is open at the time, not the next PR you write
  five minutes later). This is what review *is* — a fix authored and merged in one breath was never
  reviewed, and reporting a bug is a request to diagnose it, not a pre-approval of the patch. Erring
  the wrong way is not symmetric: an unmerged PR costs one message, while an unwanted merge on a
  public repo is in the history, and on `main` it is what the next release ships.
- **Always branch from an up-to-date `main`.** Before creating a branch, check what's checked out
  (`git branch --show-current`); a new branch must be based on **`origin/main`**, *not* on whatever
  feature branch is currently active — else that branch's commits ride into your PR (e.g. an unrelated
  open PR leaking into a new one). Use `git fetch origin && git switch -c <name> origin/main`. The one
  exception is *intentionally stacking* on an open PR — then base the branch on it **and** set the PR's
  base to match. Sanity-check before pushing: `git diff --stat origin/main..HEAD` should list only your
  own files.
- **When the owner says that a PR is merged, first run `bash ~/pdfproj/tools/after_merge.sh`**, before any other
  work, and tell the owner what it removed and what it left. Do the same after merging a PR yourself. It
  brings `main` in `~/pdfproj` up to date, because every new session reads its `CLAUDE.md` from there.
  It deletes each local branch that GitHub merged into `main`, with its worktree, also those that an
  earlier session missed. It keeps a branch with commits that were not merged, and a folder with unsaved
  work. GitHub deletes the remote branch itself. Why: `docs/why-the-rules.md` §Refresh after a merge.
- **When a session starts, a hook prints any rules in this file that `main` has and the folder does
  not** (`.claude/hooks/newer_rules.sh`). Follow the newer ones. Why: `docs/why-the-rules.md`
  §Refresh after a merge.
- **One PR per milestone** (implementation); one PR per logical unit for planning/process changes. In
  the same PR, record the milestone as done (step 2 under *Where things live*).
- **Cite sources.** Tie claims/numbers back to a `PLAN.md` section or a milestone file; don't present
  assumptions as facts.
- **Where things live — update in exactly one place** (avoid the drift that let a stale status blurb
  triplicate across the docs).
  * **`PROGRESS.md`**: status. The current release's notes, every roadmap with its status, the 1.0
    list and the open follow-ups.
  * **`docs/closed-follow-ups.md`**: follow-ups that need nothing more, each with its reason.
  * **`PLAN.md`**: design that holds across milestones: architecture, packaging, verification and
    the roadmaps.
  * **`docs/milestones/<id>.md`**: everything about one milestone, from the day it is first written
    down. It has two parts. `## Design` says why the milestone exists and how it is built.
    `## Progress` holds the PR details: what the PR did, and a link to it. A part such as M152.1
    goes in its parent's file. A group planned as one, such as M133–M136, has one file, `M133-M136.md`.
    When each milestone of a group is large, each has a file of its own, and the first holds what
    they share, as M213 does for M213–M219 (the owner, 2026-12-22).
  * **`docs/releases.md`**: the notes of every release before the current one.
  * **`CLAUDE.md`**: how we work: conventions, gotchas, environment.
  * **`docs/why-the-rules.md`**: the incidents and measurements behind the longer rules in
    `CLAUDE.md`. Each rule there links to its section.
  * **`functional_tests/`**: the functional test cases, one document for each feature group, their
    code, and the test PDFs they use.
  * **A reproducible defect**: a GitHub issue (see *A reproducible defect in shipped code goes to
    GitHub Issues* below).

  The others **link**, never restate.

  **Where a milestone lives.** A milestone gets its file the first time it is written down. From
  then on, everything about it is in that file. `PLAN.md` never holds a milestone's details.
  In `PROGRESS.md`, every milestone belongs to one roadmap. A roadmap has a heading
  `### <date planned> · <milestones> · <title> · <status>`, and the roadmaps are listed newest
  first.

  A status has one of five values, and no others: **Not started**, **In progress**, **Done**,
  **Put off** and **Replaced**. Every roadmap heading has one. In a roadmap of several milestones, each milestone
  not yet done also has a line with its own status: `- **M178** · Not started · **<title>** — …`.
  A roadmap of one milestone has no such line, because its heading says the same. The items on
  `PROGRESS.md` §1.0 release readiness use the same values.

  The status changes at the five moments below. Each one is part of a PR that happens anyway, so
  nothing waits for a cleanup.
  1. **When a milestone is planned**, in a planning PR: create `docs/milestones/M178.md` with its
     `## Design`. Add its roadmap to `PROGRESS.md` with status Not started. The roadmap says in a
     few sentences what the milestone does, the order if it matters, and links to the milestone's
     file. It does not restate the design.
  2. **When a PR builds a milestone, or a part of one**: the PR adds what it did and a link to the
     file's `## Progress`. After the first part merges, the status is In progress. When the last
     part merges, the status is Done: the milestone's line is taken out, and the milestone is added
     to the roadmap's `Done:` line. A milestone built in one PR goes straight to Done. The roadmap's
     heading says Done when all its milestones are.
  3. **When a milestone is built without a plan**: the PR that builds it creates the file with both
     parts, and adds a roadmap of its own to `PROGRESS.md`, dated the day it was written down, with
     status Done and a `Done:` line.
  4. **When the owner postpones a milestone**: its status is Put off, and the roadmap gives the
     owner's words and the date.
  5. **When the owner replaces a milestone with another plan**: its status is Replaced. The roadmap
     gives the owner's words, the date and what replaces it. The milestone's file stays as it was,
     as the record of what was decided. A Replaced milestone is not built.

  At a release, the release PR moves the previous release's notes from `PROGRESS.md` §Current
  release to the top of `docs/releases.md` (`RELEASE.md` §3 step 2).

  `PLAN.md` changes only when a milestone changes the design that holds across milestones. It is
  not where a new milestone's write-up goes. Cite a milestone by its file, `docs/milestones/M178.md`.
  An older citation such as `PLAN.md §M152` still works, because `PLAN.md` kept each moved heading
  with a link to its file.
- **`README.md` is the one exception, and it is updated on every release.** It restates the shipped
  version, a one-line what's-new for the current release, and a **Features** list. The version and
  the what's-new change in the release PR (`RELEASE.md` §3 step 2). The Features list changes in the
  PR that changes a user-facing behaviour, not at the release. Why: `docs/why-the-rules.md` §README.
- **Install examples lead with `uv`; `pipx` is the named equivalent, never the lead** (2026-09-07).
  In a code block, `uv` is the line and `pipx` is a trailing `# pipx: <equivalent>` comment. In prose
  and tables, `uv` is named first. This applies to `README.md`, `klarpdf/mcp_bridge/README.md`,
  `klarpdf/mcp_bridge/QUICKSTART.md` and any text `install.py` prints. `PLAN.md`, `PROGRESS.md` and
  the milestone files are records: do not rewrite them to match. Why: `docs/why-the-rules.md` §uv first.

- **Write down every follow-up in the session that found it.** Commit anything deferred, rejected,
  or noticed but not fixed before the session ends. Open questions go to `PROGRESS.md` §Open
  follow-ups, and defects go to GitHub Issues. Give a rejection its reason, so the next session does
  not argue it again. When a follow-up is decided, fixed, or becomes a milestone or an issue, move
  it to the top of `docs/closed-follow-ups.md`. Do not leave an item only in the chat: a session can
  end or be compacted at any time. Why: `docs/why-the-rules.md` §Follow-ups.
- **A reproducible defect in shipped code goes to GitHub Issues. Anything that still needs a
  decision stays in `PROGRESS.md` §Open follow-ups** (owner, 2026-08-25). An item that becomes an
  issue does not also get a follow-up bullet. A follow-up that gets decided becomes an issue or a
  milestone, and moves to `docs/closed-follow-ups.md` with a one-line pointer to it. The fix still
  owes its milestone file. A fix built in parts says `Part of #N` in each PR and `Fixes #N` in the
  last one.
  **Label every issue** (owner, 2026-09-18) `bug` or `enhancement`, plus each of these that
  applies: `app` (seen in the desktop app), `mcp-bridge` (seen through the bridge's tools) and
  `core` (the fix belongs in `klarpdf/model/` or `klarpdf/util/`, so it owes tests on both
  surfaces). Check the code before labelling, and relabel when the fix goes elsewhere.
  Details: `docs/why-the-rules.md` §Issues and follow-ups.
- **Investigate a defect once, when it is fixed** (owner, 2026-09-19). **Filing an issue** records
  the report: what the reader sees, the steps, the document, the environment and what was expected.
  Do not go looking for the cause. **Planning** groups issues from what their tickets say, and
  measures nothing. **Building the fix** is where the diagnosis, measurements, design, questions for
  the owner and the milestone file happen. Why: `docs/why-the-rules.md` §Investigate once.
- **Every defect fix looks for the functional case that would have caught it** (owner, 2026-12-22,
  M212). The fix adds that case, or corrects the case that missed the defect, in
  `functional_tests/cases/`. The pull request names the case. If no functional case could have caught
  the defect, it says why.
- **Each milestone starts with its functional tests** (owner, 2026-12-22, M212). A functional test
  uses KlarPDF as a person or an agent does: it works the app's window, or calls the bridge's tools.
  Its cases are in plain English, in one document for each feature group in `functional_tests/cases/`.
  A milestone first writes the cases of every group it changes, and the owner reviews them. Then,
  where it can, it writes their code and the test PDFs they need, before the milestone itself. A
  session that changes a feature reviews that feature's cases and updates them, as it does its unit
  tests. For a feature that has been there for some time, start with hard cases: values past the
  limits, and steps combined. Run the groups a change touches with `invoke functional --group PAGES`.
  The run does the app's cases first, then the bridge's. CI runs every group on every pull request
  that changes more than documents, on Linux and on Windows, and a failure blocks the merge (M222, M230). Cases marked *by hand* are advisory. How to write and run them:
  `functional_tests/README.md`. The decisions: `docs/milestones/M212.md` and `docs/milestones/M222.md`.
- **A functional case says what the reader should get, also where KlarPDF gets it wrong today** (owner,
  2026-12-24, M226). Never write the case or its test to match a wrong result, and never leave out what
  you know is wrong. File the issue, give the defect a case of its own, and mark it, as in `(app and
  bridge, known defect #582)`. The run lists it and does not fail. It fails when the case passes, or when
  the issue is closed, so the fix takes the mark off. How: `functional_tests/README.md` §Write a case.
- **Every non-trivial change belongs to a milestone, and its PR fills in the milestone's file**
  (`docs/milestones/<id>.md`). For a planned milestone, the file exists and the PR adds `## Progress`.
  For an unplanned one, the PR creates the file (*Where things live*, above). Non-trivial means it changes how the app behaves or how it is built; a typo fix is not.
  The milestone takes the next free number, and `*(unplanned)*` if it was not on the roadmap.
  **"Next free" counts the open PRs too, and a reserved number counts as taken.** Check first:
  `for n in $(gh pr list --state open --json number -q '.[].number'); do gh pr diff $n | grep -E '^\+' | grep -oE '\bM[0-9]{2,3}\b'; done | sort -u`.
  Why: `docs/why-the-rules.md` §Milestone numbers.
- **`docs/redaction-scope.md` is the primary reference for Find, Find and Redact, Flatten and Sanitize** (owner,
  2026-12-27). Read what it says about a case before you choose or ask, and check the change against it in the app and in
  the bridge. Where it says nothing, propose an addition to the owner. Never change it to fit what the code does. It
  states the rules only: who decided and when goes in the commit or the pull request.
- **Two consumers share one core, so every change answers for both.** `klarpdf/model/` and
  `klarpdf/util/` are used by the app (`app.py`, `main_window.py`) and by the MCP bridge
  (`klarpdf/mcp_bridge/`). Every behaviour change, design entry and feature names the surfaces it
  touches. A core change wants a test on both sides (`tests/test_mcp_*.py` for the bridge). Code
  only the app uses goes outside `klarpdf/`; when the bridge needs it, move it into
  `klarpdf/model/` first. `tests/test_mcp_no_qt.py` enforces this. When a claim says "we write",
  "we open" or "we refuse", check it at every surface: `PyMuPDFEngine.materialize`,
  `MainWindow._write_to` and `transforms._write`. No surface writes to the original file. The OS
  is a separate rule (*Keep OS-specific code quarantined*). Details: `docs/why-the-rules.md` §Two consumers.

- **Break a check on purpose and watch it fail.** A test fixture, CI job or runbook step is not
  done because it passed. Break what it checks and confirm it fails, then keep it. A CI job builds
  what it tests; it never fetches a published copy of the version under development. A test that
  runs a `#!/bin/sh` fixture or uses `chmod` fails on Windows. A runbook step is written down only
  after it has been run once. A green local suite is grounds to push, not proof the change is
  right. Examples: `docs/why-the-rules.md` §Verify the checks.

- **A new test earns its place** (owner, 2026-12-18, M210.4). Every test runs on every pull request
  and has to be kept up. So before adding one:
  * **It catches a mistake that no other test catches.** Make that mistake in the code, and run the
    test files that cover it. For a fix, the mistake is the bug itself. If another test fails too,
    the new one repeats it: add what is missing to that test instead.
  * **A test with several values runs a few sets of them, not every mix.** Every value is in at least
    one set. Check that the sets catch what the full mix catches.
  * **A core change still has a test on both sides.** The bridge's test checks how the bridge uses the
    core. It does not repeat the core's cases.
  * **When a new unit test makes an old one a repeat, remove the old one** in the same pull request,
    and name it in the description.
  * **The pull request says what its tests cost**, such as "Tests: 3 added, 0.4 s". `pytest` with the
    new tests' names prints both numbers.
  * **A functional case earns its place the same way**: it catches a mistake that no other case
    catches.
  * **Functional cases do not replace unit tests** (owner, 2026-12-23). A change to a behaviour also
    corrects the unit tests that cover it, and adds one where a mistake could get past them, in the
    same pull request.
  * **Keep the overlap between the two to a minimum** (owner, 2026-12-23). A unit test checks one
    piece of code: a rule with its edge values, an error, or a state that is hard to reach from the
    window. A functional case checks what a person or an agent sees, with steps combined. So a detail
    is checked in one of them, not in both. Before adding a unit test, make its mistake and run the
    functional group too. If a case catches it, the unit test is not needed.
  * **Remove the unit tests that new cases make redundant** (owner, 2026-12-23, M222). A unit test is
    redundant when functional cases that pass check everything it checks. Read the test to see that, and
    make its mistakes to see a case catch each one. The pull request that adds or builds the cases
    removes it, and names it in its description. The milestone's file lists each one with the case that
    repeats it.

  Why: `docs/why-the-rules.md` §New tests.

- **Run the tests for your change locally, and let CI run the full suite** (owner, 2026-09-25 and
  2026-12-04). Run the test files that cover your change. When it reaches the core, that means the
  tests of both surfaces that cover it. Check that each new test fails when the fix is broken.
  Then push, and wait for CI once in the background, not by polling (about 2 minutes on Linux and
  3.5 on Windows, M210.1). Do not run the full suite locally before a push, even for a change to the
  core: CI runs it on both systems. Run it locally only to look into a CI failure. Record CI's
  result, not a local count. Send test output to a file and read only the end. Do not hand a test
  run to a separate agent; for many failures, use `pytest -rf --tb=line`. Why:
  `docs/why-the-rules.md` §Tests before a push.

- **Run `invoke lint` before a push, and give every suppression a reason** (M167, M172, M173). It
  runs the pinned Ruff, then mypy as Windows and as Linux, like the required `lint` and `typecheck`
  checks. Every function says what it takes and returns. Use the core's type names: `TextMarkup`,
  `AdditiveMark`, `Mark` and `PageEdit` in `klarpdf/model/page_edits.py`, and `Box`, `Point`,
  `Color` and `Word` in `klarpdf/model/tuples.py`. A `tuple`, `dict` or `list` says what it holds.
  Suppress one line and say why: `# noqa: BLE001 — <reason>` or `# type: ignore[code]  # <reason>`.
  `invoke lint --fix` makes the safe fixes; long lines, one-letter names and `%` formatting are fixed
  by hand. Details, including `Any`, bridge replies and Qt imports: `docs/why-the-rules.md` §Ruff and mypy. Which
  rules are on, and why: `PLAN.md` §*Linting, dead code and type checking*.
- **Shipped code that nothing in shipped code uses is dead, and a test says so** (M169, #409).
  `tests/test_no_dead_code.py` runs vulture over the shipped files git tracks, with the rest of the
  suite. When it names your code, delete the code, or have its tests use the path the app runs:
  a test of a helper the app never calls checks nothing a user does. Whitelist it in
  `tests/dead_code_whitelist.py`, with the reason, only when something vulture cannot see calls it
  (Qt by name, the MCP SDK), or when it is a read-only accessor the tests observe state through.
  An MCP tool needs no entry, and neither does a field of a `TypedDict`: code reads it by its key,
  which vulture cannot see, so the test skips it (M174.2). A deletion often frees something else:
  run the test again.
- **Compare, don't guess.** Before adding a rule that decides something about a document, ask
  whether it compares two things the page actually shows and answers yes or no, or guesses from what
  documents usually look like — a threshold, a tuned distance, a shape filter. Guesses get beaten by
  the next document, so prefer a check that needs no tuned number; and when a check grows into a
  repair, keep the check. This is measured, not taste: M141's first attempt (PR #348) carried ~22
  tuned numbers, six of them beaten outright by real documents, and at least three of its five
  repairs that *rebuilt* what a cell should say were beaten too — while its two checks that compared
  the page with the output never were (`PLAN.md` §M141).
- **Fix a class of bug once, then question the approach.** A second report of the same kind of
  defect is evidence against the approach, not a new case to patch — #348 patched left-clipped labels
  four times before anyone counted, and six in all. After a fix, check what it newly touches, not
  only the case that prompted it, and compare every run against **fixed expectations you have
  verified**, not only against the previous run: the M141 rewrite lost a label column in one round,
  and six rounds of run-to-run diffs did not notice. Keep measured numbers out of user-facing
  documentation unless a test re-checks them — `klarpdf://docs/get_tables` once said a reader
  returned tables "with no damage of any kind", true when written and false eight rounds later.
- **Choose new test documents for the least-tested part of a feature.** A corpus that grows by adding
  whatever broke last keeps finding shapes it has already seen: nine rounds of ruled financial
  statements found ~20 defects in #348, while one round on a chart-heavy statistics annual found two
  serious ones nobody had looked for.
- **Check what the document holds before concluding anything about the code.** Before calling a
  result a defect — or a success — compare it with the page: `extract_text`, `search`, `render_page`.
  It costs one call; in M141's test rounds it withdrew three findings that were the document's doing,
  and the same comparison caught both regressions the first attempt shipped.

## Gotchas (cost real time if missed)
- **`insert_pdf` copies pages, not documents.** Everything a PDF keeps at the *catalog* level — the
  accessibility structure tree, `/MarkInfo`, Reader Extensions `/Perms`, the `/Names` tree,
  encryption — is invisible to it and vanishes without a word. It hides well, because the pages come
  through perfectly: the output opens correctly in every viewer while a tagged, AES-encrypted form
  has quietly become untagged, unencrypted and fully permitted (M93, found by TC-002 — *the app*
  did this, not just the bridge). **The tell is to check the catalog, not the pages**:
  `doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")`, `doc.permissions`,
  `doc.metadata["encryption"]`. Two of these can be repaired afterwards and were (the outline M33,
  the metadata stores M53); the structure tree cannot, which is why the save now avoids the graft
  entirely when no page has moved. The lock is kept since M202: a rebuild grafts into a copy of
  the original file with every page removed, and saves it with `PDF_ENCRYPT_KEEP`.
- **`insert_pdf` brings along whatever a page leads to, also a deleted page** (M239.1). A group of form fields, or a
  button that jumps to a page, brought that page with all its text. It also gives fields other names. It leaves out how
  a page mixes see-through colours, and the list of layers, so text in a layer that is off showed (M239.2). So a save
  copies pages with `copy_pages` (`klarpdf/model/page_copy.py`), and never with `insert_pdf` by itself: a test checks it.
  To check a new file, look for parts of the type `/Page` that are not in its list of pages.
- **One path can give two files, one after the other** (M242, #738). Another program writes it, or the reader applies a redaction and
  saves. So the key of a file in `VirtualDocument.sources` says nothing about another document, or about the file on the disk now.
  Hand a page to another document only with `page_clip` and `take_page`, which compare what the files hold. The key of a
  document's own file must stay the same when it is loaded again: the page view and the ticks in Find and Redact rely on it.
- **PyMuPDF loses the replies to a mark** (M239.3, #606). `insert_pdf` leaves them out, and `Page.delete_annot` deletes them
  with the mark, also when the mark is only taken off to be drawn again. Call `hold` first, and give them back with
  `Replies` (`klarpdf/model/replies.py`). A reply goes away with its mark only when the reader deletes the mark, and the
  document says so at once (`VirtualDocument._replies_that_go`).
- **`annot.rect` of a sticky note changes with what was read before** (M239.3). Without a drawing of its own, a note is 16
  points wide or as wide as the file says. Read `/Rect` from the file when two readings must agree.
- **`insert_pdf` of one page twice shares its annotations.** When a save rebuilds the file and a
  source page appears twice (Duplicate Pages, a file merged with itself), both output pages point
  at the same annotation objects. Taking a mark out of one page's list is safe. Writing into the
  object changes the mark on both pages: a move did (#498). `own_foreign_copies` in
  `klarpdf/model/foreign_annots.py` gives the later pages their own copies first. It runs before
  anything else loads the page, because `reload_page` refuses while something still holds it.
- **`tobytes()` writes the copy *decrypted* unless told otherwise**, and `Document.is_encrypted` is
  False for a file that opened without a password — so an owner-password-restricted document reads
  as "not encrypted" and silently saves that way. Ask `doc.metadata["encryption"]` (or
  `doc.permissions != -4`), never `is_encrypted`, when the question is "was this file protected".
- **MuPDF writes a new `/ID` on every save, and an RC4 or AES-128 key is made from the old one.**
  A file encrypted with no `/ID` was keyed on the empty string. The spec requires one, but some
  producers leave it out. `PDF_ENCRYPT_KEEP` keeps that key while MuPDF writes a fresh `/ID`, so
  the output opens for nobody, and `fresh_source`'s round trip raises *document closed or
  encrypted*. Every fixture PyMuPDF writes has an `/ID`, so the suite cannot see this unless it
  builds the shape: `write_idless_pdf` in `tests/conftest.py`. `pin_file_id` is the fix (M161,
  [#422](https://github.com/utyagi24/klarpdf/issues/422)), and any new path that opens an
  encrypted file and writes it with `KEEP` needs it too.
- **`Document.permissions` answers for the password, not the file** (M202.2, #544, #550). After the
  owner password it reads -4, everything allowed, so a file opened with it read as having no
  limits. It is not steady either: on a document whose objects were read before it was unlocked,
  it gave the file's limits. Read the limits from `/P` with `written_limits`
  (`klarpdf/model/pdf_lock.py`). To write into the encryption dictionary, find it first: pypdf and
  many other programs write it as an object of its own, and `xref_set_key(-1, "Encrypt/P", …)`
  then writes a placeholder over the value, and the file no longer opens.
- **An incremental save is refused for exactly four reasons** (PyMuPDF 1.27.2.3, M116): any
  `garbage` level; a stream-opened document or a save to another path; a repaired file
  (`doc.is_repaired`); and a change of encryption. The default `PDF_ENCRYPT_NONE` counts as a
  change, so pass `PDF_ENCRYPT_KEEP` even for an unencrypted file. `Document.stream` returns the
  exact bytes a stream-opened document came from (`VirtualDocument.origin_bytes()`). An incremental
  save with nothing changed writes 0 bytes. Details: `docs/why-the-rules.md` §Incremental save.
  Write it with `use_objstms=0`: with object streams on, `garbage` 0 or 1 fails on a file whose
  cross-reference table leaves an object number out, as Brave writes them (M196, #501).
- **PyMuPDF grows a `Square`/`Circle` annotation's `/Rect` by exactly 1.0 pt per side, at any border
  width** (1.27.2.3; M120, [#292](https://github.com/utyagi24/klarpdf/issues/292)).
  `parse_annotation` undoes it with `_SHAPE_RECT_GROWTH`. `FreeText` grows by `border_width / 2`,
  and the two must stay different; a test pins each against the library. When a read-back undoes
  something the writer did, measure what the writer did, and test at more than the default value.
  Details: `docs/why-the-rules.md` §Shape growth.
- **Text extraction reports a letter whose ink the clip cuts off.** `get_text` lists a character
  if any of it is inside the drawing, so a test that compares extracted letters passes while the
  bottom of a `g` or the end of a word is gone in every viewer (M166). To ask whether text is
  clipped, read each character's ink with `flags=fitz.TEXT_ACCURATE_BBOXES` and compare it with
  the clip, on text that has letters reaching below the line.
- **PyMuPDF's ordinary text reading leaves out text the page does not show** (M200, #526). Every
  default reading (`get_text`, `search_for`, `get_textpage`) drops text outside the visible area
  (`/CropBox`) and text a clipping region cuts off. pypdf and Poppler read both, so a search or a
  redaction check on the ordinary reading misses text still in the file. When the question is what
  the file holds, read with `read_page`, `PageText(page, hidden=True)` or `all_text`
  (`klarpdf/model/page_text.py`, `klarpdf/model/hidden_text.py`). PyMuPDF judges a letter by its
  ink, as `TEXT_ACCURATE_BBOXES` measures it, not by its ordinary box, which reaches above and
  below the ink: a line whose boxes reach 3 points into the visible area is still left out (M200,
  TC-049).
- **A layer that is off is left out of every reading, not only of the drawing** (M207, #564). MuPDF
  decides what a layer hides by what the page is read for, and PyMuPDF reads every page for the
  screen (`"View"`). So `get_text`, `search_for` and `read_page` leave out text in a layer that is
  off. pypdf reads it, and Poppler does not. Read for no use, every layer counts as on. MuPDF's
  redaction does remove text in a layer that is off. Details: `docs/why-the-rules.md` §Layers that
  are off.
- **MuPDF reads a tag's replacement text in place of the letters the page draws** (M209, #579). A
  tagged file can give a run of drawn letters a replacement text (ActualText). Unless told
  `TEXT_IGNORE_ACTUALTEXT`, MuPDF reads the replacement: a page that draws `No. US` reads `Number
  United States`. It lays the replacement one letter over each drawn letter, and puts the letters
  left over at a point with no width, so a match there shows nothing and its redaction removes
  nothing. After a redaction, MuPDF keeps a piece's replacement text in the tags only if, spaces
  aside, it begins with the drawn letters. It keeps the words of a tag over a drawing, and of a tag
  that holds other tags. The search reads the two apart (M213): the letters with
  `klarpdf/model/page_letters.py`, and the tags' words with `klarpdf/model/tag_words.py`. To read a
  page as copying gives it, use `klarpdf/model/page_reading.py` (M213.5), as the app's selection,
  `extract_text` and the search do. A device is
  told where a tag starts and not where it ends, so drawing that is in no tag seems to belong to the
  tag before it. Details: `docs/why-the-rules.md` §Replacement text.
- **MuPDF's content filter goes wrong in about ten places, and says nothing** (M215.3). It can take single letters,
  shapes and pictures out of a page. It also loses settings around shared drawings, changes soft masks and patterns for
  other pages, and skips what shows in clipping letters. Use `Applying` (`klarpdf/model/redact_page.py`), and never the
  filter by itself. Its places, one by one: `docs/why-the-rules.md` §MuPDF's filter.
- **A crop moves the corner that every place on a page is measured from** (M228, #656). Text, marks and links all have
  other numbers after it. MuPDF also draws and reads nothing outside the crop. So the save crops last, when all marks and
  links are written. Read a page with `VirtualDocument.page_of(ref)`, and never with `vdoc.sources[…][…]`: after Remove
  Crop, `page_of` gives the whole page, and the marks are measured on that one. A test in `tests/test_project_rules.py`
  checks it.
- **`xref_set_key` makes a new object** (M215.3). PyMuPDF writes the object as text and reads it back. A MuPDF
  dictionary that code took from the object before then belongs to the old one, and a change to it is lost without a
  word. Take it from the object again. Details: `docs/why-the-rules.md` §MuPDF's filter.
- **A copy of a PDF object can share its inner parts with the original** (M215.5, #644). `pdf_copy_dict` makes such a
  copy, and so does MuPDF's filter. A save that renumbers the file then changes the shared part twice, and it points to
  the wrong parts. Give the copy parts of its own with `pdf_deep_copy_obj`. Details: the same section.
- **MuPDF keeps an open page in memory, with the comments and fields it had** (M216.2). Python can hold a page open long
  after the code is done with it. Code that changes a page's list of them (`/Annots`) itself then still sees the old
  ones, in some runs only. Call `pdf_sync_open_pages` after the change. To test such code, keep the pages open.
- **A mark can be written inside the page's own list, and then it has no number** (M244, #677). PyMuPDF's `page.annots()`
  leaves it out. `VirtualDocument` gives it a number when it opens the file. Code that opens a file's own bytes again calls
  `number_items` (`klarpdf/model/page_items.py`) too.
- **MuPDF reads the signs of the font ZapfDingbats as letters** (M218.2). Most forms draw their ticks with it. A tick
  reads as "3", or as a character that nobody can print, depending on the file. `read_page` and `PageLetters` give the
  sign that shows, such as "✓". Any other reading, such as `page.get_text`, does not.
- **PDFium believes the size that a letter states about itself** (M234, #708). In a Type 3 font, the letters are drawings in
  the file, and each says how large it is. Some bills say it wrong, and PDFium's boxes are then four times too large and
  too high. MuPDF measures the drawing. `SecondReader` (`klarpdf/model/second_reader.py`) corrects the sizes first. Any
  other use of PDFium's boxes does not.
- **MuPDF gives the letters in the order the file draws them, and starts a new line where the file goes
  back** (M224.4, #629). A file can draw most letters of a line, and then the ones between them. So
  `get_text` and `search_for` read "Your policy" as "Yo", "po cy", "ur" and "li". Read a page's letters
  with `PageLetters` (`klarpdf/model/page_letters.py`), and its words with `page_words`
  (`klarpdf/model/page_reading.py`). Both put the pieces together.
- **MuPDF gives each letter of text written from top to bottom the place of the one below it** (M215.6, #642). Japanese
  and Chinese books are written like that. `read_page` and `PageLetters` correct it. Any other reading, such as
  `page.get_text`, `search_for` or `page.get_textpage`, does not: pass it through `with_downward_text_right`
  (`klarpdf/model/page_text.py`). A test that compares with PyMuPDF's own boxes is wrong for such text. Details:
  `docs/why-the-rules.md` §Text from top to bottom.
- **On Python 3.13, a list comprehension over one of MuPDF's own lists fails** (M215.6): `[c for c in line]` raises
  *'IteratorWrap' object is not iterable*. This is so for `textpage.this`, its blocks and its lines. A `for` statement
  and `list(line)` work. The bridge runs on 3.13 and the app does not, so only CI's `bridge-pyver` check sees it.
- **MuPDF draws some form answers wrong** (M227, #636). It does not mark the rows chosen in a list. In a field
  of one line, it puts a text with a letter such as Ł or ř too low, so only the tops of the letters show, and nothing shows
  where the form leaves the letters' size open. Its text is still read correctly, so a test that reads the words
  passes. It draws a password as typed. PyMuPDF chooses the last radio button of a group, whichever is asked for. So do
  not set `field_value` and call `update()` yourself. Fill in a dropdown or a list with `fill_choice`
  (`klarpdf/model/form_choices.py`), a text field with `fill_text_field` (`klarpdf/model/text_answers.py`), and a radio
  button or a tick box with `fill_button` (`klarpdf/model/button_answers.py`).
- **Text boxes are measured on the unturned page, and the page's drawing on the page as
  displayed** (M201, [#547](https://github.com/utyagi24/klarpdf/issues/547)). `get_text`,
  `search_for` and every text box read as if `/Rotate` were 0. `page.get_pixmap(clip=…)`, a display
  list and `fz_run_page` work on the page as displayed. So on a turned page, a text box used as a
  clip looks at another part of the page: M95's check for white-on-white text called visible text
  hidden there. Turn the box first: `fitz.Rect(box) * page.rotation_matrix`. `get_bboxlog()`,
  `get_drawings()` and `get_cdrawings()` give unturned boxes by setting the page's rotation to 0 and
  back, which changes the open document. The app searches the open document, so the check for hidden
  text runs the drawing log itself (`LettersShown._log`, `klarpdf/model/letters_shown.py`).
- **A word drawn at an angle has an upright box far larger than itself** (M208,
  [#573](https://github.com/utyagi24/klarpdf/issues/573)). `search_for`, `get_text("words")` and
  every letter's box give the level rectangle around it, which covers the lines the word crosses.
  So a match's box does not say which letters the match holds. `search_for(..., quads=True)` gives
  the tilted outline, and even that holds letters of a line the word is drawn over. KlarPDF's own
  search knows each match by its letters (`klarpdf/model/find_text.py`, M213). Two more traps: without
  `quads`, `search_for` joins two overlapping boxes on one line, and `add_redact_annot` turns any
  outline into its upright box, so a redaction cannot follow a tilt (#574).
- **mypy cannot see PyMuPDF's `PDF_` constants, so `klarpdf/` reads them from one file.** PyMuPDF
  copies names such as `PDF_ANNOT_HIGHLIGHT` in with a loop when it is imported, so they exist
  when the code runs and are missing from its types. In `klarpdf/`, import them from
  `klarpdf/model/pymupdf_constants.py`, and add a line there for a new one. `fitz.PDF_…` fails
  the `typecheck` check there and in the app (M173). Only the tests, which are not type-checked,
  still write `fitz.PDF_…`. PyMuPDF's types have one more gap: a `Rect` and a `Document` can be
  looped over, and mypy says they cannot. Read a rect's four numbers by name and use
  `doc.pages()` (`PLAN.md` §M172).
- **A method or property named like one of Qt's own hides it.** The page view's `scale`
  property hid `QGraphicsView.scale()`, and two style controls' `style()` hid `QWidget.style()`,
  until M173 renamed them. Nothing called Qt's versions on those objects, so nothing broke, but
  the next call would have. mypy reports it as `[override]`: pick another name rather than
  suppress it. Check the new name with the dead-code test too. vulture matches names only, so a
  name another class already uses counts as used, and the first new name for `style()` hid an
  unused method that way (`PLAN.md` §M173).
- **A mark's `id` is not part of its equality** (M112). Two marks with the same values compare
  equal even when their IDs differ, so undo and the value fallbacks work as they did. A check that
  decides whether something changed, or whether the file already holds a mark, must compare IDs
  too, with `mark_id()` in `klarpdf/model/page_edits.py`. Five places in `VirtualDocument` do.
  Without it, `set_annotations` dropped a change of ID alone. A copy of a mark needs a new ID:
  `with_new_ids`. PyMuPDF names every new annotation by its place on the page (`fitz-A0`), and
  those names change at every save, so `klarpdf/model/mark_ids.py` never uses them.
- **An annotation crashes once its page is gone.** `doc[0].first_annot` lets the page be collected,
  and an annotation only holds a weak reference to it. Then `.rect` is a Windows access violation
  that takes down the whole test run, and `.parent` is a `ReferenceError`. Keep the page in a
  variable: `page = doc[0]`, then `page.first_annot`. Both happened in M163–M166's scripts and fixtures.
- **PyMuPDF's FreeText drawing is a starting point, not a limit** (M164, #427). It puts the text at
  the top of the box, so an outline moves the text. Move the text in the file instead: everything
  after the drawing's one `cm` line is the text, so rewriting that line moves it alone
  (`_place_textbox_text`). Write to the objects last, because `annot.update()` and `set_info` redraw
  it; `/RD` does not help. A box read back keeps where its drawing put the text (`TextBox.origin`).
  Test a tiny shift by its number, not only by pixels. Details: `docs/why-the-rules.md` §FreeText drawing.
- **`Page.get_pixmap` reads the whole page on every call, clip or not.** It builds a display list
  internally each time, so a small clip saves the drawing but not the reading. On the NADA cover a
  16 px piece took 44–64 ms, nearly all of it reading; from a kept `page.get_displaylist()` it took
  3–4 ms (M152.2). Two consequences: draw repeated pieces of one page from a kept display list, and
  a test that counts drawings by patching `Page.get_pixmap` and `DisplayList.get_pixmap` sees every
  whole-page drawing twice unless it ignores the inner call. The whole-page measurement that
  rejected display lists in the M152 plan was right for whole pages and wrong for pieces: measure
  the operation you will actually repeat.
- **Work out how large a picture of a page is before you draw it** (M232, #691). A page can be 200 inches wide, and
  `page.rect` is larger still when the file gives the page a scale of its own (`UserUnit`). Each pixel takes 6 to 9 bytes in
  all, so one picture could take all the memory. Use `zoom_within` or `check_picture` (`klarpdf/model/picture_size.py`) with
  every new `get_pixmap`. In a test, make the limit small, and do not draw a picture that is really too large.
- **A page picture's width in pixels is not its size on screen, and the tests cannot tell.** Every
  page picture carries the screen's pixel ratio (M88.2): on the owner's 1.75× laptop, a picture
  1,000 pixels wide covers 571 units of the scene. Size or place an item from
  `pixmap.deviceIndependentSize()`, never from `pixmap.width()`. The offscreen suite runs at one
  pixel to a point, where the two are equal, so the mistake passes every test that does not set
  `view._dpr`. M152.2's PR had one until the owner's hand check: on the laptop, a picture kept
  across a zoom showed at 57% of its size (432 px wide instead of 756). A test that checks where a
  picture lands should also run at another ratio: set `view._dpr`, or use `_fake_dpr` in
  `tests/test_dpi_scale.py`.
- **A green Windows + WSL suite does not mean CI is green — and Qt failures are *segfaults*, not
  assertion failures.** M88.3 crashed the Ubuntu runner inside `QGraphicsView`'s constructor ~74%
  into the suite while both local platforms ran it green, because the fault was in Qt's C++ and
  surfaced far from its cause. When CI fails and the local suite passes, read the log for
  `Fatal Python error: Segmentation fault` before assuming a flaky test. The suite is split over
  processes (M210.1), so the failure also names the test: `worker 'gw2' crashed while running …`.
- **The tests never show the Windows look, on Windows either** (M216.10). They run `offscreen`, and Qt then takes its own
  look, Fusion. On GitHub's Windows computer they also have no fonts, so each letter is an empty box: a unit test that
  measures letters brings its own font, as `tests/test_match_rows.py` does, and the functional tests bring one for all
  their cases (M233). To see such a failure on Linux, set `FONTCONFIG_FILE` to a fonts.conf that names no
  folder. Windows 11 colours a chosen row and places a button's words in another way. To see that, draw the window with
  `QT_QPA_PLATFORM=windows` on a `workflow_dispatch` probe branch, and keep the picture as an artifact.
- **Find what caused a CI segfault before fixing it.** M88.3 was a lifetime bug. M89 looked the same
  and was the suite running out of memory, with about 107,000 leaked widgets. If the reported test
  moves when you change something unrelated, it is resource exhaustion. Split the change across
  `workflow_dispatch` probe branches (`gh workflow run test.yml --ref <branch>`) and print memory,
  file and widget counts from a `conftest` hook. `tests/test_no_widget_leak.py` pins the invariant.
  Details: `docs/why-the-rules.md` §Attribute a segfault.
- **Closing a Qt window does not destroy it, and `gc.collect()` will not save you.** `MainWindow` is
  a parentless top-level, and the overlay controllers hold *bound methods of the window* as
  callbacks, so the reference cycle spans into C++ where the collector cannot follow (measured:
  collecting frees nothing). Tests must destroy explicitly — `conftest.py`'s
  `pytest_runtest_teardown` hook does it suite-wide, and its docstring records the four traps
  (hookwrapper vs autouse fixture ordering; drain pending `singleShot`s first;
  `sendPostedEvents(DeferredDelete)` because `processEvents` skips them; clear `PdfApp._windows`).
- **Never connect a widget's slot to a signal on a QObject that outlives it** — in particular
  `self.window().windowHandle()`. PySide6 does **not** reliably drop such a connection when the
  receiver is destroyed (measured), so the slot is later invoked on freed memory: a crash, not an
  exception. Prefer the **widget events** Qt delivers to the widget itself (e.g.
  `QEvent.Type.DevicePixelRatioChange`, `ScreenChangeInternal`), which die with it.
  `tests/test_project_rules.py` fails on a `.connect` to a `windowHandle()` signal in shipped code
  (M168).
- **A key routed "through the view" never arrives if a child widget accepted it, and
  `QAbstractItemView` accepts `Space`** (M91.4). Call `event.ignore()` in the panel and handle the key
  in `MainWindow.keyPressEvent`. Never use a `QAction` shortcut for this: it fires before the focused
  widget and steals the key from the inline editors. A `QLineEdit` with a validator swallows keys
  too. When a key does nothing, find out who accepted it. Details: `docs/why-the-rules.md` §Keys a child accepted.
- **When a key looks broken, suspect a mouse wheel that is still coasting** (M78, M91.4). A
  flywheel mouse and Windows' smooth scrolling send wheel events for seconds, and they undo what a
  key just did. The tells: it depends on how fast the wheel was spun, and the number of dead presses
  grows with it. To reproduce it, replay the wheel with timestamps (`QWheelEvent.setTimestamp`).
  Details: `docs/why-the-rules.md` §A coasting wheel.
- **A wheel event sent to a widget with `sendEvent` is not passed on when the widget leaves it** (M227.2). A real one
  goes on to the widget around it, so the page moves under a list that is at its end. Send it through the window:
  `QTest.wheelEvent(window.windowHandle(), …)`.
- **`editingFinished` fires on *every* focus-out, not only after an edit.** The Qt docs say
  "contents have changed"; `QLineEdit::focusOutEvent` says `if (hasAcceptableInput() || fixup())
  emit editingFinished()` — measured, no modification check. So a field wired straight to an action
  re-runs it every time the reader clicks away, and if that action *moves* something (M91.4:
  `goto_page` re-seats the view on the page's top) it silently fights them. Guard on `isModified()`,
  which Qt sets on user edits and clears on `setText`.
- **A plain `QWidget` added to a `QToolBar` will eat the bar.** `addWidget` leaves it on the default
  **Preferred** size policy and the toolbar's layout hands it every spare pixel — M91.3's page counter
  stretched to 627 px in an 1100 px window and pushed the whole zoom cluster *off the right-hand end*.
  Always `setSizePolicy(Fixed, …)` (or a fixed width, which is why `ZoomWidget` never showed it). The
  failure mode is chrome that is simply **not there**, so grab the bar and look.
- **A menu item passes a flag to the method it calls.** `QAction.triggered` sends `checked`, a
  `bool`, and PySide6 hands it to any method that can take an argument. So connecting
  `self._paste_pages` directly calls `_paste_pages(False)`, and `False` counts as 0: Paste Pages
  would paste before page 1 every time. Keep the `lambda:` that drops the flag. Ruff's `PLW0108`
  calls such a lambda needless and suggests exactly this change, so each one carries a `noqa` that
  says why (M170).
- **Ask the reader with `ui/asking.py`, and not with a dialog's `exec()`** (M240). `exec()` waits in place. With a dialog
  open in two windows, the first one goes on only when the second one is answered, and it locks every window. Write what the
  reader does as an `async` function that says `await ask(dialog)`, and begin it with `start`, or mark the method with
  `@starts`. After an answer, read again what another window can have changed meanwhile, such as which files are open. In a
  unit test, the fixture `answers` answers each window by its title. A test in `tests/test_project_rules.py` fails when code
  asks in the old way. The core wants a password at once, so open a file with `unlocked` (`ui/password_question.py`): it tries,
  asks, and tries again.
- **Call `MainWindow._finish_typing` before a step that writes the document, asks about losing changes, or adds, moves or deletes
  pages** (M241). A text box, a note or a form answer that is still being typed is not in the document yet, and Ctrl+S or a menu does
  not finish it. Read first which pages are marked in the sidebar: finishing a text is a change, and leaves one marked. A unit test
  that leaves one open finishes it before it closes the window.
- **On WSLg, a Qt window that is hidden rather than closed stays on the desktop** (#388, #396,
  M153). `ui/popup_closer.py` closes any popup Qt only hid. Close the app's own windows rather than
  hide them. Run with `WAYLAND_DEBUG=1` to see what Qt sends. Check popups by hand: a script cannot
  open one on WSLg. `platform_integration.py` drops one harmless Wayland line
  (`HARMLESS_WAYLAND_LINES`). Details: `docs/why-the-rules.md` §WSLg popups and `docs/milestones/M153.md`.
- **Never rebuild the scene inside a Qt callback.** `scene.clear()` during `showEvent` /
  `paintEvent` / an event handler destroys every `QGraphicsItem` while Qt is still walking them.
  Defer to the event loop with a `QTimer` **parented to the view** (it is then cancelled on
  destruction, and a burst of events collapses into one pass).
- **A drag keeps an item in the scene, and `_build_scene` ends every drag before it clears it.** A
  new kind of drag needs its item dropped in `cancel_drags` (or `_end_drags`), or a zoom or an undo
  mid-drag raises on a dead object at every mouse move. It does not crash, it only prints `Internal
  C++ object … already deleted` to a console, and the drag is lost. So it hides: the editor's delayed
  commit did this from M27 until the owner saw the console in M165. To test anything that depends on
  focus, use `QTest.mousePress` on the viewport. Calling `view.mousePressEvent` directly skips the
  focus change, which is the step this defect needed.
- **An MCP tool description over 2,048 characters is cut off in transit, and nothing errors.**
  Claude Code truncates it, and the server's `instructions` too. Keep each description within
  1,900 characters, and put the rest in `klarpdf://docs/{tool}` (capped at 100,000). What the
  caller needs before calling stays; what they need to read the reply moves.
  `tests/test_mcp_docs.py` enforces this on the live server. When it fails, move text to the
  resource; do not raise the budget. Both are in the tool's file, `klarpdf/mcp_bridge/text/tools/<tool>.md`:
  `# Description` and `# Reference`. Its `# Parameters` says what each parameter means, and a test
  fails until it matches the schema, so a parameter added or renamed in the code needs a line there.
  Its `# Reply` does the same for each reply field, against the type in `replies.py`.
  The `instructions` are in `klarpdf/mcp_bridge/text/server.md`.
  Claude Desktop's text is there too, and `build_mcpb.py` copies it into the bundle's manifest. The
  server will not start if a file is missing or malformed (M179).
  Details: `docs/why-the-rules.md` §MCP descriptions, `PLAN.md` §Architecture and `docs/milestones/M105.md`.
- **PyMuPDF's `find_tables` locates tables; do not let it read them** (M141, M148). On a page with
  `/Rotate` it measures the page as displayed, while `get_text` reports it unrotated: convert at
  the boundary. It keeps state in module-level lists and turns on the process-wide
  `set_small_glyph_heights`, so `get_tables` holds a lock. Build cells from the ordinary word
  extraction, not from its text page or `Table.extract()`. Its vertical edges built from text run
  the full height of the page's text, so a region's top and bottom lines are checked against the
  table. Details: `docs/why-the-rules.md` §find_tables.
- **A PDF can carry its text twice, with only one copy visible.** Some converters add an invisible
  copy of every line (render mode 3), and a scan's OCR layer is the same. `get_text()` returns both.
  The tell is `span["char_flags"] & (FZ_STEXT_FILLED | FZ_STEXT_STROKED) == 0` (and `alpha == 0`);
  `get_texttrace()` reports `type == 3`. `get_heading_candidates` skips such spans. `get_tables`
  does not yet ([#352](https://github.com/utyagi24/klarpdf/issues/352)), and `extract_text` returns
  both copies. Details: `docs/why-the-rules.md` §Text twice.
- **A cloud session commits as `Claude <noreply@anthropic.com>` unless told otherwise, and the
  `emails` check rejects it** (G7). **Before the first commit, run `git var GIT_AUTHOR_IDENT`.** If
  it says `anthropic.com`, stop and ask rather than commit. The fix is in the environment's
  settings: `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`, `GIT_COMMITTER_NAME` and `GIT_COMMITTER_EMAIL`.
  Re-authoring pushed commits needs the owner's go-ahead. Details: `docs/why-the-rules.md` §Cloud commit identity.
- **Do not move a directory that holds a lock file outside the repo root without a strong reason.**
  GitHub's dependency graph keeps the old path forever, frozen at its old pins, and only GitHub
  Support can remove it. M133's move left 13 alerts that no commit can close. If such a directory
  moves, write to GitHub Support in the same PR and note the old path in `RELEASE.md` §2. Files at
  the repo root are safe. Details: `docs/why-the-rules.md` §Lock file moves.
- **Windows Python must be python.org 3.12.x**, not the Microsoft Store stub (which can't build).
  That is the **app's build** requirement and nothing else. The MCP bridge is `pip`-installed rather
  than frozen, so `requires-python` genuinely gates it, and since M132 it is `>=3.11,<3.15` — do not
  "fix" a bridge file back to 3.12 for consistency with this line.
- **WSL dev venv installs from `requirements-dev.txt`** (same `==` versions, **no hashes**):
  `pip install --require-hashes` fails on Linux by design (manylinux wheel hashes ≠ the `win_amd64`
  hashes pinned in `requirements-win.txt`). The hashed/offline lock is the **Windows ship** artifact only.
- **Keep OS-specific code quarantined** behind `platform_integration.py` and `packaging/` — never
  inline in `app.py`/`launcher.py`. `klarpdf/util/paths.py:normalize_path()` is the single identity chokepoint.
  Ruff enforces it (M168): `sys.platform`, `os.name`, `platform.system`, `os.startfile`, `winreg`
  and `ctypes`'s Windows names are banned everywhere except `platform_integration.py`,
  `packaging/`, `tasks.py`, `tools/` and `tests/` (`[tool.ruff.lint.flake8-tidy-imports]` in
  `pyproject.toml`).
- **Win10 Home has no Windows Sandbox** — the clean-machine install test (M9) uses VirtualBox / a
  spare machine / a fresh local user with networking disabled.

## Status

**Current: v0.21.0 shipped.** 1.0 is deliberately not taken yet; the gate is in `PROGRESS.md`
§1.0 release readiness. What each release brought: `PROGRESS.md` §Current release for this one,
`docs/releases.md` and GitHub Releases for earlier ones. Design and what comes next: `PLAN.md`.
The Status text this replaced: `docs/why-the-rules.md` §The old Status section.
