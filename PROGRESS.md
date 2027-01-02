# KlarPDF — Build Progress

## About this file

This file shows where the project stands: what is done, what is open, and what waits for the
owner's decision. It is written for the owner and for AI agents working on the project. An agent
starts each session knowing nothing of earlier ones, so it reads this file to catch up.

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

### v0.22.0 · 2027-01-02 · M112 and M170–M249, except M180–M187, M189, M190, M192, M194, M207 and M209 · Find, redact and clean a PDF

A **minor**: new features in the app and in the bridge. Four of the bridge's tools are replaced, so a saved prompt can need a change (part 2).
Release: <https://github.com/utyagi24/klarpdf/releases/tag/v0.22.0>.

**(1) In the app.**

- **Find** also looks in text boxes, stamps, form fields and comments, and in text that is hidden, covered or partly cut off. A label says where
  each match is (**M200**, **M203**, **M213**, **M224**, **M233**). Several words are searched as a phrase (**M211**). A search starts where
  you are reading, and does not freeze the window (**M205**, **M206**).
- **Find and Redact** is a panel beside the page. It lists the matches, the marks, and what stays in the file. Before the marks are applied,
  KlarPDF says what else goes. It checks the new file, and PDFium, the PDF engine of Chrome, reads it too (**M214**–**M216**, **M231**, **M235**).
- **Sanitized PDF** is new in File ▸ Export: a copy without what the file holds and its pages do not show. You choose the kinds that go
  (**M219**). It can be stopped at any time. On a page where too many shapes lie on top of each other, it does not look for covered drawings,
  and it names the page (**M248**, **M249**). **Flattened PDF** says what it changed (**M218**).
- **Forms.** Dropdowns, lists, radio buttons, passwords and text with letters such as Ł or ř are filled in correctly (**M227**).
- **Cropping.** Eight faults are corrected, such as a blank part after Remove Crop (**M228**).
- **Moving, copying and deleting pages.** Replies to notes, layers that are off, and fields on several pages are kept (**M239**). Pages from
  another file keep the marks that KlarPDF made on them (**M195**).
- **Dialogs and Save As no longer block your other documents** (**M240**). Until now, an open dialog locked every window of KlarPDF. Now it
  locks only the document it belongs to. With Save As open in one document, you can read, edit and save another, or open a new one from
  File Explorer. The same is true of the exports, Properties, questions and messages. Two limits: only one Print window can be open at a time,
  and Save As does not write over a file that is open in another window.
- **Signatures.** The ink can get another colour, and soft edges keep their colour (**M188**, **M191**).
- **Also.** What you are still typing is saved (**M241**). A web link asks before it opens (**M236**). KlarPDF says so when a folder refuses
  a file, or a file to insert cannot be opened (**M237**, **M243**).

**(2) In the bridge: 23 tools become 26.**

| Gone | Use instead |
| --- | --- |
| `reorder`, `extract_pages` | `organize_pages` (**M220**). `extract_pages` with `[3, 1]` gave pages 1 and 3. `organize_pages` gives 3, then 1. |
| `redact_text`, `redact_regions` | `mark_text` or `mark_regions`, and then `apply_redactions` (**M217**). The marks can be looked at in between. |

New as well: `edit_annotations` (**M112**), `get_pictures` (**M217**) and `sanitize` (**M219**). In the reply of `search`, `labels` replaces
`invisible`. `search` with several words finds the phrase. Bad input is refused with the reason (**M199**). `klarpdf-mcp --version` works
(**M176**). Replies are shorter with the new MCP library (**M246**).

**(3) In both.** A file keeps its passwords and its limits in every save and export (**M202**). A mark can be added to a file that Brave saved
(**M196**). A very large page can no longer use up the memory (**M232**). A comment that is written inside the page is found (**M244**).

**(4) Dependencies.** The installer gains `cryptography` 51.0.1 (**M202**, **M245**) and `pypdfium2` 5.16.1 (**M214**, **M245**). In the bridge,
`mcp` 2.3.0 → 2.4.1, and the packages it needs (**M246**). On a Mac, the bridge now needs macOS 13 or later, because of `pypdfium2`.
PySide6 and PyMuPDF are the same as in v0.21.0. PySide6 6.12 and PyMuPDF 2 come after this release (§Open follow-ups).

**(5) How it is checked.** Functional tests use the app's window and the bridge's tools as a person or an agent does. They run on Linux
and on Windows for every pull request (**M212**, **M222**). mypy checks the types of all shipped code (**M172**–**M174**).

4,223 unit tests, and 522 functional tests for 257 cases. CI runs both on Linux and on Windows. 7 of the functional tests are marked as known
defects.

Older release notes: [`docs/releases.md`](docs/releases.md).

---

## Roadmap items

A roadmap is one milestone, or a range of milestones planned together. Every roadmap has a heading
in this form:

`### <date planned> · <milestones> · <title> · <status>`

- **The date** is the day the roadmap was planned. A milestone built without a plan has a roadmap of
  its own, dated the day it was first written down.
- **The status** is one of five, and no others:
  - **Not started**: planned, and nothing merged yet.
  - **In progress**: some of its work is merged, and some is not.
  - **Done**: all of it is merged.
  - **Put off**: the owner chose to postpone it.
  - **Replaced**: the owner replaced it with another plan, and it will not be built.

  When a roadmap's milestones differ, the heading says so after the status, as in
  "Done · M142 put off".
- **The order** is newest first.
- **Inside a roadmap of several milestones**, each one not yet done has a line that starts with its
  number and its status, such as `- **M189** · Not started · …`. A roadmap of one milestone has no
  such line, because its heading says the same. The milestones that are done are on the `Done:`
  line, each linked to its file.

To list the current release and every roadmap with its status: `grep '^### ' PROGRESS.md`. To list
everything not yet done:
`grep -E '· (Not started|In progress|Put off)' PROGRESS.md`.

### 2027-01-01 · M249 · Sanitize can always be stopped, and leaves out a check that would take too long · Done

