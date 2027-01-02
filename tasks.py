"""Task runner for KlarPDF - ``invoke <task>`` ties the build steps into one interface.

Thin orchestration only: each task shells out to the existing authoritative scripts
(``packaging/app/build.ps1``, ``pip-compile``, ``vendor/gen-sources.py``, ``tools/audit-deps.ps1``,
``gh``), so OS-specific logic stays quarantined there (the same discipline as
``platform_integration.py`` / ``packaging/``). The step *semantics* and the *why* live in
``RELEASE.md``; this file just makes those documented steps single, discoverable commands.

    invoke --list                      # every task + its one-line description
    invoke test                        # headless suite
    invoke functional --group PAGES    # functional tests, several cases at once
    invoke functional --show           # the same, with the app's windows on screen
    invoke lint                        # Ruff and mypy, as the `lint` and `typecheck` CI jobs run them
    invoke typecheck                   # mypy alone, as Windows and as Linux
    invoke audit                       # scan the locks for known advisories
    invoke lock --package pyside6-essentials==6.11.1 # recompile the locks (Windows)
    invoke vendor                      # re-fetch wheels + regenerate vendor/wheels-sources.md (Windows)
    invoke build                       # freeze + installer + portable (Windows)
    invoke tag --version 0.9.5         # pre-flight test+audit, then tag + push -> CI draft Release
    invoke publish --version 0.9.5     # flip the CI-built draft public

Every shelled command is echoed before it runs (``echo=True``) - so for any step you can see
exactly what executes under the hood (or add ``invoke --echo`` globally).

Windows-only tasks (lock / vendor / build) fail fast off Windows: PyInstaller, Inno Setup, and the
``win_amd64`` hashed locks can't be produced elsewhere.
"""

from __future__ import annotations

import platform
import shutil
import sys
from pathlib import Path

from invoke import task

ROOT = Path(__file__).resolve().parent
IS_WIN = platform.system() == "Windows"
_BIN = ROOT / ".venv" / ("Scripts" if IS_WIN else "bin")
_VENV_PY = _BIN / ("python.exe" if IS_WIN else "python")
# Prefer the project .venv; otherwise fall back to the interpreter running invoke - so `invoke test`
# / `audit` work in WSL even if the dev venv lives elsewhere, as long as invoke is run from it (the
# intended dev-dependency model). On Windows invoke is run from .venv, so behaviour is unchanged.
PY = str(_VENV_PY) if _VENV_PY.exists() else sys.executable
PIP_COMPILE = str(_BIN / ("pip-compile.exe" if IS_WIN else "pip-compile"))
# PowerShell 7 (pwsh, matches release.yml / CI) if present, else Windows PowerShell 5.1.
POWERSHELL = shutil.which("pwsh") or "powershell"


def _windows_only(name: str) -> None:
    if not IS_WIN:
        sys.exit(f"`invoke {name}` is Windows-only (PyInstaller / Inno Setup / win_amd64 hashes).")


def _ps(script: str, args: str = "") -> str:
    return f"{POWERSHELL} -NoProfile -ExecutionPolicy Bypass -File {script} {args}".strip()


@task
def test(c):
    """Run the headless test suite (pytest, offscreen).

    No ``-rs`` needed: ``tests/conftest.py`` names every skipped test and its reason in the summary
    of *any* pytest run, so a bare ``pytest`` reports it too (M125). That is deliberate — ``-rs``
    prints `path:line`, which still sends the reader to the file, and a flag only helps the people
    who remember it.

    Split over the machine's processors (M210.1), as CI does. Each test file stays in one process,
    and a crash ends the run and names the test. To run a few files, call ``pytest`` yourself:
    starting the processes takes longer than they save.
    """
    c.run(f'"{PY}" -m pytest -n auto --dist loadfile --max-worker-restart=0', echo=True)


@task(
    iterable=["group"],
    help={
        "group": "a feature group, such as PAGES. Give it again for more. Leave it out for all of them.",
        "surface": "app or bridge, to run only that side's cases",
        "show": "show the app's windows on screen, and pause after each step to follow it",
    },
)
def functional(c, group=None, surface=None, show=False):
    """Run the functional tests (M212): KlarPDF used as a person or an agent uses it.

    Several cases run at once (M247), except with ``--show``. The report at the end gives each case's result and
    time, and lists the cases run by hand, the cases not built yet, the cases with no test, and any
    problem in the case documents. ``functional_tests/README.md`` says how to write a case.
    """
    options = " --show" if show else " -n auto --dist worksteal --max-worker-restart=0"
    options += "".join(f" --group {name}" for name in group or ())
    if surface:
        options += f" --surface {surface}"
    c.run(f'"{PY}" -m pytest functional_tests{options}', echo=True, pty=not IS_WIN)


