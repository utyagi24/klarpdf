"""Read the case documents in ``functional_tests/cases/`` (M212).

A case document is one feature group's cases, in plain English. The run reads only two things from
it: each case's heading, and its Scope table line if it has one. A heading looks like this:

    ## PAGES-03: Rotate a page, then drag it with another (app)

The brackets say who the case is for: ``app``, ``bridge`` or ``app and bridge``. After a comma, they
can add ``by hand`` (a person runs it, and it has no test), ``not built yet``, or ``not built yet in
the app`` or ``in the bridge``. ``known defect #582`` marks what KlarPDF gets wrong today, with its
issue on GitHub. It too can end in ``in the app`` or ``in the bridge``. A case that checks rows or
decisions of the scope table names them on a line of its own, by their lasting names:

    Scope table: `clipped-text`, `partly-cut-off`

:func:`not_named` finds the rows and decisions that no case names (M229).

``functional_tests/README.md`` says how to write a case.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CASES = Path(__file__).resolve().parent / "cases"
SCOPE_TABLE = ROOT / "docs" / "redaction-scope.md"
SURFACES = ("app", "bridge")
#: The feature group whose cases check each column of the scope table (M212).
GROUP_OF_COLUMN = {"Selection": "TEXT", "Find": "FIND", "Find and Redact": "REDACT", "Redact (in the area)": "REDACT",
                   "Flatten": "FLATTEN", "Sanitize": "SANITIZE"}

_HEADING = re.compile(r"^## (?P<name>(?P<group>[A-Z]+)-\d{2}): (?P<title>.+) \((?P<marks>[^()]+)\)$")
_SCOPE_LINE = re.compile(r"^Scope table: (?P<names>.+)$")
_SCOPE_NAME = re.compile(r"`([^`]+)`")
_FOR = {"app": ("app",), "bridge": ("bridge",), "app and bridge": ("app", "bridge")}
_NOT_BUILT = {
    "not built yet": SURFACES,
    "not built yet in the app": ("app",),
    "not built yet in the bridge": ("bridge",),
}
_KNOWN_DEFECT = re.compile(r"^known defect #(?P<issue>\d+)(?: in the (?P<surface>app|bridge))?$")


@dataclass(frozen=True)
class Case:
    """One case, as its document gives it."""

    name: str
    group: str
    title: str
    surfaces: tuple[str, ...]
    by_hand: bool
    not_built: tuple[str, ...]
    #: The issue of what KlarPDF gets wrong in this case, by surface.
    defects: dict[str, int]
    #: The rows and the decisions of the scope table that the case checks.
    scope_names: tuple[str, ...]
    where: str

    def runs_on(self, surface: str) -> bool:
        """Whether a test runs this case on ``surface``: it is for that surface, and not by hand."""
        return surface in self.surfaces and not self.by_hand


def _marks(text: str) -> tuple[tuple[str, ...], bool, tuple[str, ...], dict[str, int]] | None:
    """Read the brackets of a heading: who the case is for, by hand, what is not built yet, and what is wrong today."""
    first, *rest = (part.strip() for part in text.split(","))
    surfaces = _FOR.get(first)
    if surfaces is None:
        return None
    by_hand = False
    not_built: tuple[str, ...] = ()
    defects: dict[str, int] = {}
    for mark in rest:
        if mark == "by hand":
            by_hand = True
        elif mark in _NOT_BUILT:
            not_built = tuple(s for s in _NOT_BUILT[mark] if s in surfaces)
        elif defect := _KNOWN_DEFECT.match(mark):
            wrong_in = (defect["surface"],) if defect["surface"] else surfaces
            if any(s in defects or s not in surfaces for s in wrong_in):
                return None
            defects.update(dict.fromkeys(wrong_in, int(defect["issue"])))
        else:
            return None
    if any(s in defects for s in not_built):
        return None   # what is not built cannot be wrong yet
    return surfaces, by_hand, not_built, defects


def read_document(path: Path) -> tuple[list[Case], list[str]]:
    """The cases of one document, and every way it is written wrong."""
    group = path.stem
    cases: list[Case] = []
    problems: list[str] = []
    in_case = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        where = f"{path.relative_to(ROOT).as_posix()}:{number}"
        if line.startswith("## "):
            match = _HEADING.match(line)
            marks = _marks(match["marks"]) if match else None
            in_case = match is not None and marks is not None
            if match is None or marks is None:
                problems.append(
                    f"{where}: a case heading reads `## {group}-01: Title (app)`, with `app`, `bridge` or "
                    f"`app and bridge`, then `by hand`, `not built yet` or `known defect #582` if they apply: {line!r}"
                )
                continue
            if match["group"] != group:
                problems.append(f"{where}: {match['name']} is in {path.name}, which holds the {group} cases")
            surfaces, by_hand, not_built, defects = marks
            cases.append(Case(match["name"], group, match["title"], surfaces, by_hand, not_built, defects, (), where))
        elif in_case and (scope := _SCOPE_LINE.match(line)):
            cases[-1] = replace(cases[-1], scope_names=tuple(_SCOPE_NAME.findall(scope["names"])))
    seen: set[str] = set()
    for case in cases:
        if case.name in seen:
            problems.append(f"{case.where}: {case.name} is used twice")
        seen.add(case.name)
    return cases, problems


def _scope_page() -> Any:
    """The script that reads the scope table, and builds its page. It is loaded from its file, so it has no type."""
    spec = importlib.util.spec_from_file_location("redaction_scope_page", ROOT / "tools" / "redaction_scope_page.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look themselves up here while it loads
    spec.loader.exec_module(module)
    return module


def not_named(cases: Iterable[Case], groups: Iterable[str] = ()) -> dict[str, list[str]]:
    """What the scope table asks for and no case names: the decisions, and for each column, its rows.

    A column is checked by the cases of one group, so only those count for it. A row where the operation does nothing
    is left out, and so is a decision that only unit tests can check. With ``groups``, only their columns.
    """
    page = _scope_page()
    scope, _errors = page.parse(SCOPE_TABLE.read_text(encoding="utf-8"))
    cases, groups = list(cases), list(groups)
    missing: dict[str, list[str]] = {}
    for column, group in GROUP_OF_COLUMN.items():
        if not groups or group in groups:
            named = {name for case in cases if case.group == group for name in case.scope_names}
            missing[column] = [r.name for r in scope.rows if r.cells[column] != "—" and r.name not in named]
    if not groups:
        named = {name for case in cases for name in case.scope_names}
        missing["Decisions"] = [d.name for d in scope.made
                                if not d.text.endswith(page.FOR_UNIT_TESTS) and d.name not in named]
    return missing


def read_all() -> tuple[dict[str, Case], list[str], list[str]]:
    """Every case by name, the groups that have a document, and every problem in the documents."""
    cases: dict[str, Case] = {}
    groups: list[str] = []
    problems: list[str] = []
    for path in sorted(CASES.glob("*.md")):
        found, wrong = read_document(path)
        groups.append(path.stem)
        problems += wrong
        for case in found:
            cases.setdefault(case.name, case)
    scope, errors = _scope_page().parse(SCOPE_TABLE.read_text(encoding="utf-8"))
    problems += [f"docs/redaction-scope.md: {error}" for error in errors]
    names = {one.name for one in (*scope.rows, *scope.made)}
    for case in cases.values():
        problems += [f"{case.where}: {case.name} names `{name}`, which no row and no decision of "
                     "docs/redaction-scope.md has" for name in case.scope_names if name not in names]
    return cases, groups, problems
