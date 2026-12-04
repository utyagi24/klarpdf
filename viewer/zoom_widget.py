"""Editable zoom-percentage combo, two-way bound to a :class:`~viewer.pdf_view.PdfView` (M11).

Shows the live magnification (``150%``) and lets the user pick a preset or type a percentage. The
binding is one source of truth — the view's zoom: selecting/typing calls ``view.set_zoom`` and the
view's ``zoomChanged`` signal drives the displayed text, so fit-width/zoom-in/keyboard all keep the
indicator in sync. Programmatic text updates use ``setEditText`` (which does not emit ``activated``),
so there is no feedback loop.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QWidget

if TYPE_CHECKING:  # named in annotations only
    from viewer.pdf_view import PdfView

# Preset zoom factors offered in the dropdown (1.0 == 100%). Spans the full 25%–500% range the view
# accepts (M88.6) — both ends included, so the reader can reach the limits from the list instead of
# having to know to type them, and no preset silently clamps to a different number than the one on
# the item they clicked.
_PRESETS = (0.25, 0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 3.00, 4.00, 5.00)


class ZoomWidget(QComboBox):
    def __init__(self, view: PdfView, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view = view
        self.setEditable(True)
        edit = self.lineEdit()
        if edit is None:  # setEditable(True) has just made it
            raise RuntimeError("an editable QComboBox has no line edit")
        self._edit = edit
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)  # typed values never grow the list
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setToolTip("Zoom level — pick a preset or type a percentage")
        self._edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedWidth(72)
        for factor in _PRESETS:
            self.addItem(f"{round(factor * 100)}%", factor)

        self.activated.connect(self._apply_index)              # user chose a preset
        self._edit.editingFinished.connect(self._apply_text)  # user typed a value
        view.zoomChanged.connect(self.show_zoom)
        self.show_zoom(view.zoom)

    def show_zoom(self, zoom: float) -> None:
        """Reflect the view's current zoom in the edit field (no signal feedback)."""
        text = f"{round(zoom * 100)}%"
        if self._edit.text() != text:
            self.setEditText(text)

    def _apply_index(self, index: int) -> None:
        factor = self.itemData(index)
        if factor is not None:
            self._view.set_zoom(float(factor))

    def _apply_text(self) -> None:
        """Apply a typed percentage. **Only when the reader typed one** (M197, #390).

        ``editingFinished`` fires on every focus-out, and opening the zoom list takes the focus
        from the box. So opening the list applied the box's text, even with nothing chosen. The
        text is the zoom rounded to a whole percent, so Fit Page at 60.3% became a plain 60%, and
        Fit Page no longer followed the window. Qt sets ``isModified`` when the reader edits the
        box, and :meth:`show_zoom` clears it through ``setEditText``. The page counter has the
        same guard (M91.4).
        """
        if not self._edit.isModified():
            return
        self._edit.setModified(False)   # applied: the next focus-out must not apply it again
        raw = self._edit.text().strip().rstrip("%").strip()
        try:
            percent = float(raw)
        except ValueError:
            self.show_zoom(self._view.zoom)  # ignore garbage, restore the live value
            return
        self._view.set_zoom(percent / 100.0)
        self.show_zoom(self._view.zoom)  # echo back the clamped result