@task
def lint(c, fix=False):
    """Run Ruff over the repository, then mypy, as the `lint` and `typecheck` CI jobs do.

    Both run from the dev venv, at the versions requirements-dev.txt pins. Any other Ruff refuses
    to start, because pyproject.toml sets `required-version`. That keeps this, an editor and CI
    giving one answer. PLAN.md §Linting, dead code and type checking says which rules are on and why.

    mypy runs as `invoke typecheck` does. Both checks always run, so one failing does not hide the
    other.

    `invoke lint --fix` also makes the changes Ruff can make safely, such as sorting imports and
    removing quotes from type hints (M171), and then reports what is left to fix by hand. mypy has
    no fixes to make.
    """
    ruff = c.run(f'"{PY}" -m ruff check{" --fix" if fix else ""} .', echo=True, warn=True)
    mypy_failed = _mypy(c)
    if ruff.failed or mypy_failed:
        sys.exit(1)


#: mypy checks the code as each platform the app runs on. It reads `if sys.platform == "win32":` as
#: true or false and skips the other branch, and a few lines of the app run on one platform only
#: (M173). `.github/workflows/test.yml` runs this task, so the list is written once.
TYPECHECK_PLATFORMS = ("win32", "linux")


def _mypy(c) -> list[str]:
    """Run mypy once per platform; return the platforms it failed as.

    Each platform keeps its own cache, because mypy throws a cache away when the platform changes.
    The first run takes about 5 seconds each. Later runs take well under one.
    """
    return [
        platform_
        for platform_ in TYPECHECK_PLATFORMS
        if c.run(
            f'"{PY}" -m mypy --platform {platform_} --cache-dir .mypy_cache/{platform_}', echo=True, warn=True
        ).failed
    ]


@task
def typecheck(c):
    """Run mypy over klarpdf/ and the app, as Windows and as Linux (M172, M173).

    `[tool.mypy]` in pyproject.toml says which files and how strictly. The `typecheck` CI job runs
    this task.
    """
    failed = _mypy(c)
    if failed:
        sys.exit(f"mypy found errors when checking as: {', '.join(failed)}")


@task
def audit(c):
    """Scan the dependency locks for known advisories.

    pip-audit is installed into a THROWAWAY venv (never the project .venv) so the scanner's own
    dependency tree can't pollute the dev env or the audited locks - matching the CI job
    (`pipx install pip-audit`) and the Windows script (`tools/audit-deps.ps1`). Needs network.
    """
    if IS_WIN:
        c.run(_ps("tools/audit-deps.ps1"), echo=True)
        return
    # Linux/WSL twin of tools/audit-deps.ps1: self-provision pip-audit in a throwaway venv.
    import tempfile

    venv = Path(tempfile.mkdtemp(prefix="klarpdf-audit-"))
    try:
        c.run(f'"{sys.executable}" -m venv "{venv}"', echo=True)
        vpy = venv / "bin" / "python"
        c.run(f'"{vpy}" -m pip install --quiet --disable-pip-version-check pip-audit', echo=True)
        # The same four locks as tools/audit-deps.ps1 and the CI job, and the same rule: audit them
        # all, then fail if any had findings. This used to skip requirements-mcp.txt and never
        # fail, so `invoke tag`, which runs this first, could not be stopped by it in WSL (M162).
        locks = ("requirements-win.txt", "requirements-dev.txt", "requirements-build-win.txt",
                 "requirements-mcp.txt")
        failed = [
            lock
            for lock in locks
            if c.run(f'"{vpy}" -m pip_audit -r {lock} --no-deps --desc', echo=True, warn=True).failed
        ]
        if failed:
            sys.exit(f"pip-audit found advisories in: {', '.join(failed)}")
    finally:
        shutil.rmtree(venv, ignore_errors=True)


