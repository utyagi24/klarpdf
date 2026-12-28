"""Build the review page of docs/redaction-scope.md: one HTML file, with headings that stay in view.

Usage: python tools/redaction_scope_page.py OUT.html
       python tools/redaction_scope_page.py --index

The Markdown file is the source. This script reads its shape, checks it, and writes the page from
tools/redaction_scope_page.html. It fails, and writes nothing, if a number is out of order, a decision
stands under no heading, the lasting name of a row or a decision is missing, malformed or used twice, a
column other than Notes is missing or out of order, a "row N" in the text points past the last row, a
name in backticks belongs to nothing, or the index at the top of the file does not list every row in
order. --index prints the index as it should be, to paste over the old one after a row is added, removed
or renamed.

The page has a filter box, a box per column to hide it, and the column headings and the first two
columns stay in view while the table scrolls.
"""

from __future__ import annotations

import html
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "redaction-scope.md"
TEMPLATE = Path(__file__).with_name("redaction_scope_page.html")

#: The table's columns after the row number and the item, in order. Only Notes may be left out.
COLUMNS = ["Selection", "Find", "Find and Redact", "Redact (in the area)", "Flatten", "Sanitize", "Notes"]

BULLET = re.compile(r"^- \*\*(?P<key>.+?):\*\* (?P<text>.*)$")
DECISION = re.compile(r"^(?P<n>\d+)\. \*\*(?P<title>.+?[^.])\*\* \(`(?P<name>[^`]*)`\) - (?P<text>.+)$")
ROW = re.compile(r"^#### (?P<n>\d+)\. (?P<item>.+)$")
#: The lasting name of a row or a decision: what a test case points at, because numbers change.
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
NAME_REF = re.compile(r"`([^`]+)`")
#: How a decision ends when a functional test case cannot check it.
FOR_UNIT_TESTS = "Unit tests check this, and no case can."
ROW_REF = re.compile(r"\b[Rr]ows? (\d+(?:(?:, | and )\d+)*)")
INDEX_ROW = re.compile(
    r"^\| (?P<n>\d+) \| `(?P<lasting>[^`]+)` \| \[(?P<name>.+)\]\(#(?P<slug>[^)]+)\) \| (?P<group>.+) \|$"
)


@dataclass
class Row:
    """One row of the table: its group, its item, its lasting name and its cells, keyed by column."""

    group: str
    number: int
    item: str
    name: str = ""
    cells: dict[str, str] = field(default_factory=dict)


@dataclass
class Decision:
    """One decision: its title, its lasting name and its text."""

    title: str
    name: str
    text: str
    #: The heading it stands under.
    group: str = ""


@dataclass
class Scope:
    """Everything the page shows, read from the Markdown file."""

    columns_legend: list[tuple[str, str]] = field(default_factory=list)
    values_legend: list[tuple[str, str]] = field(default_factory=list)
    made: list[Decision] = field(default_factory=list)
    still_open: list[Decision] = field(default_factory=list)
    rows: list[Row] = field(default_factory=list)
    index: list[tuple[int, str, str, str]] = field(default_factory=list)


