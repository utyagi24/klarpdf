# Functional tests

A functional test uses KlarPDF as a person or an agent does. For the app, it works the window: it
chooses menu items, presses keys, and clicks and drags pages. For the bridge, it starts the bridge as
a program of its own and calls its tools, as Claude Code does. Then it checks what the window shows,
the bridge's reply, and the saved file.

The tests in `tests/` check the code from the inside: does this piece do what it should. These check
from the outside: does the feature do what a person expects. The design and the owner's decisions are
in [M212](../docs/milestones/M212.md).

## Run them

```
invoke functional                          # every group, the app and the bridge
invoke functional --group PAGES            # one group; give --group again for more
invoke functional --surface bridge         # only the bridge's cases; or --surface app
invoke functional --surface app --show     # the app's windows on screen, to watch each step
```

Or with pytest itself: `pytest functional_tests --group PAGES --surface app`. The ordinary test run
never reaches this folder, and none of `tests/conftest.py` applies here.

**Several cases run at once** ([M247](../docs/milestones/M247.md)), with `invoke functional` and in CI: one for each processor.
Each process has an app and a bridge of its own. So a case must not count on what another one left behind. With `--show`, and with plain pytest, one case runs after the other. To run several at once with pytest, add
`-n auto --dist worksteal --max-worker-restart=0`.

CI runs every group on every pull request and on every push to `main` that changes more than documents, on Linux and on
Windows ([M222](../docs/milestones/M222.md)). When only the case documents or the scope table changed, it checks these
documents and runs no case ([M230](../docs/milestones/M230.md)). On each system, two computers run every second test each, and
each has a report of its own (`--part 1/2` and `--part 2/2`). The checks are `functional` and `functional-windows`, from the
`functional` workflow. Each passes when both of its parts do. A failure blocks the merge. To run one group on GitHub, start it from the Actions tab or with
`gh workflow run functional.yml --ref <branch> -f group=PAGES`.

The app's windows are drawn where nobody sees them, so a run needs no display. To watch the app's
cases, add `--show`. The windows then open on your screen, and each step waits 0.7 seconds, so you
can follow it. A case then takes about 10 seconds instead of 1.5. Leave the mouse and keyboard
alone while it runs. `--show` was tried on WSL, with Wayland and with X11, and not yet on Windows.

## Read the report

At the end, the run prints each case's result and the seconds it took, the app's cases first. When several run at once,
the seconds of a side are those of all its cases added up, and the last line says how long the run took. For example:

```
The app: 5.7 s in all
  PAGES-01   Turns add up, and four quarter turns are none          passed      1.5 s
...
The bridge: 0.7 s in all, of which 0.5 s to start it
  PAGES-07   Page lists the bridge refuses [2-page-2-twice]          FAILED      0.0 s
...
Run by hand: none
Not built yet: none
Passes now, though marked not built yet: none
Known defects: TEXT-07 (app) #582, TEXT-07 (bridge) #582
Passes now, though marked a known defect, which fails the run: none
No test yet: none
In the scope table, and named by no case:
  Flatten, for FLATTEN cases: layer-off, tags-to-nothing, …
  Decisions: extract-text-hidden, …
Problems in the case documents and tests: none
```

* **Run by hand**: cases a person runs. They have no test. They are advisory: nothing requires a
  person to run them after a change (decision 15).
* **Not built yet**: cases for something planned and not built. A check that fails is expected, and
  does not fail the run. Any other error, such as a mistake in the test, does.
* **Passes now, though marked not built yet**: the thing was built. Take the mark off the case.
* **Known defects**: cases that KlarPDF gets wrong today, each with its issue on GitHub. A check that
  fails is expected, and does not fail the run. Any other error does.
* **Passes now, though marked a known defect**: the defect is gone. This fails the run until the mark
  is taken off, so from then on the case is an ordinary check.
