"""M105 — what an agent can actually read: the description budget, and the docs resource.

**The client truncates.** Claude Code cuts a deferred tool's description at 2,048 characters and
appends `… [truncated]`; the same constant caps an MCP server's `instructions` block. Nothing
errors, so three milestones' worth of agent-facing documentation was written into a channel that
silently discarded it — 69% of `redact_text`'s 6,573 characters never arrived, and it was the wrong
69%: the residual-field catalogue, `matches` vs `boxes_redacted`, and `residual_scope` all sat past
the cut while the opening third was narrative (ENV-001, PLAN.md §M105).

So the budget is a **contract with the transport**, not a style preference, and it has to hold for
tools that do not exist yet — which is why every test here enumerates the live server rather than
listing tool names. A tool added next year is covered the day it is registered.

The depth that no longer fits lives in `klarpdf://docs/{tool}`, read through a channel that caps at
100,000 characters rather than 2,048. Since M179 both halves are in the tool's own file,
`klarpdf/mcp_bridge/text/tools/<tool>.md`: its `# Description` and its `# Reference`.
"""

from __future__ import annotations

import asyncio
import inspect
import re

import pytest

from klarpdf.mcp_bridge.config import Config
from klarpdf.mcp_bridge.server import ENV_URI, create_server, server
from klarpdf.mcp_bridge.text_files import tool_texts


def references() -> dict[str, str]:
    """Each tool's `# Reference` part, for the tools whose file has one."""
    return {name: text.reference for name, text in tool_texts().items() if text.reference is not None}

CLIENT_CAP = 2048
"""Where the client actually cuts, verified in the Claude Code binary (`yfe = 2048`).

Applied to a deferred tool's rendered description and, by the same constant, to the server's
`instructions`. Recorded here so the margin below is a decision rather than an accident.
"""

BUDGET = 1900
"""What we hold ourselves to: `CLIENT_CAP` less a margin.

The margin exists because the cap was read out of a minified bundle and belongs to a client we do
not ship — a future version may trim slightly differently, and being 148 characters clear of it
costs nothing. It is deliberately *not* generous enough to sit on: a description that needs more
than this has reference material in it, and reference material belongs in the docs resource.
"""


def tools(target=None):
    return asyncio.run((target if target is not None else server).list_tools())


def test_the_budget_leaves_real_margin_under_the_client_cap():
    """Pins the relationship rather than the numbers, so raising one without the other fails."""
    assert BUDGET < CLIENT_CAP
    assert CLIENT_CAP - BUDGET >= 100


@pytest.mark.parametrize("tool", tools(), ids=lambda t: t.name)
def test_no_tool_description_exceeds_the_budget(tool):
    """Every registered tool, enumerated live — a tool added later is covered without an edit here.

    If this fails, the fix is almost never to raise `BUDGET`: it is to move the reference material
    into `klarpdf://docs/{tool}`, which is what that resource is for.
    """
    size = len(tool.description or "")
    assert size <= BUDGET, (
        f"{tool.name}'s description is {size} chars, {size - BUDGET} over the {BUDGET} budget "
        f"(the client cuts at {CLIENT_CAP} and says nothing). Move reference material into the "
        f"docs resource rather than raising the budget."
    )


@pytest.mark.parametrize("tool", tools(), ids=lambda t: t.name)
def test_no_description_carries_its_docstring_indentation(tool):
    """The wasted-whitespace regression, pinned directly rather than left to the budget to notice.

    Nobody typed these spaces. Python stores a docstring **exactly as written**, so every line after
    the first carries the indentation that keeps the source readable, and the MCP SDK sends
    ``fn.__doc__`` verbatim — no ``inspect.getdoc``, which is the call that normally strips it. That
    was ~1,800 characters across the tools, billed against a 2,048-character transport cap to say
    nothing. Until M179 `guarded` ran `cleandoc` for this reason. Now the description comes from a
    Markdown file, and the same mistake is a file whose every line is indented.

    **Why `cleandoc`-equality is the right invariant** rather than "no leading whitespace": relative
    indentation is meaningful here — a wrapped bullet continuation is indented two spaces on
    purpose, and markdown needs it. `cleandoc` removes the *uniform* prefix and leaves the relative
    structure, so a description that already equals its own `cleandoc` has no dead margin left.

    """
    description = tool.description or ""
    assert description == inspect.cleandoc(description), (
        f"{tool.name}'s description still carries indentation "
        f"({len(description) - len(inspect.cleandoc(description))} wasted chars). "
        f"Is every line of its `# Description` indented?"
    )


