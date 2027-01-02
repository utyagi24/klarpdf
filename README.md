<!-- The hero, the screenshots and the badges are the repo's shop window (assets/brand/BRAND.md
     §GitHub assets). GitHub strips CSS from markdown, so brand colour can only arrive via images and
     badges — and <picture> + prefers-color-scheme is the *supported* way to theme them: GitHub wraps
     it in its own <themed-picture> element and swaps on the viewer's theme. -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/github-hero-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/brand/github-hero-light.svg">
  <img src="assets/brand/github-hero-light.svg" alt="KlarPDF — PDF viewer + editor" width="100%">
</picture>

<p align="center">
  <a href="LICENSE"><img alt="License: AGPL-3.0-or-later" src="https://img.shields.io/badge/license-AGPL--3.0--or--later-3B82F6?style=flat-square"></a>
  <a href="https://github.com/utyagi24/klarpdf/actions/workflows/test.yml"><img alt="tests" src="https://img.shields.io/github/actions/workflow/status/utyagi24/klarpdf/test.yml?branch=main&style=flat-square&label=tests&color=13B8A6"></a>
  <a href="https://github.com/utyagi24/klarpdf/releases/latest"><img alt="latest release" src="https://img.shields.io/github/v/release/utyagi24/klarpdf?style=flat-square&color=13B8A6&label=release"></a>
  <img alt="platform: Windows" src="https://img.shields.io/badge/platform-Windows-1CA6C9?style=flat-square">
  <a href="https://github.com/sponsors/utyagi24"><img alt="Sponsor" src="https://img.shields.io/badge/sponsor-%E2%99%A5-13B8A6?style=flat-square"></a>
</p>

<!-- A nav strip standing in for tabs, carrying ONLY what GitHub's real tab row cannot. That row is
     generated from recognised filenames — README, CODE_OF_CONDUCT.md, CONTRIBUTING.md, LICENSE,
     SECURITY.md — and cannot be extended or renamed, so the two MCP documents can never appear
     there. Those five are deliberately absent here: they already have tabs, and repeating them
     would be noise competing with the links that are the point. The current page is bold and
     unlinked, the way an active tab reads. tests/test_readme_links.py fails if a target moves. -->
<table align="center">
  <tr>
    <td><b>🏠 The app</b><br><sub>you are here</sub></td>
    <td><a href="klarpdf/mcp_bridge/QUICKSTART.md">🚀 <b>MCP — quick setup</b></a><br><sub>running in three commands</sub></td>
    <td><a href="klarpdf/mcp_bridge/README.md">📖 <b>MCP — full reference</b></a><br><sub>26 tools · client config · restricting what it may touch</sub></td>
  </tr>
</table>

Local, offline, **native-Windows** PDF viewer + page editor (Python · PySide6 · PyMuPDF) — a
trustworthy replacement for macOS Preview's view + splice/split workflow on Windows. The source is
the unit of audit; it ships as a pinned, fully offline Windows installer.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/klarpdf-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="assets/screenshots/klarpdf-light.png">
  <img src="assets/screenshots/klarpdf-light.png" alt="KlarPDF showing a document with the Pages sidebar open" width="100%">
</picture>

<p align="center"><sub>The real app, captured from a real build — and it follows the Windows theme, so
this screenshot follows your GitHub one.</sub></p>

