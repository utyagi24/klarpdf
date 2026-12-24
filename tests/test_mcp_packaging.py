"""M42 — the packaging invariants, which are exactly the things that rot silently.

None of this is exercised by using the app or the bridge, so nothing notices when it drifts: a tool
added without a manifest entry, a lock recompiled without regenerating the bundle's pyproject, an
audit step that quietly stops covering a lock, a hashed line creeping into a lock that has to stay
cross-platform. Each of those is one commit away and none of them fails a normal test run — so they
are asserted here instead.

Deliberately no network and no `npx`: these read committed files, or build the PyPI packages with
setuptools, which downloads nothing. Actually packing a `.mcpb` needs the Node CLI and is a release
step, not a test; staging its folder is not.
"""

from __future__ import annotations

import ast
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "requirements-mcp.txt"
MANIFEST = ROOT / "packaging" / "mcp" / "mcpb" / "manifest.json"
BUNDLE_PYPROJECT = ROOT / "packaging" / "mcp" / "mcpb" / "pyproject.toml"
BUNDLE_UV_LOCK = ROOT / "packaging" / "mcp" / "mcpb" / "uv.lock"
PROJECT_PYPROJECT = ROOT / "pyproject.toml"
AUDIT_WORKFLOW = ROOT / ".github" / "workflows" / "audit.yml"
AUDIT_SCRIPT = ROOT / "tools" / "audit-deps.ps1"
MCP_JSON = ROOT / ".mcp.json"


