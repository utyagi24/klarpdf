"""What a person does to flatten a file in the app, for the app's functional tests (M218).

The names of the windows, and the lines of the message, are in this file only.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from functional_tests.app.redact_panel import QUESTION
from functional_tests.flatten_expected import KINDS, Summary, wrong_words

if TYPE_CHECKING:
    from functional_tests.app.window import Shown, Window

#: The titles of three windows: the one that asks where to save, the message afterwards, and the question about a signed
#: file. With redaction marks, the question is the one that a save asks.
WHERE = "Export Flattened PDF"
MESSAGE = "File flattened"
SIGNED = "Flatten the file?"
#: The button of each question that goes on.
_GO_ON = {QUESTION: "Apply and Save", SIGNED: "Flatten and Save"}

_ITEM = "File ▸ Export ▸ Flattened PDF…"
_COUNTED = re.compile(r"(\d+) (" + "|".join(sorted((*KINDS, *KINDS.values()), key=len, reverse=True)) + r")\b")


def flatten(window: Window, to: Path | None = None, asks: str | None = None, *, replaces: bool = False
            ) -> tuple[Path, Shown, Shown | None]:
    """Choose File ▸ Export ▸ Flattened PDF…, and leave the name that KlarPDF suggests, or give another. ``asks`` is the
    title of a question that comes next, which is agreed to. ``replaces``: the file is there, and may be replaced. Gives
    the new file, the message, and what was asked."""
    watch = window.user.watch
    out = to.with_suffix(".pdf") if to else window.path.with_name(f"{window.path.stem} (flattened).pdf")
    watch.save_to(to)
    if replaces:
        watch.answer("Yes", "already exists")
    asked = watch.read(asks, _GO_ON[asks]) if asks else None
    message = watch.read(MESSAGE, "Close")
    window.choose(_ITEM)
    assert out.exists(), f"{out.name} was not written"
    return out, message, asked


def cancel(window: Window, to: Path, asks: str) -> Shown:
    """The same, and choose Cancel in the question. Gives what it said."""
    watch = window.user.watch
    watch.save_to(to)
    asked = watch.read(asks, "Cancel")
    window.choose(_ITEM)
    assert not to.exists(), f"{to.name} was written"
    return asked


def do_not_replace(window: Window, to: Path) -> None:
    """Choose the name of a file that is there. Say no when the computer asks whether to replace it, and cancel."""
    watch = window.user.watch
    watch.save_to(to)
    watch.answer("No", "already exists")
    watch.fill_in(WHERE, "Cancel")
    window.choose(_ITEM)


def wrong_message(message: Shown, right: Summary | None) -> list[str]:
    """How the message differs from what the case says."""
    if right is None:
        return []
    said = _summary(message.text)
    return ([] if said == right else [f"the message says {said}, not {right}"]) + wrong_words(message.text, right)


def _summary(text: str) -> Summary:
    """The numbers in the message. Each line starts with what it is about, as in the table "What KlarPDF says after" at
    the top of ``cases/FLATTEN.md``."""
    lines = {what: rest for what, _colon, rest in (line.partition(": ") for line in text.split("\n"))}

    def kinds(what: str) -> dict[str, int]:
        one = {many: name for name, many in KINDS.items()}
        return {one.get(name, name): int(count) for count, name in _COUNTED.findall(lines.get(what, ""))}

    def number(what: str) -> int:
        found = re.match(r"\d+", lines.get(what, ""))
        return int(found[0]) if found else 0

    signed = lines.get("Signature removed")
    return Summary(
        kinds("Part of the pages now"), kinds("Removed, because no page showed them"),
        kinds("Still in a layer that is off"), marks=number("Redaction marks applied"), notes=number("Notes removed"),
        files=number("Files moved"), scripts=number("Scripts removed"),
        answers="Second copy of the answers removed" in lines, signed=(signed,) if signed else ())
