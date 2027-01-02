"""The Sanitize panel, on the right side of the window (M219.6): File ▸ Export ▸ Sanitized PDF….

It lists what the file holds and its pages do not show. ``docs/redaction-scope.md`` decides what belongs to each kind
and which ones have a tick at first. The core finds and removes it (:mod:`klarpdf.model.sanitized_copy`).
``functional_tests/cases/SANITIZE.md`` says all that the panel shows.

**The reader decides by kind.** Each kind can be opened, to see its pages and its words. A click on something that has a
page shows its place there.

**It locks nothing** (the owner, 2026-12-31). The reader can use and change the document while the panel is open. So
the panel compares the document with the one that its list is about, after every change. When they differ, the list is
old, and nothing can be written until KlarPDF has looked again. It does not look again by itself: that can take a
minute, and would begin anew with every change.

**A long file takes minutes to read and to write.** The core says again and again how far it is. The panel shows that,
and lets Qt work off what waits. In that time the reader can do anything, also start the next look. So each work has an
object of its own (:class:`_Work`), and ends at its next step when it is no longer the one that the panel waits for.
"""

from __future__ import annotations

import html
import os
import time
from collections import Counter
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QHideEvent, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QDockWidget,
    QFrame,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from klarpdf.model.hidden_data import KINDS, NOT_TICKED
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from klarpdf.model.sanitized_copy import SanitizedCopy
from ui.asking import ask, start
from ui.redact_parts import (
    PanelBody,
    WarningBox,
    count,
    in_bold,
    listed,
    on_one_line,
    pages_named,
    push_button,
    row_of,
    wrapped_text,
)
from viewer.edited_page import marks_not_applied

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Collection, Iterable, Iterator

    from klarpdf.model.apply_marks import Applied
    from klarpdf.model.hidden_data import NeedsFlatten, Thing
    from klarpdf.model.sanitized_copy import Sanitized
    from klarpdf.model.virtual_document import State
    from viewer.pdf_view import PdfView

#: The longest text of a row, in letters. The text over a scan can be a whole page.
_LONGEST = 300
#: How long the work goes on before Qt gets its turn, in seconds.
_A_MOMENT = 0.05
#: How many fields and text boxes that need Flatten the panel names.
_NAMED = 5


class _Stopped(Exception):
    """The panel no longer waits for this work."""


class _Work:
    """A look at the document, and the writing of a new file from what it found. Both have the same step."""

    def __init__(self, of: State | None) -> None:
        #: The document that it is about.
        self.of = of
        self.writes = False
        #: The new file takes the place of the one that is open, so a change would be lost.
        self.replaces = False


class _Row(QTreeWidgetItem):
    """One finding. Only one that has a page can be chosen."""

    def __init__(self, thing: Thing) -> None:
        text = on_one_line(thing.text)
        super().__init__([f"{'File' if thing.page is None else f'p. {thing.page + 1}'}  {text[:_LONGEST]}"])
        self.thing = thing
        self.setToolTip(0, f"<p>{html.escape(text[:4 * _LONGEST])}</p>")   # with a "<p>", Qt breaks long lines
        self.setFlags(Qt.ItemFlag.ItemIsEnabled if thing.page is None else
                      Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)