**Status: `v0.22.0` shipped** — [download the installer or portable exe](https://github.com/utyagi24/klarpdf/releases/latest).
**New in v0.22.0 — find, redact and clean a PDF:** Find also looks in text boxes, form fields, comments and hidden text, and says where each match is.
**Find and Redact** is a panel beside the page: search, mark, see what stays in the file, then apply. KlarPDF checks the new file, and so does
the PDF engine of Chrome. **Sanitize** is new: it lists what a file holds and its pages do not show, and writes a copy without it. **Save As
and other dialogs** lock only their own document, so you can go on working in the others. Filling in forms, cropping, and moving or deleting
pages are corrected in many places. A file keeps its passwords and limits when you save it. In the MCP bridge, four tools are replaced
(see [Use it from an agent](#use-it-from-an-agent-mcp)).
Full release notes live on
[GitHub Releases](https://github.com/utyagi24/klarpdf/releases); live status — every roadmap
with its status, and the open follow-ups — in [PROGRESS.md](PROGRESS.md); each milestone's
design and record in [docs/milestones/](docs/milestones/).

## Features

The macOS-Preview workflow, rebuilt for Windows — a fast viewer that is also a page editor.
Everything here works **fully offline**: the app opens no network connection of its own. The only
thing that ever reaches the network is a link *you click* — a web link in a document, or Help ▸ View
Source / Donate… — which is handed to your own browser.

**Read & navigate**
- **Two-tier toolbar** — a calm reading bar at rest; the markup kit appears only when you summon it.
- **Continuous scroll** with zoom, a live readout, and sticky **Fit Width / Fit Page**. With a fit on, resizing the window keeps the line you are reading at the top. A page that is slow to draw never freezes the window: after a zoom, a resize or a restore it shows at once, a little soft, and turns sharp piece by piece from the middle of the window. Zooming out and back in with the zoom buttons returns you to where you were.
- **Scrolling that behaves** — a wheel click moves a defined distance that scales with zoom (not with your window size), eased over 200 ms; **Space / PgUp / PgDn** step a page from anywhere. Turn the easing off at **View ▸ Smooth Scrolling**.
- **An editable page counter** on the toolbar — `[ 10 ] of 320`; type a number to jump.
- **View modes** — **Full Screen** (F11), **Slideshow**, and a **Two-Page** facing layout.
- **Select & copy** the real text layer. In a tagged file, a signature or a letter drawn as a picture can have a text of its own, and it is selected and copied like a word. The words of form fields and text boxes are not copied with the page; **Night mode** inverts the page (file, print and export stay true-colour).
- **Search** for a word or a phrase, with highlighted hits, next/previous, **Match case** + **Whole words**, and **List All** — every match with its context line. Click a row, or move to it with the arrow keys and press Enter, to go to that match. Find also looks in text boxes, stamps, form fields and comments, with the changes you have not saved yet. Each such match has a label that says where it is. Text the page does not show is found too, with a label: hidden, covered, or partly cut off. A covered word in a text box has both labels. In the list, a label is in a small blue tag, so it does not look like text of the file. A match in a comment opens the comment. A search starts where you are reading: the first match from there on is the current one, and earlier ones go in above it. The window stays usable while a search runs: matches appear and the count grows as they are found. Close the bar and open it again, and its matches are still there, unless an edit could have changed them. A word drawn at an angle, such as a watermark, is highlighted along its slant, and the lines it crosses are still found. A word split by a hyphen at the end of a line is found, with the hyphen or without it. So are the words a tagged file gives only to screen readers, also when a word runs on from a drawn capital. A straight quote finds a curly one, a hyphen finds a longer dash, and "Jose" finds "José".
- **Pages sidebar** with live thumbnails — a 320-page file opens in ~150 ms.
- **Outline** and **Annotations** tabs appear only when the document has them — a live bookmark tree and a list of every mark, both click-to-jump. In the list of marks, Enter goes to the highlighted one. Plus **Go to Page** (Ctrl+G).
- **Clickable links** — jump internal links, landing on the exact spot the link points at rather than the top of the page (bookmarks too); click a web link to see its whole address, and choose whether to open it in your browser. Right-click it to open it at once, or to copy the address. **Right-click menus** everywhere fit whatever is under the cursor.
- **Opens a document at the page where you left it**, with the whole page in view, and has **Open Recent**; opens **password-protected** PDFs and follows the **Windows light/dark theme** live.
- **Each document works on its own** — while one asks for a file name, a password or anything else, you can go on in all the others and open more files.

**Organize pages** — the splice/split workflow
- **Reorder, delete, rotate, duplicate**, and **insert blank** pages.
- **Merge** — drag a PDF in from Explorer to splice its pages in at any position.
- **Crop** to hide (this / selected / all), with **Remove Crop** to restore — even a crop the file arrived with.
- **Extract** pages to a new file; **cut / copy / paste** pages, even **between two open documents**.
- **Lossless saves** — text layer, form fields, bookmarks and internal links all survive a reorder or delete, **each still pointing at the exact spot on the page it was authored for**. If a page is in the document more than once, a link or a bookmark to it goes to the first one. A link or a bookmark to a page that is not in the document is removed. A page that you delete is gone from the saved file, with its text, its pictures and its form answers. Text in a layer that is turned off stays hidden. Replies to a note or a highlight stay with it.
- **Your document comes back whole** — an edit that doesn't move pages (filling a form, annotating, redacting, rotating) also keeps the accessibility tags and the links exactly as they were. Reordering or deleting pages rebuilds the file and loses the tags.
- **A locked file stays locked the way it was** — every save and export keeps the file's passwords and its limits on printing, copying and changes, whichever password opened it. Pages inserted from another file take on the lock of the file they go into, and a file that needs a password is asked for it. KlarPDF tells you when that leaves them without a password. Only a change you make in File ▸ Password Protection… writes a new lock.
- **Pages you didn't touch are never rewritten** — highlighting one page of a 572-page report *appends* the mark, the way Edge and Acrobat do: the file's other 9 MB stay byte-for-byte where they were, and the save takes a tenth of a second. Text extracted by other tools reads in the same order it did before. (Anything that removes or changes what was already there — a redaction above all — rewrites the document properly instead.)
- **…and neither are the marks you didn't touch** — adding one highlight to a page that already carries two hundred writes about a kilobyte, not a fresh copy of all 201. So a document you keep coming back to stops getting bigger every time you open it: six sittings of one highlight each on a heavily marked file used to add 693 KB, and now add 7.
- **Undo / redo** every page edit (Ctrl+Z / Ctrl+Y).

**Annotate & mark up**
- **Highlight, underline, strike out** — armed once, mark passage after passage; re-marking **merges** instead of stacking a second layer.
- **Draw** — pen, lines, arrows (any end, **dashed or solid**), rectangles, ellipses — with a shared colour · width · **opacity** · fill picker. A filled shape can have **no border**.
- **Text boxes** — styled font, size, colour, fill and outline; drag the edge to reflow. Text sits centred in its box, and saves exactly where it shows. A word too long for its box breaks across lines, and a box grows to hold its lines, so nothing KlarPDF shows is missing from the file. On a page that is turned, a new text box, stamp or form field reads upright as you see the page.
- **Edit what you drew** — select, move (or **nudge** with arrow keys), **resize**, restyle (on several marks at once, only the setting you change), re-order and group copy/paste; each action one undo step, all editable after reopening.
- **Stamps, signatures & watermarks** — text or image, any angle, baked at save; **sign with a photo** and its white background keys out automatically; redraw a signature's ink in black, blue or any colour.
- **Change a mark in place** — right-click to recolour, or add and remove markup layers.
- **Fill forms** right on the page: text of one line or several, checkboxes, radio buttons, dropdowns, and lists that take one answer or several. **Create fields** too — text, checkbox or dropdown.

**Redact — for real**
- **Destructive redaction** — drag over text or a region, and everything under the mark is permanently removed at save: text, pictures, drawings, comments, and what a form field holds. What is under a mark, such as a text box, cannot be moved or changed until the mark is removed, so its words cannot slip out from under it. KlarPDF checks the new file before it takes the place of the old one, and has PDFium, the PDF engine of Chrome, read it too. No export and no printing starts while there are marks: apply them or remove them first.
- **Find and Redact** — a panel beside the page, with three lists. **Search** has the matches to decide on: mark the ones you tick, in one undo step. **Marks** has every mark in the document, by search, so you can search for one name after another, go to any mark, and take one or a whole group away. **Stays in the file** has what no mark will remove: matches you left alone, words that the options leave out, and places where no mark can go, such as the file's properties and hidden comments, each with what to do about it.
- **You know what happens, before and after** — before a save applies the marks, KlarPDF lists what else goes: other words under a mark, form fields that turn into plain text, a signature that breaks. When the save would replace the file you opened, it warns you and offers another name. Afterwards it searches the new file for the same words, and says what is still there.

**Foreign annotations** — marks left by another PDF tool
- **Delete**, **move** (appearance preserved exactly), or **adopt** one into an ordinary editable KlarPDF mark, in the colour you see. A warning first lists anything adopting would lose.
- **Read a sticky note** — click its icon to open it, with any replies, and click again to close it.
- **Marks an agent made are ordinary marks** — highlights written through the MCP bridge open here editable, notes and all, so an agent can propose and you dispose. See [Use it from an agent](#use-it-from-an-agent-mcp).
- **An agent can change marks too** — through the MCP bridge it can delete, recolour or re-note any mark. Another tool's mark is left as it is until an agent changes its colour or note; then it becomes a KlarPDF mark, the way a double-click does here, and the agent is told anything the mark could not keep.

**Export, print & images**
- **Print** with your annotations and form values baked in.
- **Export → Flattened PDF** — a final copy that nobody can edit: what the pages show of form fields, text boxes, highlights, stamps and drawings becomes a part of the page, and its text can still be copied. Comments, hidden fields, scripts and stored answers are not in the new file. KlarPDF asks first when the file is signed, and says afterwards what it changed.
- **Export → Sanitized PDF** — a copy without what the file holds and its pages do not show: comments and author names, document properties, bookmarks, attached files, text that is hidden, covered or cut off, layers that are off, scripts and more. KlarPDF first lists what it found, by kind, and you choose the kinds that go. A click on something in the list shows its place on the page. The list is in a panel beside the page, and you can go on working in the document. The pages look as they did, and form fields can still be filled in. KlarPDF then looks through the new file again, and keeps it only when nothing that you chose is left. You can stop it at any time by closing the panel. On a page with too many shapes on top of each other, KlarPDF does not look for covered drawings such as a signature, and it warns you about that page.
- **Import** a PNG/JPEG as a page; **export** pages as PNG/JPEG at a chosen DPI; **Reduced-Size PDF** for email.

**Files, security & Windows**
- **Properties** — edit or strip metadata (both stores cleared, not just the visible one).
- **Password-protect** with **AES-256** — add, change or remove the password to open, and set the limits on printing, copying and editing, each on its own. Limits need no password, and removing the password keeps them. The window shows the limits written in the file, whichever password opened it, and new limits on an AES-256 file keep both of its passwords.
- **File safety** — Revert to Saved, a warning when another program changes the open file, an overwrite guard, and a Save / Discard / Cancel prompt on close.
- **A native Windows citizen** — registers in the `.pdf` **Open With** list; **single instance, one window per document**; per-user install (no admin) or a single-file portable exe.

**Private & auditable**
- **No network, no telemetry, no accounts, no upsell** — ever.
- Readable Python source is the unit of audit; every dependency **pinned by hash and vendored**; free software under the **AGPL**.

## Use it (Windows)

Grab the [latest release](https://github.com/utyagi24/klarpdf/releases/latest):

- **`klarpdf-setup-x64.exe`** — installer (per-user, no admin). Adds KlarPDF to the `.pdf` **Open
  With** list + a Start-Menu shortcut; clean uninstall. *Recommended.*
- **`klarpdf-portable-x64.exe`** — single-file portable build; run from any folder (slower first
  launch, no file association).

Windows-on-Arm devices run this via x64 emulation (no native arm64 build yet). The `-x64` suffix
names the only architecture built today — see PLAN.md §Packaging.

No Python and no network needed at install or runtime. Unsigned for now → a one-time SmartScreen
"unknown publisher" prompt. Verify a download against `SHA256SUMS` in the release.

*Upgrading from a pre-rename `pdfproj` build (≤ v0.9.6)?* **Uninstall it first** — KlarPDF installs
as a separate application, and the old uninstaller is the only thing that removes its file
association. Then delete `%LOCALAPPDATA%\pdfproj` by hand.

## Use it from an agent (MCP)

The same PDF engine, exposed as a local [MCP](https://modelcontextprotocol.io) server to **any
MCP-compatible client** — Claude Code, Claude Desktop, Codex CLI and the rest; stdio is the only
transport, so a client needs nothing beyond the `klarpdf-mcp` command. It is a **separate, optional
component** — the Windows installer above does not contain it and is not made bigger by it — and
**unlike the app it is cross-platform**, running on macOS and Linux as readily as on Windows, on
**any Python from 3.11 to 3.14**. Like the app, it makes no network connections.

```bash
uv tool install klarpdf                       # pipx: pipx install klarpdf
claude mcp add --scope user klarpdf -- ~/.local/bin/klarpdf-mcp   # other clients just need the path
```

All 30 dependencies are pinned exactly in the published package, so an install gets the set our CI
tests and our weekly audit scans — not whatever is newest that day.

Full install options, the Claude Desktop config, and the one-click `.mcpb` bundle are in
**[klarpdf/mcp_bridge/README.md](klarpdf/mcp_bridge/README.md)**.

Twenty-six tools in three groups. **Read** — `get_info`, `get_outline`, `get_links`, `get_tables`,
`get_heading_candidates`, `search`, `extract_text`, `render_page`, `get_form_fields`,
`get_annotations`, `get_pictures` — let an agent pull only the pages it needs instead of loading an 800-page file
whole. **Transform** — `organize_pages` (extract, delete, copy and reorder in one call), `split`,
`merge`, `delete_pages`, `rotate`, `fill_form`, `flatten`, `sanitize`, `set_outline`,
`export_images`, `annotate`, `edit_annotations` — keep the content and always write a *new* file.
**Redact** —
`mark_text`, `mark_regions`, `apply_redactions` — mark words and areas in a copy, look at the marks, and
then physically remove what is under them. KlarPDF checks the new file, and so does PDFium, the PDF
engine of Chrome. If text is left under a mark, the call fails and the marked copy stays as it was.

**Coming from v0.21.0 or earlier?** Four tools are gone. `organize_pages` replaces `reorder` and `extract_pages`. `mark_text` and
`mark_regions`, followed by `apply_redactions`, replace `redact_text` and `redact_regions`. A saved prompt or a permission setting that
names an old tool needs the new name.

**Follow a document's own links.** `get_links` reports every link a PDF carries — where it points
(a page in this file, a web address, a `tel:` number, another document) and the words it is anchored
on. Two questions that had no answer before it: *where does this document send me*, which is a
privacy question as much as a navigation one, and *what is its structure* when it has no bookmarks —
because a printed contents page is usually a stack of link annotations, each already carrying its
title, its target page and, in its indent, its level. Authored by the publisher, not inferred from
typography.

**No bookmarks and no linked contents page? Read the typography.** `get_heading_candidates` lists
the lines a document sets to stand out — larger than its body text, bold, or italic, including a
heading that opens a paragraph — each with its page, its position and a style, plus a short table
describing each style once. The agent decides which styles are headings and at what level; the tool
only makes sure none is missed. "Larger" is measured against the body text of the whole document,
so a section full of tables does not make every paragraph look like a heading, and text a reader
cannot see — a hidden copy of the page's text, which some converters add — is ignored rather than
doubling every line. Name a chapter's pages and the same call finds the sections to add under an
outline that has only chapters.

**Then write that structure back.** `set_outline` takes `[{level, title, page}]` — the same shape
`get_outline` returns — and writes it into a copy of the document as real bookmarks, so a manual
whose contents page only worked if you found page 3 gets a sidebar that works in every viewer. The
page set does not change, so the copy keeps everything the original held, encryption and
permissions included: a restricted published manual comes back restricted, with navigation. A page
the document does not have is an **error** rather than a bookmark quietly pointing at the nearest
real page, which is what the PDF layer would do on its own. Each entry can also carry a `top`, how
far down its page to land, so a bookmark opens on its heading rather than the top of the page:
a heading's box from `get_heading_candidates` or a link's `target_top` from `get_links` feeds in
unchanged, and `get_outline` returns it, so the round trip keeps every position.

It never merges, and it will not let you find that out afterwards: if the document already has
bookmarks, the call is **refused** unless you pass `replace_outline`. To *enrich* an outline rather
than replace it — chapters that want sections under them — read it with `get_outline`, weave your
entries into that list and send the whole tree back. The two shapes are identical by construction,
so keeping an existing entry is one `+`.

**Read the tables — or say plainly why not.** `get_tables` returns the tables on the pages you name
as rows, each with its page, its box on the page and its caption: the one the page sets over it, or
in a first row drawn across the table, or none, never a heading or a note that belongs to something
else. It reads a table only from what the
page itself draws: a drawn grid, or ruled lines or shaded bands for the rows — the shape of nearly
every financial statement — with the columns taken from the white space no text crosses. Each cell
holds whole lines of the page's text, so a label is never cut in two and `(1,234)` keeps both
brackets, and every table is checked against its page before it is returned. Where a table cannot be
read without guessing — a chart that looks like a grid, several rows with no line between them — it
is **declined by name**, with the region and what to try, so every page you ask about comes back in
one list or the other. Text sitting level with a ruled or shaded table's rows but outside it — a
chart beside it, a second table, labels the table needs — is named too. A table continuing onto the
next page is *flagged*, never merged, and `extract_text` now reports `table_pages`, so an agent finds
out there was a table at all.

**Mark up a document, then hand it to a person.** `annotate` writes highlights, underlines and
strike-throughs — each able to carry a **note** — and `get_annotations` reads back every mark a file
holds, including ones made in Acrobat, Preview or Edge, each reporting the text it actually covers
and a colour named the way a person would name it rather than by raw arithmetic (another tool's
default yellow reads as "Yellow", not as the orange a naive RGB distance makes it). So an agent can
propose in a form that deletes nothing, you review it in KlarPDF where every one of those marks is
ordinary and editable, and it then acts on what you left. `annotate` takes **boxes, not queries**:
deciding which text is a name or a termination clause is yours, not the engine's, and colour means
whatever your review says it means — nothing here decides that orange means delete.
`edit_annotations` then changes the marks already there, anyone's: it deletes one, or gives it a
new colour or note. Each mark is named by an ID that stays the same through every change. A new
colour or note makes a reviewer's mark an ordinary KlarPDF mark, and the reply lists anything the
mark could not keep, such as its transparency.

Every tool rejects an argument name it does not declare, rather than ignoring it, and each one's
full field-by-field contract, with what each parameter and each reply field means, is readable as
an MCP resource at `klarpdf://docs/<tool>` — because clients truncate long tool descriptions without
saying so.
`klarpdf-mcp --version` prints the bridge's version, and an agent can read it, with the versions of
the libraries under it and the switches in force, at `klarpdf://env`.

<details>
<summary><b>What that looks like in practice</b></summary>

**"Which pages of this 400-page contract mention indemnity, and what do they say?"**
`get_info` (400 pages, has a text layer) → `search "indemnity"` (11 hits with snippets) →
`extract_text pages=[87, 88, 213]`. Three pages enter the conversation instead of four hundred.

**"Send them just the appendix."**
`get_outline` finds "Appendix A" starting at page 361 → `organize_pages pages=["361-"]` (or `split` to
cut the whole document up at once). The part keeps its text layer, its form fields, and the
bookmarks that landed in it.

**"Remove the bank details before this goes out."**
`mark_text` with every value that has to go, such as `texts: ["20-45-77", "41870293"]`. It writes a
marked copy, where nothing is removed yet, and names each match with the words around it. It also says
where else in the file the values are and no mark can go, such as a comment or the title, and what to do
about each. Look at the marks: with `whole_words` off, "Smith" also matches inside "Smithsonian". Then
`apply_redactions` on the marked copy, with the IDs of the wrong marks in `reject`. What is under the
other marks is gone from the file, and the reply says what else went with it. To check, call `mark_text`
on the finished file with the same values.

**"Fill this form and lock it."**
`get_form_fields` (names, types, current values, and what each field will accept — a checkbox's
export value is `"2"` on one form and `"1"` on the next) → `fill_form` → `flatten`. Two files, the
original untouched, and the filled copy keeps the original's tags, permissions and encryption.

**"This scan is unreadable — what does page 3 say?"**
`get_info` reports `has_text_layer: false`, so searching is pointless → `render_page page=3` and
read it as an image.

**"Show me the signature block, and cut the ID card out as a PNG."**
Both imaging tools take a `clip` — a rectangle in the same page-point coordinates `search` reports
hits in. `render_page clip=[…]` reads one stamp or table cell at 300 dpi without paying for the
whole page. On a marked copy, it shows a person the *actual pixels* of what is about to be deleted. `export_images clip=[…] name="card_front"` crops the same region out of every page as
files. A clip that runs off the edge of a page is an error naming that page's rect, never a quietly
smaller image, and it reads the same unrotated coordinates `search` reports even on a turned page.
</details>

Two switches for a smaller blast radius: `--read-only` withholds the write tools entirely (they are
not registered, so the model never sees them), and `--allow-root DIR` confines the server to a
directory tree. Both are opt-in — a stdio server is a subprocess running as you, with the file
access you already have.

## The repo — docs & layout

| Doc | What |
|---|---|
| [PLAN.md](PLAN.md) | The design across milestones: product spec, architecture, dependencies/packaging, portability, build order, **Execution**, verification, roadmaps |
| [PROGRESS.md](PROGRESS.md) | The status source of truth: the current release, every roadmap with its status, the 1.0 list, **Open follow-ups** |
| [docs/milestones/](docs/milestones/) | One file per milestone: its design and its record |
| [docs/releases.md](docs/releases.md) | The notes of every release before the current one |
| [RELEASE.md](RELEASE.md) | Maintainer runbook — change a dependency · respond to a Dependabot alert · cut a release (via the `invoke` tasks) |
| [CLAUDE.md](CLAUDE.md) | Orientation + working conventions for contributors/agents |
| [DEPENDENCIES.md](DEPENDENCIES.md) | Pinned libraries + build toolchain — exact versions, licenses |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How contributions work: issues open to everyone; pull requests maintainer-only |
| [SECURITY.md](SECURITY.md) | Security policy — supported versions, threat model, how to report |
| [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) | Community standards |

Source layout, briefly:

```text
launcher.py                # entry point — single-instance logic, then hands off to app.py
app.py · main_window.py    # Qt application + the document window
klarpdf/model/                     # edit engine: virtual document, page edits, save, outline/link remap
klarpdf/mcp_bridge/                # the MCP server — reuses klarpdf/model/ with no Qt; the GUI never imports it
viewer/                    # rendering, selection, search, annotations, forms, printing
organize/                  # Pages sidebar (thumbnails, drag-and-drop)
ui/ · store/ · klarpdf/util/       # icons + About · view-state/recents · path identity + resources
platform_integration.py    # ALL OS-specific code, quarantined behind one seam
packaging/                 # PyInstaller spec, Inno Setup script, build.ps1
vendor/ · requirements-*   # the pinned + vendored offline dependency ship-set
tests/                     # 1891 headless tests (offscreen Qt), run in CI on every PR
```

## Develop

In WSL:

```bash
# one-time: base Ubuntu python lacks ensurepip
sudo apt install -y python3.12-venv

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
invoke test                     # the headless tests (offscreen Qt)
invoke --list                   # all build/release tasks: test · audit · lock · build · tag · publish
python launcher.py file.pdf     # run the GUI via WSLg
```

Or natively on Windows, with python.org 3.12 (the clone path must be short, or long paths enabled;
[CONTRIBUTING.md](CONTRIBUTING.md#or-set-up-the-dev-venv-on-windows) says why):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\invoke.exe test
```

The cross-platform code (`klarpdf/model/`, `viewer/`, `organize/`) + headless tests run in WSL; the GUI
iterates via WSLg. Packaging and Windows shell-integration happen on Windows only
(PLAN.md §Development environment). **git is the only bridge** between the WSL and Windows checkouts.
Build steps are wrapped as [`invoke`](tasks.py) tasks; CI runs the full suite on every PR and a
weekly dependency audit (`.github/workflows/test.yml`, `audit.yml`).

## Build the Windows installer

On Windows (python.org 3.12 + Inno Setup 6), from the repo root:

```powershell
invoke build            # wraps packaging\app\build.ps1: wheels -> clean venv -> freeze -> installer + portable + SHA256SUMS (dist\)
```

CI does the same on a tag: push a `v*` tag and `.github/workflows/release.yml` builds on
`windows-latest` and publishes a **draft** GitHub Release (PLAN.md §Packaging §5). The full
end-to-end flow — version bump → tag → draft → smoke → publish, with the `invoke tag` / `invoke
publish` shortcuts — is in **[RELEASE.md](RELEASE.md)**.

## Support

KlarPDF is free, and free software — every feature, no upsell, no telemetry, and that does not change.
If it saves you time and you want to fund the work, you can
**[sponsor it on GitHub](https://github.com/sponsors/utyagi24)**. Entirely voluntary; nothing here is
gated on it. The same link lives in the app under **Help ▸ Donate…**.

Not paying? Just as useful: a good [bug report or feature request](https://github.com/utyagi24/klarpdf/issues/new/choose).

## License

KlarPDF is licensed under the **GNU Affero General Public License v3.0 or later
(`AGPL-3.0-or-later`)** — full text in [LICENSE](LICENSE).

Why AGPL and not MIT/BSD: KlarPDF renders and edits PDFs with **PyMuPDF**, which is itself
**AGPL-3.0** (or an Artifex commercial license). KlarPDF links it and is a derivative work, so the
whole project must ship under the AGPL — it cannot be relicensed as MIT/BSD (see
PLAN.md §Public-release readiness). The LGPL-3.0 (PySide6 / shiboken6) terms
of the other bundled libraries are satisfied by the same source release. Per-dependency versions,
license identifiers, and notices are in **[THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES)**
(cross-referenced by [DEPENDENCIES.md](DEPENDENCIES.md)).

Because the app is AGPL, public distribution must offer the corresponding source — this repository at
the exact release tag each installer is built from satisfies that. Building for **your own machines**
is private use with no such obligation.

**Build from source:** see [Develop](#develop) to run it, and
[Build the Windows installer](#build-the-windows-installer) to produce `klarpdf-setup-x64.exe` /
`klarpdf-portable-x64.exe` yourself.

## Audit notes

Dependencies are pinned with hashes and vendored for an offline, auditable build, and
**continuously scanned** for known advisories (`pip-audit` in CI + Dependabot alerts; bumps follow
[RELEASE.md](RELEASE.md)). See DEPENDENCIES.md and PLAN.md §Packaging.
