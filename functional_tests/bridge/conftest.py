"""The bridge's side of the functional tests (M212): an agent talking to the bridge.

The bridge runs as a program of its own, as Claude Code or Claude Desktop starts it, and the tests
call its tools over the same connection an agent uses. It starts once for the whole run: starting it
takes about a second, and the tools keep nothing from one call to the next.
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import Future
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from functional_tests.conftest import note_start_up

ROOT = Path(__file__).resolve().parents[2]

#: A call that takes longer than this has hung.
CALL_TIME_LIMIT_S = 120


class Refused(Exception):
    """The bridge answered a call with an error. Its text is what the agent reads."""


class Agent:
    """Calls the bridge's tools, as an agent does, from the test's thread.

    The connection lives on an event loop in a thread of its own, so a test calls a tool with a plain
    function call and gets the reply back.
    """

    def __init__(self, log: Path) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="bridge-connection", daemon=True)
        self._thread.start()
        self._ready: Future[ClientSession] = Future()
        self._stop = asyncio.Event()
        self._log = log
        self._tools: dict[str, set[str]] | None = None
        self._done = asyncio.run_coroutine_threadsafe(self._connect(), self._loop)
        self._session = self._ready.result(timeout=CALL_TIME_LIMIT_S)

    async def _connect(self) -> None:
        params = StdioServerParameters(command=sys.executable, args=["-m", "klarpdf.mcp_bridge"], cwd=str(ROOT))
        try:
            with self._log.open("w", encoding="utf-8") as errlog:
                async with stdio_client(params, errlog=errlog) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        self._ready.set_result(session)
                        await self._stop.wait()
        except BaseException as exc:
            if not self._ready.done():
                self._ready.set_exception(exc)
            raise

    def call(self, tool: str, **arguments: Any) -> dict[str, Any]:
        """Call ``tool`` and give its reply. Raises ``Refused`` with the bridge's text on an error."""
        future = asyncio.run_coroutine_threadsafe(self._session.call_tool(tool, arguments), self._loop)
        result = future.result(timeout=CALL_TIME_LIMIT_S)
        text = "\n".join(getattr(block, "text", "") for block in result.content)
        if result.is_error:
            raise Refused(text)
        reply: dict[str, Any] = json.loads(text)
        return reply

    def picture(self, tool: str, **arguments: Any) -> bytes:
        """Call ``tool``, which answers with a picture, and give the picture's file."""
        future = asyncio.run_coroutine_threadsafe(self._session.call_tool(tool, arguments), self._loop)
        result = future.result(timeout=CALL_TIME_LIMIT_S)
        assert not result.is_error, result.content
        return base64.b64decode(result.content[0].data)

    def tools(self) -> dict[str, set[str]]:
        """The names of the tools, as the bridge lists them to an agent, each with the names of its settings."""
        if self._tools is None:   # the bridge has the same tools for as long as it runs
            listed = asyncio.run_coroutine_threadsafe(self._session.list_tools(), self._loop)
            self._tools = {t.name: set(t.input_schema["properties"])
                           for t in listed.result(timeout=CALL_TIME_LIMIT_S).tools}
        return self._tools

    def settings_of(self, tool: str) -> set[str]:
        """The names of the settings ``tool`` takes."""
        return self.tools()[tool]

    def close(self) -> None:
        self._loop.call_soon_threadsafe(self._stop.set)
        self._done.result(timeout=30)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=30)


@pytest.fixture(scope="session")
def agent(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Agent]:
    """The connection to the bridge, for the whole run. What the bridge writes to its log is in
    ``bridge.log``, in the run's temporary folder."""
    started = time.monotonic()
    connection = Agent(tmp_path_factory.mktemp("bridge") / "bridge.log")
    note_start_up(request.config, "bridge", time.monotonic() - started)
    yield connection
    connection.close()