class SanitizePanel(QDockWidget):
    #: Sanitize and Save As… was clicked.
    saveWanted = Signal()
    #: The reader closed the panel.
    closed = Signal()

    def __init__(self, view: PdfView, parent: QWidget) -> None:
        super().__init__("Sanitize", parent)
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        self._view = view
        self._copy: SanitizedCopy | None = None   # what the list is about
        self._looked: _Work | None = None   # the look that made the list
        self._work: _Work | None = None   # what goes on now
        self._ticks: dict[str, Qt.CheckState] = {}   # those that the reader has seen, by kind
        self._wrote = self._why = ""   # what the panel says after it wrote a file, or why there is no list
        self._last = 0.0   # when Qt had its last turn
        self._is_open = False   # also while Full Screen hides the panel
        self._question: QMessageBox | None = None   # whether to stop writing, while it is on screen
        self._may_go = False   # the reader has agreed, or there was nothing to ask

        self._says = wrapped_text(bold=True)
        self._again_button = push_button("Look Again", "Read the document again, and list what it holds now")
        self._summary = wrapped_text()
        self._summary.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._summary_area = QScrollArea()   # it can have more lines than the window has room for
        #: Which fields and text boxes show something else than they hold.
        self._differs = WarningBox()
        after = QWidget()
        lines = QVBoxLayout(after)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.addWidget(self._differs)
        lines.addWidget(self._summary, 1)
        self._summary_area.setWidget(after)
        self._summary_area.setWidgetResizable(True)
        self._summary_area.setFrameShape(QFrame.Shape.NoFrame)
        self._signed, self._left_out = WarningBox(), WarningBox()
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._how = wrapped_text()
        self._how.setText("Click a finding with a page number to see its place in the document.")
        self._found = QTreeWidget()
        self._found.setAccessibleName("What the file holds and does not show")
        self._found.setHeaderHidden(True)
        self._found.setUniformRowHeights(True)
        self._stays = wrapped_text()
        self._stays.setText("Form fields, highlights and text boxes stay. To make them part of the page, use Flattened "
                            "PDF first.")
        self._go_on = push_button("Sanitize and Save As…", "Write a copy without what is ticked")
        body = PanelBody()
        column = QVBoxLayout(body)
        says = row_of(self._says, self._again_button)
        says.setStretch(0, 1)   # the text has all the room beside the button
        column.addLayout(says)
        for thing in (self._bar, self._signed, self._left_out, self._how):
            column.addWidget(thing)
        column.addWidget(self._summary_area, 1)
        column.addWidget(self._found, 1)
        column.addWidget(self._stays)
        column.addStretch()   # it takes the space while there is no list
        column.addLayout(row_of(None, self._go_on))
        self.setWidget(body)
        body.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for button in self.findChildren(QAbstractButton, "qt_dockwidget_closebutton"):
            button.setAccessibleName("Close")
        self._found.currentItemChanged.connect(self._go_to)
        self._found.itemClicked.connect(self._go_to)   # once more, when the reader has scrolled away from it
        self._again_button.clicked.connect(self._look)
        self._go_on.clicked.connect(self.saveWanted)
        self.hide()

    # ---- opening and closing ------------------------------------------------------------------

    def open(self) -> None:
        """Show the panel, with a list of what the document holds now."""
        self._is_open = True
        self.show()
        self.widget().setFocus()
        if self._work is None and not self.is_ready():
            self._look()

    async def may_close(self, what: str) -> bool:
        """Whether ``what`` can close, the panel or its document. While the new file is being written, the reader
        decides, because there would be no new file. KlarPDF writes on meanwhile. Once the file is there, the question
        goes, and nothing closes: the panel then says what was removed."""
        if not self.writes:
            return True
        close, cancel = QMessageBox.StandardButton.Close, QMessageBox.StandardButton.Cancel
        self._question = QMessageBox(
            QMessageBox.Icon.Question, "Sanitize is not finished",
            f"KlarPDF is still writing the sanitized file. If you close this {what} now, there will be no new file.",
            close | cancel, self.window())
        self._question.setDefaultButton(cancel)
        try:
            return await ask(self._question) == close.value
        finally:
            self._question = None

    async def leave(self) -> bool:
        """Close the panel. ``False`` when the reader wants it to go on."""
        may = await self.may_close("panel")
        self._close_now(may)
        return may

    def _close_now(self, may: bool) -> None:
        if may:
            self._may_go = True
            self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._may_go and not start(self.may_close("panel"), later=self._close_now):
            event.ignore()
            return
        self._may_go = False
        super().closeEvent(event)
        self.clear()
        self._view.setFocus()
        self.closed.emit()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        if not event.spontaneous():
            self._leave_row()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """The keys that nothing in the panel took."""
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def clear(self) -> None:
        """The panel or the window closes. Work that still goes on ends at its next step. The ticks stay."""
        self._is_open = False
        self._work = None
        self._drop_copy()
        self._wrote = self._why = ""

    def _drop_copy(self) -> None:
        self._keep_ticks()
        if self._copy is not None:
            self._copy.close()
            self._copy = None
        self._leave_row()   # Qt does not say that the row is gone when it clears a list
        self._found.clear()   # it can have thousands of rows

    # ---- the document changes -----------------------------------------------------------------

    def _document(self) -> State:
        """The document as it is now. A mark for redaction changes nothing that the list is about."""
        return self._view._vdoc.without_redactions().snapshot()

    def document_changed(self) -> None:
        """Call this after every change to the document, and after Undo."""
        work = self._work
        if work is not None and work.of != self._document() and (work.replaces or not work.writes):
            self._work = None
            if work.writes:
                self._why = ("The document has changed while KlarPDF replaced its file. So KlarPDF stopped, and the "
                             "file is as it was.")
        self._show_state()

    def file_reloaded(self) -> None:
        """The file was read again. Call :meth:`document_changed` when the view shows it."""
        for work in (self._looked, self._work):
            if work is not None:
                work.of = None

    def is_ready(self) -> bool:
        """Whether the new file can be written: the list is about the document as it is now."""
        return self._work is None and self._is_fresh() and not marks_not_applied(self._view)

    def _is_fresh(self) -> bool:
        return self._copy is not None and self._looked is not None and self._looked.of == self._document()

    @property
    def writes(self) -> bool:
        return self._work is not None and self._work.writes

    # ---- the work ----------------------------------------------------------------------------------

    def _begin(self, work: _Work, says: str) -> Callable[[float], None]:
        """Show that ``work`` goes on. Gives what the core calls at each step."""
        self._work = work
        self._wrote = self._why = ""
        self._says.setText(says)
        self._bar.setValue(0)
        self._show_state()

        def step(part: float) -> None:
            if self._work is work:
                self._bar.setValue(round(100 * part))
                if time.monotonic() - self._last > _A_MOMENT:
                    QApplication.processEvents()
                    self._last = time.monotonic()
            if self._work is not work:
                raise _Stopped

        return step

    def _look(self) -> None:
        """Look through the document, and list what there is, once the panel is on screen."""
        self._drop_copy()
        work = _Work(self._document())
        step = self._begin(work, "KlarPDF is reading the pages…")
        QTimer.singleShot(0, self, lambda: self._read(work, step))

    def _read(self, work: _Work, step: Callable[[float], None]) -> None:
        try:
            step(0)
            found = SanitizedCopy(self._view._vdoc, step)
        except _Stopped:
            return
        except Exception:
            self._work = None
            self._why = "KlarPDF could not read all of the document, so it cannot sanitize it."
            self._show_state()
            raise
        self._work, self._copy, self._looked = None, found, work
        self._list(found.found, found.applied)
        self._left_out.say(_about_left_out(found.shapes_left_out))
        self._show_state()
        if self.widget().hasFocus():   # not when the reader went on in the document meanwhile
            (self._found if found.found else self._go_on).setFocus()

    def write(self, path: str, *, replaces: bool) -> Sanitized | None:
        """Write the new file to ``path``. ``None`` when the reader closed the panel, or changed the document that the
        new file ``replaces``. Call :meth:`show_done` or :meth:`nothing_written` once it has its name."""
        kinds = {kind for kind, row in self._kinds() if row.checkState(0) == Qt.CheckState.Checked}
        copy, self._copy = self._copy, None   # it can be written once
        work = self._looked
        assert copy is not None and work is not None
        work.writes, work.replaces = True, replaces
        step = self._begin(work, "KlarPDF is writing the new file, and looks through it again…")
        try:
            step(0)
            return copy.write(path, kinds)
        except _Stopped:
            return None
        finally:
            if self._work is work:
                self._work = None
                if self._question is not None:
                    self._question.reject()
            copy.close()

    def nothing_written(self) -> None:
        """It went wrong, and a message said so. The list comes back."""
        if self._is_open and self._work is None and self._copy is None and not self._why:
            self._look()

    def show_done(self, done: Sanitized, path: str) -> None:
        """Say which file was written, what was removed, and what is still there."""
        self._drop_copy()
        self._wrote = f"KlarPDF wrote {os.path.basename(path)}."
        self._summary.setText("\n\n".join(summary(done)))
        self._differs.say(about_differing(done.needs_flatten))
        self._show_state()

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
            self._view.shown_place.show(row.thing.page, row.thing.outlines)
        else:
            self._view.shown_place.clear()

    def _leave_row(self) -> None:
        """No finding is chosen, and its outline goes."""
        self._found.selectionModel().clear()

    def _keep_ticks(self) -> None:
        self._ticks.update((kind, row.checkState(0)) for kind, row in self._kinds())

    def _list(self, found: Iterable[Thing], applied: Applied) -> None:
        """List ``found``, with the ticks that the reader left in the list before, when there was one."""
        rows: dict[str, list[_Row]] = {}
        for thing in found:
            rows.setdefault(thing.kind, []).append(_Row(thing))
        for kind, things in rows.items():
            top = QTreeWidgetItem(self._found, [f"{KINDS[kind]} ({len(things)})"])
            top.setData(0, Qt.ItemDataRole.UserRole, kind)
            top.setFont(0, in_bold(self._found.font()))
            top.setCheckState(0, self._ticks.get(kind, Qt.CheckState.Unchecked if kind in NOT_TICKED
                                                 else Qt.CheckState.Checked))
            top.addChildren(things)
        self._signed.say(_about_signatures(applied))
        self._how.setVisible(any(row.thing.page is not None for things in rows.values() for row in things))
        if first := self._found.topLevelItem(0):
            self._found.setCurrentItem(first)

    def _show_state(self) -> None:
        """Show whether KlarPDF works, and whether the list is about the document as it is now."""
        if not self._is_open:
            return
        works, has_list = self._work is not None, self._copy is not None
        fresh = self._is_fresh()
        marks = bool(marks_not_applied(self._view))
        rows = self._found.topLevelItemCount() > 0
        if not works:
            self._says.setText(
                self._wrote or self._why or
                ("Apply the redaction marks first, or remove them." if marks else
                 "The document has changed." if not fresh else
                 "What is ticked will not be in the new file." if rows else
                 "KlarPDF found nothing to remove. You can still write the new file. It holds no earlier version of "
                 "the document."))
        self._bar.setVisible(works)
        self._again_button.setVisible(not works and not marks and not fresh and not self._wrote)
        self._summary_area.setVisible(bool(self._wrote))
        self._signed.setVisible(has_list and bool(self._signed.text()))
        # It still counts once the file is written.
        self._left_out.setVisible((has_list or bool(self._wrote)) and bool(self._left_out.text()))
        for thing in (self._found, self._stays):
            thing.setVisible(rows)
        if not rows:
            self._how.hide()
        self._found.setEnabled(fresh)
        self._go_on.setVisible(not self._wrote)
        self._go_on.setEnabled(fresh and not works and not marks)
        if not fresh:
            self._leave_row()


