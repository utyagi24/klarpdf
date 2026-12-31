# About this file

This file holds the bridge's text that is not about one tool: what the bridge sends to agents, and
what Claude Desktop shows people about it. Each tool's own text is in `tools/<tool>.md`. This first
section is for people reading the file. Neither the bridge nor Claude Desktop shows it.

The bridge reads the file when it starts. Each section is used as it is written, line breaks
included. Keep the headings as they are and in this order. The bridge will not start if one is
missing, renamed or out of order.

The instructions are what an agent gets when it connects, before it calls a tool. The normal bridge
sends three sections: *start*, *writing* and *end*. A bridge started with `--read-only` has no tools
that write files, so it sends *start*, *end* and *read-only*. Either way, the instructions must stay
within 1,900 characters. `tests/test_mcp_docs.py` checks this.

The list of resources is the list of pages an agent can read. Several sections below are what that
list shows.

- `# Instructions: start`: the opening of the instructions. Both builds send it.
- `# Instructions: writing`: advice on the tools that write files. Only the normal build sends it.
- `# Instructions: end`: the close of the instructions. Both builds send it. It names the
  environment page, `klarpdf://env`.
- `# Instructions: read-only`: tells the agent that the bridge is read-only. Only the read-only
  build sends it, after *end*.
- `# Tool page: title`: the title of a tool's page, `klarpdf://docs/<tool>`, in the list of
  resources. It is also the heading at the top of the page. Only a tool whose file has a
  `# Reference` part has a page in the list.
- `# Tool page: note`: the line under that heading. It tells the reader which page they are on.
  The tool's description, further down the page, points to this page, and without the note a
  reader could follow that pointer again.
- `# Tool page: summary`: one line on what the page holds, in the list of resources.
- `# Tool page: parameters heading`: the heading over the list of parameters, on every tool's page.
  It comes after the description. The list itself is the `# Parameters` part of the tool's file.
- `# Tool page: reply heading`: the heading over what the tool sends back, on every tool's page.
  It comes after the parameters. The text itself is the `# Reply` part of the tool's file.
- `# Page template: title` and `# Page template: summary`: the entry `klarpdf://docs/{tool}` in the
  list of resource templates. A template is an address with a blank for the tool's name. It lets an
  agent read the page of any tool, including one that is not in the list of resources. The page of
  a tool with no `# Reference` part has the tool's name as its heading, then its description.
- `# Environment page: title` and `# Environment page: summary`: the entry for `klarpdf://env` in
  the list of resources. That page holds the bridge's version and settings.
- `# Claude Desktop: description`: one line about the bridge, which Claude Desktop shows before
  anyone installs it. Agents never get it. `packaging/mcp/mcpb/build_mcpb.py` copies it into the
  bundle's `manifest.json` when it builds the bundle, because Claude Desktop reads that file
  before the bridge starts.
- `# Claude Desktop: long description`: the longer text on the bridge's page in Claude Desktop. It
  is copied into `manifest.json` in the same way.

In the three `# Tool page` sections, `{tool}` stands for the tool's name. No other section may use
it.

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
replacing one is intended). The one exception is a marked copy, below.

Every write keeps the file's passwords and limits, given either password.

A tool that leaves every page in place — `fill_form`, `flatten`, `sanitize`, `set_outline`, the
redactions — keeps all it is not meant to remove, including the accessibility structure tree. A tool that moves
pages — `organize_pages`, `delete_pages`, `split`, `merge` — builds a new document. Text,
annotations, form fields, bookmarks and internal links come with the pages. The structure tree,
Reader Extensions and the `/Names` tree do not: a tagged form reordered is no longer tagged. Say so
if that matters.

Redaction has two steps. `mark_text` and `mark_regions` put marks in a copy, the marked copy.
Nothing is removed yet. `apply_redactions` DELETES what is under the marks, in the marked copy
itself, and checks the result. In between, show the user the marks, and the `reports`: what stays in
the file.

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

# Tool page: parameters heading

Parameters

# Tool page: reply heading

Reply

# Page template: title

Tool contract

# Page template: summary

The complete contract for one tool, past the client's description cap.

# Environment page: title

Bridge environment

# Environment page: summary

The bridge's version; the PyMuPDF, MuPDF, MCP SDK and Python versions it runs on; the platform; and its switches: read-only mode and the folders it may reach.

# Claude Desktop: description

Local, offline PDF engine for agents: read, transform, and verifiably redact.

# Claude Desktop: long description

Exposes KlarPDF's PDF engine to Claude Desktop as MCP tools. Read a document without pulling it whole into context (get_info, get_outline, search, extract_text, render_page); transform it losslessly to a new file (organize_pages, split, merge, delete_pages, rotate, fill_form, flatten, sanitize, set_outline, export_images); and redact in two steps (mark_text and mark_regions, then apply_redactions), so the text is physically removed rather than covered by a black box, and the new file is checked by a second PDF program. Every write tool leaves the input byte-identical. The tools make no network connections.
