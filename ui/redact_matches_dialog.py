"""Search & redact — find every occurrence of a string and redact the ones you keep (PLAN.md §R4, M64).

The flow is **mark-all → review → redact-checked**, and the review step is not optional decoration:
a search for ``Smith`` also finds ``Smithsonian``, and redaction is destructive. So the dialog drives
the *real* :class:`~viewer.search.SearchController` — the hits highlight on the page — and reviews
them in the **M47 results panel** with checkboxes, where a doubtful row can be clicked to jump to it
before deciding.

**It searches when asked, not as you type** (M205.1, #558). Enter in the search box or on a tick
box, or the Search button, runs the search. Enter on Mark for Redaction marks, and Tab reaches it.
Both are the owner's choice (2026-12-09). Before, every letter typed searched the whole document,
and the window froze until it was done: 7.6 s for the first letter on a 128-page annual report.
Changing the text clears the matches, so the list always shows the matches for the text in the
box, and Mark for Redaction cannot mark matches the reader has not seen.

**The window stays usable while it searches** (M205.3). The search reads one page at a time, and
the rows and the count grow as it finds matches. Mark for Redaction is greyed out until it has read
every page.

Nothing here is destructive. Checked hits become ordinary :class:`~model.page_edits.Redaction`
descriptors, which stay editable and undoable until the existing confirmed Save applies them. That
keeps one destructive path in the app rather than a second one that would need its own guarantees.

**It finds text the page does not show** (M200, #526): outside the part of the page a viewer
shows, cut off on the page, or white on white. Other programs read such text, so it must be found to
be removed. Its rows say why it cannot be seen, and the count says how many there are.

**What it cannot do**, said in the dialog rather than only here (PLAN.md §Design budgets → Honesty):

* **Text layer only.** A scanned page with no text layer has nothing to search; the dialog counts
  those pages and warns, because "0 matches" on an image-only document otherwise reads as "the word
  isn't there" rather than "I cannot see the words at all".
* **Form-field values are not searched.** They live in widget objects, not the page text.
* **A redaction box is as wide as the string it covers**, so a reader can infer the length of what
  was removed. Unavoidable for in-place redaction; worth knowing.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from viewer.search import SearchResultsPanel, search_of

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.tuples import Box
    from klarpdf.model.virtual_document import VirtualDocument
    from viewer.pdf_view import PdfView

_LIMITS = ("Searches the page text layer only — not scanned images without OCR, and not form-field "
           "values. Each box is as wide as the text it covers, which hints at its length.")


def image_only_pages(vdoc: VirtualDocument) -> list[int]:
    """Pages that carry images but **no text layer** — nothing here can find anything on them.

    The honest counterpart to a "0 matches" result: on a scanned document that is not a statement
    about the word, it is a statement about the page. A page with neither text nor images is simply
    blank and not worth warning about.
    """
    flagged = []
    for index in range(vdoc.page_count):
        ref = vdoc.ordered[index]
        page = vdoc.sources[ref.source_id][ref.source_page_index]
        if not page.get_text("text").strip() and page.get_images():
            flagged.append(index)
    return flagged


class RedactMatchesDialog(QDialog):
    """Search the document, review the hits, and mark the checked ones for redaction."""

    def __init__(self, parent: QWidget | None, view: PdfView) -> None:
        super().__init__(parent)
        self.setWindowTitle("Find and Redact")
        self._view = view

        self.query = QLineEdit()
        self.query.setPlaceholderText("Text to redact")
        self.search_button = QPushButton("Search", self)
        self.search_button.setToolTip("Find every match of the text (Enter)")
        self.search_button.setEnabled(False)
        # Enter searches unless Mark for Redaction, Cancel or another button has the focus: a
        # button with the focus takes Enter itself (M205.1). Set while the button belongs to the
        # window, so the window keeps it as the button Enter goes back to.
        self.search_button.setDefault(True)
        self._shown = False   # the list holds the matches for the text in the box
        self.case_sensitive = QCheckBox("Match case")
        self.whole_word = QCheckBox("Whole words only")
        self.results = SearchResultsPanel(view, checkable=True)
        self.results.setMaximumHeight(240)
        self.results.show()          # inside the dialog it is the content, not an optional band
        self.count_label = QLabel("")
        self.warning = QLabel("")
        self.warning.setWordWrap(True)
        self.warning.setVisible(False)

        self.select_all_button = QPushButton("Select All")
        self.select_none_button = QPushButton("Select None")
        self.select_all_button.clicked.connect(lambda: self._set_all_checked(True))
        self.select_none_button.clicked.connect(lambda: self._set_all_checked(False))
        self.results.itemChanged.connect(self._sync_mark)   # a row ticked or unticked

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.redact_button = self.buttons.addButton(
            "Mark for Redaction", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.redact_button.setEnabled(False)

        layout = QVBoxLayout(self)
        query_row = QHBoxLayout()
        query_row.addWidget(self.query, 1)
        query_row.addWidget(self.search_button)
        layout.addLayout(query_row)
        toggles = QHBoxLayout()
        toggles.addWidget(self.case_sensitive)
        toggles.addWidget(self.whole_word)
        toggles.addStretch(1)
        toggles.addWidget(self.select_all_button)
        toggles.addWidget(self.select_none_button)
        layout.addLayout(toggles)
        layout.addWidget(self.results)
        layout.addWidget(self.count_label)
        layout.addWidget(self.warning)
        note = QLabel("Marked text is removed permanently when you save — until then you can undo "
                      "it.\n" + _LIMITS)
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(self.buttons)
        # Tab from the box goes to Search, beside it. The button is made before the other controls,
        # so it came last (TC-056 note 1).
        QWidget.setTabOrder(self.query, self.search_button)
        QWidget.setTabOrder(self.search_button, self.case_sensitive)

        self.search_button.clicked.connect(self._run_search)
        self.query.textChanged.connect(self._on_text_changed)
        self.case_sensitive.toggled.connect(self._on_options_changed)
        self.whole_word.toggled.connect(self._on_options_changed)
        self._warn_about_image_pages()

    # ---- searching ------------------------------------------------------------

    def _on_text_changed(self, text: str) -> None:
        """Typing does not search (M205.1). It clears the matches of the text before, so that Mark
        for Redaction cannot mark them under the new text."""
        self.search_button.setEnabled(bool(text.split()))   # spaces alone find nothing (#537)
        if self._shown:
            self._shown = False
            search_of(self._view).clear()
            self.results.refresh()
            self.redact_button.setEnabled(False)
        self.count_label.setText("Press Enter or click Search." if text.split() else "")

    def _on_options_changed(self) -> None:
        """A tick box changes which matches count, so the matches shown are found again. Before a
        search, there are none to change."""
        if self._shown:
            self._run_search()

    def _run_search(self) -> None:
        self.results.clear()
        self._shown = True
        self.redact_button.setEnabled(False)
        search_of(self._view).search(
            self.query.text(),
            case_sensitive=self.case_sensitive.isChecked(),
            whole_word=self.whole_word.isChecked(), to_redact=True,
            on_change=self._on_progress,
        )
        self._on_progress()   # "Searching…" from the start

    def _on_progress(self) -> None:
        """The search read a page, or ended (M205.3). The rows and the count grow as matches are
        found. Mark for Redaction waits until every page has been read: a redaction must cover
        every match the reader asked for.

        Select All and Select None wait too (TC-056 P1). Rows found after Select None arrived
        ticked, so a reader who chose a few marked 22,060. The owner's choice (2026-12-10).
        """
        search = search_of(self._view)
        self.results.extend()
        count = search.position()[1]
        running = search.running()
        self.select_all_button.setEnabled(not running)
        self.select_none_button.setEnabled(not running)
        self._sync_mark()
        if count:
            summary = search.unseen_summary()
            # Text the page does not show is found too (M200), and each row says why.
            unseen = f" Not all of them show on the page: {summary}." if summary else ""
            self.count_label.setText(f"{count} match{'es' if count != 1 else ''} — "
                                     f"untick any you want to keep.{unseen}")
        else:
            self.count_label.setText("Searching…" if running else "No matches.")

    def _set_all_checked(self, checked: bool) -> None:
        self.results.set_all_checked(checked)
        self._sync_mark()

    def _sync_mark(self) -> None:
        """Mark for Redaction marks the ticked rows once every page has been read: greyed out while
        the search runs, and while no row is ticked (TC-056 P1, the owner's choice, 2026-12-10)."""
        self.redact_button.setEnabled(self._shown and not search_of(self._view).running()
                                      and self.results.any_checked())

    def _warn_about_image_pages(self) -> None:
        pages = image_only_pages(self._view._vdoc)
        if not pages:
            return
        listed = ", ".join(str(p + 1) for p in pages[:8])
        more = "…" if len(pages) > 8 else ""
        self.warning.setText(
            f"⚠ {len(pages)} page{'s' if len(pages) != 1 else ''} "
            f"({listed}{more}) contain images with no text layer. "
            "Nothing on those pages can be found or redacted here — use Redact Block instead."
        )
        self.warning.setVisible(True)

    # ---- result ---------------------------------------------------------------

    def checked_hits(self) -> list[tuple[int, Box]]:
        """``(page_index, box)`` for every hit still ticked when the dialog was accepted."""
        return self.results.checked_hits()
