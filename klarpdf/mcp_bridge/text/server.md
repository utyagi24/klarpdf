# Instructions: start

KlarPDF exposes a local, offline PDF engine: reading, page transforms, and verified redaction.
Nothing here touches the network.

Route with the cheap tools first. `get_info` tells you the page count, whether the file has a text
layer at all, and whether it is encrypted; `get_outline`, `get_links` and `search` locate the part
you want.
Reach for `extract_text` on specific pages once you know which, and `render_page` only when the
text layer cannot answer the question (scans, figures, layout, signatures).

# Instructions: writing

The write tools never touch the document you give them. Each one takes an explicit `out` path,
writes a new file, and refuses if `out` is the input or an existing file (pass `overwrite: true` if
replacing one is intended).

What survives a write depends on whether the **page set** changed. A tool that leaves every page in
place — `fill_form`, `flatten`, `set_outline`, the redactions — edits a copy of the original, so
everything the document holds comes through, including its accessibility structure tree and its
encryption. A tool
that moves pages — `reorder`, `delete_pages`, `extract_pages`, `split`, `merge` — builds a new
document: the text layer, annotations and form fields come with the pages and the bookmarks and
internal links are re-pointed, but the structure tree, `/Perms`, the `/Names` tree and encryption do
not survive the move. Say so if that matters for the file in hand — a tagged form reordered is no
longer tagged.

`redact_text` and `redact_regions` DELETE content and verify the result before reporting success.
Preview with `search` first and show the user what matched.

# Instructions: end

Page numbers are 1-based everywhere, matching what a reader sees. Large results are capped rather
than truncated silently: if a reply carries `truncated: true`, narrow the request.

Bridge and engine versions: `klarpdf://env`.

# Instructions: read-only

This server is running READ-ONLY: the transform and redaction tools are not available.

# Tool page: title

{tool} — full contract

# Tool page: note

*You are reading `klarpdf://docs/{tool}`. This page carries the tool's own description in full — including its pointer back to this page, which you can ignore — followed by the reference material that does not fit inside it.*

# Tool page: summary

Field-by-field reference for `{tool}`, including what does not fit in its description.

# Page template: title

Tool contract

# Page template: summary

The complete contract for one tool, past the client's description cap.

# Environment page: title

Bridge environment

# Environment page: summary

The bridge's version; the PyMuPDF, MuPDF, MCP SDK and Python versions it runs on; the platform; and its switches: read-only mode and the folders it may reach.