def parse(text: str) -> tuple[Scope, list[str]]:
    """Read the Markdown into a Scope, and list every way its shape is wrong."""
    scope = Scope()
    errors: list[str] = []
    section = subsection = ""
    group = ""
    row: Row | None = None
    cell_key = ""

    for lineno, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            section, subsection, row = line[3:], "", None
            continue
        if line.startswith("### "):
            subsection = line[4:]
            group, row = (subsection if section == "The table" else ""), None
            continue
        if section == "Rows":
            if match := INDEX_ROW.match(line):
                scope.index.append((int(match["n"]), match["lasting"], match["slug"], match["group"]))
        elif section == "How to read the table":
            if match := BULLET.match(line):
                target = scope.columns_legend if subsection == "Columns" else scope.values_legend
                target.append((match["key"], match["text"]))
        elif section == "Decisions":
            if match := DECISION.match(line):
                decisions = scope.made if subsection == "Made" else scope.still_open
                decisions.append(Decision(match["title"], match["name"], match["text"], group))
                if subsection == "Made":
                    first = [d.group for d in scope.made].count(group) == 1
                    if not group:
                        errors.append(f"line {lineno}: the decision {match['name']!r} stands under no heading")
                    if int(match["n"]) != (expected := len(scope.made) if first else 1):
                        errors.append(f"line {lineno}: the number of {match['name']!r} should be {expected}")
            elif line.startswith("#### "):
                group = line[5:]
            elif re.match(r"\d+\. ", line):
                errors.append(f"line {lineno}: a decision reads `1. **Title** (`its-name`) - Text`: {line[:60]!r}")
        elif section == "The table":
            if match := ROW.match(line):
                row = Row(group, int(match["n"]), match["item"])
                scope.rows.append(row)
                if row.number != len(scope.rows):
                    errors.append(f"line {lineno}: row {row.number} should be row {len(scope.rows)}")
            elif row is not None and (match := BULLET.match(line)) and match["key"] == "Name":
                if row.cells or row.name:
                    errors.append(f"line {lineno}: row {row.number}'s Name must come first, once")
                row.name, cell_key = match["text"].strip("`"), ""
            elif row is not None and (match := BULLET.match(line)):
                cell_key = match["key"]
                if cell_key not in COLUMNS:
                    errors.append(f"line {lineno}: row {row.number} has an unknown column {cell_key!r}")
                row.cells[cell_key] = match["text"]
            elif row is not None and line.startswith("  ") and cell_key in row.cells:
                row.cells[cell_key] += "\n" + line[2:]

    seen: dict[str, str] = {}
    decisions = scope.made + scope.still_open
    for what, name in [(f"row {r.number}", r.name) for r in scope.rows] + [(repr(d.title), d.name) for d in decisions]:
        if not NAME.fullmatch(name):
            errors.append(f"{what} needs a name in lower case, words joined by hyphens: {name!r}")
        elif name in seen:
            errors.append(f"{what} has the name {name!r} of {seen[name]}")
        seen.setdefault(name, what)
    for row in scope.rows:
        keys = list(row.cells)
        expected = [c for c in COLUMNS if c in row.cells]
        missing = [c for c in COLUMNS[:-1] if c not in row.cells]
        if missing:
            errors.append(f"row {row.number} is missing {', '.join(missing)}")
        if keys != expected:
            errors.append(f"row {row.number} has its columns out of order")
    every_text = [t for r in scope.rows for t in (r.item, *r.cells.values())]
    every_text += [f"{a} {b}" for a, b in scope.columns_legend + scope.values_legend]
    every_text += [f"{d.title} {d.text}" for d in decisions]
    for t in every_text:
        errors += [f"`{name}` is the name of no row and no decision"
                   for name in NAME_REF.findall(t) if name not in seen]
        for ref in ROW_REF.finditer(t):
            for n in re.findall(r"\d+", ref[1]):
                if not 1 <= int(n) <= len(scope.rows):
                    errors.append(f"{ref[0]!r} points past the last row, {len(scope.rows)}")
    if not scope.rows:
        errors.append("no rows found under '## The table'")
    expected_index = [(r.number, r.name, slug(f"{r.number}. {r.item}"), r.group) for r in scope.rows]
    if scope.index != expected_index:
        errors.append("the index under '## Rows' does not match the rows: run with --index and paste its output")
    return scope, errors


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading: lower case, no punctuation, spaces as hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def short_name(item: str) -> str:
    """A row's item without its examples, for the index."""
    return re.split(r"\. Examples?: ", item, maxsplit=1)[0].rstrip(".")


def index_table(scope: Scope) -> str:
    """The index of rows, as the Markdown table that goes under '## Rows'."""
    lines = ["| Row | Name | Item | Group |", "| ---: | --- | --- | --- |"]
    lines += [
        f"| {r.number} | `{r.name}` | [{short_name(r.item)}](#{slug(f'{r.number}. {r.item}')}) | {r.group} |"
        for r in scope.rows
    ]
    return "\n".join(lines)


