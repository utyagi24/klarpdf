# Contributing to KlarPDF

KlarPDF is a local, offline, native-Windows PDF viewer + page editor (Python · PySide6 · PyMuPDF).
It is open source under `AGPL-3.0-or-later`. It is **not open to pull requests**.

## How this project accepts contributions

**Issues — open to everyone.** Bug reports, security reports, and feature requests are welcome and
wanted. Filing one is the most useful thing you can do; see
[Reporting bugs and requesting features](#reporting-bugs-and-requesting-features).

**Pull requests — the maintainer and invited collaborators only.** PRs from anyone else are closed
automatically by
[`.github/workflows/close-external-prs.yml`](.github/workflows/close-external-prs.yml). This is not a
judgement on your change. Review is the scarce resource here, and the roadmap is deliberately narrow
(see [`PLAN.md`](PLAN.md)). If a feature request is accepted, a collaborator implements it — an
unsolicited PR implementing it will still be closed, however good it is.

**Forking is welcome.** The AGPL guarantees your right to fork, modify, and publish your own version.
Nothing here is meant to discourage that.

## Licensing of contributions

KlarPDF is licensed **`AGPL-3.0-or-later`** (see the root `LICENSE`). Contributions are
*inbound = outbound*: by contributing you license your contribution under those same terms. You keep
your copyright — the project asks for no assignment. Do not contribute code you are not entitled to
license this way.

> **For collaborators.** Because contributions are *licensed*, not assigned, a merged contribution
> makes its author a copyright holder in the combined work — which forecloses relicensing the project
> under any other terms without their consent. See `PLAN.md` §Public-release readiness: if the
> commercial-relicensing option is ever to be kept, a relicensing grant must be settled **before** a
> collaborator's first merge, not after.

## Provenance — the Developer Certificate of Origin (DCO) 1.1

This project uses the **DCO 1.1** rather than a CLA. It is a statement about *provenance*: that you
wrote the change, or otherwise have the right to submit it under the project's licence.

**You accept it by submitting a change.** By opening a pull request, or having a commit merged, you
certify the three clauses reproduced below. There is no `Signed-off-by` requirement and no sign-off
check — with pull requests restricted to a handful of invited collaborators, a per-commit
certification would be ceremony rather than information.

Note the DCO grants the project no rights beyond the `AGPL-3.0-or-later` under which your contribution
is already licensed. It certifies that you *may* contribute; it does not transfer anything.

<details>
<summary>Developer Certificate of Origin 1.1 (full text)</summary>

```
Developer Certificate of Origin
Version 1.1

Copyright (C) 2004, 2006 The Linux Foundation and its contributors.

Everyone is permitted to copy and distribute verbatim copies of this
license document, but changing it is not allowed.


Developer's Certificate of Origin 1.1

By making a contribution to this project, I certify that:

(a) The contribution was created in whole or in part by me and I
    have the right to submit it under the open source license
    indicated in the file; or

(b) The contribution is based upon previous work that, to the best
    of my knowledge, is covered under an appropriate open source
    license and I have the right under that license to submit that
    work with modifications, whether created in whole or in part
    by me, under the same open source license (unless I am
    permitted to submit under a different license), as indicated
    in the file; or

(c) The contribution was provided directly to me by some other
    person who certified (a), (b) or (c) and I have not modified
    it.

(d) I understand and agree that this project and the contribution
    are public and that a record of the contribution (including all
    personal information I submit with it, including my sign-off) is
    maintained indefinitely and may be redistributed consistent with
    this project or the open source license(s) involved.
```

(See also <https://developercertificate.org/>.)

</details>

## Development environment (collaborators, and anyone working in a fork)

KlarPDF is developed **hybrid**: the cross-platform code (`klarpdf/model/`, `viewer/`, `organize/`) and the
headless test suite run in **WSL** (Ubuntu, Python 3.12), the GUI iterates via **WSLg**, and only
packaging + Windows shell-integration require **Windows**. See `PLAN.md` §Development environment for
the full picture.

### Set up the WSL dev venv and run the tests

```bash
# one-time: base Ubuntu python lacks ensurepip
sudo apt install -y python3.12-venv

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt   # same pinned == versions as the ship lock, no hashes
invoke test                           # the whole headless suite (offscreen Qt), split over the processors
invoke lint                           # Ruff, then mypy (see "Lint, type and dead-code checks" below)
invoke --list                         # all build/release tasks: test · lint · audit · lock · build · tag · publish
python launcher.py file.pdf           # run the GUI via WSLg
```

Notes:

- The dev venv installs from **`requirements-dev.txt`** (version-only, no hashes). The hashed,
  vendored, offline lock (`requirements-win.txt`) is the **Windows ship** artifact only —
  `pip install --require-hashes` fails on Linux by design, because the Windows lock pins `win_amd64`
  wheel hashes and pip resolves `manylinux` wheels on Linux. See `CLAUDE.md` §Gotchas and
  `DEPENDENCIES.md`.
- **Windows-only** work (building the installer, single-instance / focus / file-association
  validation) needs **python.org 3.12.x** and Inno Setup 6 on a real Windows machine — see
  `README.md` §Build the Windows installer and `RELEASE.md`.

### Or set up the dev venv on Windows

WSL is not required to develop or run the tests. The same `requirements-dev.txt` installs on
Windows, and CI runs the suite there on every PR: the `windows` job this way, and `bridge-windows`
the bridge's tests (`tests/test_mcp_*.py`) against the bridge's own lock. Two tests (the
single-instance mutex) run only here.

```powershell
# python.org 3.12.x — not the Microsoft Store stub, which cannot build
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\invoke.exe test                   # the whole headless suite (offscreen Qt)
.venv\Scripts\invoke.exe --list                 # the same tasks as in WSL; `invoke lint` runs Ruff and mypy
.venv\Scripts\python.exe launcher.py file.pdf   # run the GUI natively
```

Notes:

- **Keep the clone path short, or enable long paths.** PySide6 installs files about 180 characters
  below the repo root, and Windows refuses a path over 260 characters unless long paths are on, so
  a clone more than ~80 characters deep fails mid-install with `OSError: [Errno 2] No such file or
  directory` and a hint about long paths. `C:\Users\<you>\pdfproj` is fine. Otherwise turn on
  `LongPathsEnabled` (the hint's link says how) and reinstall.
- The commands call `.venv\Scripts\python.exe` rather than activating the venv, because PowerShell's
  default execution policy refuses to run `Activate.ps1`. Activating works too once the policy
  allows it.
- About nine tests are skipped, and the summary names each one with its reason. They are the
  checks against Poppler's `pdftotext` (Windows has no Poppler) and the tests of POSIX behaviour
  (symlinks, `/bin/sh` stand-ins). The Linux CI job runs them all.
- Do not recompile the dev lock here. `invoke lock-dev` refuses to run on Windows, because the lock
  is compiled on Linux (`RELEASE.md` §1).

### Run the test suite

`invoke test` runs the full headless suite, split over your machine's processors; it must be green
before you open a PR. `pytest tests/test_zoom.py` runs one file. A bare `pytest` also runs the whole
suite, one test at a time, and takes several times longer. CI runs the same suite on every PR
(`.github/workflows/test.yml`), plus a weekly dependency audit (`audit.yml`).

Before you add a test, read [`CLAUDE.md`](CLAUDE.md) §How we work, *A new test earns its place*.

### Lint, type and dead-code checks

Three more checks run on every PR. Each tool is pinned to one exact version in
[`requirements-dev.in`](requirements-dev.in), so your machine and CI give the same answer.

| Check | What it reports | Configured in | CI job |
|---|---|---|---|
| **Ruff** | Lint findings across the whole repository: unused names, swallowed exceptions, import order, lines over 120 characters, and OS calls outside `platform_integration.py` | [`pyproject.toml`](pyproject.toml), the `[tool.ruff…]` sections | `lint` |
| **mypy** | Type errors in `klarpdf/` and the app, checked once as Windows and once as Linux. Every function states its types, and every `tuple`, `dict` or `list` says what it holds | [`pyproject.toml`](pyproject.toml), `[tool.mypy]` | `typecheck` |
| **vulture** | Shipped code that nothing in shipped code uses | [`tests/test_no_dead_code.py`](tests/test_no_dead_code.py). Code kept on purpose, each with its reason, is in [`tests/dead_code_whitelist.py`](tests/dead_code_whitelist.py) | `pytest`, as part of the suite |

Run them before you push:

```bash
invoke lint                           # Ruff, then mypy as Windows and as Linux
invoke lint --fix                     # the same, after Ruff fixes what it safely can (import order, say)
pytest tests/test_no_dead_code.py     # vulture
```

A rule is switched on only once nothing breaks it, so a failing check is always caused by the change
in hand. When a finding is deliberate, suppress that one line and give the reason:
`# noqa: BLE001 — why`, or `# type: ignore[code]  # why`. `tests/test_project_rules.py` fails on a
suppression with no reason.

Which rules are on, which are off, and why: [`PLAN.md`](PLAN.md) §*Linting, dead code and type
checking*, in the table *Which rules, where*. The working rules for writing code that passes are in
[`CLAUDE.md`](CLAUDE.md) §How we work, under *Run Ruff and mypy before a push*.

## Branch, commit, and PR conventions (collaborators)

- **Always branch from an up-to-date `main`.** `git fetch origin && git switch -c <name> origin/main`.
  Use a prefixed branch name: `feat/…`, `fix/…`, `docs/…`.
- **One PR per logical unit.** Keep changes focused and reviewable.
- **Keep the tests and checks green.** Run `invoke test` and `invoke lint` before pushing.
- **Match where things live.** Status → `PROGRESS.md`; one milestone → `docs/milestones/<id>.md`;
  design across milestones → `PLAN.md`; conventions → `CLAUDE.md`; the README is the shop window
  (see `CLAUDE.md` §How we work).
- Open the PR against `main` and fill in the pull-request template.

## Reporting bugs and requesting features

Use the issue templates (**New issue** → choose *Bug report* or *Feature request*). Please include
your Windows version, the KlarPDF version, how you installed it, and clear reproduction steps.

For **security** issues, do **not** open a public issue — follow [`SECURITY.md`](SECURITY.md).

## Code of conduct

Participation is governed by our [Code of Conduct](CODE_OF_CONDUCT.md). By taking part you agree to
uphold it.