On a page with thousands of shapes on each other, a click on the X of the Sanitize panel did nothing for 50 seconds or more, and the scan
did not end (#753). Now X works at any time. When a page would have to be drawn more than 1,000 times, KlarPDF does not look for covered
shapes on it, and says so. *App and bridge.* Done: [M249](docs/milestones/M249.md).

### 2027-01-01 · M248 · Sanitize looks for covers, and not at each line of a drawing · Done

Sanitize needed many minutes for a document with large line drawings, and could then refuse to save a good file (#749). Now it tests only
the shapes that a filled area or a picture was drawn over, and its check after a save compares the shapes with the list of what should be
left. A shape that only other lines hide stays. *App and bridge.* Done: [M248](docs/milestones/M248.md).

### 2027-01-01 · M247 · The functional tests run several at once · Done

There were five times as many functional tests as nine days before, and they ran one after the other, for 13 to 14 minutes. Now two
computers on each system share them, and each runs one for each processor at once. Every test still runs on every pull request. *CI and the
tests only.* Done: [M247](docs/milestones/M247.md).

### 2027-01-01 · M246 · Newer versions of the MCP library and the packages it needs · Done

17 packages are newer before v0.22.0. The bridge's replies say the same and are shorter, by 40 to 47% in the four that were measured.
*Bridge only.* Done: [M246](docs/milestones/M246.md).

### 2027-01-01 · M245 · Newer versions of pypdfium2 and cryptography · Done

Both are the newest before v0.22.0. cryptography now brings OpenSSL 4.1.1. The PDFium inside pypdfium2 is the same as before.
*App and bridge.* Done: [M245](docs/milestones/M245.md).

### 2027-01-01 · M244 · A mark that is written inside the page is a mark like any other · Done

In some files a comment or another mark is written inside the page, and not as a part of its own. Find then said "No results" for every
word of the file, and the bridge's `search` failed (#677). *App and bridge.* Done: [M244](docs/milestones/M244.md).

### 2027-01-01 · M243 · Insert Pages from File says why a file cannot be opened · Done

Edit ▸ Insert Pages from File… said nothing when the file could not be opened (#739). A dropped file gave a technical reason. Both now
give the same message in plain words. *App only.* Done: [M243](docs/milestones/M243.md).

### 2027-01-01 · M242 · Pages from a file that has changed are the new ones · Done

Pages were added from a file, the file changed, and its pages were added again: the old ones came, also with a word that had been
redacted in between (#738). KlarPDF asks for a password again only when the file has changed. *App only.*
Done: [M242](docs/milestones/M242.md).

### 2027-01-01 · M241 · What you type is on the page and in the file · Done

A text box or a note that was still being typed was missing from a file saved with Ctrl+S (#722). When the window was closed, KlarPDF did not
ask, and the text was lost, also an answer in a form. When its page was deleted, the text went to the next page. A new form field looked
empty until the file was saved (#721). *App only.* Done: [M241](docs/milestones/M241.md).

### 2026-12-31 · M240 · A dialog locks only its own window · Done

While a dialog such as Save As is open for one document, all other windows can be used, and files can be opened. *App only.*
From the owner's request. Sanitize came first, as a panel (M219.6). Four parts, one PR each, in this order: saving and closing,
exports and Print, all other dialogs, and opening a file with a password. Done: [M240](docs/milestones/M240.md).

### 2026-12-31 · M239 · Moved, copied and deleted pages: the file keeps what stays, and nothing of what goes · Done

A deleted page can stay in the file, with all its text, where nobody sees it. That was found while seven open issues were looked into, and it
comes first. Five of the seven get a fix: #689, #673, #606, #518 and #509. The other two, #514 and #551, need none: a link or a bookmark
goes to the first copy of its page, as today. Five parts, one PR each: form fields and deleted pages, layers, replies to notes, two
smaller ones about links by name and marks on two pages, and a note that is moved or deleted together with its replies (#607).
*Core, app and bridge.* Done: [M239](docs/milestones/M239.md).

### 2026-12-31 · M238 · Marks that read upright, links by name, and marks at the page's edge · Done

A new text box, form field, stamp, signature or watermark reads upright on the page as you see it, also when the page is turned
(#718). A stamp is saved where the window shows it, also on a page that is cropped and turned (#602). The bridge's `get_links`
finds the page of a link whose place has a name in UTF-16 (#517). Another program's mark at the edge of the page is moved and not
stretched (#399). The README says what the app remembers (#383). Done: [M238](docs/milestones/M238.md).

### 2026-12-31 · M237 · KlarPDF says so when a folder refuses the new file · Done

Saving to a folder where you may not write did nothing, and closing the window then lost the changes. On Windows, KlarPDF and
the bridge stopped answering (#697). Done: [M237](docs/milestones/M237.md).

### 2026-12-31 · M236 · KlarPDF asks before it opens a web link · Done

A click on a web link in a document shows the whole address, and the reader chooses whether to open it (#505). App only.
Done: [M236](docs/milestones/M236.md).

### 2026-12-30 · M235 · After a save, Find and Redact lists only what is still in the file · Done

A word that is gone from the file had a row that said "nothing is left". Now it has none. App only.
Done: [M235](docs/milestones/M235.md).

### 2026-12-30 · M234 · The right size for letters that a PDF draws itself · Done

Done: [M234](docs/milestones/M234.md). In some bills, Find and Redact reported words twice and could not save a redaction
(#708).

### 2026-12-29 · M233 · A match can have two labels · Done

Done: [M233](docs/milestones/M233.md). A covered word in a text box is labelled "Text box" and "Covered text". Before, it
had only the first.

### 2026-12-28 · M232 · A limit on the size of a picture of a page · Done

Done: [M232](docs/milestones/M232.md). A very large page, a high resolution or a watermark can no longer use up the
computer's memory (#691).

### 2026-12-28 · M231 · Find and Redact clears results that are no longer right · Done

Done: [M231](docs/milestones/M231.md). After a change to the document, the panel searches again by itself.

### 2026-12-28 · M230 · A change to the case documents runs no functional case · Done

Done: [M230](docs/milestones/M230.md). A pull request that changes only the case documents or the scope table gets a check of
these documents, and no case runs.

### 2026-12-27 · M229 · A name for each decision of the scope table · Done

Done: [M229](docs/milestones/M229.md). The functional tests' run lists the decisions and the rows that no case names.

### 2026-12-26 · M228 · Cropping a page, and removing the crop · Done

After Remove Crop, the part of the page that came back was blank, and a search did not find its text (#656). A mark made
on a page before it was cropped was saved in another place. After a crop, the page box showed the next page's number (#655).
A quick click turned Crop Pages off (#663). A crop could not start on a text box or a field open for typing (#664). A mark that
a crop goes through showed outside the page (#665). On a page just cropped, many tools did nothing or put a mark in another
place (#666). Words and fields that a crop cut off could still be copied and clicked (#667). All eight are corrected.

Done: [M228](docs/milestones/M228.md).

### 2026-12-25 · M227 · Filling in a form · Done

A dropdown whose choices have codes opened with blank rows, and picking one erased the answer (#636). A dropdown closed
without choosing showed a choice that is not the answer (#637). The bridge chose the wrong radio button. The cases for
filling in a form came first, FORM-01 to FORM-21, and then the corrections, to text, password, locked and hidden fields too.

Done: [M227](docs/milestones/M227.md) (M227.1, M227.2, M227.3, M227.4, M227.5).

### 2026-12-24 · M226 · Functional cases for known defects · Done

Done: [M226](docs/milestones/M226.md).

### 2026-12-24 · M225 · `pypdf` 6.21.4 → 7.4.2: a security fix for the tests' second reader · Done

Done: [M225](docs/milestones/M225.md).

### 2026-12-24 · M224 · Find: text that lies over other text · Done

Done: [M224](docs/milestones/M224.md).

### 2026-12-23 · M223 · The document's own note of unsaved changes is removed · Done

Done: [M223](docs/milestones/M223.md).

### 2026-12-23 · M222 · The functional tests run in CI, and the unit tests they repeat go · Done

Done: [M222](docs/milestones/M222.md).

### 2026-12-23 · M221 · A Mac is asked for only when the installer check needs one · Done

Done: [M221](docs/milestones/M221.md).

### 2026-12-23 · M220 · One bridge tool to move, copy, delete and extract pages · Done

Done: [M220](docs/milestones/M220.md).

### 2026-12-22 · M213–M219 · Find, redaction, Flatten and Sanitize as the scope table says · Done

Builds [`docs/redaction-scope.md`](docs/redaction-scope.md), which the owner decided from 2026-12-17
to 2026-12-22. Build in number order. M216 and M217 both need M215, and can go in either order. The
code is written fresh: nothing is reused from the archived PRs #570 and #581. **Each milestone
starts with its functional tests**: its test cases, which the owner reviews, then where possible the
code that runs them and the test PDFs, before the milestone itself (the owner, 2026-12-22). M212
comes first: it sets up functional tests for every milestone. M181 comes after M217. M181, M187 and
M180 name the old redaction tools, and each is updated when it is built. Design: one file for each
milestone. [`docs/milestones/M213.md`](docs/milestones/M213.md) also holds what they share.

Done: [M213](docs/milestones/M213.md), one search for Find and Find and Redact, in five parts, M213.1 to M213.5.
[M214](docs/milestones/M214.md), the reports: the places that hold the words but get no mark, in four parts, M214.1 to
M214.4. M216 and M217 show them. [M215](docs/milestones/M215.md), marks in the core: what each mark covers, and applying
them safely, in seven parts, M215.1 to M215.7. M216 and M217 use them. [M216](docs/milestones/M216.md), Find and Redact
in the app, in twelve parts, M216.1 to M216.12: a panel beside the page with the matches, the marks and what stays in the
file, what KlarPDF says before and after it applies the marks, and a lock on what is under a mark.
[M217](docs/milestones/M217.md), the bridge's redaction tools, in six parts, M217.1 to M217.6: `mark_text`,
`mark_regions` and `apply_redactions` in place of `redact_text` and `redact_regions`, and `get_pictures`, which says
where each picture is. [M218](docs/milestones/M218.md), Flatten and the other exports, in five parts, M218.1 to M218.5:
what Flatten keeps and removes, what it says about it, and no export and no printing while the document has redaction marks.
[M219](docs/milestones/M219.md), Sanitize in the app and in the bridge, in six parts, M219.1 to M219.6: it lists what the
file holds and its pages do not show, by kind, and writes a copy without the kinds that the reader chooses. In the app, this
is a panel beside the page.

### 2026-12-19 · M212 · Functional tests in the development process · Done

Done: [M212](docs/milestones/M212.md).

### 2026-12-18 · M211 · A search for several words finds the phrase · Done

Done: [M211](docs/milestones/M211.md).

### 2026-12-18 · M210 · CI is faster, and every test earns its place · Done

Done: [M210](docs/milestones/M210.md), in four parts, M210.1 to M210.4.

### 2026-12-12 · M209 · Search and copy use the letters the page shows · Replaced

Replaced by the owner on 2026-12-22, when the scope table changed most of its design: "I am leaning
towards discarding anything which is not relevant any more and then create an implementation roadmap
for the table." Its work becomes part of that roadmap, M213–M219.
[#579](https://github.com/utyagi24/klarpdf/issues/579) goes with it. PR #581 built M209.1 and was
archived without being merged. Its branch is kept for reference, and the new code is written fresh.
The design as decided on 2026-12-12: [`docs/milestones/M209.md`](docs/milestones/M209.md).

### 2026-12-12 · M208 · Search reads a match by its own letters · Done

Done: [M208](docs/milestones/M208.md), in two parts, M208.1 and M208.2. Next, by the owner's order
of 2026-12-11: #574 with #572, then #575.

### 2026-12-10 · M206 · Search starts where you are reading · Done

Done: [M206](docs/milestones/M206.md).

### 2026-12-09 · M205 · Search is fast again, and does not freeze the window · Done

Done: [M205](docs/milestones/M205.md), in four parts, M205.1 to M205.4.

### 2026-12-09 · M204 · Enter goes to the highlighted match or mark · Done

Done: [M204](docs/milestones/M204.md).

### 2026-12-09 · M203 · The find bar finds hidden text only when asked, and keeps its count right · Done

Done: [M203](docs/milestones/M203.md).

### 2026-12-06 · M202 · Keep a file's passwords and limits, and set them separately · Done

Done: [M202](docs/milestones/M202.md), in two parts, M202.1 and M202.2.

### 2026-12-05 · M201 · What search and get_info say about text that is covered or hidden · Done

Done: [M201](docs/milestones/M201.md).

### 2026-12-04 · M200 · Find, read and redact text the page does not show · Done

Done: [M200](docs/milestones/M200.md).

### 2026-12-04 · M199 · The bridge's tools refuse bad input and say what is wrong · Done

Done: [M199](docs/milestones/M199.md).

### 2026-12-03 · M198 · pypdf reads the bookmarks, emptied fields and document details KlarPDF writes · Done

Done: [M198](docs/milestones/M198.md).

### 2026-12-03 · M197 · Fit Page and Fit Width stay steady · Done

Done: [M197](docs/milestones/M197.md).

### 2026-12-03 · M196 · Adding a mark works on a file that Brave saved · Done

Done: [M196](docs/milestones/M196.md).

### 2026-12-03 · M195 · Pages from another file keep the marks KlarPDF made on them · Done

Done: [M195](docs/milestones/M195.md).

### 2026-12-02 · M194 · Change another program's mark without double-clicking it first · Not started

A person can type into another program's note, or give the mark a new colour, without double-clicking
it first. The mark becomes KlarPDF's at that moment, and the app warns then if anything would be
lost. A mark nobody edits stays as the other program left it. *App only.*

The owner chose this on 2026-12-02, in the review of M112.2. It uses the switches M112.2 adds to
`degradations`, so build it after M112.2 is merged. Design:
[`docs/milestones/M194.md`](docs/milestones/M194.md).

### 2026-12-01 · M193 · A later commit to a pull request reruns only the tests it needs · Done

Done: [M193](docs/milestones/M193.md).

### 2026-11-28 · M192 · A signature image stored at the size it prints · Not started

A placed image is stored at 600 pixels per inch of its size on the page, never larger than the
image itself. A 12-megapixel photo signature makes the saved file several times smaller, and editing
a page with several of them quicker. *The engine's image drawing, which the app uses and the bridge
does not reach.*

From the owner's answer to a follow-up found in M188. It comes after M191, because both change the
same drawing code, and M192 checks that soft edges come out as before. It does not depend on M189 or
M190. Planned as M191, and renumbered on 2026-11-28 when the owner chose to fix #477 first. Design:
[`docs/milestones/M192.md`](docs/milestones/M192.md).

### 2026-11-28 · M191 · A signature's soft edges keep their colour · Done

Done: [M191](docs/milestones/M191.md).

### 2026-11-28 · M189–M190 · Editing and saving signatures and stamps · Not started

From two of the owner's requests. M189 comes first, because it is smaller. The designs and the
questions still open: [`docs/milestones/M189.md`](docs/milestones/M189.md) and
[`docs/milestones/M190.md`](docs/milestones/M190.md).

- **M189** · Not started · **Edit a placed signature or stamp** — double-click it, or right-click
  and choose Edit…, and its window opens on the mark. OK changes the mark where it is, in one undo
  step. *App only.*
- **M190** · Not started · **Saved signatures and stamps, under names you choose** — Save as… in the
  Signature / Image window and in the Stamp window. Saved entries are listed by name in those
  windows and stay until deleted. A saved signature keeps its own copy of the image. *App only.*

### 2026-11-27 · M188 · The ink colour of a signature image · Done

Done: [M188](docs/milestones/M188.md).

### 2026-11-25 · M187 · The bridge offers skills, as a trial · Not started

Four parts, one PR each: update the MCP library to the first release with skills support; serve one
skill, on reading a long PDF without wasting steps; try it by hand in Claude Code and record whether
Claude loads and follows it; and, only if it does, a second skill on making several edits in one
call. *Bridge only.*

From the owner's question: what is "Skills over MCP", and could it help the bridge? M187.1 waited for
a release of the MCP library with skills support. 2.4.0 has it, as an extra that is still provisional, and the bridge
has 2.4.1 since [M246](docs/milestones/M246.md). M187.2 needs M179, which is done. Design:
[`docs/milestones/M187.md`](docs/milestones/M187.md).

### 2026-11-25 · M186 · Files as tabs in one window · Not started

Four parts, one PR each, built in order: an outer window around today's window, with nothing changed
on screen; KlarPDF's own title bar, with the file's tab in place of its name; several tabs in one
window, with a double-click in File Explorer opening a new tab in the front window; and pulling a
tab out into its own window and putting it back. Each tab keeps its own menus and toolbars. *App
only.*

From the owner's request. Design: [`docs/milestones/M186.md`](docs/milestones/M186.md).

### 2026-11-24 · M182–M185 · OCR, and correcting what it reads · Not started

From the owner's question: should the app and the bridge read scanned pages? Build in number order.
The measurements, the owner's decisions and the questions left for each milestone:
[`docs/milestones/M182-M185.md`](docs/milestones/M182-M185.md).

- **M182** · Not started · **Read a scan's words** — the engine reads a page's words with OCR, each
  with its box, and a bridge tool returns them without writing a file. While the English file is not
  chosen, the caller picks one from a folder. *Core and bridge.*
- **M183** · Not started · **Make a searchable copy, with corrections** — write the words as hidden
  text to a new file, from OCR or from a caller's corrections. *Core and bridge.*
- **M184** · Not started · **"Make Searchable" in the app** — read the pages that have no text, with
  progress and a cancel button. *App.*
- **M185** · Not started · **Correct words in the app** — retype a word, add one the OCR missed,
  delete junk. *App.*

### 2026-11-23 · M181 · Several edits to one document in one call · Not started

A new write tool takes a list of steps and writes one file. Each step is a call to `fill_form`,
`annotate`, `edit_annotations`, `redact_text`, `redact_regions`, `set_outline`, `rotate` or
`flatten`. No step may delete or reorder pages. *Bridge only.*

From the owner's question: how can a caller make several edits without leaving a file behind after
each one? Build it after M179 and M180. Only M179 has to come first. Design:
[`docs/milestones/M181.md`](docs/milestones/M181.md).

### 2026-11-22 · M179 · The bridge's text in one folder · Done

Done: [M179](docs/milestones/M179.md).

### 2026-11-20 · M178 · `annotate`'s description says how to search for a phrase · Done

Done: [M178](docs/milestones/M178.md).

### 2026-11-17 · M180 · The bridge's cost to every session · Not started

The bridge takes less room in sessions that do not use it. Six parts, one PR each: measure what each
client loads and pin the sizes; move "what survives a write" out of the instructions; remove the
parameter titles, and decide whether to drop "or nothing" from optional parameters; shorter
descriptions; say the cost in the install guides; and, only if a client needs it, a switch to offer
fewer tools. *Bridge only.*

From the owner's question: how much context does the bridge take in a session that never works on a
PDF? Build it after M179. The measurements and the owner's open questions:
[`docs/milestones/M180.md`](docs/milestones/M180.md).

### 2026-11-12 · M177 · A SHA256SUMS a user can check · Done

Done: [M177](docs/milestones/M177.md).

### 2026-11-12 · M176 · The bridge says which version it is · Done

Done: [M176](docs/milestones/M176.md).

### 2026-11-12 · M175 · The pointer changes before a click · Done

Done: [M175](docs/milestones/M175.md).

### 2026-11-08 · M167–M174 · Linting, dead code and type checking · Done

Design and the owner's decisions: `PLAN.md` §*Linting, dead code and type checking*. M174 was added
on 2026-11-11.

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

Every GitHub issue open on 2026-09-19, except [#352](https://github.com/utyagi24/klarpdf/issues/352)
and [#370](https://github.com/utyagi24/klarpdf/issues/370) (owner, 2026-09-19). Grouping and order:
`PLAN.md` §*The open issues, grouped*. Fixes for issues filed later have roadmaps of their own.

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

From a session that compared the bridge with another document MCP server, against the owner's three
goals: structure an agent can use when a PDF has no bookmarks, writing that structure back as real
bookmarks, and a Markdown rendering. Design: `PLAN.md` §M138–M140. The build order changed twice
while it was built. The reasons are in [`docs/milestones/M140.md`](docs/milestones/M140.md)
(*Ordering*) and [`docs/milestones/M145.md`](docs/milestones/M145.md).

Done: [M138](docs/milestones/M138.md), [M138.1](docs/milestones/M138.md), [M138.2](docs/milestones/M138.md), [M138.3](docs/milestones/M138.md), [M138.4](docs/milestones/M138.md), [M138.5](docs/milestones/M138.md), [M139](docs/milestones/M139.md), [M139.1](docs/milestones/M139.md), [M140](docs/milestones/M140.md), [M141](docs/milestones/M141.md), [M145](docs/milestones/M145.md), [M148](docs/milestones/M148.md).

- **M142** · Put off · **`extract_markdown`** — put off by the owner on 2026-09-18: *"I want to put
  off export to markdown for now"*. A Markdown rendering of a page range, built on M140 and M141 with
  no new dependency. When it is picked up, it comes after M145. Design and prototype:
  [`docs/milestones/M142.md`](docs/milestones/M142.md).

### 2026-09-05 · M137 · The dev lock is compiled off Windows, and the runbook said otherwise · Done

Done: [M137](docs/milestones/M137.md).

### 2026-09-04 · M133–M136 · How the bridge is installed · Done

From the owner's question: *"I am thinking of changing how we ship our MCP and how the end user can
install/configure it easily."* The install went from nine commands to `python install.py`, or to
`uvx --from klarpdf klarpdf-mcp` for anyone who has `uv`. Design: `PLAN.md` §M133–M136.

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

### 2026-08-21 · M112 · The bridge can edit an annotation, not only add one · Done

Done: [M112](docs/milestones/M112.md), [M112.1](docs/milestones/M112.md),
[M112.2](docs/milestones/M112.md).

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

Two notes were written with this plan, and both are in `PLAN.md`: what the corner-case document
`IAS_CaseStudy.pdf` showed about the cost of zooming (§*The corner-case document*), and items C, D
and E, put off with the condition for each (§*Deferred*). Item E was built later, as M152.2.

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

From the session that compared the app with macOS Preview, and added to the R1–R5 tranche below.
Spec and what was decided against: `PLAN.md` §GUI feature roadmap → R6. Shipped in v0.16.1.

Done: [M71](docs/milestones/M71.md), [M71.1](docs/milestones/M71.md), [M72](docs/milestones/M72.md), [M73](docs/milestones/M73.md), [M74](docs/milestones/M74.md), [M75](docs/milestones/M75.md), [M75.1](docs/milestones/M75.md), [M76](docs/milestones/M76.md), [M76.1](docs/milestones/M76.md), [M76.2](docs/milestones/M76.md), [M77](docs/milestones/M77.md), [M77.1](docs/milestones/M77.md), [M78](docs/milestones/M78.md), [M78.1](docs/milestones/M78.md), [M78.2](docs/milestones/M78.md), [M78.3](docs/milestones/M78.md), [M78.4](docs/milestones/M78.md), [M78.5](docs/milestones/M78.md), [M78.6](docs/milestones/M78.md), [M78.7](docs/milestones/M78.md), [M78.8](docs/milestones/M78.md), [M79](docs/milestones/M79.md), [M79.1](docs/milestones/M79.md), [M79.2](docs/milestones/M79.md), [M79.3](docs/milestones/M79.md).

Also done in R6, without a milestone number:

- **Dashed lines** ([#169](https://github.com/utyagi24/klarpdf/pull/169)). Lines, shapes and ink can
  be drawn dashed, and stay dashed when the file is reopened. The style menu's "Width" became "Line
  Style", with the three widths and a choice of Solid or Dashed.

<a id="gui-feature-tranche-r1-r5"></a>

### 2026-07-18 · M45–M70 · GUI feature tranche R1–R5 · Done

Spec, each milestone's scope and the design budgets: `PLAN.md` §GUI feature roadmap. The owner
approved 23 features on 2026-07-18 and rejected radio-button groups (`PLAN.md` §Future
enhancements). The tranche added no dependencies. **R1** to **R5** are its five releases.

**R1 — "Navigate & Polish"**

Done: [M45](docs/milestones/M45.md), [M46](docs/milestones/M46.md), [M47](docs/milestones/M47.md), [M48](docs/milestones/M48.md), [M49](docs/milestones/M49.md), [M50](docs/milestones/M50.md).

Also done in R1, without a milestone number:

- **The Tools menu** ([#123](https://github.com/utyagi24/klarpdf/pull/123)). Select, Grab and the
  one-shot tools (Text Box, Highlight, the two Redact tools, Crop and Remove Crop) moved from View to
  a new Tools menu. Rotate Left and Rotate Right moved to Edit, beside the other page operations.
  Shortcuts and the toolbar did not change.

**R2 — "Document Hygiene"**

Done: [M51](docs/milestones/M51.md), [M52](docs/milestones/M52.md), [M53](docs/milestones/M53.md), [M54](docs/milestones/M54.md), [M55](docs/milestones/M55.md).

**R3 — "Markup Tools"**

Done: [M56](docs/milestones/M56.md), [M57](docs/milestones/M57.md), [M58](docs/milestones/M58.md), [M59](docs/milestones/M59.md), [M59.5](docs/milestones/M59.md), [M59.6](docs/milestones/M59.md), [M59.7](docs/milestones/M59.md), [M59.8](docs/milestones/M59.md), [M59.9](docs/milestones/M59.md), [M59.10](docs/milestones/M59.md), [M59.11](docs/milestones/M59.md), [M59.12](docs/milestones/M59.md), [M59.13](docs/milestones/M59.md), [M60](docs/milestones/M60.md).

**R4 — "Stamp, Sign & Watermark"**

Done: [M61](docs/milestones/M61.md), [M62](docs/milestones/M62.md), [M63](docs/milestones/M63.md), [M63.1](docs/milestones/M63.md), [M63.2](docs/milestones/M63.md), [M64](docs/milestones/M64.md).

M65, R4's release step, was not built: the owner chose on 2026-07-20 to ship R4's features with
the next release.

**R5 — "Foreign Annotations & Form Fields"**

Done: [M66](docs/milestones/M66.md), [M67](docs/milestones/M67.md), [M68](docs/milestones/M68.md), [M69](docs/milestones/M69.md), [M69.1](docs/milestones/M69.md), [M69.2](docs/milestones/M69.md), [M69.3](docs/milestones/M69.md), [M69.4](docs/milestones/M69.md), [M69.5](docs/milestones/M69.md), [M69.6](docs/milestones/M69.md), [M69.7](docs/milestones/M69.md), [M69.8](docs/milestones/M69.md), [M69.9](docs/milestones/M69.md), [M69.10](docs/milestones/M69.md), [M69.11](docs/milestones/M69.md), [M69.12](docs/milestones/M69.md), [M69.13](docs/milestones/M69.md), [M69.14](docs/milestones/M69.md), [M69.15](docs/milestones/M69.md), [M69.16](docs/milestones/M69.md), [M70](docs/milestones/M70.md).

### 2026-06-28 · G1–G8 · Public-release readiness: go open source under AGPL-3.0 · Done

The repository went public on 2026-07-17, under `AGPL-3.0-or-later` (G8). The donation link works:
the owner confirmed it on 2026-11-29 (G6). Design: `PLAN.md` §Public-release readiness.

Done: [G1](docs/milestones/G1.md), [G2](docs/milestones/G2.md), [G3](docs/milestones/G3.md), [G4](docs/milestones/G4.md), [G5](docs/milestones/G5.md), [G5.1](docs/milestones/G5.md), [G6](docs/milestones/G6.md), [G7](docs/milestones/G7.md), [G8](docs/milestones/G8.md).

### 2026-06-22 · M38.5 and M39–M44 · The MCP / Agent Bridge · Done

A new MCP server, `klarpdf/mcp_bridge/`, that reuses the core without PySide6 and ships apart from
the Windows installer. Spec and architecture: `PLAN.md` §MCP / Agent Bridge roadmap. It was written
on 2026-06-22 and scheduled on 2026-08-12, after a review of its premises. That review's eight
decisions are in the same section, under *Revision note (2026-08-12)*.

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

Done: [M0](docs/milestones/M0.md), [M1](docs/milestones/M1.md), [M2](docs/milestones/M2.md), [M3](docs/milestones/M3.md), [M4](docs/milestones/M4.md), [M5](docs/milestones/M5.md), [M6](docs/milestones/M6.md), [M7](docs/milestones/M7.md), [M8](docs/milestones/M8.md), [M9](docs/milestones/M9.md).

---

## 1.0 release readiness

The owner chose on 2026-08-01 not to call a release 1.0 yet. On a public repo, 1.0 is a claim that
the app is ready for other people, and the items below are what that claim still needs.

- Not started: **Clean-machine install** — the one deferred M9 item: `klarpdf-setup-x64.exe` on
  Windows with **no Python and networking disabled**. It is the first thing a stranger does and has
  never been watched. (Win10 Home has no Sandbox → VirtualBox / spare machine / fresh local user.)
- Done (owner, 2026-09-24): **The Donate link led to the plain profile page, not to a Sponsors
  listing.** The account now has a public Sponsors listing, so the app's link lands on it ([`docs/milestones/G6.md`](docs/milestones/G6.md)).
- Done (owner, 2026-09-24): **Item E — background rendering** (`PLAN.md` §Deferred). A slow page no
  longer freezes the window: M152.2 draws it in pieces on the window's own thread. Two pauses
  remain, accepted with it ([`docs/milestones/M152.md`](docs/milestones/M152.md), *M152.2 as built*,
  *Its limits*).
- Put off: **Code signing** (needs a certificate). It may never be bought, so it does not block 1.0.

The flaky test `test_single_instance` was taken off this list by the owner on 2026-11-14. It has not
failed since one local failure on 2026-07-09, and CI runs it on Linux and on Windows. A new failure
of it goes to GitHub Issues. How a second flaky test went unnoticed until 2026-08-28:
[`docs/milestones/M130.md`](docs/milestones/M130.md).

---

## Open follow-ups

Questions that still wait for a decision. None of them blocks work. A reproducible defect goes to
[GitHub Issues](https://github.com/utyagi24/klarpdf/issues) instead (`CLAUDE.md` §How we work). When
a follow-up here closes, move it to the top of
[`docs/closed-follow-ups.md`](docs/closed-follow-ups.md), with its reason. Search that file before
raising a question again.

- **What happens when the computer runs out of memory or disk space?** (the owner, 2027-01-01: "Some bugs surface only during system
  resource crunch"). [M247](docs/milestones/M247.md) ran all functional cases with the processors kept busy, and found no fault in the app or
  the bridge. Not tried: a disk that is full while a file is saved, a slow disk, and too little memory. No test covers them. To decide:
  whether this becomes a milestone. The first case to write would be a save on a full disk: the file that was there must still be whole, and
  the reader must be told.
- **PyMuPDF 2, after v0.22.0** (the owner, 2027-01-01: "yes", to waiting). KlarPDF has 1.27.2.3. Tried on 2027-01-01 with 2.3: at least 64
  unit tests fail, in redaction, search, marks that are read back, outlines and links. It brings 11 more packages, such as
  numpy and onnxruntime, and its Windows file grows from 18 to 60 MB. So it is a milestone of its own. 1.28.2 is no step in between:
  its `apply_redactions()` can leave text in the file that is shown with the `'` operator, and only 2.0 corrects that.
- **PySide6 6.12, after v0.22.0** (the owner, 2027-01-01: "yes", to waiting). KlarPDF has 6.11.1. Tried on 2027-01-01 with 6.12.1 on Linux:
  all unit tests and functional cases pass. It waits because it can change how the app looks on Windows, which only a check by
  hand on Windows shows, and not because of a known fault.
- **Newer tools for the checks and the build** (found 2027-01-01). Ruff 0.17.8 and vulture 2.17 pass as they are. mypy 2.5.0 reports one line,
  `klarpdf/model/unseen.py:418`. Not tried: PyInstaller 6.22.3, pip-tools 7.7.0, and version 7 of GitHub's own `checkout`,
  `setup-python` and `setup-node`. No user sees any of them. `RELEASE.md` §1 asks for one pull request for each of the first three.
- **Should Find and Redact name a table line that only the edge of a mark covers?** (the owner, 2026-12-31: "I am not hugely
  concerned by this"). In a bill, the mark for a number in a table also covers a little of the line above it: the mark is
  16.6 points high, and the digits are 8.6. The number is gone, and the line stays. "Stays in the file" then says "1 drawn
  shape was left whole, because it crosses the edge of a mark". That follows the scope table (`vector-graphics`), but it
  reads as if the redaction was not complete. To decide: leave it, or say that it is a line or a box and not text. Leaving
  out lines would need a rule that tells a table's line from a drawn line that matters, such as one in a signature.
- **Should `mark_text` say when a number is also in the file with other spaces or hyphens?** (M217.3, 2026-12-27).
  `redact_text` did, since M98. After a redaction of `607347469 203 1`, it said that `6073474692031` was still in the
  file. `mark_text` does not, and Find and Redact in the app never did. The scope table has no rule about it. For now,
  an agent has to search for each spelling. If it comes back, it would be a report, in the app and in the bridge.
- **Should tabs be a setting?** (the owner, 2026-12-26: "Not yet. I will deal with it when we work on M186"). The owner
  would like tabs to be optional. The plan for tabs ([M186](docs/milestones/M186.md)) shows a row of tabs in every window,
  even with one file (its decision 5). Decide when M186 starts.
- **Should Fit Page and Fit Width fit the page again after it is cropped or turned?** (M228, 2026-12-26). They fit the page
  when chosen, and when the window changes size. After a crop, the page stays as large as it was. After the window is
  resized, the cropped page fills it, and Undo then gives a page larger than the window, though Fit Page is still chosen.
  Fitting it at once would show the whole page every time, but every crop would then change the zoom.
- **Rules for numbers, dates and patterns in a form's text fields** (the owner, 2026-12-25: "lets leave it as an open
  question for now"). A PDF has no field type for a number or a date. The rule is a script in the field that calls one of
  Adobe's ready-made functions, such as `AFNumber_Keystroke`. There are seven kinds: number, percentage, date, time, special
  (US postcode, phone and social security number, and a pattern of letters and digits), range, and calculation. KlarPDF
  runs no scripts, so it takes "abc" in a money field and shows 1200 as "1200", and the bridge does not say that a field has
  a rule ([M227](docs/milestones/M227.md)). Of 1,034 PDF files on the owner's computer, 212 are forms, and none has such a
  field. If a form needs it: recognise the ready-made functions by name and apply them, rather than run scripts from a
  file. Start with number, range and date. Calculation comes last, because one answer changes other fields. To decide:
  whether KlarPDF should follow these rules, and whether Add Form Field should offer them.
- **`fill_form` does not warn that a field it filled in is hidden** (M227.5, 2026-12-26). `get_form_fields` says it since
  then. The warning would be like the one for a locked field, for an agent that does not look at `hidden`. Of 212 forms on the
  owner's computer, none has a hidden field. To decide: whether to add it.
- **Two places that Find and Redact does not look in** (M214.3, 2026-12-24). The text drawn on a stamp that does not show,
  because it is hidden or in a layer that is off. MuPDF does not draw such a stamp, so there is nothing to read. And the
  answer in a form field that is on no page. Of 94 real files, none has either. To decide: whether to look there too.
- **Copying a word that starts with a large letter gives two lines.** Where a paragraph starts with an "H" several lines
  tall, copying gives "H" and then "arkness was". `extract_text` does the same. Find reads "Harkness" since M214.2, and
  finds the copied text too. Chrome copies one word. To decide: whether copying should give one word as well.
- **Text typed one character to a box in a form is not found whole** (M213, 2026-12-23). With the characters 20
  points apart, "12345678" and "SMITH" are not found. "1 2 3 4 5 6 7 8", with spaces, is. A heading with its
  letters spaced out is found by its words, but its letters stand closer, and single digits are never joined,
  because in a table they are often separate cells. **Open question:** whether a search can tell a row of boxes
  from a row of cells by something the page shows.

- **Add and edit a sticky note** (the owner, 2026-12-23, while testing M213.3). KlarPDF can put a note
  on a highlight, an underline or a strikeout, but not on a place of the page by itself. Another program's
  sticky note opens with a click since M213, read-only. The owner: "until we add the full support for adding
  notes without HUS, can we atleast just support opening, closing and optionally editing it?", and then
  "no need for editing support for now". Editing needs a new kind of change in the core, one that keeps the note's icon, author
  and replies. [M194](docs/milestones/M194.md) does not cover it: that is for notes on a mark. **Open
  question:** which milestone adds it. A save keeps the replies to a note since
  [M239](docs/milestones/M239.md). Until this is built, a reply goes away with the highlight or note that it
  answers. **Then it must stay**, as a note of its own (the owner, 2026-12-31): "down the line I would like to support
  notes/comments independent of HUS, and at that time we would need to keep the note independently." The place to change
  is `VirtualDocument._replies_that_go`.

- **Mistakes in the code that no test would notice** (M210.3, 2026-12-18). The review of the tests
  made 5,398 small deliberate mistakes in copies of the code. No test noticed 1,528 of them. Many
  make no difference a reader could see, and nobody has gone through them. They are mostly in how
  things are drawn: `viewer/annotations.py` (234 of 603), `viewer/pdf_view.py` (192 of 539) and the
  dialogs. The one gap found in the redaction checks is closed
  ([M210](docs/milestones/M210.md)). **Open question:** look through the ones in saving, passwords and
  redaction for real gaps, or leave them?

- **A test run is marked failed when GitHub has no free Mac** (noticed 2026-12-18, during M210). The
  `installer (macos-latest)` job then never starts, and GitHub cancels it after 15 minutes. This was
  the only thing wrong in 9 of the 16 failed runs of `test.yml` between 2026-11-18 and 2026-12-18,
  three of them on `main`. The job is not a required check, so it does not block a merge. But a
  failed run on `main` looks like a defect until someone opens it. Since
  [M221](docs/milestones/M221.md), a Mac is asked for only when the check needs one. Over 100 runs up to
  2026-12-24, that would have avoided 22 of the 31 cancelled Mac jobs. **Open question:** for the rest,
  leave it, run the Mac job only before a release, or keep it out of the run's result?

- **Passwords and limits: five things for later** (the owner, 2026-12-06, while deciding M202).
  M202 keeps room for the first two. **Open question:** whether and when to do each.
  - A box to type an owner password, apart from the opening password: "We should design/implement
    such that in future we are able to allow to let user enter owner password optionally,
    independent of opening password."
  - All eight limits in the Password Protection window, not three groups: "Also in future we may
    chose to provide full granularity of the the limits."
  - A bridge tool to set or remove the opening password and the limits. The owner chose "Not now,
    app only" for M202.
  - AES-GCM (ISO/TS 32003:2023) for new locks, once PyMuPDF and the common readers support it.
    It also detects an altered file. PyMuPDF 1.27.2.3 cannot write or read it, and iText's
    documentation says Acrobat and many other readers cannot open it. M202's new locks are
    AES-256, revision 6.
  - Whether a save should replace an old RC4 or AES-128 lock with AES-256. M202 keeps the lock a
    file arrived with, by the owner's first decision. Replacing it would cost the original owner
    password.

- **The Password Protection window does not say when a change replaces the owner password**
  (noticed 2026-12-08, while building M202.2). A new password to open always gets a new owner
  password, and so do new limits on an RC4 or AES-128 file. KlarPDF does not know the new one, so
  nobody does. **Open question:** should the window say so when the file has an owner password?

- **New limits on an old RC4 or AES-128 file opened with an owner password outside Latin-1**
  (noticed 2026-12-08, while building M202.2). The save finds the password to open from the owner
  password. PDF keeps that password in its own single-byte encoding, and KlarPDF reads it as
  Latin-1, so a character such as `€` gives the wrong answer. The save then stops and says to open
  the file with its password to open (`tests/test_lock_changed.py`). **Open question:** add PDF's
  encoding table (about 40 characters) so it works?

- **TC-050's second note** (noticed 2026-12-06, while building M201). The owner's black-box test
  TC-050 (2026-12-04) retested PR #530 before it merged and found TC-049's N2 and N4 fixed. Its second
  note is in no issue, and is marked cosmetic. At the left and right edges, `extract_text` calls a
  letter with no ink inside the visible area `clipped`, where `outside_visible_area` would be right.
  **Open question:** file it as an issue, or leave it?

- **`get_tables` and `get_heading_candidates` read only the text a page shows** (noticed
  2026-12-04, while building M200). They use PyMuPDF's ordinary reading, so a cut-off word in a
  cell or a heading would read as the page shows it. On page 64 of the Alphabet 10-K in the test
  corpus, a column is narrower than its labels: the page shows `sh equivalents`, and the file holds
  `Cash equivalents`. `get_tables` finds no table on that page, so no cell was seen this way yet.
  **Open question:** should a cell or a heading hold the text the file holds, or the text the page
  shows?
- **A page move prints a MuPDF error for a document with an internal link** (noticed 2026-12-01,
  while building M179.5). `delete_pages`, `merge` and `reorder` (`organize_pages` since M220) print
  `MuPDF error: format error: cannot find object in xref (13 0 R)` on stderr when the document has
  an internal link written by PyMuPDF (`page.insert_link({"kind": fitz.LINK_GOTO, ...})`). The link
  in the output is correct: after `reorder` with `[3, 1, 2]`, a link from page 1 to page 2 sits on
  page 2 and points to page 3. M138.4 saw the same message when bookmarks lost their targets
  (`docs/milestones/M138.md`). It was not investigated. **It cannot break the protocol** (measured
  2026-12-01, WSL): PyMuPDF prints it to standard output by default, but during a stdio session
  the MCP library (2.3.0) keeps the real standard output for the protocol and points ordinary
  standard output at standard error. Run over stdio, `reorder` replied normally, and the line went
  to standard error. The app turns MuPDF's messages off (`launcher.py`); the bridge does not.
  Seen again on 2026-12-03 in M198's hand check, from `merge` only (`docs/milestones/M198.md`).
  A file merged with another file came out correct in PyMuPDF, pypdf 6.21.4 and pypdf 7.2.0. A
  file merged with itself had a link from the second copy to the first, which is the rule
  ([#514](https://github.com/utyagi24/klarpdf/issues/514)).
  **Open question:** is it only noise, or a sign of a case that does break, so that it should be
  filed as an issue?

- **Point agents at every tool's page?** — not decided (2026-11-30, found while building M179.4).
  Since M179.4 every tool's page, `klarpdf://docs/<tool>`, lists what each parameter means. For
  the 15 tools with no reference, nothing points there: their descriptions do not name the page,
  and the list of resources shows only the eight pages with a reference. An agent finds the other
  15 only through the page template, `klarpdf://docs/{tool}`. M179's plan kept everything an agent
  gets when it connects unchanged, so M179.4 added no pointer. **Open question:** should the
  descriptions or the list of resources point at all 23 pages? M180 is planned to make what an
  agent gets when it connects smaller, so decide it with M180 (`docs/milestones/M180.md`).
  Seen again on 2026-12-04 in the black-box retest TC-046, N3: M199 added "A page past the end is
  an error" to `split`'s `ranges`, and the tester did not find it in the tool list, because a
  parameter's text is only on the tool's page. `fill_form`'s new line, that `null` empties a
  field, is in the same place. Both errors explain themselves, so M199 changed nothing for it.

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
  threads, so a `search` or `mark_text` executing at that moment would measure glyph boxes tighter than
  usual. `get_tables` serialises itself (`tables._READ_LOCK`) but cannot serialise other tools;
  redaction re-reads what it wrote before reporting success, so a miss would surface as a failed call
  rather than a leak. Decision owed: serialise every tool call in `server.guarded` — one lock, changing
  nothing but concurrency — or accept the window.

- **Text under 1 pt: `get_tables` skips it, `extract_text` and `search` do not** (M141; the owner asked
  where such text comes from, 2026-09-13). A market report's page carries a regular-weight copy of a
  table's Total row at 0.1 pt, drawn just before the bold row a reader sees, so `extract_text` returns
  the figures twice and `search` finds a second hit of 0.56 × 0.12 pt. Whether the text tools should
  flag or skip it is a change to those tools. Since M213, `search` labels a match in letters 0.1 point high
  `Hidden text`, which answers TC-033 for `search`. Decision owed for `extract_text`.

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
  At v0.22.0 the count was wrong in five places again: the front page's link, `QUICKSTART.md`, the About text, and two lines of the
  bridge's README.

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
  bridge's boxes are documented to feed `mark_regions`, and a box that covers the *drawn stroke*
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

- **Export ▸ Reduced Size PDF takes minutes on a file with very many parts.** Measured on 2026-08-22 on a file of
  572 pages and **48,877 objects**: 248 s, against 1.9 s for a save. The time goes into the search for equal parts
  (`GARBAGE_DEDUP`, M111), which compares each part with every other. The reader sees no progress and cannot cancel.
  Leaving the search out of a very large file would solve it. That needs a word to the reader, because the file is then
  larger than it could be. **Until then**, deleting one page first takes that file from 48,877 objects to 2,178.
  `klarpdf/model/export.py`. Flattened PDF had the same problem until M218.2 (`docs/milestones/M218.md`).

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
