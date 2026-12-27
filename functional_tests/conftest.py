"""The functional test run (M212): which cases run, in what order, and the report at the end.

Run it with ``invoke functional``, or with pytest itself::

    pytest functional_tests                    # every group, the app's cases, then the bridge's
    pytest functional_tests --group PAGES      # one group; give --group again for more
    pytest functional_tests --surface bridge   # only the bridge's cases; or --surface app
    pytest functional_tests --show             # the app's windows on screen, a pause after each step

The ordinary test run never reaches this folder, and none of ``tests/conftest.py`` applies here: no
instant search, no zoom without its pause. A functional test uses KlarPDF as it ships.

Each test names its case with ``@pytest.mark.case("PAGES-03")``. The folder it is in says the
surface: ``app/`` or ``bridge/``. The report then lists, apart from the results, the cases run by a
person, the cases not built yet, the known defects, the cases with no test, and every problem in the
case documents. A problem fails the run. So does a known defect that passes, or whose issue is closed
(M226).
"""

from __future__ import annotations

import faulthandler
import hashlib
import os
import shutil
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

import pytest

from functional_tests.case_documents import GROUP_OF_COLUMN, SURFACES, not_named, read_all
from functional_tests.known_defects import check, on_github

if TYPE_CHECKING:
    from functional_tests.other_readers import Reading

_T = TypeVar("_T")

HERE = Path(__file__).resolve().parent
PDFS = HERE / "pdfs"

#: A case that runs longer than this is stuck, most often on a window nobody can see. The run then
#: stops, and prints where each thread was.
CASE_TIME_LIMIT_S = 300

#: What a case marked as a known defect came to, when it passes. It fails the run.
PASSES_NOW = "PASSES NOW"

#: With ``--show``, how long the app waits after each step, so a person can follow it.
SHOW_PAUSE_MS = 700