def test_a_tool_that_removes_content_says_that_it_writes_a_clean_file():
    """The rule ``clean-file-in-descriptions`` in ``docs/redaction-scope.md``."""
    said = {tool.name: " ".join(tool.description.split()) for tool in tools()}
    for name in ("apply_redactions", "flatten", "sanitize"):
        for rule in ("written whole", "never added to the end of the old one", "no earlier version of the document",
                     "no part that nothing uses any more", "nothing after its end"):
            assert rule in said[name], (name, rule)


def test_the_instructions_carry_no_dead_margin_either():
    """Same invariant on the block that shares the same 2,048 cap.

    Compared after `strip()`, because a trailing newline is one byte and not the failure mode this
    guards: what matters is that the lines share no indent, which a Python string written inside a
    function picks up. Since M179.2 the parts are in `text/server.md`, so this fails only if every
    line of a part after its first is indented.
    """
    for read_only in (False, True):
        text = create_server(Config(read_only=read_only)).instructions or ""
        assert text.strip() == inspect.cleandoc(text)


def test_every_tool_still_has_a_description_after_the_trimming():
    """The budget must not be met by deleting the contract. Pairs with the ceiling above: one test
    stops descriptions growing past the transport, this one stops them shrinking into stubs."""
    for tool in tools():
        assert len(tool.description or "") > 200, f"{tool.name} has no usable description"


@pytest.mark.parametrize("read_only", [False, True], ids=["default", "read-only"])
def test_the_server_instructions_fit_the_same_budget(read_only):
    """`instructions` goes through the same 2,048 constant, and the `--read-only` build appends to
    it — so the configuration with the *longest* instructions is not the default one."""
    built = create_server(Config(read_only=read_only))
    size = len(built.instructions or "")
    assert size <= BUDGET, f"instructions are {size} chars, {size - BUDGET} over the {BUDGET} budget"


@pytest.mark.parametrize("read_only", [False, True], ids=["default", "read-only"])
def test_the_instructions_name_only_tools_this_build_serves(read_only):
    """Advice on a tool the server does not offer spends the budget and sends the model looking for
    it. Under `--read-only` the paragraphs on writing and redacting are left out for this (M176),
    and that is what made room for the pointer to `klarpdf://env`."""
    every_tool = {t.name for t in tools()}
    built = create_server(Config(read_only=read_only))
    served = {t.name for t in tools(built)}
    named = set(re.findall(r"`([a-z_]+)`", built.instructions or "")) & every_tool
    assert named, "the check found no tool names, so it is not reading the instructions"
    assert named <= served, f"the instructions name tools this build does not serve: {named - served}"


# ---- the docs resource -------------------------------------------------------

RESOURCE_CAP = 100_000
"""What `ReadMcpResourceTool` caps a resource read at (`maxResultSizeChars: 1e5`), against the
2,048 the description channel gets. The whole point of moving material here is this ratio."""


def read(uri: str, target=None) -> str:
    got = asyncio.run((target if target is not None else server).read_resource(uri))
    return got[0].content


def test_every_documented_tool_publishes_a_static_resource():
    """Static, not only templated: `resources/list` shows static entries only, and that listing is
    how a caller finds out the documentation exists (ENV-001 probed for it and found nothing)."""
    listed = {str(r.uri) for r in asyncio.run(server.list_resources())}
    assert listed == {f"klarpdf://docs/{name}" for name in references()} | {ENV_URI}