def _build_module():
    """Load `packaging/mcp/mcpb/build_mcpb.py` **by path**, not by import.

    `import packaging.mcpb.build_mcpb` does not work, and the reason is worth knowing because it is
    the same trap that renamed `mcp/` to `mcp_bridge/`: `packaging` is also a real PyPI package
    (pytest depends on it), and a regular installed package beats this repo's `__init__.py`-less
    directory of the same name. Here it is harmless — nothing imports `packaging/` at runtime, it
    holds build inputs — so the fix is to load the file directly rather than to rename anything.
    """
    import importlib.util

    path = ROOT / "packaging" / "mcp" / "mcpb" / "build_mcpb.py"
    spec = importlib.util.spec_from_file_location("_klarpdf_build_mcpb", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def build_mcpb():
    return _build_module()


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def built_manifest(build_mcpb) -> dict:
    """The manifest the bundle carries: the committed copy with its text filled in (M179.3)."""
    from klarpdf.version import __version__

    return build_mcpb.render_manifest(__version__)


@pytest.fixture(scope="module")
def tool_names() -> set[str]:
    from klarpdf.mcp_bridge.server import server

    return {tool.name for tool in asyncio.run(server.list_tools())}


# ---- the lock -------------------------------------------------------------------


def test_the_mcp_lock_is_cross_platform_and_unhashed():
    """The constraint PLAN.md flags as expensive to discover late: a hashed or platform-marked lock
    makes the bridge accidentally Windows-only, which defeats its entire audience."""
    text = LOCK.read_text(encoding="utf-8")
    assert "--hash" not in text, "a hashed lock is per-platform; --require-hashes fails elsewhere"
    assert "sys_platform" not in text and "platform_system" not in text
    assert "win32" not in text


def test_every_line_in_the_mcp_lock_is_an_exact_pin():
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        assert "==" in stripped, f"not an exact pin: {stripped!r}"


def test_the_gui_ship_lock_does_not_carry_the_mcp_sdk():
    """The headline promise of "separate optional component": the installer's audit surface, size
    and offline lock are untouched by any of this.

    ``cryptography`` was on this list until M202.2. The core now uses it to write new limits into
    an AES-256 file (the owner, 2026-12-06), so it is the core's, declared in
    ``requirements-core.in`` like PyMuPDF. ``pyjwt``, which only the SDK brings, takes its place."""
    ship = (ROOT / "requirements-win.txt").read_text(encoding="utf-8").lower()
    for package in ("mcp==", "mcp-types", "starlette", "uvicorn", "pydantic", "pyjwt"):
        assert package not in ship, f"{package} leaked into the shipped Windows lock"


def test_requirements_in_does_not_carry_the_mcp_sdk():
    """Read the *requirements*, not the prose. This asserted over the whole file — comments
    included — so writing the word "MCP" in a comment failed it, which is what happened the moment
    a security bump explained in-file that the bridge was unaffected because it ships no pypdf.
    A file that documents why the SDK is absent is evidence for this invariant, not against it."""
    requirements = [
        line.split("#")[0].strip()
        for line in (ROOT / "requirements.in").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    for requirement in requirements:
        assert not re.match(r"mcp\b", requirement, re.IGNORECASE), f"the MCP SDK leaked in: {requirement!r}"


# ---- the audit steps ------------------------------------------------------------


def test_ci_audits_the_mcp_lock():
    assert "requirements-mcp.txt" in AUDIT_WORKFLOW.read_text(encoding="utf-8")


def test_the_local_audit_twin_covers_the_same_locks():
    """`tools/audit-deps.ps1` is documented as the offline twin of the CI job. A twin that audits a
    different set of locks is worse than no twin, because it reports clean over a gap."""
    ci = AUDIT_WORKFLOW.read_text(encoding="utf-8")
    script = AUDIT_SCRIPT.read_text(encoding="utf-8")
    locks = set(re.findall(r"requirements[\w-]*\.txt", ci))
    for lock in locks:
        assert lock in script, f"{lock} is audited in CI but not by tools/audit-deps.ps1"


# ---- the entry point --------------------------------------------------------------


def test_the_console_script_points_at_something_that_exists():
    text = PROJECT_PYPROJECT.read_text(encoding="utf-8")
    assert 'klarpdf-mcp = "klarpdf.mcp_bridge.server:main"' in text

    from klarpdf.mcp_bridge.server import main

    assert callable(main)


def test_the_built_metadata_declares_dependencies():
    """The bug this exists for: `pyproject.toml` had no `dependencies`, so the built metadata
    carried **zero `Requires-Dist`** and the documented `pipx install .` produced a `klarpdf-mcp`
    that died on `import mcp`. Found by hand; nothing in CI noticed, because every other test ran
    against a working tree where the imports resolve anyway.

    Builds the real metadata through the declared backend rather than re-parsing the TOML, so it
    checks what a *user's installer* would see. No network: the backend is called directly, which
    skips build isolation.
    """
    import tempfile

    pytest.importorskip("setuptools", reason="build backend; not in the bridge's runtime lock")

    from setuptools.build_meta import prepare_metadata_for_build_wheel

    cwd = os.getcwd()
    out = tempfile.mkdtemp()
    try:
        os.chdir(ROOT)
        dist_info = prepare_metadata_for_build_wheel(out)
    finally:
        os.chdir(cwd)

    metadata = (Path(out) / dist_info / "METADATA").read_text(encoding="utf-8")
    requires = [
        line.split(":", 1)[1].strip()
        for line in metadata.splitlines()
        if line.startswith("Requires-Dist")
    ]
    assert requires, "no Requires-Dist — `pipx install .` would install a script with no deps"
    joined = " ".join(requires).lower()
    assert "mcp" in joined and "pymupdf" in joined

    entry_points = (Path(out) / dist_info / "entry_points.txt").read_text(encoding="utf-8")
    assert "klarpdf-mcp" in entry_points


def _requirements(text: str, base: Path | None = None) -> dict[str, tuple[str, str]]:
    """`{name: (operator, version)}` from a requirements-style block, ignoring comments.

    Follows `-r other.in` includes when `base` is given, because that is how the inputs are now
    written: PyMuPDF lives in `requirements-core.in` and both `requirements.in` and
    `requirements-mcp.in` pull it in from there (M115), so a parser that stopped at the top level
    would report the shared engine as declared by nobody.

    Every requirement line counts, whatever its operator. A bare name comes back as `("", "")`. A
    line with two operators, such as `mcp>=2,<3`, keeps the first. Until M156 only `==` and `>=`
    lines were read. That also skipped every line with extras, such as `pyjwt[crypto]==2.13.0` in
    the bridge's lock. `tests/test_pypdf_is_dev_only.py` asks whether a name is required at all, so
    it needs every line.
    """
    out = {}
    for raw in text.splitlines():
        line = raw.split("#")[0].strip().strip('",')
        if not line:
            continue
        include = re.match(r"^-r\s+(\S+)$", line)
        if include and base is not None:
            nested = base.parent / include.group(1)
            if nested.exists():
                out.update(_requirements(nested.read_text("utf-8"), nested))
            continue
        m = re.match(
            r"^([A-Za-z0-9][A-Za-z0-9_.\-]*)\s*(?:\[[^\]]*\])?\s*"
            r"(?:(===|==|~=|!=|>=|<=|>|<)\s*([^,;\s]+))?\s*(?:$|[,;@])",
            line,
        )
        if m:
            out[m.group(1).lower()] = (m.group(2) or "", m.group(3) or "")
    return out


def _input(name: str) -> dict[str, tuple[str, str]]:
    """Parse one `.in` file, following its `-r` includes."""
    path = ROOT / name
    return _requirements(path.read_text("utf-8"), path)


def _version(v: str) -> tuple:
    return tuple(int(p) if p.isdigit() else 0 for p in v.split("."))


def test_the_declared_dependencies_cover_the_locks_direct_inputs():
    """Every package `requirements-mcp.in` names directly must appear in `pyproject.toml`, pinned
    at the version the lock compiled.

    **This comparison has now changed twice, each time because the two files stopped being the same
    kind of thing, and the history is the point.** It began as string equality, valid only while
    both sides were floors. M115 made it a superset-plus-floor check, because `pyproject.toml` said
    what the code needs to work while `requirements-mcp.in` said the exact set we audit. M135
    changed the kind again: the published metadata now carries the **whole transitive set as `==`
    pins**, because it is an application's metadata rather than a library's (`PLAN.md` §M133–M136,
    decision 2). So `pyproject` is legitimately much larger than the `.in` — 29 against 2 — and
    equality would fail for the right reasons.

    What still has to hold is *direction*: nothing the bridge declares as a direct dependency may go
    missing from what a `pip install` resolves. The stronger statement — that the pinned set equals
    the compiled lock exactly — is `tests/test_pypi_metadata.py`, over built metadata rather than a
    TOML read.
    """
    declared_block = re.search(
        r"dependencies = \[(.*?)\n\]", PROJECT_PYPROJECT.read_text("utf-8"), re.S
    )
    declared = _requirements(declared_block.group(1))
    wanted = _input("requirements-mcp.in")

    missing = sorted(set(wanted) - set(declared))
    assert not missing, (
        f"requirements-mcp.in names {missing}, which pyproject.toml does not declare — a "
        f"`pip install klarpdf` would not install them. Regenerate: "
        f"python packaging/mcp/pypi/sync_pins.py"
    )
    for name, (op, version) in wanted.items():
        if op == "==":
            declared_op, declared_version = declared[name]
            assert (declared_op, declared_version) == ("==", version), (
                f"{name}: requirements-mcp.in pins {version} but pyproject declares "
                f"{declared_op}{declared_version}"
            )


def _app_lock() -> dict[str, tuple[str, str]]:
    """The shipped app's pins, with the hashed lock's `\\` continuations stripped."""
    return _requirements(
        "\n".join(
            line.split("\\")[0]
            for line in (ROOT / "requirements-win.txt").read_text("utf-8").splitlines()
        )
    )


def test_the_bridge_and_the_app_never_ship_different_versions_of_a_shared_library():
    """**Every** package both locks carry must be at the same version — not just PyMuPDF (M115).

    PyMuPDF is the one that bit us, because it *is* the PDF engine: `model/` hands it every read and
    write both surfaces make, so two versions can write different bytes for the same edit. The app
    shipped 1.27.2.3 while the bridge's lock said 1.28.2 for three months. But the defect is the
    *shape*, not the package, so this asserts the general invariant — a library shared by both
    surfaces cannot be at two versions, whichever one somebody adds next.

    Deliberately compares the **locks**, not the inputs: an input can say anything, the lock is what
    is installed. `requirements-dev.txt` is not a third party to this — CI installs it and it tracks
    the app, which is precisely why the bridge's real lock went three months without being run.
    """
    app, bridge = _app_lock(), _requirements(LOCK.read_text("utf-8"))
    shared = sorted(set(app) & set(bridge))
    assert shared, "expected at least PyMuPDF in common; did a lock stop parsing?"
    mismatched = {
        name: (app[name][1], bridge[name][1]) for name in shared if app[name][1] != bridge[name][1]
    }
    assert not mismatched, (
        "the app and the bridge would install different versions of a shared library "
        f"(app, bridge): {mismatched} — bump both together, never one"
    )



def test_the_bridge_is_tested_on_the_versions_it_ships():
    """Every package the bridge's lock shares with the dev lock must be at the same version (M159).

    The test above compares the bridge with the *shipped app*. This one compares it with
    `requirements-dev.txt`, which CI's `pytest` and `windows` jobs install to run
    `tests/test_mcp_*.py`. A version that differs there means those runs test the bridge on a
    dependency its users never get. The `bridge` jobs install the bridge's own lock and would still
    cover it, but nothing kept the two lists in step. `typing-inspection` sat at 0.4.3 in the dev
    lock and 0.4.4 in the bridge's for seven weeks. Both locks were first compiled on 2026-08-12,
    hours either side of the 0.4.4 release, and `pip-compile` keeps a pin that still satisfies, so
    every later recompile left both versions where they were.

    The two locks are compiled separately and by hand, and `RELEASE.md` §2 bumps them one at a time,
    so a one-sided bump is easy to make. This turns it into a failure that names the package.
    """
    dev = _requirements((ROOT / "requirements-dev.txt").read_text("utf-8"))
    bridge = _requirements(LOCK.read_text("utf-8"))
    missing = sorted(set(bridge) - set(dev))
    assert not missing, (
        f"the dev lock does not carry {missing}, so CI's pytest job cannot import the bridge"
    )
    mismatched = {
        name: (dev[name][1], bridge[name][1]) for name in bridge if dev[name][1] != bridge[name][1]
    }
    assert not mismatched, (
        "the dev lock and the bridge's lock pin different versions (dev, bridge): "
        f"{mismatched} - move the dev lock with `invoke lock-dev --package <name>==<version>` in WSL"
    )

def test_a_library_the_app_also_ships_is_pinned_in_the_bridge_input_not_floored():
    """The root cause, asserted directly: a **floor** cannot hold two locks together.

    Both inputs asked for `PyMuPDF>=1.25.5` and `pip-compile` resolves `>=` to whatever was newest
    on the day it ran — so the same line produced 1.27.2.3 for the app and 1.28.2 for the bridge
    (M115). The version test above catches the drift once it has happened; this one catches the
    construction that allows it, which is the part that silently re-arms after any recompile.

    Only packages the *app also ships* are constrained. Everything else in the bridge's input is
    free to float — `mcp>=2,<3` is not shared with anything and stays a range.
    """
    app = _app_lock()
    declared = _input("requirements-mcp.in")
    floored = {
        name: f"{op}{version}" for name, (op, version) in declared.items()
        if name in app and op != "=="
    }
    assert not floored, (
        f"shared with the shipped app but not pinned in requirements-mcp.in: {floored} — "
        "a floor lets pip-compile resolve the two locks to different versions"
    )


def test_nothing_tells_a_user_to_run_the_module_form():
    """`python -m mcp_bridge` only works when the CWD *is* the repo — `-m` puts the working
    directory on `sys.path`, never the interpreter's location — and a client launches its servers
    from its own directory. Both the checked-in `.mcp.json` and the README said to use it, and it
    failed for exactly that reason the first time anyone ran it from a real folder of PDFs.

    `mcp_bridge/__main__.py` stays (it is a genuine convenience *inside* a checkout); what must not
    come back is documenting it as the way to wire up a client.
    """
    config = json.loads(MCP_JSON.read_text(encoding="utf-8"))
    assert config["mcpServers"]["klarpdf"]["command"] == "klarpdf-mcp"
    assert "args" not in config["mcpServers"]["klarpdf"]

    for doc in (ROOT / "klarpdf" / "mcp_bridge" / "README.md", ROOT / "README.md"):
        for line in doc.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if "python -m mcp_bridge" not in stripped:
                continue
            # Allowed only where the text is warning against it, not prescribing it.
            assert any(
                word in stripped for word in ("not", "fails", "only works", "must")
            ), f"{doc.name} prescribes `python -m mcp_bridge`: {stripped!r}"


def test_an_install_carries_the_core_but_not_the_gui():
    """The quarantined seam as a package boundary — `pip install` for the bridge pulls no PySide6."""
    text = PROJECT_PYPROJECT.read_text(encoding="utf-8")
    packages = re.search(r"packages\s*=\s*\[([^\]]+)\]", text).group(1)
    assert "mcp_bridge" in packages and "model" in packages and "util" in packages
    for gui in ("viewer", "organize", "ui", "store"):
        assert f'"{gui}"' not in packages, f"{gui} would drag Qt into a bridge install"


def _imports(path: Path) -> list[tuple[str, int]]:
    """Every absolute import in the file at `path`, as `(module, line)`.

    Every import statement counts, including one inside a function, since that is where a lazy
    import hides. The file is parsed from its bytes, the way Python reads it. Read as text, a file
    that starts with a byte-order mark fails to parse, although Python runs it. Some Windows editors
    write that mark. `tests/test_pypdf_is_dev_only.py` uses this too.
    """
    found = []
    for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
        if isinstance(node, ast.Import):
            found += [(alias.name, node.lineno) for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append((node.module, node.lineno))
    return found


def test_nothing_in_the_package_imports_qt():
    """The wheel and the `.mcpb` both ship `klarpdf/` whole, and neither installs PySide6, so a module
    in it that imports Qt would reach bridge users unable to load (M147).

    Until M147 one did: `model/edit_commands.py`, the app's undo commands. The two packages handled it
    differently: the bundle deleted it by name, and the wheel shipped it with a comment saying so. It
    now lives outside `klarpdf/`, beside `main_window.py`, so the package is Qt-free by what is in it
    rather than by a list of exceptions. Every import counts, including one inside a function, since
    that is where a lazy import hides.
    """
    offenders = [
        f"{path.relative_to(ROOT).as_posix()}:{line}"
        for path in sorted((ROOT / "klarpdf").rglob("*.py"))
        for module, line in _imports(path)
        if module.split(".")[0] in ("PySide6", "shiboken6")
    ]
    assert offenders == [], f"Qt imported inside klarpdf/, which the bridge ships: {offenders}"


# ---- the bridge's text files (M179) ---------------------------------------------------

TEXT = ROOT / "klarpdf" / "mcp_bridge" / "text"


def _text_files() -> set[str]:
    """Every file under `klarpdf/mcp_bridge/text/`, as its path inside the package."""
    found = {path.relative_to(ROOT).as_posix() for path in TEXT.rglob("*") if path.is_file()}
    assert len(found) >= 23, "the check found too few files, so it is not reading the folder"
    return found


def _backend(call: str, source: Path, out: Path) -> Path:
    """Run one of setuptools' build hooks on ``source`` and return the file it wrote into ``out``.

    In a child process with ``source`` as its folder, as a build front-end runs the backend, so
    the two builds share no state with each other or with the test run. Without build isolation,
    so nothing is downloaded: setuptools is in the dev lock for this reason.
    """
    script = f"import sys; from setuptools import build_meta; print(build_meta.{call}(sys.argv[1]))"
    done = subprocess.run(
        [sys.executable, "-c", script, str(out)],
        cwd=source, capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    return out / done.stdout.strip().splitlines()[-1]


@pytest.fixture(scope="module")
def released(tmp_path_factory) -> tuple[Path, Path]:
    """The source package and the wheel, built the way the release builds them.

    `python -m build` (`.github/workflows/publish-pypi.yml`) builds the source package from the
    checkout, then the wheel **from the unpacked source package**. So a file the source package
    leaves out is missing from the wheel too, even when the checkout has it.

    **It builds from a clean copy, not from the checkout.** A build leaves `klarpdf.egg-info/` in
    the folder it ran in, and the next build reads that folder's file list and ships what it names.
    So in a checkout that was built once with the package data listed, the files keep shipping after
    the line is deleted, and this test passed with the line gone. CI's fresh checkout has no such
    folder. The copy holds `klarpdf/` and the files at the top of the repository, which is all a
    build reads.
    """
    pytest.importorskip("setuptools", reason="build backend; not in the bridge's runtime lock")
    source = tmp_path_factory.mktemp("checkout")
    for path in ROOT.iterdir():
        if path.is_file():
            shutil.copy2(path, source / path.name)
    shutil.copytree(
        ROOT / "klarpdf", source / "klarpdf", ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    out = tmp_path_factory.mktemp("dist")
    sdist = _backend("build_sdist", source, out)
    unpacked = tmp_path_factory.mktemp("unpacked")
    with tarfile.open(sdist) as archive:
        archive.extractall(unpacked, filter="data")
    wheel = _backend("build_wheel", next(unpacked.iterdir()), out)
    return sdist, wheel


def test_both_pypi_packages_carry_every_text_file(released):
    """A file added under `klarpdf/` that is not Python is left out of both packages unless
    `pyproject.toml` lists it as package data. Without its files the installed bridge cannot start."""
    sdist, wheel = released
    with tarfile.open(sdist) as archive:
        in_sdist = {name.split("/", 1)[1] for name in archive.getnames() if "/" in name}
    with zipfile.ZipFile(wheel) as archive:
        in_wheel = set(archive.namelist())
    expected = _text_files()
    assert expected - in_sdist == set(), "missing from the source package"
    assert expected - in_wheel == set(), "missing from the wheel"


def test_the_installed_bridge_reads_its_text_from_outside_the_checkout(released, tmp_path):
    """The wheel's own files, not the checkout's, give the description and the page an agent gets.

    The wheel is unpacked into a folder, which is what installing a pure-Python wheel does. The
    child runs from outside the checkout with `-P`, so the checkout is not on its path. The folder
    is first on `PYTHONPATH`, so `klarpdf` is found there before any copy the environment adds,
    such as the dev environment's editable install, which points at the checkout. The last assert
    checks where it came from.

    Not `-S` as well. It would keep that editable install out, but on Windows it also stops
    `pywin32` from adding its folders to the path, and the MCP library imports `pywintypes` there.
    The first CI run of this test failed that way, on the `windows` job only.
    """
    _, wheel = released
    installed = tmp_path / "installed"
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(installed)
    script = (
        "import asyncio, json, klarpdf\n"
        "from klarpdf.mcp_bridge.server import server\n"
        "tools = {t.name: t.description for t in asyncio.run(server.list_tools())}\n"
        "page = asyncio.run(server.read_resource('klarpdf://docs/search'))[0].content\n"
        "print(json.dumps({'file': klarpdf.__file__, 'merge': tools['merge'], 'page': page}))\n"
    )
    done = subprocess.run(
        [sys.executable, "-P", "-c", script],
        cwd=tmp_path, capture_output=True, text=True, check=False,
        env={**os.environ, "PYTHONPATH": str(installed)},
    )
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)

    from klarpdf.mcp_bridge.server import server

    assert Path(got["file"]).is_relative_to(installed), f"read the checkout, not the wheel: {got['file']}"
    descriptions = {t.name: t.description for t in asyncio.run(server.list_tools())}
    assert got["merge"] == descriptions["merge"]
    assert got["page"] == asyncio.run(server.read_resource("klarpdf://docs/search"))[0].content


# ---- the .mcpb bundle ---------------------------------------------------------------


def test_the_manifest_validates_against_the_schema_we_can_check_offline(manifest):
    """`mcpb validate` needs Node, so the parts that can be checked here are checked here."""
    assert manifest["manifest_version"] in {"0.1", "0.2", "0.3"}
    assert manifest["name"] == "klarpdf"
    assert manifest["server"]["type"] in {"python", "node", "binary"}


def test_the_bundle_launches_through_uv(manifest):
    """PLAN.md specified `server.type = "uv"`; that type does not exist in the MCPB schema (see
    packaging/mcp/mcpb/build_mcpb.py). The behaviour survives because the *command* is uv — if that
    ever changes back to a bare interpreter, the bundle silently starts needing vendored deps it is
    forbidden from shipping."""
    config = manifest["server"]["mcp_config"]
    assert config["command"] == "uv"
    assert "--directory" in config["args"]


def test_the_manifest_lists_every_tool_the_server_registers(built_manifest, tool_names):
    """The listing Desktop shows a user before they install. A tool added without a manifest entry
    is invisible there — and this is the only thing that would notice."""
    listed = {tool["name"] for tool in built_manifest["tools"]}
    assert listed == tool_names, f"manifest/server drift: {listed ^ tool_names}"


def test_the_built_manifest_takes_its_text_from_the_text_files(built_manifest):
    """M179.3 — what Claude Desktop shows comes from the same files as what agents get. Each
    tool's summary is its file's `# Summary`, and the bridge's two descriptions are in `server.md`."""
    from klarpdf.mcp_bridge.text_files import server_text, tool_texts

    desktop = server_text()
    assert built_manifest["description"] == desktop.desktop_description
    assert built_manifest["long_description"] == desktop.desktop_long_description
    for tool in built_manifest["tools"]:
        assert tool["description"] == tool_texts()[tool["name"]].summary, tool["name"]


def test_the_committed_manifest_holds_no_text_the_files_hold(manifest):
    """One place for each text. The build fills these in; a copy left here would be overwritten at
    build time, and a reviewer would read the wrong one."""
    assert not {"description", "long_description"} & set(manifest)
    assert [tool for tool in manifest["tools"] if set(tool) != {"name"}] == []


@pytest.mark.parametrize(
    ("change", "says"),
    [
        (lambda tools: tools + [{"name": "merge_all"}], "lists tools that have no file"),
        (lambda tools: [tool for tool in tools if tool["name"] != "merge"],
         "does not list these tools, so Claude Desktop would not show them: merge"),
    ],
    ids=["no-file", "not-listed"],
)
def test_the_build_refuses_a_manifest_out_of_step_with_the_files(
    build_mcpb, manifest, tmp_path, monkeypatch, change, says
):
    """The release builds the bundle on its own, so the build checks this too, not only the test
    above."""
    changed = tmp_path / "manifest.json"
    changed.write_text(json.dumps({**manifest, "tools": change(manifest["tools"])}), encoding="utf-8")
    monkeypatch.setattr(build_mcpb, "MANIFEST", changed)
    with pytest.raises(SystemExit, match=says):
        build_mcpb.render_manifest("0.0.0")


def test_the_manifest_version_tracks_the_app_version(manifest):
    from klarpdf.version import __version__

    assert manifest["version"] == __version__


def test_the_bundle_pyproject_is_in_step_with_the_lock(build_mcpb):
    """It is generated from requirements-mcp.txt. Recompiling the lock without re-running the build
    script would ship a bundle that installs different versions from the ones we audited."""
    expected = build_mcpb.render_pyproject(build_mcpb.read_version(), build_mcpb.read_pins())
    assert BUNDLE_PYPROJECT.read_text(encoding="utf-8") == expected, (
        "packaging/mcp/mcpb/pyproject.toml is stale — run: python packaging/mcp/mcpb/build_mcpb.py --validate"
    )


def test_the_bundle_pins_the_whole_transitive_set():
    """Floors would let two users installing a month apart get different transitive sets — the
    reason PLAN.md requires `==` here even though everything else installs from a lock."""
    text = BUNDLE_PYPROJECT.read_text(encoding="utf-8")
    # Stop at the closing bracket on its own line: an entry can contain one (`pyjwt[crypto]==…`),
    # so a lazy `(.*?)\]` truncates the list at the first extra and silently under-counts.
    deps = re.search(r"dependencies = \[\n(.*?)\n\]", text, re.S).group(1)
    pins = re.findall(r'"([^"]+)"', deps)
    assert len(pins) >= 25, f"only {len(pins)} pins — the transitive set is ~29"
    for pin in pins:
        assert "==" in pin, f"{pin} is not an exact pin"


def test_the_bundle_never_ships_a_vendored_environment(build_mcpb):
    """`server/lib/` and `server/venv/` are forbidden by the format for this bundle, because MCPB
    cannot portably vendor the compiled dependencies we have (PyMuPDF is C, pydantic is Rust)."""
    assert "lib" not in build_mcpb.PAYLOAD_PACKAGES
    assert "venv" not in build_mcpb.PAYLOAD_PACKAGES


def _lock_versions(text: str) -> dict[str, str]:
    """`{name: version}` for every `[[package]]` block in a `uv.lock`."""
    found = {}
    for block in text.split("[[package]]")[1:]:
        name = re.search(r'^\s*name = "([^"]+)"', block, re.M)
        version = re.search(r'^version = "([^"]+)"', block, re.M)
        if name and version:
            found[name.group(1).lower().replace("_", "-")] = version.group(1)
    return found


def test_the_bundle_ships_its_lock(build_mcpb, tmp_path):
    """M129 — the `.mcpb` must carry `uv.lock`, because that is what makes the install hash-verified.

    `uv run --directory` **honours a committed lock** — measured by shipping one with `colorama`
    pinned a version back and watching that older version install where a fresh resolve picks the
    newer one. Without this file the bundle carries pins only, `uv` writes its own lock on the user's
    machine, and the hashes attest to whatever PyPI served then rather than to anything we audited.

    Before M129 `stage()` copied the packages, `version.py` and `pyproject.toml` and stopped, while
    `RELEASE.md` told a reader to run `uv lock` and rebuild "so the lock travels inside the bundle".
    It did not travel, and the person checking whether locks are honoured would have installed a
    bundle with no lock in it and recorded the wrong answer.
    """
    staged = build_mcpb.stage(tmp_path / "stage", "0.0.0", ["mcp==1.0.0"])
    shipped = staged / "server" / "uv.lock"

    assert shipped.exists(), "the bundle must ship uv.lock — see M129"
    assert shipped.read_bytes() == BUNDLE_UV_LOCK.read_bytes(), "shipped lock differs from committed"
    assert "sha256" in shipped.read_text(encoding="utf-8"), "a lock without hashes buys nothing"


def test_the_bundle_carries_every_text_file(build_mcpb, tmp_path):
    """M179 — the bridge cannot start without its text, and the bundle has two ways to lose it.

    `stage()` copies `klarpdf/` but drops every file called `README.md`, so no text file may have
    that name. And Claude Desktop runs the bundle through `uv run`, which installs the staged folder
    with the bundle's own generated `pyproject.toml`. If that file did not list the text as package
    data, an install from a wheel would leave it out, so the wheel is built here too.
    """
    pytest.importorskip("setuptools", reason="build backend; not in the bridge's runtime lock")
    staged = build_mcpb.stage(tmp_path / "stage", "0.0.0", ["mcp==1.0.0"]) / "server"
    in_stage = {path.relative_to(staged).as_posix() for path in staged.rglob("*") if path.is_file()}
    expected = _text_files()
    assert expected - in_stage == set(), "missing from the staged bundle"

    wheel = _backend("build_wheel", staged, tmp_path)
    with zipfile.ZipFile(wheel) as archive:
        assert expected - set(archive.namelist()) == set(), "missing from a wheel of the bundle"


def test_the_committed_lock_is_in_step_with_the_generated_pyproject():
    """A stale lock ships silently, and it is the lock — not the pins — that now decides the install.

    `pyproject.toml` is regenerated from `requirements-mcp.txt` on every build, but `uv.lock` is
    refreshed only when someone runs `uv lock`. So a dependency bump that skips that step leaves a
    lock pinning the previous version, and since M129 that lock is what a Desktop install obeys.
    Regenerate with: `cd packaging/mcp/mcpb && uv lock`.

    The bundle's **own** version is compared too (M144). A release bump regenerates the pyproject
    and changes no pin, so a check over the pins alone passed while v0.19.0 shipped a lock still
    recording `klarpdf-mcp 0.18.0` — which `uv lock --check` calls stale, so the install re-locks on
    the user's machine instead of obeying the file.
    """
    pyproject = BUNDLE_PYPROJECT.read_text(encoding="utf-8")
    locked = _lock_versions(BUNDLE_UV_LOCK.read_text(encoding="utf-8"))
    declared = re.findall(r'"([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?==([^"]+)"', pyproject)
    assert declared, "no pins found in the generated pyproject"
    project = re.search(r'^name = "([^"]+)"\nversion = "([^"]+)"', pyproject, re.M)
    assert project, "no [project] name/version in the generated pyproject"
    declared.append(project.groups())

    drift = [
        (name, want, locked.get(name.lower().replace("_", "-")))
        for name, want in declared
        if locked.get(name.lower().replace("_", "-")) != want
    ]
    assert not drift, f"uv.lock is stale — run `uv lock` in packaging/mcp/mcpb. Drift: {drift}"


def test_the_manifest_runtime_range_is_semver_not_pep_440(manifest):
    """M128 — the manifest is read by a Node host, so this field is a **node-semver** range.

    `>=3.12,<3.13` is the PEP 440 spelling and it is correct in `pyproject.toml`, where pip and uv
    read it. In `compatibility.runtimes` it is parsed by node-semver, where a comma is not the AND
    separator — a space is — so the range is unsatisfiable and Claude Desktop reported the runtime
    as unmet on a machine running exactly 3.12.10. Measured with semver@7:
    `>=3.12,<3.13` rejects 3.12.10; `>=3.12.0 <3.13.0` accepts it.

    `mcpb validate` passes either way (it checks the field is a string), so nothing upstream catches
    this. The comma is the whole bug and is what this asserts.
    """
    declared = manifest["compatibility"]["runtimes"]["python"]

    assert "," not in declared, (
        f"{declared!r} is PEP 440 syntax in a node-semver field — no Python can satisfy it. "
        "Separate comparators with a space: '>=3.12.0 <3.13.0'."
    )
    # node-semver compares part by part, so a bare `3.12` bound is a trap of its own: spell the
    # patch component out rather than relying on the parser's zero-fill.
    for bound in declared.split():
        assert re.match(r"^[<>=~^]*\d+\.\d+\.\d+$", bound), f"{bound!r} is not a full-version bound"


def test_the_two_python_requirements_describe_the_same_window(manifest, build_mcpb):
    """The bundle states its Python floor twice, in two ecosystems' syntaxes, and they must agree.

    `pyproject.toml` is what actually installs (PEP 440, comma-separated); the manifest is what the
    host pre-flights (node-semver, space-separated). They are written in different files by different
    rules, so nothing but this keeps them from drifting into a bundle that installs fine and warns,
    or pre-flights fine and fails to install.
    """
    rendered = build_mcpb.render_pyproject("0.0.0", ["mcp==1.0.0"])
    pep440 = re.search(r'requires-python = "([^"]+)"', rendered).group(1)
    semver = manifest["compatibility"]["runtimes"]["python"]

    def bounds(text: str) -> set[tuple[str, str, str]]:
        found = set()
        for part in re.split(r"[,\s]+", text.strip()):
            match = re.match(r"^([<>]=?)(\d+)\.(\d+)", part)
            if match:
                found.add((match.group(1), match.group(2), match.group(3)))
        return found

    assert bounds(pep440) == bounds(semver), (
        f"pyproject says {pep440!r}, manifest says {semver!r} — same window, two syntaxes"
    )


def test_npx_is_started_by_resolved_path_never_by_the_bare_name(build_mcpb, monkeypatch):
    """M127 — a bare "npx" does not start a process on the one platform this project ships.

    npm installs the launcher as `npx.CMD` on Windows, and `subprocess` with a list argv goes to
    `CreateProcess`, which searches PATH appending only `.exe` — it never reads `PATHEXT`. So the
    spelling that works on Linux and macOS raised `FileNotFoundError: [WinError 2]` here, and the
    `.mcpb` could not be built on Windows at all. It went unseen because the bundle had only ever
    been built in WSL, where `npx` is a real executable.

    Asserting on argv[0] rather than on a successful build keeps this a unit test: it pins the
    regression without needing Node installed on the runner.
    """
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(build_mcpb.shutil, "which", lambda name: rf"C:\node\{name}.CMD")
    monkeypatch.setattr(build_mcpb.subprocess, "run", fake_run)

    build_mcpb.mcpb("validate", "manifest.json")

    launcher = calls[0][0]
    assert launcher != "npx", "a bare 'npx' is unstartable on Windows; resolve it through PATHEXT"
    assert launcher.endswith("npx.CMD")


def test_a_missing_node_is_reported_rather_than_raising_winerror_2(build_mcpb, monkeypatch):
    """The failure mode without Node should name Node. Before M127 it was a raw traceback ending in
    `FileNotFoundError: [WinError 2] The system cannot find the file specified`, which names neither
    the missing tool nor the fact that it is a build-time dependency only."""
    monkeypatch.setattr(build_mcpb.shutil, "which", lambda name: None)

    with pytest.raises(SystemExit) as excinfo:
        build_mcpb.resolve_npx()

    message = str(excinfo.value)
    assert "npx is not on PATH" in message
    assert "nodejs.org" in message


# ---- the Claude Code config -----------------------------------------------------------


def test_the_checked_in_mcp_json_names_a_real_entry_point():
    """It must name the console script `pyproject.toml` actually declares — the two drifting apart
    is a config that looks right and fails at launch with `command not found`."""
    config = json.loads(MCP_JSON.read_text(encoding="utf-8"))
    command = config["mcpServers"]["klarpdf"]["command"]
    assert f"{command} =" in PROJECT_PYPROJECT.read_text(encoding="utf-8")

    from klarpdf.mcp_bridge.server import main

    assert callable(main)


# ---- the Python version window (M132) -------------------------------------------------


def _declared_window(text: str) -> tuple[int, int]:
    """`(floor_minor, ceiling_minor)` from a `>=3.x,<3.y` / `>=3.x.0 <3.y.0` range, either syntax.

    It raises rather than returning a default when either bound is missing, and the message names
    the string, because the most likely way to get here is the one real failure this guards: a
    `uv.lock` still holding uv's own `==3.12.*` spelling after the pyproject was widened. A silent
    default would turn that into a passing test.
    """
    floor = re.search(r">=\s*3\.(\d+)", text)
    ceiling = re.search(r"<\s*3\.(\d+)", text)
    if not floor or not ceiling:
        raise AssertionError(
            f"{text!r} is not a two-bounded range. If this came from uv.lock, uv writes `==3.12.*` "
            "when it resolves for a single version — re-run `uv lock` in packaging/mcp/mcpb so the lock "
            "covers the whole window the pyproject declares."
        )
    return int(floor.group(1)), int(ceiling.group(1))


def test_the_three_python_declarations_are_one_window(manifest):
    """M132 — the window is now written in THREE files, not two, and `uv.lock` is the new one.

    `test_the_two_python_requirements_describe_the_same_window` above pairs the root pyproject with
    the manifest. The lock is the third, and it is the one that silently matters most: uv resolves
    wheels **for the window the lock declares**, so a lock still saying `==3.12.*` while the
    pyproject says `>=3.11,<3.15` records cp312 wheels only — an install that pre-flights fine,
    declares support for four Pythons and can only actually install on one.

    That is not hypothetical. It is exactly the state this repo was in before `uv lock` was re-run:
    the committed lock held 16 `rpds-py` wheels, all of them cp312.
    """
    pyproject = _declared_window(
        re.search(r'requires-python = "([^"]+)"', PROJECT_PYPROJECT.read_text(encoding="utf-8")).group(1)
    )
    semver = _declared_window(manifest["compatibility"]["runtimes"]["python"])
    lock = _declared_window(
        re.search(r'requires-python = "([^"]+)"', BUNDLE_UV_LOCK.read_text(encoding="utf-8")).group(1)
    )

    assert pyproject == semver == lock, (
        f"pyproject {pyproject}, manifest {semver}, uv.lock {lock} — one window, three spellings. "
        "If the pyproject moved, re-run `uv lock` in packaging/mcp/mcpb."
    )


def _wheel_covers(filename: str, minor: int) -> bool:
    """Does this wheel install on CPython 3.`minor`?

    `abi3` is the stable ABI: `cp310-abi3` is ONE wheel that serves 3.10 and every later version,
    which is why PyMuPDF needs no per-version build and why nothing here imposes a ceiling. A `t`
    suffix (`cp314t`) is the free-threaded build — a separate ABI that a normal interpreter cannot
    load, so it must not be counted as coverage. `py3-none-win_amd64` is not built for a Python at
    all: pypdfium2 loads PDFium as a plain library, so one wheel for each platform serves them all.
    """
    if "-py3-none-" in filename:
        return True
    match = re.search(r"-cp3(\d+)-(abi3|cp3\d+t?)-", filename)
    if not match:
        return False
    built_for, abi = int(match.group(1)), match.group(2)
    if abi == "abi3":
        return minor >= built_for
    if abi.endswith("t"):
        return False
    return built_for == minor


def test_every_compiled_pin_has_a_wheel_for_every_python_in_the_window():
    """The window is only real if a wheel exists at each end of it, on each platform we claim.

    A missing wheel does not fail the install — pip and uv fall back to building from source, and
    two of these are C (PyMuPDF, cffi) and two are Rust (pydantic-core, rpds-py). On a user's
    machine that means a compiler toolchain they do not have, at install time, from a one-click
    bundle. So this walks the committed lock rather than trusting the range.

    Pure-Python packages are skipped: a `py3-none-any` wheel is every version and every platform.
    `pywin32` is skipped for non-Windows because the lock marks it `sys_platform == 'win32'` and it
    is therefore never resolved there — the one package whose absence off-Windows is correct.
    """
    text = BUNDLE_UV_LOCK.read_text(encoding="utf-8")
    floor, ceiling = _declared_window(re.search(r'requires-python = "([^"]+)"', text).group(1))

    platforms = {
        "win_amd64": lambda name: "win_amd64" in name,
        "macos-arm64": lambda name: "macosx" in name and "arm64" in name,
        "linux-x86_64": lambda name: ("manylinux" in name or "musllinux" in name)
        and "x86_64" in name
        and "i686" not in name,
    }
    windows_only = {"pywin32"}

    gaps = []
    for block in text.split("[[package]]")[1:]:
        name_match = re.search(r'name = "([^"]+)"', block)
        wheels = re.findall(r'/([^/"]+\.whl)', block)
        if not name_match or not wheels:
            continue
        name = name_match.group(1)
        if any(w.endswith(("-py3-none-any.whl", "-py2.py3-none-any.whl")) for w in wheels):
            continue
        for minor in range(floor, ceiling):
            for platform, matches in platforms.items():
                if name in windows_only and platform != "win_amd64":
                    continue
                if not any(matches(w) and _wheel_covers(w, minor) for w in wheels):
                    gaps.append(f"{name} has no wheel for 3.{minor} on {platform}")

    assert not gaps, (
        "the declared Python window promises more than the lock can deliver; these would fall back "
        "to a source build on a user's machine:\n  " + "\n  ".join(gaps)
    )


def test_every_python_in_the_window_is_run_by_some_ci_job():
    """A range nobody runs is a guess. This ties the declaration to the runners that test it.

    The pyproject's comment says widening the window means adding a runner first; this is what makes
    that true rather than advisory.

    It reads every job that runs the bridge suite, not just one, because coverage is deliberately
    split: `bridge` and `bridge-windows` pin 3.12, and `bridge-pyver` carries the rest — 3.12 is
    left out of that matrix rather than run a third time. Asserting against the union is what lets
    that stay a free choice instead of something this test forces.

    Regex rather than `yaml.safe_load`, and not by preference: this file runs in the `bridge` job
    under `requirements-mcp.txt` + pytest, and PyYAML is in neither.
    """
    workflow = (ROOT / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    floor, ceiling = _declared_window(
        re.search(r'requires-python = "([^"]+)"', PROJECT_PYPROJECT.read_text(encoding="utf-8")).group(1)
    )

    # Split into top-level jobs, then keep the ones that actually run the bridge suite. A job that
    # sets up a Python but never runs these tests proves nothing about the window.
    jobs = re.split(r"\n  (?=[a-z][a-z0-9-]*:\n)", workflow)
    tested = set()
    for job in jobs:
        if "tests/test_mcp_*.py" not in job:
            continue
        tested |= set(re.findall(r'python-version: "(3\.\d+)"', job))
        matrix = re.search(r"python-version: \[([^\]]+)\]", job)
        if matrix:
            tested |= set(re.findall(r'"(3\.\d+)"', matrix.group(1)))

    missing = {f"3.{minor}" for minor in range(floor, ceiling)} - tested
    assert not missing, (
        f"requires-python claims {sorted(missing)} but no CI job runs the bridge suite on it. "
        "Add it to the bridge-pyver matrix in .github/workflows/test.yml, or narrow the window."
    )
