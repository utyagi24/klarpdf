"""The stdio MCP server: one tool per row of PLAN.md's tool table, over the helper modules.

Deliberately thin. Every tool converts arguments, applies the server's policy, calls one helper, and
shapes the result — the PDF behaviour lives in :mod:`mcp_bridge.queries`,
:mod:`mcp_bridge.transforms` and :mod:`mcp_bridge.redaction`, none of which import the SDK. What
remains here is the part only a protocol can get wrong: tool names, schemas, the transport, and the
three server-wide policies from :mod:`mcp_bridge.config`. What the model reads is in Markdown files
(:mod:`mcp_bridge.text_files`, M179): a tool's description and page in `text/tools/<tool>.md`, and
the instructions and the titles in the list of resources in `text/server.md`.

**stdio only.** Streamable HTTP is a non-goal, not a deferral: stdio is what Claude Code, Claude
Desktop, Codex CLI, Cursor and VS Code all accept as ``command`` + ``args``, while a listening port
would contradict the product's no-network guarantee and attach AGPL §13 remote-interaction
obligations that a subprocess never triggers (PLAN.md §Architecture).

**Nothing may ever print to stdout.** stdout *is* the protocol — a stray ``print`` corrupts the JSON
-RPC stream and the client drops the connection with no useful error. Diagnostics go to stderr.

**Why the tools are built by a factory.** ``--read-only`` has to *withhold* the write tools, not
refuse them when called: a tool the model can see is a tool it will try, and a server that lists
sixteen tools and errors on ten is worse than one that lists six. So registration is conditional,
which means it happens inside :func:`create_server` rather than at import time.

**Why the list-returning tools return a dict.** The SDK serialises a bare ``list`` into one content
block *per element* — a 500-hit search would arrive as 500 blocks. Wrapping the list in
``{"count": …, "<items>": [...]}`` makes it one block, and hands the caller the total before it
reads the items, which is the number that decides whether to narrow the query. It is also where the
size caps report a truncation.
"""

from __future__ import annotations

import argparse
import functools
import inspect
import json
import os
import sys
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any, cast

from mcp.server import MCPServer
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.extension import Extension
from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from mcp_types import CallToolRequestParams, CallToolResult, TextContent

from klarpdf.mcp_bridge import (
    annotation_edits,
    flattening,
    headings,
    queries,
    redaction,
    sanitizing,
    tables,
    transforms,
)
from klarpdf.mcp_bridge import annotations as annotation_tools
from klarpdf.mcp_bridge.config import Config, PathNotAllowed, PathPolicy
from klarpdf.mcp_bridge.environment import environment
from klarpdf.mcp_bridge.strict_args import rejection_message, unknown_parameters
from klarpdf.mcp_bridge.text_files import (
    ServerText,
    check_every_file_has_a_tool,
    server_text,
    text_for,
    tool_texts,
    with_tool,
)
from klarpdf.model.virtual_document import PasswordRequired
from klarpdf.version import __version__

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.mcp_bridge.replies import ExtractedPage, FormFieldsReply, OutlineReply, SearchReply

ENV_URI = "klarpdf://env"
"""The resource that reports the bridge's version, its libraries' and its switches (M176).

`text/server.md` writes it out in full in the instructions. `tests/test_mcp_env.py` checks that the
two agree."""


def _instructions(text: ServerText, read_only: bool) -> str:
    """The server's `instructions`, from `text/server.md`. Under ``--read-only``, without the
    advice on writing (M176).

    The advice on writing is its own part so that `--read-only` can leave it out. It is about tools
    that mode does not serve, and the client cuts the whole block at 2,048 characters (M105). When
    M176 measured it, sending it would have put the read-only build 27 characters over the 1,900
    that `tests/test_mcp_docs.py` allows.
    """
    if read_only:
        parts = (text.instructions_start, text.instructions_end, text.instructions_read_only)
    else:
        parts = (text.instructions_start, text.instructions_writing, text.instructions_end)
    return "\n\n".join(parts) + "\n"