@pytest.mark.parametrize("read_only", [False, True], ids=["default", "read-only"])
def test_every_listed_resource_can_actually_be_read(read_only):
    """A listed resource whose read fails is worse than one that was never listed. Under
    `--read-only` the redactors are not registered, so their docs must not be advertised."""
    built = create_server(Config(read_only=read_only))
    served = {t.name for t in tools(built)}
    for resource in asyncio.run(built.list_resources()):
        uri = str(resource.uri)
        body = read(uri, built)
        assert body, f"{uri} read back empty"
        if uri.startswith("klarpdf://docs/"):
            assert uri.rsplit("/", 1)[-1] in served
        else:
            assert uri == ENV_URI, f"{uri} is neither a tool's docs nor the environment page"


@pytest.mark.parametrize(
    "tool", [t for t in tools() if t.description and "klarpdf://docs/" in t.description],
    ids=lambda t: t.name,
)
def test_a_description_that_points_at_a_resource_has_one(tool):
    """A pointer to documentation that does not exist is worse than no pointer."""
    assert read(f"klarpdf://docs/{tool.name}")


def test_the_resource_contains_the_live_description_verbatim():
    """The anti-drift guarantee, as a test rather than a promise.

    The resource is assembled from the *registered* description plus a disjoint appendix, so there
    is no second copy of the description anywhere. If someone rewrites a `# Description`, this keeps
    passing; if the page were ever built from a copy of the description instead, the two could
    diverge and there would be no way to tell which is authoritative — so the shape is pinned here.
    """
    for tool in tools():
        if tool.name not in references():
            continue
        assert tool.description in read(f"klarpdf://docs/{tool.name}")


def test_the_appendix_does_not_restate_the_description():
    """Disjoint by construction; a sampled check that it stayed that way.

    Long shared sentences are the tell that someone duplicated rather than moved.
    """
    for tool in tools():
        appendix = references().get(tool.name)
        if not appendix:
            continue
        described = {
            line.strip() for line in (tool.description or "").splitlines() if len(line.strip()) > 60
        }
        repeated = described & {line.strip() for line in appendix.splitlines()}
        assert not repeated, f"{tool.name}: appendix repeats description lines {repeated}"


def test_the_assembled_contract_fits_the_resource_channel():
    for name in references():
        size = len(read(f"klarpdf://docs/{name}"))
        assert size <= RESOURCE_CAP, f"{name} docs are {size} chars, over the {RESOURCE_CAP} cap"


def test_an_unknown_tool_name_says_what_is_served():
    with pytest.raises(Exception, match="no such tool"):
        read("klarpdf://docs/not_a_tool")


def test_the_docs_page_says_where_the_reader_is():
    """M107.2 — the description ends by pointing at this resource, so a reader who followed that
    pointer would find it again and could follow it in a loop. The preamble pre-empts that.

    Stripping the sentence instead would have been the obvious fix and the wrong one: it breaks the
    verbatim containment above, which is what makes drift between the two halves impossible.

    Since M179.2 the heading and the note are in `text/server.md`. This checks what they must say,
    not their wording: the heading names the tool, and the note, the paragraph after it, names this
    page. The description points at the page too, so the check reads the note alone.
    """
    for name in references():
        heading, note = read(f"klarpdf://docs/{name}").split("\n\n", 2)[:2]
        assert heading.startswith("# ") and name in heading, f"{name}'s page heading: {heading}"
        assert f"`klarpdf://docs/{name}`" in note, f"{name}'s page does not say which page it is"


def test_each_listed_page_has_its_own_title():
    """The list of resources shows a title for each tool's page. Since M179.2 it is one line in
    `text/server.md`, with `{tool}` where the name goes. Without it, every page would share one
    title."""
    for resource in asyncio.run(server.list_resources()):
        uri = str(resource.uri)
        if uri.startswith("klarpdf://docs/"):
            assert uri.rsplit("/", 1)[-1] in (resource.title or ""), f"{uri}: {resource.title}"