def esc(text: str) -> str:
    """Escape text for HTML."""
    return html.escape(text, quote=True)


def cell(text: str) -> str:
    """One table cell. Lines that start with "1. " become numbered lists; other lines stay text."""
    if text == "—":
        return f'<td class="nil">{esc(text)}</td>'
    parts: list[str] = []
    items: list[str] = []
    plain: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        if line.startswith("1. "):
            if plain:
                parts.append("<br>".join(esc(x) for x in plain))
                plain = []
            items.append(f"<li>{esc(line[3:])}</li>")
        else:
            if items:
                parts.append(f"<ol>{''.join(items)}</ol>")
                items = []
            plain.append(line)
    if plain:
        parts.append("<br>".join(esc(x) for x in plain))
    if items:
        parts.append(f"<ol>{''.join(items)}</ol>")
    return f"<td>{''.join(parts)}</td>"


def body_rows(rows: list[Row]) -> str:
    """The table's body: a heading row for each group, then its rows."""
    out: list[str] = []
    group = None
    for row in rows:
        if row.group != group:
            group = row.group
            out.append(
                f'<tr class="grp" data-g="{esc(group)}"><td colspan="{len(COLUMNS) + 2}" data-l="">'
                f"<span>{esc(group)}</span></td></tr>"
            )
        cells = "".join(cell(row.cells.get(c, "")) for c in COLUMNS)
        out.append(
            f'<tr data-g="{esc(row.group)}"><td class="n">{row.number}</td>'
            f'<td class="it">{esc(row.item)}<br><code>{esc(row.name)}</code></td>{cells}</tr>'
        )
    return "\n".join(out)


def page(scope: Scope) -> str:
    """The whole HTML page."""
    toggles = "".join(
        f'<label><input type="checkbox" id="col{i + 3}" data-c="{i + 3}" checked> {esc(c)}</label>'
        for i, c in enumerate(COLUMNS)
    )

    def pairs(items: list[tuple[str, str]], fmt: str) -> str:
        return "".join(fmt.format(esc(a), esc(b)) for a, b in items)

    def listed(decisions: list[Decision]) -> str:
        out: list[str] = []
        for number, d in enumerate(decisions, 1):
            if number == 1 or d.group != decisions[number - 2].group:
                heading = f"<h4>{esc(d.group)}</h4>" if d.group else ""
                out.append(f'{"</ol>" if out else ""}{heading}<ol start="{number}">')
            out.append(f"<li><b>{esc(d.title)}</b> (<code>{esc(d.name)}</code>) - {esc(d.text)}</li>")
        return "".join(out) + "</ol>" if out else "<p>None.</p>"

    return (
        TEMPLATE.read_text(encoding="utf-8")
        .replace("{{HEAD}}", "".join(f"<th>{esc(c)}</th>" for c in COLUMNS))
        .replace("{{ROWS}}", body_rows(scope.rows))
        .replace("{{TOGGLES}}", toggles)
        .replace("{{LEGEND}}", pairs(scope.columns_legend, "<dt>{}</dt><dd>{}</dd>"))
        .replace("{{VALUES}}", pairs(scope.values_legend, "<dt>{}</dt><dd>{}</dd>"))
        .replace("{{MADE}}", listed(scope.made))
        .replace("{{DECISIONS}}", listed(scope.still_open))
        .replace("{{COUNT}}", str(len(scope.rows)))
        .replace("{{GROUPS}}", str(len({r.group for r in scope.rows})))
    )


def main(argv: list[str]) -> int:
    """Check the Markdown file and write the page. Returns the exit code."""
    if len(argv) != 2:
        print("\n".join(__doc__.strip().splitlines()[2:4]), file=sys.stderr)
        return 2
    scope, errors = parse(SOURCE.read_text(encoding="utf-8"))
    if argv[1] == "--index":
        print(index_table(scope))
        return 0
    if errors:
        print(f"{SOURCE.relative_to(ROOT)} is not in the expected shape:", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1
    out = Path(argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(scope), encoding="utf-8")
    print(f"wrote {out}: {len(scope.rows)} rows and {len(scope.made)} decisions")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