class _Run:
    """The run: which cases it chose, what each test did, and the report at the end.

    Registered as a plugin, so each hook below reaches what the run has collected.
    """

    def __init__(self, config: pytest.Config) -> None:
        self.cases, self.groups, self.problems = read_all()
        self.asked_groups = [g.upper() for g in config.getoption("--group")]
        self.chosen_groups = self.asked_groups or self.groups
        self.problems += [f"there is no case document for the group {g}: functional_tests/cases/{g}.md"
                          for g in self.chosen_groups if g not in self.groups]
        surface = config.getoption("--surface")
        self.surfaces: tuple[str, ...] = (surface,) if surface else SURFACES
        #: (surface, case name) of each test, by the test's id.
        self.tests: dict[str, tuple[str, str]] = {}
        #: The outcome and seconds of each test, by the test's id.
        self.results: dict[str, tuple[str, float]] = {}
        #: Seconds a surface spent before its first case, such as starting the bridge.
        self.start_up: dict[str, float] = {}
        #: Seconds each surface took in all: its cases, their fixtures and its start.
        self.spent: dict[str, float] = {}
        #: Which other PDF programs read a test's saved file, by the test's id (decision 17).
        self.read_by: dict[str, str] = {}
        #: The issues of known defects that GitHub said nothing about.
        self.not_asked: list[int] = []
        self.started = time.monotonic()

    def pytest_ignore_collect(self, collection_path: Path) -> bool | None:
        """Leave out the other surface's folder, so a bridge-only run never imports the app."""
        if collection_path.parent == HERE and collection_path.name in SURFACES:
            return collection_path.name not in self.surfaces or None
        if collection_path == PDFS:
            return True
        return None

    def pytest_collection_modifyitems(self, config: pytest.Config, items: list[pytest.Item]) -> None:
        """Tie each test to its case, keep the chosen groups, and put the app's cases first."""
        kept: list[pytest.Item] = []
        dropped: list[pytest.Item] = []
        for item in items:
            surface = _surface(item)
            marker = item.get_closest_marker("case")
            name = str(marker.args[0]) if marker and marker.args else ""
            case = self.cases.get(name)
            if case is None:
                self.problems.append(f"{item.nodeid}: names no case in functional_tests/cases/ ({name or 'no mark'})")
            elif case.by_hand:
                self.problems.append(f"{item.nodeid}: {name} is run by hand, so it has no test")
            elif surface not in case.surfaces:
                self.problems.append(f"{item.nodeid}: {name} is not a case for the {surface}")
            if case is None or case.group not in self.chosen_groups:
                dropped.append(item)
                continue
            if surface in case.not_built:
                # Only a check that fails means "not built yet". Any other error is a fault in the
                # test, or a crash, and fails the run.
                item.add_marker(pytest.mark.xfail(reason="not built yet", strict=False, raises=AssertionError))
            elif surface in case.defects:
                # The same, but one that passes fails the run too. Then the mark is out of date (M226).
                item.add_marker(pytest.mark.xfail(
                    reason=f"{name} is marked known defect #{case.defects[surface]}. If it passes, take the mark off",
                    strict=True, raises=AssertionError))
            self.tests[item.nodeid] = (surface, name)
            kept.append(item)
        if dropped:
            config.hook.pytest_deselected(items=dropped)
        kept.sort(key=lambda item: SURFACES.index(_surface(item)))  # stable: each file keeps its order
        items[:] = kept

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_protocol(self, item: pytest.Item) -> Iterator[None]:
        """Stop a stuck run: after CASE_TIME_LIMIT_S, print where each thread is and end the process."""
        faulthandler.dump_traceback_later(CASE_TIME_LIMIT_S, exit=True)
        try:
            return (yield)
        finally:
            faulthandler.cancel_dump_traceback_later()

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.nodeid not in self.tests:
            return
        surface, name = self.tests[report.nodeid]
        self.spent[surface] = self.spent.get(surface, 0.0) + report.duration
        outcome, seconds = self.results.get(report.nodeid, ("passed", 0.0))
        if report.when == "call":
            seconds += report.duration  # the case itself; what the fixtures took is in the total
        if report.when == "call" and hasattr(report, "wasxfail"):
            defect = self.cases[name].defects.get(surface)
            outcome = f"known defect #{defect}" if defect else "not built yet" if report.skipped else "passes now"
        elif report.failed and str(report.longrepr).startswith("[XPASS(strict)]"):
            outcome = PASSES_NOW
        elif report.failed:
            outcome = "FAILED" if report.when == "call" else f"ERROR ({report.when})"
        elif report.skipped and outcome == "passed":
            outcome = "skipped"
        self.results[report.nodeid] = (outcome, seconds)

    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        worker = hasattr(session.config, "workerinput")   # one of several processes, with ``-n``
        if not worker and not session.config.option.collectonly:
            closed, self.not_asked = check(
                (case.where, case.name, issue) for case in self.cases.values() if case.group in self.chosen_groups
                for issue in sorted({case.defects[s] for s in self.surfaces if s in case.defects}))
            self.problems += closed
            if self.not_asked and on_github():
                self.problems.append(f"GitHub did not say whether these issues are open: {_numbers(self.not_asked)}")
        if self.problems and session.exitstatus == 0:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED

    def pytest_terminal_summary(self, terminalreporter: pytest.TerminalReporter) -> None:
        write = terminalreporter.write_line
        chosen = [c for c in self.cases.values() if c.group in self.chosen_groups]
        terminalreporter.section("Functional tests")
        width = max((len(c.title) for c in chosen), default=20) + 22
        tested: set[tuple[str, str]] = set()
        for surface in self.surfaces:
            ids = [nodeid for nodeid, (s, _name) in self.tests.items() if s == surface]
            if not ids:
                continue
            start_up = self.start_up.get(surface, 0.0)
            write("")
            write(f"{'The app' if surface == 'app' else 'The bridge'}: {self.spent.get(surface, 0.0):.1f} s in all"
                  + (f", of which {start_up:.1f} s to start it" if start_up else ""))
            for nodeid in ids:
                name = self.tests[nodeid][1]
                tested.add((surface, name))
                outcome, seconds = self.results.get(nodeid, ("not run", 0.0))
                part = nodeid.partition("[")[2].rstrip("]")
                title = f"{self.cases[name].title}{f' [{part}]' if part else ''}"
                write(f"  {name:<10} {title:<{width}}  {outcome:<17} {seconds:6.1f} s")

        write("")

        def listed(heading: str, entries: list[str]) -> None:
            write(f"{heading}: {', '.join(entries) if entries else 'none'}")

        listed("Run by hand", [c.name for c in chosen if c.by_hand])
        listed("Not built yet", [f"{c.name} ({s})" for c in chosen for s in c.not_built if s in self.surfaces])
        listed("Passes now, though marked not built yet",
               [f"{self.tests[i][1]} ({self.tests[i][0]})" for i, (o, _s) in self.results.items()
                if o == "passes now"])
        listed("Known defects", [f"{c.name} ({s}) #{c.defects[s]}" for c in chosen for s in self.surfaces
                                 if s in c.defects])
        listed("Passes now, though marked a known defect, which fails the run",
               [f"{self.tests[i][1]} ({self.tests[i][0]})" for i, (o, _s) in self.results.items() if o == PASSES_NOW])
        if self.not_asked:
            write(f"GitHub did not say whether these issues are open: {_numbers(self.not_asked)}")
        listed("No test yet", [f"{c.name} ({s})" for c in chosen for s in self.surfaces
                               if c.runs_on(s) and (s, c.name) not in tested])
        listed("Read by other PDF programs", [f"{self.tests[i][1]} ({self.tests[i][0]}): {programs}"
                                              for i, programs in self.read_by.items()])
        self._write_what_no_case_names(write)
        if self.problems:
            write("Problems, which fail the run:", red=True)
            for problem in self.problems:
                write(f"  {problem}", red=True)
        else:
            write("Problems in the case documents and tests: none")
        outcomes = [o.partition(" #")[0] for o, _s in self.results.values()]   # without the number of a defect's issue
        counts = ", ".join(f"{outcomes.count(o)} {o}" for o in dict.fromkeys(outcomes))
        write(f"{len(outcomes)} tests: {counts or 'none run'}. {time.monotonic() - self.started:.1f} s in all.")

    def _write_what_no_case_names(self, write: Callable[[str], None]) -> None:
        """The rows and decisions of the scope table that have no case yet. It does not fail the run (M229)."""
        missing = {what: names for what, names in not_named(self.cases.values(), self.asked_groups).items() if names}
        if missing:
            write("In the scope table, and named by no case:")
        for what, names in missing.items():
            group = GROUP_OF_COLUMN.get(what)
            write(f"  {what}{f', for {group} cases' if group else ''}: {', '.join(names)}")