def _is_directory_error(exc: OSError) -> bool:
    """Was ``exc`` raised because the path is a directory? (M119 — issue #294.)

    **The exception type is not the answer, because the two platforms disagree.** A document is read
    with ``Path(path).read_bytes()`` (`model/virtual_document.py`), so the failure comes out of
    CPython's own file layer, and there it is POSIX that has a distinct errno: ``EISDIR`` →
    :class:`IsADirectoryError`. Windows has none, and reports ``EACCES`` → :class:`PermissionError`
    instead — a type that also means what it says on any platform, so it cannot simply be added to
    the branch. Asking the filesystem separates the two cases with no reference to errno at all.

    ``filename`` is checked before use because :class:`OSError` does not guarantee it: ``isdir(None)``
    raises :class:`TypeError`, which would turn a tidy error into a crash inside the error handler.
    """
    return bool(exc.filename) and os.path.isdir(exc.filename)


def _explain(exc: Exception) -> Exception:
    """Turn an internal failure into something an agent can act on.

    `guarded` hands the result to the SDK as a `ToolError` carrying its `str()`, so the message is
    the entire interface at that point. A bare `PasswordRequired('/path/x.pdf')` tells the model
    nothing about what to do next; the rewrite does.
    """
    if isinstance(exc, PasswordRequired):
        return ValueError(
            f"{exc.args[0] if exc.args else 'the document'} is encrypted and the password was "
            "missing or wrong. Call again with `password`; `get_info` reports "
            "`needs_password: true` without one."
        )
    if isinstance(exc, FileNotFoundError):
        return ValueError(f"no such file: {exc.filename or exc}")
    # POSIX: the type alone is conclusive, and stays that way with no filesystem call.
    if isinstance(exc, IsADirectoryError):
        return ValueError(f"{exc.filename or exc} is a directory, not a PDF")
    # A sandbox refusal is NOT a failure to open something — it is this server declining to look
    # (M124). It has to be caught before the branch below, because `PathNotAllowed` subclasses
    # `PermissionError` and would otherwise be rewritten by rules written for a different problem.
    # Its own message already names the path and the `--allow-root` remedy, which is the most
    # actionable thing available, so the right treatment is to leave it entirely alone.
    #
    # Today this changes only the wording. The reason it is a guard and not a cosmetic fix is what
    # happens next: `PathNotAllowed` is raised with a single string, so `filename` is None and the
    # directory check below cannot fire. That is luck, not design. Raise it the ordinary way for an
    # OSError -- with the path attached, an obvious future improvement -- and refusing a *directory*
    # outside the roots would report "is a directory, not a PDF": true, irrelevant, and it deletes
    # the security refusal from the message. The test beside this pins the behaviour so that edit
    # fails loudly instead of silently.
    if isinstance(exc, PathNotAllowed):
        return exc
    if isinstance(exc, PermissionError):
        # Windows: the same mistake arrives as EACCES, so the filesystem has to be asked.
        if _is_directory_error(exc):
            return ValueError(f"{exc.filename or exc} is a directory, not a PDF")
        # A genuine one — the path exists and is not readable. Kept distinct, because "is a
        # directory" about a file the caller simply cannot open sends them after the wrong mistake.
        return ValueError(f"permission denied: {exc.filename or exc}")
    return exc


