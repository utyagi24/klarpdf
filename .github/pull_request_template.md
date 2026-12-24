> [!IMPORTANT]
> **KlarPDF does not accept pull requests.** Only the maintainer and invited collaborators may open
> them; every other PR is closed automatically, unread. That is not a judgement on the change — see
> [CONTRIBUTING.md](../blob/main/CONTRIBUTING.md) for why.
>
> Found a bug, or want a feature? **[Open an issue](../issues/new/choose)** — issues are open to
> everyone and are the most useful thing you can send. Security problems go through
> [private vulnerability reporting](../security/advisories/new), never a public issue.

<!--
Collaborators: keep changes focused — one PR per logical unit — branched from an up-to-date main.
-->

## Summary

<!-- What does this PR do, and why? -->

## Related issue

<!-- e.g. Fixes #123 — or "none". -->

## Checklist

- [ ] I read [CONTRIBUTING.md](../blob/main/CONTRIBUTING.md).
- [ ] The headless test suite passes locally (`invoke test` / `pytest`).
- [ ] Each new test catches a mistake that no other test catches, and the summary says how many tests
      I added and how many seconds they take (`CLAUDE.md` §How we work, *A new test earns its place*).
- [ ] The summary names the functional cases I added or changed in `functional_tests/cases/`, or says
      why none changed. For a defect fix, it names the case that would have caught the defect.
- [ ] I removed the unit tests that my new cases repeat, and the summary names them.
- [ ] I updated the docs where relevant (status → `PROGRESS.md`, one milestone →
      `docs/milestones/<id>.md`, design across milestones → `PLAN.md`, conventions → `CLAUDE.md`,
      shop window → `README.md`).
- [ ] My contribution is licensed under `AGPL-3.0-or-later` (the project licence).

## Notes for the reviewer

<!-- Anything that needs extra context, screenshots for GUI changes, manual test steps, etc. -->
