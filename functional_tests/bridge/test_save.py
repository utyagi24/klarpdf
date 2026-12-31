"""The bridge's cases in functional_tests/cases/SAVE.md: saving and file safety."""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from functional_tests.bridge.conftest import Agent, Refused
from functional_tests.conftest import fingerprint
from functional_tests.locked_folder import no_new_files


@pytest.mark.case("SAVE-02")
def test_a_folder_where_the_agent_may_not_write(agent: Agent, copy_pdf: Callable[..., Path], tmp_path: Path) -> None:
    folder = tmp_path / "locked"
    folder.mkdir()
    path = Path(shutil.move(copy_pdf("six-pages.pdf"), folder / "six-pages.pdf"))
    before = fingerprint(path)

    says = re.escape(f"is not allowed to write in the folder {str(folder)!r}")
    with no_new_files(folder), pytest.raises(Refused, match=says):
        agent.call("rotate", path=str(path), degrees=90, out=str(folder / "out.pdf"))
    assert [file.name for file in folder.iterdir()] == ["six-pages.pdf"] and fingerprint(path) == before