def _numbers(issues: Sequence[int]) -> str:
    return ", ".join(f"#{issue}" for issue in issues)


_PLUGIN = "klarpdf-functional-run"


def pytest_addoption(parser: pytest.Parser) -> None:
    options = parser.getgroup("functional", "KlarPDF's functional tests")
    options.addoption("--group", action="append", default=[], metavar="GROUP",
                      help="run only this feature group, such as PAGES. Give it again for more.")
    options.addoption("--surface", choices=SURFACES, default=None,
                      help="run only the app's cases, or only the bridge's.")
    options.addoption("--show", action="store_true", default=False,
                      help="show the app's windows on screen, and pause after each step to follow it.")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "case(name): the case in functional_tests/cases/ this test runs")
    # Where Qt draws the app's windows. It is read when the app starts, after this. Off screen, unless
    # the run is asked to show them: then on the system's own display.
    if not config.getoption("--show"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    elif os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        del os.environ["QT_QPA_PLATFORM"]
    config.pluginmanager.register(_Run(config), _PLUGIN)


def _surface(item: pytest.Item) -> str:
    return Path(item.path).relative_to(HERE).parts[0]


def note_start_up(config: pytest.Config, surface: str, seconds: float) -> None:
    """Record time a surface spent before its first case, such as starting the bridge."""
    run = config.pluginmanager.get_plugin(_PLUGIN)
    run.start_up[surface] = run.start_up.get(surface, 0.0) + seconds


# ---- what both surfaces' tests use ------------------------------------------------------------


@pytest.fixture
def copy_pdf(tmp_path: Path) -> Callable[..., Path]:
    """Copy a test PDF to the case's own folder, and give its path. A run never changes the originals.

    ``copy_pdf("six-pages.pdf")``, or ``copy_pdf("six-pages.pdf", as_name="other.pdf")``.
    """

    def copy(name: str, as_name: str | None = None) -> Path:
        target = tmp_path / (as_name or name)
        shutil.copyfile(PDFS / name, target)
        return target

    return copy


@pytest.fixture
def other_programs(request: pytest.FixtureRequest) -> Callable[[Path], list[Reading]]:
    """Read a saved file with the other PDF programs installed here: pypdf always, and Poppler where
    it is installed (decision 17). The report says which read each case, so a missing Poppler shows.
    """
    from functional_tests import other_readers

    run = request.config.pluginmanager.get_plugin(_PLUGIN)

    def read(path: Path) -> list[Reading]:
        readings = [other_readers.pypdf(path)]
        if other_readers.poppler_installed():
            readings.append(other_readers.poppler(path))
            run.read_by[request.node.nodeid] = "pypdf and Poppler"
        else:
            run.read_by[request.node.nodeid] = "pypdf only, as Poppler is not installed here"
        return readings

    return read


def only(found: Sequence[_T], what: str) -> _T:
    """The one thing in ``found``. Fails the case, saying how many there are, if it is not one."""
    assert len(found) == 1, f"there are {len(found)} of these, not one: {what}"
    return found[0]


def fingerprint(path: Path) -> str:
    """A file's checksum, to show it did not change."""
    return hashlib.sha256(path.read_bytes()).hexdigest()