class StrictArguments(Extension):
    """Reject a `tools/call` carrying an argument name the tool does not declare (M106).

    **Why this is an extension and not a `guarded`-style wrapper.** The drop happens inside the
    SDK: `func_metadata.create_model(..., __base__=ArgModelBase)` builds each tool's argument model
    with no `extra=`, so pydantic's default `extra="ignore"` applies and `model_validate` deletes
    unknown keys *before the tool function is ever called*. Nothing wrapping the function can see
    them. The check has to sit above that validation, and there is no knob to turn it off — the
    base class is hardcoded.

    **Why the extension seam and not `Server.middleware`.** PLAN.md §M106 scoped this to middleware
    and flagged the cost: that API carries a `TODO(L54): provisional — signature and semantics
    change with the Context/middleware rework before v2 final`. It turns out not to be needed.
    `intercept_tool_call` wraps the *handler*, which is below the runner's `CallToolRequestParams`
    validation but still above the per-tool argument model — and `CallToolRequestParams.arguments`
    is a plain `dict[str, Any]`, so the unknown keys are all still there (measured). That buys the
    same visibility from a documented, non-provisional API, and a short-circuit return is "sieved
    and stamped exactly like the wrapped handler's", so the rejection reaches the agent in the same
    shape as every other tool error rather than as a JSON-RPC protocol error.

    The cost is one line in `capabilities.extensions`, which is an honest description of a server
    that does check its arguments strictly.
    """

    identifier = "io.klarpdf/strict-arguments"

    def __init__(self) -> None:
        self._server: MCPServer | None = None
        self._accepted: dict[str, list[str]] | None = None

    def bind(self, server: MCPServer) -> None:
        """Point the extension at the server whose tools it guards.

        A setter rather than a constructor argument because `MCPServer` takes its extensions at
        construction, so the extension has to exist first. It may be called immediately afterwards
        and before any tool is registered: nothing is read here.
        """
        self._server = server

    async def accepted(self, tool: str) -> list[str] | None:
        """The parameter names `tool` declares, in signature order, or `None` if it has no schema.

        Read from the tool's own published input schema rather than a list kept here, so a tool
        that gains an argument cannot fall out of step with its guard. Cached on first use: the
        tool set is fixed once `create_server` returns, and rebuilding seventeen pydantic models
        per call to read their keys would be wasted work.
        """
        if self._accepted is None:
            if self._server is None:  # pragma: no cover — a wiring bug, not a reachable state
                raise RuntimeError("StrictArguments.bind() was never called; the guard is unarmed")
            self._accepted = {
                tool_info.name: list((tool_info.input_schema or {}).get("properties", {}))
                for tool_info in await self._server.list_tools()
                # A schema that admits extras means the tool wants them; do not second-guess it.
                if not (tool_info.input_schema or {}).get("additionalProperties")
            }
        return self._accepted.get(tool)

    async def intercept_tool_call(
        self,
        params: CallToolRequestParams,
        ctx: ServerRequestContext[Any, Any],
        call_next: CallNext,
    ) -> HandlerResult:
        """Fail closed on an unrecognised name; otherwise leave the call untouched.

        Annotated to match the base signature exactly, so an SDK bump that changes the contract is
        a diff here rather than a silently unbound override.
        """
        given = list(params.arguments or {})
        accepted = await self.accepted(params.name)
        # `accepted is None` means the tool is not registered (or opted out above): let the SDK
        # answer for it, so an unknown *tool* keeps reporting as an unknown tool.
        if accepted is None or not given:
            return await call_next(ctx)
        unknown = unknown_parameters(accepted, given)
        if not unknown:
            return await call_next(ctx)
        message = rejection_message(params.name, accepted, unknown)
        return CallToolResult(content=[TextContent(type="text", text=message)], is_error=True)


def _sent(reply: Mapping[str, object]) -> dict[str, Any]:
    """``reply`` as a tool hands it to the MCP library. It changes the type, not the value (M174.2).

    A tool's return type has to stay ``dict[str, Any]``: the library reads it to build the reply
    schema the tool advertises, and that one gives the schema the tools have always had. A reply's
    own type, from :mod:`mcp_bridge.replies`, names its fields, and the library cannot resolve it,
    so it would drop the schema and the structured copy of every reply. Every reply is a plain
    ``dict`` when the code runs, so this is a ``cast`` and nothing more.
    """
    return cast("dict[str, Any]", reply)