* **No test yet**: cases nobody has written the code for.
* **In the scope table, and named by no case**: what still has no case, and does not fail the run. The decisions, and
  for each column of the table, its rows. Each column belongs to one group: Selection to TEXT, Find to FIND, Find and
  Redact and Redact to REDACT, Flatten to FLATTEN, Sanitize to SANITIZE. So a row that has a Find case and no Flatten
  case is listed for Flatten. A run of one group lists only that group's columns. A case that names a rule can still
  check it badly, so the list does not replace a review.
* **Problems** stop the run before its first case, and then it prints nothing else: a case heading written wrongly, a
  test that names no case, a case that names a row or a decision the scope table does not have, a mistake in the shape
  of the scope table, or a known defect whose issue is closed.

## What is here

| Path | What it holds |
| --- | --- |
| [`cases/`](cases/) | One document for each feature group, such as [`PAGES.md`](cases/PAGES.md). The cases, in plain English |
| [`pdfs/`](pdfs/) | The test PDFs, the script that makes them, and a note on what each holds |
| [`app/`](app/) | The code that runs the app's cases. `window.py` does what a person does with a window, `find_bar.py` with its find bar, and `form.py` with a form |
| [`bridge/`](bridge/) | The code that runs the bridge's cases. `conftest.py` starts the bridge and calls its tools |
| `saved_file.py` | What a saved file holds, read the same way for both sides |
| `letters.py` | Which letters of a page a highlight or a hit's box covers |
| `form_page.py` | What each field of a form shows and stores, and which rows of a list are marked |
| `find_expected.py` | What each Find case should find. Both sides check against it, as they should give the same matches |
| `flatten_expected.py`, `flattened_file.py` | What each Flatten case should say, and how to check the new file |
| `redact_expected.py` | What each Redaction case should mark, report and leave out. `tests/test_reports.py` checks the core against it until those cases are built |
| `case_documents.py` | Reads the case documents |
| `locked_folder.py` | Takes away the right to make files in a folder, and gives it back |
| `known_defects.py` | Asks GitHub whether the issue of each known defect is open |
| `conftest.py` | The run: which cases, in what order, and the report |

## Write a case