@task(help={"package": "re-pin only this package, e.g. pyside6-essentials==6.11.1 (optional)"})
def lock(c, package=None):
    """Recompile the two hashed win_amd64 locks from the *.in files (Windows).

    The dev lock is deliberately NOT here - it is cross-platform and must be compiled off Windows.
    See `lock_dev`, and M137 for what a Windows compile of it does to Linux CI.
    """
    _windows_only("lock")
    up = f" --upgrade-package {package}" if package else ""
    c.run(f'"{PIP_COMPILE}" --generate-hashes{up} -o requirements-win.txt requirements.in', echo=True)
    c.run(
        f'"{PIP_COMPILE}" --generate-hashes --allow-unsafe{up} '
        "-o requirements-build-win.txt requirements-build.in",
        echo=True,
    )
    print("Ship/build locks recompiled - next: `invoke vendor` to refresh wheels + the sources record.")
    print("A runtime bump also moves requirements-dev.txt: run `invoke lock-dev` in WSL, not here.")


@task(help={"package": "re-pin only this package, e.g. pypdf==6.17.0 (optional)"})
def lock_dev(c, package=None):
    """Recompile the cross-platform dev lock (Linux/WSL - NOT Windows).

    Two flags' worth of hard-won detail, both of which a Windows run gets wrong (M137):
    `--allow-unsafe` keeps the `setuptools` pin that tests/test_mcp_packaging.py needs, and
    compiling off Windows keeps `pywin32` out - pip-tools bakes in whichever markers are true on
    the compiling interpreter, and pywin32 has no Linux wheel at all, so a Windows-compiled dev
    lock cannot be installed by Linux CI or the WSL dev venv.
    """
    if IS_WIN:
        sys.exit(
            "`invoke lock-dev` must NOT run on Windows: it would bake in `pywin32` (mcp's\n"
            "win32-marked dep, no Linux wheel), breaking `pip install -r requirements-dev.txt`\n"
            "in Linux CI and the WSL dev venv. Run it in WSL. See RELEASE.md section 1."
        )
    up = f" --upgrade-package {package}" if package else ""
    c.run(f'"{PIP_COMPILE}" --allow-unsafe{up} -o requirements-dev.txt requirements-dev.in', echo=True)


@task
def vendor(c):
    """Re-fetch win_amd64 wheels + regenerate vendor/wheels-sources.md (Windows)."""
    _windows_only("vendor")
    c.run(f'"{PY}" -m pip download -r requirements-win.txt --only-binary=:all: -d vendor/wheels', echo=True)
    c.run(
        f'"{PY}" -m pip install -r requirements-win.txt --require-hashes --ignore-installed '
        "--dry-run --report report.json",
        echo=True,
    )
    c.run(f'"{PY}" vendor/gen-sources.py', echo=True)


@task(help={"version": "installer version (defaults to klarpdf/version.py)"})
def build(c, version=None):
    """Freeze (onedir + onefile) + Inno Setup installer (Windows)."""
    _windows_only("build")
    c.run(_ps("packaging/app/build.ps1", f"-Version {version}" if version else ""), echo=True)


@task(pre=[test, audit], help={"version": "must equal klarpdf/version.py, e.g. 0.9.5"})
def tag(c, version):
    """Pre-flight (test + audit), then annotated tag + push - triggers the CI draft Release."""
    branch = c.run("git rev-parse --abbrev-ref HEAD", hide=True).stdout.strip()
    if branch != "main":
        sys.exit(f"on '{branch}', not main - tag releases from an up-to-date main (RELEASE.md sec 3).")
    import runpy

    actual = runpy.run_path(str(ROOT / "klarpdf" / "version.py"))["__version__"]
    if actual != version:
        sys.exit(f"klarpdf/version.py is {actual}, not {version} - bump it (or fix --version) first.")
    c.run(f"git tag -a v{version} -m v{version}", echo=True)
    c.run(f"git push origin v{version}", echo=True)
    print(f"Pushed v{version} - CI builds the draft; then `invoke publish --version {version}`.")


@task(help={"version": "the tag to publish, e.g. 0.9.5"})
def publish(c, version):
    """Flip the CI-built draft Release public (gh release edit --draft=false)."""
    c.run(f"gh release edit v{version} --draft=false", echo=True)


@task
def clean(c):
    """Remove local build artifacts (build/, dist/, report.json)."""
    for d in ("build", "dist"):
        shutil.rmtree(ROOT / d, ignore_errors=True)
        print(f"removed {d}/")
    (ROOT / "report.json").unlink(missing_ok=True)
    print("removed report.json")
