"""Tips that show words from a document (M236, #715).

Qt reads a tip that looks like HTML as HTML. So a comment that says "Use <b> here" showed as "Use here". Give each tip
with words from a document to :func:`as_written` first.
"""

from __future__ import annotations

from html import escape

from PySide6.QtGui import Qt

#: Qt gives a tip of HTML lines of at most about this many letters.
_LINE = 80


def as_written(text: str) -> str:
    """``text`` for a tip that shows it letter for letter. What Qt would not read as HTML stays as it is."""
    if not Qt.mightBeRichText(text):
        return text
    # Qt would put a short line on two lines, unless it may not break it.
    spaces = "pre-wrap" if any(len(line) > _LINE for line in text.split("\n")) else "pre"
    return f"<p style='white-space:{spaces}'>{escape(text)}</p>"
