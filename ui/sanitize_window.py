"""File ▸ Export ▸ Sanitized PDF… (M219.3): the window with what a file holds and does not show, and the message after.

``docs/redaction-scope.md`` decides what belongs to each kind and which ones have a tick at first. The core finds and
removes it (:mod:`klarpdf.model.sanitized_copy`). ``functional_tests/cases/SANITIZE.md`` says all that the window shows.

**The reader decides by kind.** So this is a window, and not a panel beside the page. Each kind can be opened, to see
its pages and its words. The document waits behind the window, and a click on something that has a page shows its place
there. The other documents do not wait: the reader can work in them while the window is open (M219.5).

**A long file takes minutes to read and to write.** The core says again and again how far it is. The window shows that,
and lets Qt work off what waits, such as a click on Cancel, or what the reader does in another document.
"""

from __future__ import annotations

import html
import os
import time
from collections import Counter
from contextlib import contextmanager
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QProgressBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from klarpdf.model.hidden_data import KINDS, NOT_TICKED
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from klarpdf.model.sanitized_copy import SanitizedCopy
from ui.after_export import AfterExport
from ui.redact_parts import count, in_bold, listed, on_one_line, pages_named, wrapped_text

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterable, Iterator

    from klarpdf.model.apply_marks import Applied
    from klarpdf.model.hidden_data import NeedsFlatten, Thing
    from klarpdf.model.sanitized_copy import Sanitized
    from klarpdf.model.virtual_document import VirtualDocument
    from viewer.shown_place import ShownPlace

    #: Asks for a name, and has a file of that name written. ``None`` when there is no such file in the end.
    PutInPlace = Callable[[Callable[[str], Sanitized | None]], Sanitized | None]

#: The longest text of a row, in letters. The text over a scan can be a whole page.
_LONGEST = 300
#: How long the work goes on before Qt gets its turn, in seconds.
_A_MOMENT = 0.05
#: How many fields and text boxes that need Flatten the message names.
_NAMED = 5
#: What stays free between the window and the edge of the screen, in pixels.
_EDGE = 16


class _Stopped(Exception):
    """The reader chose Cancel while KlarPDF read or wrote."""


class _Row(QTreeWidgetItem):
    """One finding. Only one that has a page can be chosen."""

    def __init__(self, thing: Thing) -> None:
        text = on_one_line(thing.text)
        super().__init__([f"{'File' if thing.page is None else f'p. {thing.page + 1}'}  {text[:_LONGEST]}"])
        self.thing = thing
        self.setToolTip(0, f"<p>{html.escape(text[:4 * _LONGEST])}</p>")   # with a "<p>", Qt breaks long lines
        self.setFlags(Qt.ItemFlag.ItemIsEnabled if thing.page is None else
                      Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)