def _about_signatures(applied: Applied) -> str:
    said = []
    if applied.signed_by:
        said.append(f"{listed([name or 'Somebody' for name in applied.signed_by])} signed this file. The new file will "
                    f"not have the signature{'' if len(applied.signed_by) == 1 else 's'}.")
    if applied.reader_extensions:
        said.append("Adobe signed this file, so that Adobe Reader can save the form. The new file will not have "
                    "Adobe’s signature.")
    return " ".join(said)


def _about_left_out(pages: Collection[int]) -> str:
    return (f"{pages_named(pages).capitalize()}: KlarPDF looked for covered text and pictures, but not for covered "
            "drawings such as a signature, because too many shapes lie on top of each other.") if pages else ""


# ---- after it wrote a file ---------------------------------------------------------------------------


def summary(done: Sanitized) -> Iterator[str]:
    """What was removed, and what is still there (``sanitize-summary``)."""
    yield "\n".join(["Removed:", *_counts(done.removed)]) if done.removed else "Nothing was removed."
    if signed := [*done.signed_by, *([ADOBES_SEAL] if done.reader_extensions else [])]:
        yield f"Signature{'' if len(signed) == 1 else 's'} removed: {listed([name or 'no name' for name in signed])}"
    if done.still:
        yield "\n".join(["Still in the file, because it had no tick:", *_counts(done.still)])


def about_differing(things: Collection[NeedsFlatten]) -> str:
    """What to do about fields and text boxes that show something else than they hold."""
    return " ".join([*_needs_flatten(things), "To keep only what shows, use Flattened PDF first, and sanitize the file "
                                              "that it writes."]) if things else ""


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