The 18 feature groups are in [M212](../docs/milestones/M212.md#the-feature-groups). Each group has
one document, `cases/<GROUP>.md`, named by the group's short name, such as `PAGES`. A case starts
with a heading:

```
## PAGES-03: Rotate a page, then drag it with another (app)
```

* **The name**, such as `PAGES-03`, never changes. A new case takes the next number. A case that is
  dropped keeps its number, and no other case gets it.
* **The brackets** say who the case is for: `app`, `bridge` or `app and bridge`. After a comma they
  can add `by hand`, for a case a person runs, or `not built yet`, `not built yet in the app` or
  `not built yet in the bridge`. `known defect #582` is for a case that KlarPDF gets wrong today
  (*A known defect*, below). It can end in `in the app` or `in the bridge` too.
* **The text** says what to do and what you should then see, in plain English. It names menu items
  as the screen shows them, such as Edit ▸ Rotate Right, and the bridge's tools and arguments by
  name. A person must be able to run it from the text alone.
* **A case that checks the scope table** names its rows and its decisions on a line of their own, by their lasting
  names: ``Scope table: `clipped-text`, `partly-cut-off` ``. The table decides what should happen, and the case says how
  to see it happen. Name a decision only when the case would fail without it.

**A known defect** ([M226](../docs/milestones/M226.md)). A case says what the reader should get, also
where KlarPDF gets it wrong today. Never write the case or its test to match the wrong result, and never
leave out what you know is wrong. File an issue, and mark the case with it:

```
## TEXT-07: The cells of a table row, in order (app and bridge, known defect #582)
```

* **Give each defect a case of its own.** The mark covers the whole case, so anything else in it could
  break and nobody would see. End the case with what happens today.
* **While the case fails**, the run lists it and does not fail.
* **When the case passes**, the run fails until the mark is taken off. So the pull request that corrects
  the defect also takes off the mark.
* **When the issue is closed**, the run fails. If the case still fails, open the issue again. If KlarPDF
  will not change, correct the case.

To see whether an issue is open, the run asks GitHub before the first case, and sends only the issue's number. With no
connection it says that it could not ask, and does not fail. On GitHub it must get an answer.

**Start with hard cases for a feature that has been there for some time** (decision 12): values past
the limits, such as a turn of 749 degrees, and steps combined, such as rotating a page and then
dragging it with others. Simple cases are for features that are new.

The owner reviews a milestone's cases before their code is written (decision 2).

## Write its test

A test names its case with a mark. The folder it is in says the side: `app/` or `bridge/`. A case for
both has a test in each.

```python
@pytest.mark.case("PAGES-03")
def test_rotate_a_page_then_drag_it_with_another(user: User, copy_pdf: Callable[..., Path]) -> None:
    path = copy_pdf("six-pages.pdf")
    window = user.open(path)
    window.choose("View ▸ Sidebar")
    window.click_page(3)
    window.choose("Edit ▸ Rotate Right")
    ...
```

* **The app's tests** use `user` and the `Window` it opens, in [`app/window.py`](app/window.py).
  They choose menu items by the names on screen, press keys such as `Ctrl+S`, and click and drag in
  the Pages tab. They read what the window shows. A step the window does not offer yet goes in
  `window.py`, written as a person does it, not by calling the app's code directly.
* **Wait for what the step needs, and not for a time.** A test that passes alone can fail on a busy computer. Each step of `Window` ends when
  the page is drawn and the search has read every page. A new step that opens something waits until it is there. To see whether a case is
  steady, run about 12 copies of it at the same time on two processors ([M247](../docs/milestones/M247.md)).
* **The one stand-in.** A real drag waits for the operating system to say where the mouse let go,
  which cannot happen in a window nobody sees. So `drag_selected_pages` lets the app start its own
  drag, and then delivers the drop where the test says. It gives back what the screen showed while
  the pages were held: the picture under the pointer, and the Pages tab as drawn.
* **The window that asks where to save a file** is Qt's own in a test, and not the system's, which a test cannot type
  in. `user.watch.save_to(path)` types the name.
* **A window that stays open** while the case works in another document: `user.watch.leave_open(title)` before the step
  that opens it. Later, say what to do with it, as for a window that opens, and call `user.answer_left_open`. To see that a
  document can be used, click with `click_in_toolbar`: a dialog keeps that click away from the document that it locks.
  Choosing a menu item does not show this, because the test starts it directly.
* **A redacted file** is read with [`redacted_file.py`](redacted_file.py): each mark is black, and the rest of the page
  looks as it did.
* **Other PDF programs.** A case can have a saved file read by PDFium, the PDF engine of Chrome, and by
  pypdf, with [`other_readers.py`](other_readers.py). KlarPDF writes with neither. It is a case of its
  own, PAGES-09, not a step in every case (decision 17).
* **A window nobody expects**, such as a warning, is closed at once, and the case fails with its
  text. So a run cannot hang on one. A case that runs longer than five minutes stops the run, which
  then prints where it was stuck. The same happens when the app crashes, and the report says CRASHED.
* **The bridge's tests** use `agent.call("rotate", path=..., degrees=90, out=...)`. It returns the
  reply, or raises `Refused` with the text the agent reads.
* **Both** read saved files with [`saved_file.py`](saved_file.py), and work on copies of the test
  PDFs, made by `copy_pdf`.

**A case marked not built yet or a known defect** cannot be seen to pass. So run it with pytest's `--runxfail`, which
ignores the mark, and compare every difference it lists with the case's "Today" line. A test that checks
many searches lists all its differences at once, and does not stop at the first.

**Show that each case fails when its feature is broken** before you keep it (decision in
[M212](../docs/milestones/M212.md#how-a-module-runs-a-case), and `CLAUDE.md`, *Break a check on
purpose*). Break the code the way a real defect would, run the case, and see it fail with a message
that says what is wrong. Then put the code back.

**Then remove the unit tests the case makes redundant**, and name them in the pull request and in the
milestone's file. The rule is in [`CLAUDE.md`](../CLAUDE.md), *A new test earns its place*.

## Test PDFs

The rules and what each file holds: [`pdfs/README.md`](pdfs/README.md).