class SanitizeWindow(QDialog):
    """``place`` shows something in the document that the window lies over. Show it with ``open``, which locks only that
    document. ``exec`` locks them all. The window is gone after it was closed."""

    def __init__(self, parent: QWidget, vdoc: VirtualDocument, place: ShownPlace, put_in_place: PutInPlace) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Sanitize {os.path.basename(vdoc.path) if vdoc.path else 'the document'}")
        self._vdoc, self._place, self._put_in_place = vdoc, place, put_in_place
        #: What was written in the end. ``None`` as long as there is no file.
        self.sanitized: Sanitized | None = None
        self._copy: SanitizedCopy | None = None
        self._stopped = False
        self._at_work = False
        self._last = 0.0   # when Qt had its last turn

        self._says = wrapped_text(bold=True)
        self._signed = wrapped_text()
        self._found = QTreeWidget()
        self._found.setAccessibleName("What the file holds and does not show")
        self._found.setHeaderHidden(True)
        self._found.setUniformRowHeights(True)
        self._found.currentItemChanged.connect(self._go_to)
        self._how = wrapped_text()
        self._how.setText("Click a finding with a page number to see its place in the document.")
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._stays = wrapped_text()
        self._stays.setText("Form fields, highlights and text boxes stay. To make them part of the page, use Flattened "
                            "PDF first.")
        buttons = QDialogButtonBox()
        self._go_on = buttons.addButton("Sanitize and Save As…", QDialogButtonBox.ButtonRole.ActionRole)
        cancel = buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        cancel.setAutoDefault(False)
        self._go_on.setDefault(True)   # it asks for a name first, and the document stays as it is
        self._go_on.clicked.connect(self._write)
        buttons.rejected.connect(self.reject)
        column = QVBoxLayout(self)
        column.addWidget(self._says)
        column.addWidget(self._signed)
        column.addWidget(self._bar)
        column.addWidget(self._how)
        column.addWidget(self._found, 1)
        column.addWidget(self._stays)
        column.addStretch()   # it takes the space while there is no list
        column.addWidget(buttons)
        self.setMinimumWidth(420)
        self.resize(480, 560)
        self._stand_aside(parent)
        self._show_work("KlarPDF is reading the pages…")
        self._signed.hide()
        self._how.hide()
        self._found.hide()
        self._stays.hide()
        QTimer.singleShot(0, self, self._read)   # once the window is on screen

    def _stand_aside(self, parent: QWidget) -> None:
        """Beside the document where the screen has room, and else at the right edge, to cover little of the page."""
        there, room = parent.frameGeometry(), parent.screen().availableGeometry()
        self.move(max(room.left(), min(there.right(), room.right() - self.width() - _EDGE)),
                  max(room.top(), min(there.center().y() - self.height() // 2, room.bottom() - self.height() - _EDGE)))

    # ---- the work ----------------------------------------------------------------------------------

    def _show_work(self, says: str) -> None:
        self._says.setText(says)
        self._bar.setValue(0)
        self._bar.show()
        self._go_on.setEnabled(False)
        self._found.setEnabled(False)

    @contextmanager
    def _work(self) -> Iterator[None]:
        """While KlarPDF reads or writes. The click that started it is not over yet, so Qt must not destroy the window,
        also when the reader closes it."""
        self._at_work = True
        try:
            yield
        finally:
            self._at_work = False
            if self._stopped:
                self.deleteLater()

    def _step(self, part: float) -> None:
        """Show how much is done, and let Qt work off what waits."""
        self._bar.setValue(round(100 * part))
        if time.monotonic() - self._last > _A_MOMENT:
            QApplication.processEvents()
            self._last = time.monotonic()
        if self._stopped:
            raise _Stopped

    def _read(self) -> None:
        """Look through the document, and list what there is."""
        ticks = {kind: row.checkState(0) for kind, row in self._kinds()}
        self._show_work("KlarPDF is reading the pages…")
        try:
            with self._work():
                self._step(0)
                self._copy = SanitizedCopy(self._vdoc, self._step)
        except _Stopped:
            return
        except Exception:
            self._bar.hide()
            self._found.hide()
            self._says.setText("KlarPDF could not read all of the document, so it cannot sanitize it.")
            raise
        self._show(self._copy.found, self._copy.applied, ticks)

    def _write(self) -> None:
        """Ask for a name, and write the new file. The window stays when there is none in the end."""
        kinds = {kind for kind, row in self._kinds() if row.checkState(0) == Qt.CheckState.Checked}

        def make(path: str) -> Sanitized | None:
            copy, self._copy = self._copy, None   # it can be written once
            assert copy is not None
            self._show_work("KlarPDF is writing the new file, and looks through it again…")
            try:
                with self._work():
                    self._step(0)
                    return copy.write(path, kinds)
            except _Stopped:
                return None
            finally:
                copy.close()

        self.sanitized = self._put_in_place(make)
        if self.sanitized is not None:
            self.accept()
        elif self._copy is None:   # it went wrong, and a message said so. After Cancel, this ends at once
            self._read()

    def done(self, result: int) -> None:
        """The window closes. Work that still goes on ends at its next step."""
        self._stopped = True
        self._place.clear()
        if self._copy is not None:
            self._copy.close()
            self._copy = None
        super().done(result)
        if not self._at_work:
            self.deleteLater()   # its list can have thousands of rows

    # ---- what it shows -----------------------------------------------------------------------------

    def _kinds(self) -> Iterator[tuple[str, QTreeWidgetItem]]:
        """The kinds in the list, each with its row."""
        for number in range(self._found.topLevelItemCount()):
            row = self._found.topLevelItem(number)
            assert row is not None
            yield row.data(0, Qt.ItemDataRole.UserRole), row

    def _go_to(self, row: QTreeWidgetItem | None) -> None:
        """Show the finding that is chosen, with a click or with the arrow keys."""
        if isinstance(row, _Row) and row.thing.page is not None:
            self._place.show(row.thing.page, row.thing.outlines)
        else:
            self._place.clear()

    def _show(self, found: Iterable[Thing], applied: Applied, ticks: dict[str, Qt.CheckState]) -> None:
        """List ``found``. ``ticks`` has those that the reader left in the list before, when there was one."""
        self._bar.hide()
        self._found.clear()
        rows: dict[str, list[_Row]] = {}
        for thing in found:
            rows.setdefault(thing.kind, []).append(_Row(thing))
        for kind, things in rows.items():
            top = QTreeWidgetItem(self._found, [f"{KINDS[kind]} ({len(things)})"])
            top.setData(0, Qt.ItemDataRole.UserRole, kind)
            top.setFont(0, in_bold(self._found.font()))
            top.setCheckState(0, ticks.get(kind, Qt.CheckState.Unchecked if kind in NOT_TICKED
                                           else Qt.CheckState.Checked))
            top.addChildren(things)
        self._says.setText("What is ticked will not be in the new file." if rows else
                           "KlarPDF found nothing to remove. You can still write the new file. It holds no earlier "
                           "version of the document.")
        self._signed.setText(_about_signatures(applied))
        self._signed.setVisible(bool(self._signed.text()))
        self._found.setVisible(bool(rows))
        self._stays.setVisible(bool(rows))
        self._how.setVisible(any(row.thing.page is not None for things in rows.values() for row in things))
        self._found.setEnabled(True)
        self._go_on.setEnabled(True)
        if first := self._found.topLevelItem(0):
            self._found.setCurrentItem(first)
        (self._found if rows else self._go_on).setFocus()


def _about_signatures(applied: Applied) -> str:
    said = []
    if applied.signed_by:
        said.append(f"{listed([name or 'Somebody' for name in applied.signed_by])} signed this file. The new file will "
                    f"not have the signature{'' if len(applied.signed_by) == 1 else 's'}.")
    if applied.reader_extensions:
        said.append("Adobe signed this file, so that Adobe Reader can save the form. The new file will not have "
                    "Adobe’s signature.")
    return " ".join(said)


# ---- the message after -------------------------------------------------------------------------------


class AfterSanitize(AfterExport):
    def __init__(self, parent: QWidget, done: Sanitized, path: str) -> None:
        super().__init__(parent, "File sanitized", path, summary(done))


def summary(done: Sanitized) -> Iterator[str]:
    """What was removed, and what is still there (``sanitize-summary``)."""
    yield "\n".join(["Removed:", *_counts(done.removed)]) if done.removed else "Nothing was removed."
    if signed := [*done.signed_by, *([ADOBES_SEAL] if done.reader_extensions else [])]:
        yield f"Signature{'' if len(signed) == 1 else 's'} removed: {listed([name or 'no name' for name in signed])}"
    if done.still:
        yield "\n".join(["Still in the file, because it had no tick:", *_counts(done.still)])
    if done.needs_flatten:
        yield " ".join([*_needs_flatten(done.needs_flatten),
                        "To keep only what shows, use Flattened PDF first, and sanitize the file that it writes."])


def _counts(things: Iterable[Thing]) -> list[str]:
    many = Counter(thing.kind for thing in things)
    return [f"{name}: {many[kind]}" for kind, name in KINDS.items() if many[kind]]


def _needs_flatten(things: Iterable[NeedsFlatten]) -> Iterator[str]:
    """What shows something else than it holds, and what shows only in part."""
    kinds: dict[str, list[NeedsFlatten]] = {}
    for one in things:
        kinds.setdefault(one.kind, []).append(one)
    for kind, several in kinds.items():
        names = [f"“{on_one_line(one.text)[:_LONGEST]}” on {pages_named(one.pages)}" for one in several[:_NAMED]]
        if more := len(several) - len(names):
            names.append(count(more, "other"))
        shows, holds = ("shows", "it holds") if len(several) == 1 else ("show", "they hold")
        what = "only in part" if kind == "text box" else f"something else than {holds}"
        yield f"{count(len(several), kind)} {shows} {what}: {listed(names)}."