def create_server(config: Config | None = None) -> MCPServer:
    """Build a server with ``config``'s policies applied. See the module docstring for why."""
    cfg = config or Config()
    check = cfg.policy.check
    limits = cfg.limits

    # Read once per process, and checked as they are read: a wrong file stops the server here,
    # before any client connects (M179).
    general = server_text()
    texts = tool_texts()
    registered: set[str] = set()

    strict = StrictArguments()
    server = MCPServer(
        name="klarpdf",
        title="KlarPDF",
        version=__version__,
        extensions=[strict],
        instructions=_instructions(general, cfg.read_only),
        # Since mcp 2.1 the SDK logs each refused call at INFO on stderr, with the refusal's text,
        # and a client may keep a server's stderr in a file. That text can hold what the user wants
        # removed. At WARNING the bridge's stderr stays as empty as it was on 2.0.0 (M162, owner's
        # call).
        log_level="WARNING",
    )
    # Safe before a single tool is registered: `bind` stores the reference and nothing else, and
    # the schemas are not read until the first call arrives. Binding here rather than on the way
    # out is what keeps it correct — `create_server` has two exits, and the `--read-only` one had
    # already been missed once.
    strict.bind(server)

    def guarded(function: Callable[..., Any]) -> Callable[..., Any]:
        """Translate internal exceptions at the tool boundary.

        ``__signature__`` is copied explicitly, not just via ``functools.wraps``: the SDK builds
        each tool's JSON schema by introspecting the callable, so a bare ``*args, **kwargs``
        wrapper silently produces a schema with two required parameters called `args` and `kwargs`
        and every real argument gone. It fails at *call* time with a pydantic validation error,
        which is a long way from the cause.

        Every failure leaves as a ``ToolError``, because since mcp 2.1 that is the only exception
        whose text the SDK passes on. Anything else counts as a crash and reaches the agent as a
        bare ``Error executing tool <name>`` (M162). The SDK withholds that text to keep a server's
        internals from a remote client. This server is local, and the text is the agent's only
        clue, whether it is one of our refusals or MuPDF's own reason for not opening a file.
        """

        @functools.wraps(function)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return function(*args, **kwargs)
            except Exception as exc:  # re-raised, possibly reworded
                raise ToolError(str(_explain(exc))) from exc

        # `inspect` and the SDK read `__signature__` from a function that carries one.
        wrapper.__signature__ = inspect.signature(function)  # type: ignore[attr-defined]  # its type omits it
        return wrapper

    def register_tool(**options: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Register a tool under its function's name, with the description from its file (M179).

        The file is `text/tools/<name>.md`, and a tool without one stops the server here. The
        function keeps no docstring: the SDK would send it as the description if `description`
        were ever left out, and two places for one text is what M179 removed.

        Every tool goes through this, so it is the one place that sees the whole roster
        synchronously. `publish_docs` needs that: `list_tools()` is async, and `asyncio.run`
        inside a sync factory would fail the day anything builds a server from a running loop.
        """

        def decorate(function: Callable[..., Any]) -> Callable[..., Any]:
            text = text_for(texts, function.__name__)
            registered.add(function.__name__)
            return server.tool(description=text.description, **options)(guarded(function))

        return decorate

    async def _documentation(tool: str) -> str:
        """The page for one tool: its description, then its reference, both from its file.

        The description is the same string the tool is registered with, so the page and the tool
        cannot say different things. The reference never restates it. The parameters (M179.4) and
        the reply (M179.5) come between them, each under its heading from `text/server.md`. A page
        with a reference starts with the title and note from `text/server.md`.
        """
        if tool in {t.name for t in await server.list_tools()}:
            text = texts[tool]
            body = text.description
            if text.parameters is not None:
                body += f"\n\n## {general.tool_page_parameters_heading}\n\n{text.parameters}"
            if text.reply is not None:
                body += f"\n\n## {general.tool_page_reply_heading}\n\n{text.reply}"
            if text.reference is None:
                return f"# {tool}\n\n{body}"
            # The note exists because the description below ends by pointing *here*, and a
            # reader arriving through that pointer would otherwise find it and follow it again.
            # Saying where they are is cheaper than stripping the sentence: the description has
            # to stay the one the tool is registered with.
            return (
                f"# {with_tool(general.tool_page_title, tool)}\n\n"
                f"{with_tool(general.tool_page_note, tool)}\n\n"
                f"{body}\n\n{text.reference}\n"
            )
        known = ", ".join(sorted(t.name for t in await server.list_tools()))
        # `ResourceError`, not `ValueError`: the SDK re-raises its own type untouched and rewrites
        # anything else into a bare "Error creating resource from template <uri>", which tells the
        # caller nothing about what they could have asked for instead.
        raise ResourceError(f"no such tool: {tool}. This server serves: {known}")

    # A template so any tool resolves, plus a static entry per documented tool — only the static
    # ones appear in `resources/list`, and that listing is how a caller discovers the documentation
    # exists at all (ENV-001 probed for it and found nothing published).
    server.resource(
        "klarpdf://docs/{tool}",
        title=general.template_title,
        description=general.template_summary,
        mime_type="text/markdown",
    )(_documentation)

    def _environment() -> str:
        """The bridge's version, its libraries', and the switches it was started with (M176)."""
        return json.dumps(environment(cfg), indent=2)

    # Served in both modes, so registered before `--read-only`'s early exit. It is static, so it
    # appears in `resources/list`, and the instructions name it, because a model would not think
    # to look for it otherwise.
    server.resource(
        ENV_URI,
        name="env",
        title=general.environment_title,
        description=general.environment_summary,
        mime_type="application/json",
    )(_environment)

    def publish_docs() -> None:
        """Advertise a static docs resource for each documented tool **this build serves**.

        Called at each exit of `create_server` rather than here, because it has to run after tool
        registration: under `--read-only` the redactors are never registered, and advertising
        `klarpdf://docs/mark_text` there would list a resource whose read fails. Listing a
        resource that cannot be read is worse than not listing it.
        """
        for name, text in texts.items():
            if text.reference is None or name not in registered:
                continue
            server.resource(
                f"klarpdf://docs/{name}",
                name=f"docs/{name}",
                title=with_tool(general.tool_page_title, name),
                description=with_tool(general.tool_page_summary, name),
                mime_type="text/markdown",
            )(functools.partial(_documentation, name))

    # ---- query / route -------------------------------------------------------

    # The description: text/tools/get_info.md
    @register_tool()
    def get_info(path: str, password: str | None = None) -> dict[str, Any]:
        return _sent(queries.document_info(check(path), password))

    # The description: text/tools/get_outline.md
    @register_tool()
    def get_outline(path: str, password: str | None = None) -> dict[str, Any]:
        entries = queries.outline(check(path), password)
        reply: OutlineReply = {"count": len(entries), "entries": entries}
        return _sent(reply)

    # The description: text/tools/get_links.md
    @register_tool()
    def get_links(
        path: str,
        pages: list[int] | None = None,
        kinds: list[str] | None = None,
        password: str | None = None,
        offset: int = 0,
    ) -> dict[str, Any]:
        return _sent(queries.links(
            check(path),
            pages,
            kinds=kinds,
            password=password,
            max_links=limits.max_links,
            max_chars=limits.max_link_chars,
            offset=offset,
        ))

    # The description: text/tools/search.md
    @register_tool()
    def search(
        path: str,
        query: str,
        match_case: bool = False,
        whole_words: bool = False,
        password: str | None = None,
    ) -> dict[str, Any]:
        hits = queries.search(
            check(path),
            query,
            match_case=match_case,
            whole_words=whole_words,
            password=password,
        )
        total = len(hits)
        capped = hits[: limits.max_search_hits]
        result: SearchReply = {"count": len(capped), "hits": capped}
        if total > len(capped):
            result["truncated"] = True
            result["total_matches"] = total
            # The advice names only what this call can still do: a setting `search` has, and one that is off
            # (TC-011, M213.4). Advice that does not fit teaches a caller to skip the note.
            also = [why for on, why in (
                (whole_words, "`whole_words` to leave out matches inside longer words"),
                (match_case, "`match_case` to keep only the same capital letters")) if not on]
            result["note"] = (
                f"{total} matches found, first {len(capped)} returned. Narrow the search: use a longer phrase"
                + (f", or set {' and '.join(also)}." if also else ".")
            )
        return _sent(result)

    # The description: text/tools/extract_text.md
    @register_tool()
    def extract_text(
        path: str, pages: list[int] | None = None, password: str | None = None
    ) -> dict[str, Any]:
        result = queries.extract_text(check(path), pages, password)
        budget = limits.max_text_chars
        kept: list[ExtractedPage] = []
        used = 0
        for page in result["pages"]:
            if used + len(page["text"]) > budget:
                break
            kept.append(page)
            used += len(page["text"])
        if len(kept) < len(result["pages"]):
            dropped = [p["page"] for p in result["pages"][len(kept) :]]
            result["truncated"] = True
            result["pages_omitted"] = dropped
            result["note"] = (
                f"Stopped at {used} characters ({limits.max_text_chars} budget). "
                f"Pages {dropped[0]}-{dropped[-1]} were not returned — ask for them directly."
            )
            result["pages"] = kept
        return _sent(result)

    # The description: text/tools/get_tables.md
    @register_tool()
    def get_tables(
        path: str,
        pages: list[int],
        password: str | None = None,
        offset: int = 0,
    ) -> dict[str, Any]:
        return _sent(tables.tables(
            check(path),
            pages,
            password=password,
            max_tables=limits.max_tables,
            max_chars=limits.max_table_chars,
            offset=offset,
        ))

    # The description: text/tools/get_heading_candidates.md
    @register_tool()
    def get_heading_candidates(
        path: str,
        pages: list[int] | None = None,
        styles: list[str] | None = None,
        tables: bool = False,  # the argument an agent sees; shadows the module only in this body
        password: str | None = None,
        offset: int = 0,
    ) -> dict[str, Any]:
        return _sent(headings.heading_candidates(
            check(path),
            pages,
            styles=styles,
            tables=tables,
            password=password,
            max_candidates=limits.max_heading_candidates,
            max_chars=limits.max_heading_chars,
            offset=offset,
        ))

    # `structured_output=False` because the return is an image block, not JSON. Without it the SDK
    # tries to build a pydantic output schema from the `-> Image` annotation and fails at import;
    # it only worked before `guarded` existed because an undecorated function's annotations stay
    # unresolved strings under `from __future__ import annotations`, and the wrapper resolves them.
    # The description: text/tools/render_page.md
    @register_tool(structured_output=False)
    def render_page(
        path: str,
        page: int,
        dpi: int = 150,
        password: str | None = None,
        clip: list[float] | None = None,
    ) -> Image:
        result = queries.render_page(check(path), page, dpi, password, clip=clip)
        if len(result["png"]) > limits.max_image_bytes:
            raise ValueError(
                f"the rendered page is {len(result['png']) // 1024} KiB, over the "
                f"{limits.max_image_bytes // 1024} KiB limit — render it at a lower dpi "
                f"(you asked for {dpi})."
            )
        return Image(data=result["png"], format="png")

    # The description: text/tools/get_form_fields.md
    @register_tool()
    def get_form_fields(path: str, password: str | None = None) -> dict[str, Any]:
        fields = queries.form_fields(check(path), password)
        reply: FormFieldsReply = {"count": len(fields), "fields": fields}
        return _sent(reply)

    # The description: text/tools/get_annotations.md
    @register_tool()
    def get_annotations(
        path: str,
        pages: list[int] | None = None,
        password: str | None = None,
        offset: int = 0,
    ) -> dict[str, Any]:
        return _sent(annotation_tools.get_annotations(
            check(path),
            pages,
            password=password,
            max_annotations=limits.max_annotations,
            max_chars=limits.max_annotation_chars,
            offset=offset,
        ))

    # The description: text/tools/get_pictures.md
    @register_tool()
    def get_pictures(
        path: str,
        pages: list[int] | None = None,
        password: str | None = None,
        offset: int = 0,
    ) -> dict[str, Any]:
        return _sent(redaction.get_pictures(
            check(path),
            pages,
            password=password,
            offset=offset,
            max_chars=limits.max_redaction_chars,
        ))

    if cfg.read_only:
        publish_docs()
        return server

    # ---- transforms: every one writes a NEW file and leaves the input untouched ----

    # The description: text/tools/organize_pages.md
    @register_tool()
    def organize_pages(
        path: str,
        pages: list[int | str],
        out: str,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(transforms.organize_pages(
            check(path), pages, check(out), password=password, overwrite=overwrite
        ))

    # The description: text/tools/delete_pages.md
    @register_tool()
    def delete_pages(
        path: str,
        pages: list[int],
        out: str,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(transforms.delete_pages(
            check(path), pages, check(out), password=password, overwrite=overwrite
        ))

    # The description: text/tools/rotate.md
    @register_tool()
    def rotate(
        path: str,
        degrees: int,
        out: str,
        pages: list[int] | None = None,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(transforms.rotate(
            check(path),
            degrees,
            check(out),
            pages=pages,
            password=password,
            overwrite=overwrite,
        ))

    # The description: text/tools/split.md
    @register_tool()
    def split(
        path: str,
        out_dir: str,
        ranges: list[str] | None = None,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(transforms.split(
            check(path), check(out_dir), ranges=ranges, password=password, overwrite=overwrite
        ))

    # The description: text/tools/merge.md
    @register_tool()
    def merge(paths: list[str], out: str, overwrite: bool = False) -> dict[str, Any]:
        return _sent(transforms.merge([check(p) for p in paths], check(out), overwrite=overwrite))

    # The description: text/tools/fill_form.md
    @register_tool()
    def fill_form(
        path: str,
        values: dict[str, object],
        out: str,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(transforms.fill_form(
            check(path), values, check(out), password=password, overwrite=overwrite
        ))

    # The description: text/tools/set_outline.md
    @register_tool()
    def set_outline(
        path: str,
        entries: list[dict[str, object]],
        out: str,
        replace_outline: bool = False,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(transforms.set_outline(
            check(path),
            entries,
            check(out),
            replace_outline=replace_outline,
            password=password,
            overwrite=overwrite,
        ))

    # The description: text/tools/flatten.md
    @register_tool()
    def flatten(
        path: str,
        out: str,
        confirm: bool = False,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(flattening.flatten(
            check(path),
            check(out),
            confirm=confirm,
            password=password,
            overwrite=overwrite,
            max_chars=limits.max_redaction_chars,
        ))

    # The description: text/tools/sanitize.md
    @register_tool()
    def sanitize(
        path: str,
        remove: list[str] | None = None,
        out: str | None = None,
        confirm: bool = False,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(sanitizing.sanitize(
            check(path),
            remove,
            check(out) if out else None,
            confirm=confirm,
            password=password,
            overwrite=overwrite,
            max_chars=limits.max_redaction_chars,
        ))

    # The description: text/tools/export_images.md
    @register_tool()
    def export_images(
        path: str,
        out_dir: str,
        pages: list[int] | None = None,
        dpi: int = 150,
        fmt: str = "png",
        password: str | None = None,
        overwrite: bool = False,
        clip: list[float] | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        result = transforms.export_images(
            check(path),
            check(out_dir),
            pages=pages,
            dpi=dpi,
            fmt=fmt,
            password=password,
            overwrite=overwrite,
            clip=clip,
            name=name,
        )
        # Every file is written; this caps the *listing*. 320 pages returned 320 near-identical
        # absolute paths with no `truncated` flag — the one bulk tool that did not follow the
        # server's own convention (TC-011). `out_dir` plus the first and last name says where they
        # are and how they are named, which is what the reply is actually for.
        files = result["files"]
        if len(files) > limits.max_listed_files:
            kept = files[: limits.max_listed_files]
            result["files"] = kept
            result["truncated"] = True
            result["note"] = (
                f"{result['count']} files were written to {result['out_dir']}; the first "
                f"{len(kept)} are listed. They are named "
                f"{os.path.basename(files[0])} … {os.path.basename(files[-1])} — list the "
                "directory for the rest."
            )
        return _sent(result)

    # The description: text/tools/annotate.md
    @register_tool()
    def annotate(
        path: str,
        marks: list[dict[str, object]],
        out: str,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(annotation_tools.annotate(
            check(path), marks, check(out), password=password, overwrite=overwrite
        ))

    # The description: text/tools/edit_annotations.md
    @register_tool()
    def edit_annotations(
        path: str,
        edits: list[dict[str, object]],
        out: str,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(annotation_edits.edit_annotations(
            check(path), edits, check(out), password=password, overwrite=overwrite
        ))

    # ---- redaction: mark first, then apply. Only `apply_redactions` removes anything, and it checks the new file ----

    # The description: text/tools/mark_text.md
    @register_tool()
    def mark_text(
        path: str,
        texts: list[str],
        out: str | None = None,
        match_case: bool = False,
        whole_words: bool = False,
        pages: list[int] | None = None,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(redaction.mark_text(
            check(path),
            texts,
            None if out is None else check(out),
            match_case=match_case,
            whole_words=whole_words,
            pages=pages,
            password=password,
            overwrite=overwrite,
            max_chars=limits.max_redaction_chars,
        ))

    # The description: text/tools/mark_regions.md
    @register_tool()
    def mark_regions(
        path: str,
        regions: list[dict[str, object]],
        out: str | None = None,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(redaction.mark_regions(
            check(path),
            regions,
            None if out is None else check(out),
            password=password,
            overwrite=overwrite,
            max_chars=limits.max_redaction_chars,
        ))

    # The description: text/tools/apply_redactions.md
    @register_tool()
    def apply_redactions(
        path: str,
        out: str | None = None,
        reject: list[str] | None = None,
        password: str | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _sent(redaction.apply_redactions(
            check(path),
            None if out is None else check(out),
            reject=reject,
            password=password,
            overwrite=overwrite,
            max_chars=limits.max_redaction_chars,
        ))

    # Only here, with every tool registered. The `--read-only` build above leaves out the write
    # tools while their files stay, and the default build at the foot of this module runs on every
    # import, so this check runs whenever the bridge starts.
    check_every_file_has_a_tool(texts, registered)
    publish_docs()
    return server


# The default server: unrestricted paths, writes enabled, standard caps. This is what `.mcp.json`
# and `python -m mcp_bridge` reach through `main()`, and what the tests exercise.
server = create_server()


def parse_args(argv: list[str] | None = None) -> Config:
    # `--version` and `--help` print to stdout and exit before `main` starts the server, so they
    # cannot corrupt the JSON-RPC stream that stdout becomes (M176).
    parser = argparse.ArgumentParser(
        prog="klarpdf-mcp",
        description=(
            f"klarpdf-mcp {__version__}: KlarPDF's PDF engine as MCP tools, over stdio. "
            "Makes no network connections."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}",
        help="print the version and exit",
    )
    parser.add_argument(
        "--read-only",
        action="store_true",
        help=(
            "expose only the query tools; the transform and redaction tools are not "
            "registered at all, so the model never sees them. Writes are ON by default: no "
            "write tool can destroy data by construction (each needs an explicit new output "
            "path, in-place save is never exposed), so this is the cautious opt-out rather "
            "than the default."
        ),
    )
    parser.add_argument(
        "--allow-root",
        action="append",
        metavar="DIR",
        help=(
            "restrict the server to this directory tree; repeatable. Unrestricted by default, "
            "because a stdio server is a subprocess running as you with the file access you "
            "already have. Use this when you want a smaller blast radius than your own account."
        ),
    )
    args = parser.parse_args(argv)
    return Config(
        policy=PathPolicy.from_args(args.allow_root),
        read_only=args.read_only or Config.from_env().read_only,
    )


def main(argv: list[str] | None = None) -> None:
    """Console-script entry point (`klarpdf-mcp`). Serves MCP over stdio until the client closes."""
    config = parse_args(argv)
    # stderr, never stdout: stdout is the JSON-RPC stream and a stray line breaks the session.
    if config.read_only or config.policy.restricted:
        print(  # noqa: T201 — to stderr, never stdout, which is the JSON-RPC stream
            f"klarpdf-mcp {__version__}: "
            f"{'read-only, ' if config.read_only else ''}"
            f"{'roots=' + os.pathsep.join(config.policy.roots) if config.policy.restricted else 'unrestricted paths'}",
            file=sys.stderr,
        )
    create_server(config).run("stdio")


if __name__ == "__main__":
    main()
