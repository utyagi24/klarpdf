"""Headless test fixtures, built programmatically with fitz (no binaries checked in).

PLAN.md, Verification / Headless pytest:
 * ``A.pdf`` — 3 pages, each with a unique text layer, a **multi-level** outline, and a form
   field named ``name``.
 * ``B.pdf`` — 2 pages with distinct text and a form field of the **same name** ``name`` (to
   exercise duplicate-field handling on merge).

These run with no Qt display (offscreen), so they execute in WSL, CI, and web sessions.
"""

from __future__ import annotations

import gc
import os
import pathlib
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # headless: no display needed
# Headless printing: QPrinter's only Linux backend is the CUPS plugin, which enumerates print
# destinations at construction. With no cupsd (a bare WSL box has none), libcups falls back to
# localhost:631; on WSL2 that connect never gets refused, so QPrinter(...) hangs the whole suite
# (test_printing.py). Point CUPS at a dead domain socket so it fails fast — the tests render to PDF
# and need no real printer. setdefault keeps a real CUPS setup (or CI's) if one is configured.
os.environ.setdefault("CUPS_SERVER", "/dev/null")

import importlib.util

import pymupdf as fitz
import pytest

#: Is the GUI toolkit installed at all? (M115.1)
#:
#: Normally yes — every lock this project tests with carries PySide6. The exception is the `bridge`
#: CI job, which installs **`requirements-mcp.txt`**, the lock a bridge *user* installs: it has no
#: PySide6 and no pypdf on purpose, because the server never touches either. That job exists because
#: nothing had ever run a line of code against that lock, which is how the app and the bridge came
#: to be on different PyMuPDF builds for three months (M115).
#:
#: The three `autouse` fixtures below all reach into Qt, so without this they would error the
#: *setup* of every bridge test — before any test body ran — and the job would report a wall of
#: errors that say nothing about the bridge. Each returns early instead: there are no widgets to
#: destroy, no modal to intercept and no debounce to zero out when the toolkit is not installed.
#:
#: ``find_spec`` rather than a ``try: import``: it answers "is it installed" **without importing
#: it**, so this line does not pull ~60 MB of Qt into the interpreter a moment earlier than the
#: suite would have anyway.
GUI_INSTALLED = importlib.util.find_spec("PySide6") is not None

# Unique, searchable strings per page so we can assert a specific page's text survived a move.
A_TEXT = ["ALPHA-zero-A0", "ALPHA-one-A1", "ALPHA-two-A2"]
B_TEXT = ["BETA-zero-B0", "BETA-one-B1"]


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """Name every skipped test at the end of a run, with the reason beside it (M125).

    **Why this is not just `-rs`.** pytest's own short summary prints `path:line: reason`, which
    tells a reader where to look rather than what did not run — they still have to open the file to
    learn the test's name. That matters here more than it usually would, because the skip count is
    genuinely confusing: it differs by platform (5 tests are platform-locked and can only ever run on
    one OS) *and* by shell on the same machine, since `pdftotext` sits on Git Bash's PATH but not
    PowerShell's. "7 skipped" on its own is a puzzle; "7 skipped, and here they are" is a report.

    The names carry the answer now — a `_windows_only` or `_posix_only` suffix says why a skip was
    inevitable rather than suspicious — so printing them is what makes the naming convention visible
    at the moment someone is looking at the number.
    """
    skipped = terminalreporter.stats.get("skipped", [])
    if not skipped:
        return

    # ASCII on purpose: this line lands in CI logs and in consoles whose encoding is not UTF-8,
    # and a mojibaked header on the one report meant to remove confusion would be its own joke.
    terminalreporter.write_sep("-", f"{len(skipped)} skipped - what did NOT run here")
    for report in skipped:
        # For a skip, `longrepr` is a (path, lineno, reason) triple; the reason is prefixed
        # "Skipped: " by pytest. Fall back to the raw value if that ever stops holding.
        reason = ""
        longrepr = getattr(report, "longrepr", None)
        if isinstance(longrepr, tuple) and len(longrepr) == 3:
            reason = str(longrepr[2]).removeprefix("Skipped: ")
        elif longrepr:
            reason = str(longrepr)
        terminalreporter.write_line(f"  {report.nodeid}")
        if reason:
            terminalreporter.write_line(f"      reason: {reason}")


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_teardown(item, nextitem):
    """Destroy every widget the finished test left behind — **the suite leaked all of them**.

    Closing a window does not destroy it. ``MainWindow`` is a parentless top-level, so Qt hands
    ownership to Python — and Python could not free it either, because the overlay controllers hold
    *bound methods of the window* (``_add_annotation``, ``_set_field_value``, …) as callbacks, so
    window → view → overlay → bound method → window is a cycle that also spans into C++, where the
    collector cannot follow. ``gc.collect()`` on its own frees **nothing** (measured).

    So every test that opened a document left the whole window alive. Measured on the CI runner
    before this hook: **~107,000 live widgets, ~16,000 of them top-level, and 8 GiB RSS** by the end
    of the suite, growing linearly from the first twenty-five tests. That is what has been
    segfaulting the Ubuntu runner — memory exhaustion inside whatever allocation happened to be next,
    which is why the crash reported itself from ``QGraphicsView``'s constructor in a test that had
    nothing to do with the change, and why the *reported* test moved with every edit. After this
    hook: **0 widgets, 0 top-level, a flat ~200 MiB** across all of it.

    Four details, each of which cost a wrong attempt:

    * **A ``trylast`` hookwrapper, not an autouse fixture.** An autouse fixture declared here is set
      up first and therefore torn down *last*-to-first — i.e. **before** the test's own ``win``
      fixture has finished with the window. Everything after this ``yield`` runs after every
      finaliser.
    * **Drain pending events first.** The inline text-box editor defers its commit with
      ``QTimer.singleShot(0, …)``; delete the widgets first and that callback fires against a freed
      C++ object ("Internal C++ object already deleted") on the way out of an unrelated test.
    * **``sendPostedEvents(DeferredDelete)``, not ``processEvents()``.** ``processEvents`` documents
      that it does *not* deliver ``DeferredDelete`` — Qt only delivers those when the event loop that
      posted them returns, and this suite never runs one. ``deleteLater()`` alone would post events
      nothing ever collects.
    * **Clear ``PdfApp._windows``.** The registry keeps a window until its ``closeEvent`` runs, so a
      test that never closed one leaves a wrapper pointing at an object destroyed here; the next
      test's fixture then calls ``.close()`` on it and dies. The registry must not outlive the
      widgets.

    Deliberately **not** ``close()``: ``closeEvent`` prompts on a dirty document, and the
    ``_no_real_modals`` guard would turn that into a baffling teardown error. Destroying a widget
    does not run ``closeEvent``, and everything that hook releases (render copies, cache entries,
    file handles) is released by destruction anyway.
    """
    yield
    if not GUI_INSTALLED:
        return              # no toolkit, no widgets to destroy — see GUI_INSTALLED
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return
    app.processEvents()                       # let deferred callbacks finish while their widgets live
    registry = getattr(app, "_windows", None)
    if registry is not None:
        registry.clear()
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()


@pytest.fixture(autouse=True)
def _no_real_modals(monkeypatch):
    """Turn any unexpected modal dialog into a loud failure. Offscreen, a real modal blocks
    forever — nothing can click it — and it has deadlocked the suite twice: a stale
    file-changed prompt from a lingering closed window, then a "Save failed" error box whose
    underlying exception the hang swallowed. Tests that exercise a prompt patch the
    ``_confirm_*`` / provider seam *above* these Qt calls (their per-test monkeypatch overrides
    this one), so anything reaching a real Qt modal is a bug — and the message raised here
    carries the dialog's text, so the root cause lands in the failure output.

    Skipped when the toolkit is absent — nothing there can raise a modal (see ``GUI_INSTALLED``)."""
    if not GUI_INSTALLED:
        return
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

    def deny(cls_name: str, method: str):
        def raiser(*args, **kwargs):
            raise AssertionError(f"unexpected modal {cls_name}.{method} in headless test: {args!r}")

        return raiser

    for method in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(QMessageBox, method, staticmethod(deny("QMessageBox", method)))
    monkeypatch.setattr(QMessageBox, "exec", deny("QMessageBox", "exec"))
    for method in ("getInt", "getText", "getItem"):
        monkeypatch.setattr(QInputDialog, method, staticmethod(deny("QInputDialog", method)))
    for method in ("getOpenFileName", "getSaveFileName"):
        monkeypatch.setattr(QFileDialog, method, staticmethod(deny("QFileDialog", method)))


@pytest.fixture(autouse=True)
def _instant_search(monkeypatch):
    """Run live search synchronously. In the app a keystroke only *schedules* the search
    (``SEARCH_DEBOUNCE_MS``), because one full-document scan per keystroke made a 320-page file
    unusable; tests type with ``setText`` and assert on the result in the next line, with no event
    loop to let a timer fire. ``test_search_perf.py`` restores the real interval to test the
    debounce itself. A search also runs to the end at once.

    Skipped when the toolkit is absent — ``viewer/search.py`` imports Qt at module level, and there
    is no live search to make instant without it (see ``GUI_INSTALLED``)."""
    if not GUI_INSTALLED:
        return
    import viewer.search

    monkeypatch.setattr(viewer.search, "SEARCH_DEBOUNCE_MS", 0)
    # A search reads every page before it returns, rather than one page each time the event loop
    # runs (M205.3). ``test_search_steps.py`` turns the steps back on to test them.
    monkeypatch.setattr(viewer.search, "SEARCH_IN_STEPS", False)


@pytest.fixture(autouse=True)
def _instant_zoom(monkeypatch):
    """Apply Ctrl+wheel zoom on the next event-loop pass instead of a frame later. In the app a
    wheel event only *accumulates* (``_ZOOM_COALESCE_MS``), because a burst rebuilt the scene once
    per event; tests send a detent and assert on the next line, with no event loop to let a 16 ms
    timer expire. ``test_zoom_coalescing.py`` restores the real interval to test the coalescing
    itself — the same arrangement ``_instant_search`` has with ``test_search_perf.py``.

    Skipped when the toolkit is absent, for the same reason as ``_instant_search``."""
    if not GUI_INSTALLED:
        return
    import viewer.pdf_view

    monkeypatch.setattr(viewer.pdf_view, "_ZOOM_COALESCE_MS", 0)


@pytest.fixture(autouse=True)
def _quick_pages(monkeypatch):
    """Count every page as quick to draw, so a resize draws at once. In the app a resize stretches
    the pictures of pages that took longer than ``_DRAW_BUDGET_S`` to draw, and draws them once the
    edge rests (M152.1). The first drawing in a process pays for loading fonts, and on a slow CI
    machine that can pass 30 ms, so tests that resize and then look for a picture would fail at
    random. ``test_resize_stretch.py`` sets the budget itself to test the stretching.

    Skipped when the toolkit is absent, for the same reason as ``_instant_search``."""
    if not GUI_INSTALLED:
        return
    import viewer.pdf_view

    monkeypatch.setattr(viewer.pdf_view, "_DRAW_BUDGET_S", float("inf"))


def _build(path: str, texts: list[str], field_value: str) -> None:
    doc = fitz.open()
    for i, text in enumerate(texts):
        page = doc.new_page()
        page.insert_text((72, 72 + 20 * i), text, fontsize=11)
    # A form field named "name" on page 0 (both A and B use the same name on purpose).
    widget = fitz.Widget()
    widget.field_name = "name"
    widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    widget.rect = fitz.Rect(72, 200, 272, 220)
    widget.field_value = field_value
    doc[0].add_widget(widget)
    doc.save(path)
    doc.close()


@pytest.fixture
def a_pdf(tmp_path) -> str:
    """3-page A.pdf with a multi-level outline and a ``name`` form field. Returns the path."""
    path = str(tmp_path / "A.pdf")
    _build(path, A_TEXT, field_value="A-value")
    # Multi-level outline: Chapter 1 (p1) > Section 1.1 (p2); Chapter 2 (p3).
    doc = fitz.open(path)
    doc.set_toc([[1, "Chapter 1", 1], [2, "Section 1.1", 2], [1, "Chapter 2", 3]])
    doc.saveIncr()
    doc.close()
    return path


@pytest.fixture
def b_pdf(tmp_path) -> str:
    """2-page B.pdf with a colliding ``name`` form field. Returns the path."""
    path = str(tmp_path / "B.pdf")
    _build(path, B_TEXT, field_value="B-value")
    return path


def _pdf_string_end(data: bytes, i: int) -> int:
    """The index just past the PDF string that starts at ``data[i]``: hex ``<…>``, or literal
    ``(…)``, whose parentheses nest and whose backslash escapes the byte after it."""
    if data[i:i + 1] == b"<":
        return data.index(b">", i) + 1
    depth = 0
    while True:
        byte = data[i:i + 1]
        if byte == b"\\":
            i += 2
            continue
        if byte == b"(":
            depth += 1
        elif byte == b")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1


def write_idless_pdf(path: str, texts: list[str], encryption: int | None = None) -> str:
    """Write a PDF whose trailer has **no** ``/ID`` — encrypted with an owner password only when
    ``encryption`` is given, keyed the way such a file from the field is (M161).

    PyMuPDF always writes an ``/ID``, and an encrypted file's key is made from it, so the identifier
    cannot simply be cut out afterwards. It is preset empty instead, which is what a reader assumes
    for a file with none and so makes the key the one a producer that omits ``/ID`` would have made,
    and then blanked with spaces of the same length, so no offset in the file moves. The result is
    checked before it is handed back: a fixture that quietly kept its ``/ID`` would pass every test
    it exists to fail.

    The blank has to find the end of the array by reading its two strings, not by looking for the
    first ``]``. MuPDF writes the random second element as a hex string, and about once in 70 saves
    as a literal one, which about once in 750 holds a ``]`` of its own. Cut there, the trailer broke,
    MuPDF repaired the file without its ``/Encrypt``, and the self-check failed CI's Windows job
    (M161).
    """
    doc = fitz.open()
    for text in texts:
        doc.new_page().insert_text((72, 72), text, fontsize=14)
    doc.xref_set_key(-1, "ID", "[<> <>]")
    if encryption is None:
        doc.save(path)
    else:
        doc.save(path, encryption=encryption, owner_pw="owner",
                 permissions=int(fitz.PDF_PERM_PRINT | fitz.PDF_PERM_ANNOTATE))
    doc.close()

    data = pathlib.Path(path).read_bytes()
    start = data.index(b"/ID", data.rindex(b"trailer"))
    end = data.index(b"[", start) + 1
    for _ in range(2):
        while data[end:end + 1].isspace():
            end += 1
        end = _pdf_string_end(data, end)
    end = data.index(b"]", end) + 1
    pathlib.Path(path).write_bytes(data[:start] + b" " * (end - start) + data[end:])
    with fitz.open(path) as check:
        assert not check.is_repaired, "blanking the /ID broke the trailer"
        assert not check.needs_pass, "fixture is not openable without a password"
        assert check.xref_get_key(-1, "ID")[0] == "null", "fixture kept its /ID"
        assert bool(check.metadata["encryption"]) == (encryption is not None)
    return path


#: The limits :func:`write_locked_pdf` writes: printing and screen readers allowed, copying and
#: changes not. ``/P`` reads -3388.
LOCK_LIMITS = int(fitz.PDF_PERM_PRINT | fitz.PDF_PERM_ACCESSIBILITY)


def write_locked_pdf(
    path: str, *, method: int, opening: str | None, owner: str, pages: int = 3,
    limits: int = LOCK_LIMITS,
) -> str:
    """A locked PDF with ``limits`` (M202). ``opening=None`` makes one that opens freely.

    Page ``n`` reads ``Page n Uniqueword<n>`` and carries a note ``Secretnote<n>``, a text field
    ``field<n>`` holding ``Secretvalue<n>``, and a bookmark ``Chapter <n>``, so a test can tell
    which pages, and which of their objects, a copy holds.
    """
    doc = fitz.open()
    for n in range(1, pages + 1):
        page = doc.new_page()
        page.insert_text((72, 100), f"Page {n} Uniqueword{n}", fontsize=12)
        page.add_text_annot((72, 300), f"Secretnote{n}")
        widget = fitz.Widget()
        widget.field_name = f"field{n}"
        widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        widget.rect = fitz.Rect(72, 400, 300, 420)
        widget.field_value = f"Secretvalue{n}"
        page.add_widget(widget)
    doc.set_toc([[1, f"Chapter {n}", n] for n in range(1, pages + 1)])
    keywords: dict[str, object] = {"encryption": method, "owner_pw": owner, "permissions": limits}
    if opening is not None:
        keywords["user_pw"] = opening
    doc.save(path, **keywords)
    doc.close()
    return path


def lock_entries(path: str) -> dict[str, str]:
    """The entries of ``path``'s encryption dictionary that hold its lock (M202).

    ``O`` and ``U`` check the two passwords, ``OE`` and ``UE`` hold the key under each of them
    (AES-256 only), ``P`` and ``Perms`` hold the limits, and ``V``, ``R`` and ``Length`` name the
    method. Two files with the same entries open with the same passwords and the same limits. An
    RC4 or AES-128 key is also made from the first element of ``/ID``, so that is returned too.
    ``{}`` for a file with no lock.
    """
    with fitz.open(path) as doc:
        if doc.xref_get_key(-1, "Encrypt")[0] == "null":
            return {}
        entries = {
            key: doc.xref_get_key(-1, f"Encrypt/{key}")[1]
            for key in ("O", "U", "OE", "UE", "P", "Perms", "V", "R", "Length")
        }
        trailer_id = doc.xref_get_key(-1, "ID")[1]
        first = re.match(r"\[\s*(<[^>]*>|\((?:\\.|[^\\)])*\))", trailer_id)
        entries["ID0"] = first.group(1) if first else trailer_id
        return entries


#: The one line of text :func:`write_gapped_xref_pdf` draws.
GAPPED_XREF_TEXT = "Minimum to open - $25.00"


def write_gapped_xref_pdf(path: str, table: str) -> str:
    """Write a one-page PDF whose cross-reference table leaves object number 3 out (M196, #501).

    Its objects are numbered 1, 2, 4, 5 and 6. Nothing refers to 3, and the table has no entry
    for it, not even a free one. Brave saves files like this, and MuPDF's object-stream step
    failed on them. PyMuPDF lists every number it writes, so the file is written by hand.

    ``table`` is the form of the cross-reference table:

    * ``"plain"``: an uncompressed table in two sections, ``0 3`` and ``4 3``, as Brave writes it.
    * ``"stream"``: a cross-reference stream (PDF 1.5) whose ``/Index`` is ``[0 3 4 4]``.

    The result is checked before it is handed back: MuPDF must open it without repairing it, and
    must find no entry for object 3. A fixture that MuPDF repaired would have a complete table again.
    """
    content = b"BT /F1 24 Tf 72 700 Td (" + GAPPED_XREF_TEXT.encode() + b") Tj ET"
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
        4: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 5 0 R"
           b" /Resources << /Font << /F1 6 0 R >> >> >>",
        5: b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        6: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    data = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for number, body in objects.items():
        offsets[number] = len(data)
        data += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    table_at = len(data)
    if table == "plain":
        def entry(number: int) -> bytes:
            return b"%010d 00000 n\r\n" % offsets[number]

        data += b"xref\n0 3\n0000000000 65535 f\r\n" + entry(1) + entry(2)
        data += b"4 3\n" + entry(4) + entry(5) + entry(6)
        data += b"trailer\n<< /Size 7 /Root 1 0 R >>\n"
    elif table == "stream":
        # Each row is a type byte, a 4-byte offset and a 2-byte generation (/W [1 4 2]). The last
        # row is the cross-reference stream itself, object 7.
        rows = [(0, 0, 65535)] + [(1, offsets[n], 0) for n in (1, 2, 4, 5, 6)] + [(1, table_at, 0)]
        packed = b"".join(bytes([kind]) + at.to_bytes(4, "big") + gen.to_bytes(2, "big")
                          for kind, at, gen in rows)
        data += (b"7 0 obj\n<< /Type /XRef /Size 8 /Index [0 3 4 4] /W [1 4 2] /Root 1 0 R"
                 b" /Length %d >>\nstream\n" % len(packed) + packed + b"\nendstream\nendobj\n")
    else:
        raise ValueError(f"unknown table form {table!r}")
    data += b"startxref\n%d\n%%%%EOF\n" % table_at
    pathlib.Path(path).write_bytes(bytes(data))

    with fitz.open(path) as check:
        assert not check.is_repaired, "MuPDF repaired the fixture, so its table is complete again"
        with pytest.raises(RuntimeError, match="cannot find object in xref"):
            check.xref_object(3)
        assert check[0].get_text().strip() == GAPPED_XREF_TEXT
    return path


def write_top_aligned_textbox(path: str) -> str:
    """Write one of our text boxes as every version up to v0.20.0 saved it (M164): drawn by PyMuPDF
    alone, so its text sits at the top of the box. A box a person has already lined up against a
    form must stay where this file has it. The result is checked, since a fixture that came out
    centred would pass the tests it exists to fail.
    """
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Print Name: ______________________", fontsize=12)
    box = page.add_freetext_annot(fitz.Rect(150, 82, 230, 102), "JANE DOE", fontsize=12,
                                  fontname="helv", text_color=(0, 0, 0))
    box.set_info(title="klarpdf")
    box.update()
    doc.save(path)
    doc.close()
    with fitz.open(path) as check:
        page = check[0]
        (line,) = [line for block in page.first_annot.get_text("rawdict")["blocks"]
                   for line in block.get("lines", [])]
        assert line["spans"][0]["chars"][0]["origin"][1] == pytest.approx(82 + 9.6, abs=0.01), \
            "fixture's text is not at the top of its box"
    return path


def write_narrow_textbox(path: str, short_by: float = 0.5, text: str = "JANE DOE", **kwargs) -> str:
    """Write one of our text boxes with its ``/Rect`` narrower than its text (M166, #430), as
    another program can leave one. Its drawing was made wider, so it holds the text on one line, and
    its ``/BBox`` is narrowed with the ``/Rect``, or a viewer would squeeze the text to fit. Checked,
    since a box that came out wide enough would pass the tests it exists to fail."""
    fontsize = kwargs.get("fontsize", 12)
    fontname = kwargs.get("fontname", "helv")
    width = max(fitz.get_text_length(line, fontname=fontname, fontsize=fontsize)
                for line in text.split("\n"))
    doc = fitz.open()
    page = doc.new_page()
    box = page.add_freetext_annot(fitz.Rect(150, 82, 400, 102), text, **{
        "fontsize": fontsize, "fontname": fontname, **kwargs})
    box.set_info(title="klarpdf")
    box.update()
    narrowed = f"[150 740 {150 + width - short_by:.3f} 760]"
    doc.xref_set_key(box.xref, "Rect", narrowed)
    doc.xref_set_key(int(doc.xref_get_key(box.xref, "AP/N")[1].split()[0]), "BBox", narrowed)
    doc.save(path)
    doc.close()
    with fitz.open(path) as check:
        page = check[0]                 # held: an annotation's .rect crashes once its page is gone
        annot = page.first_annot
        assert annot.rect.width < width, "fixture's box is not narrower than its text"
        assert annot._getAP().count(b"Tj") == text.count("\n") + 1, "fixture's drawing wrapped"
    return path


def write_cut_off_textbox(path: str) -> str:
    """Write a one-line box a save has already wrapped (M166, #430): 1.5 pt too narrow and 13.5 pt
    tall, the size Edge left a box in the owner's form. Its drawing holds two lines, and the second
    is wholly below the box, so no viewer shows it. ``/Contents`` still holds the whole text."""
    text = "JANE DOE"
    width = fitz.get_text_length(text, fontname="helv", fontsize=12)
    doc = fitz.open()
    page = doc.new_page()
    box = page.add_freetext_annot(fitz.Rect(150, 82, 150 + width - 1.5, 95.5), text, fontsize=12,
                                  fontname="helv")
    box.set_info(title="klarpdf")
    box.update()
    doc.save(path)
    doc.close()
    with fitz.open(path) as check:
        page = check[0]
        annot = page.first_annot
        assert annot._getAP().count(b"Tj") == 2, "fixture's drawing did not wrap"
        assert "DOE" not in annot.get_text("text"), "fixture's second line is not cut off"
    return path


#: How PyMuPDF paints a text box's background in the box's drawing: a rectangle, filled
#: (``… re\nf\n``). A test's own check, so it does not lean on the lexer it is testing.
FILLED_RECT = re.compile(rb"\bre\s+f\b")


def write_edge_moved_textbox(path: str, author: str = "klarpdf") -> str:
    """Write one of our text boxes as Microsoft Edge saves it after moving it (M163, #426).

    Edge keeps the author tag, adds ``/C [0 0 0]`` and draws the box with no background. The real
    file holds personal data, so this makes the same change to a box PyMuPDF drew: ``/C`` is set
    after the drawing, which therefore paints no fill. The result is checked before it is handed
    back, since a fixture whose drawing did fill would pass the tests it exists to fail.
    """
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Print Name: ______________________", fontsize=12)
    box = page.add_freetext_annot(fitz.Rect(150, 82, 230, 102), "JANE DOE", fontsize=12,
                                  fontname="helv", text_color=(0, 0, 0))
    box.set_info(title=author)
    box.update()
    doc.xref_set_key(box.xref, "C", "[0 0 0]")
    doc.save(path)
    doc.close()
    with fitz.open(path) as check:
        annot = check[0].first_annot
        assert check.xref_get_key(annot.xref, "C") == ("array", "[0 0 0]"), "fixture lost its /C"
        assert not FILLED_RECT.search(annot._getAP()), "fixture's drawing paints a fill"
    return path


# ---- forms as they arrive in the wild (M94, modelled on the SSA-3 of TC-002) ----


def cropped_doc(crop: str = "[100 242 400 642]", rotation: int = 0) -> fitz.Document:
    """A 612 x 792 page that shows only ``crop`` (a PDF ``/CropBox``): from (100, 150) to (400, 550)
    measured from the top, by default. One line is in the part shown. Three are outside it: left,
    below, and beyond even the page's right edge (M200, #526)."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((150, 200), "Shown alpha", fontsize=11)
    page.insert_text((20, 100), "Left bravo", fontsize=11)
    page.insert_text((150, 700), "Below charlie", fontsize=11)
    page.insert_text((640, 300), "Beyond delta", fontsize=11)
    doc.xref_set_key(page.xref, "CropBox", crop)
    doc.xref_set_key(page.xref, "Rotate", str(rotation))
    return fitz.open("pdf", doc.tobytes())


def clipped_doc() -> fitz.Document:
    """A page that draws "Cash equivalents" and cuts off "Ca", as a table cell narrower than its
    words does (M200). The page shows "sh equivalents"; Poppler reads "Cash"."""
    source = fitz.open()
    source.new_page(width=300, height=200).insert_text((50, 100), "Cash equivalents", fontsize=12)
    doc = fitz.open()
    page = doc.new_page(width=300, height=200)
    page.show_pdf_page(page.rect, source, 0, clip=fitz.Rect(70, 0, 300, 200))
    return fitz.open("pdf", doc.tobytes())


def covered_doc(rotation: int = 0) -> fitz.Document:
    """A page of text drawn so that a reader sees none or part of it, beside text that shows (M201,
    #533, #536). The shapes of the owner's TC-048 and TC-049 test files ``f11_covered.pdf`` and
    ``f14_half_ink.pdf``, and two controls:

    * "Shown words", in black.
    * "Whitecovered", "Greycovered" and "Imagecovered": black, each under a white box, a grey box
      or a picture drawn after it. None of them shows.
    * "Halfwhite": black, with a white box drawn over its second half. "Half" shows.
    * "Visibleword Whiteword": one black word and one white word on a line. The first shows.
    * "Onbanner": white, on a black box drawn before it. It shows (#547 on a turned page).
    * "Onground": black, on a white box drawn before it, as some files draw a white box the size
      of the page under its text. It shows.
    * "Onblack": black, on a black box drawn before it. None of it shows: dark on dark is found as
      white on white is (the owner, 2026-12-06).
    """
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 100), "Shown words", fontsize=12)
    for y, word, fill in ((150, "Whitecovered", (1, 1, 1)), (200, "Greycovered", (0.6, 0.6, 0.6))):
        page.insert_text((72, y), word, fontsize=12)
        page.draw_rect(fitz.Rect(70, y - 15, 200, y + 5), color=fill, fill=fill)
    page.insert_text((72, 250), "Imagecovered", fontsize=12)
    picture = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 20, 4), False)
    picture.set_rect(picture.irect, (200, 120, 40))
    page.insert_image(fitz.Rect(70, 235, 200, 255), pixmap=picture, keep_proportion=False)
    page.insert_text((72, 300), "Halfwhite", fontsize=12)
    page.draw_rect(fitz.Rect(97, 285, 140, 305), color=(1, 1, 1), fill=(1, 1, 1))
    page.insert_text((72, 350), "Visibleword", fontsize=12)
    page.insert_text((150, 350), "Whiteword", fontsize=12, color=(1, 1, 1))
    page.draw_rect(fitz.Rect(70, 385, 200, 405), color=(0, 0, 0), fill=(0, 0, 0))
    page.insert_text((72, 400), "Onbanner", fontsize=12, color=(1, 1, 1))
    page.draw_rect(fitz.Rect(70, 435, 200, 455), color=(1, 1, 1), fill=(1, 1, 1))
    page.insert_text((72, 450), "Onground", fontsize=12)
    page.draw_rect(fitz.Rect(70, 485, 200, 505), color=(0, 0, 0), fill=(0, 0, 0))
    page.insert_text((72, 500), "Onblack", fontsize=12)
    doc.xref_set_key(page.xref, "Rotate", str(rotation))
    return fitz.open("pdf", doc.tobytes())


def grounded_doc(width: float = 612, height: float = 792) -> fitz.Document:
    """A page with a white box the size of the page drawn under its text, as the SpaceX prospectus
    and the Cisco annual report draw (#558). Three black lines hold 15 "c"s, which show. "chalk",
    white on the white box, holds one more, which does not."""
    doc = fitz.open()
    page = doc.new_page(width=width, height=height)
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    for y in (100, 130, 160):
        page.insert_text((72, y), "a cat can catch cod", fontsize=12)
    page.insert_text((72, 200), "chalk", fontsize=12, color=(1, 1, 1))
    return fitz.open("pdf", doc.tobytes())


def record_drawings(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The zoom of each picture drawn from a kept display list from now on: 1 for the page at its
    own size, 4 for the check's 288 dpi (M205.2)."""
    zooms: list[float] = []
    real = fitz.DisplayList.get_pixmap

    def recording(self: fitz.DisplayList, matrix: fitz.Matrix | None = None, *args: object,
                  **kwargs: object) -> fitz.Pixmap:
        zooms.append(1.0 if matrix is None else matrix.a)
        return real(self, matrix, *args, **kwargs)

    monkeypatch.setattr(fitz.DisplayList, "get_pixmap", recording)
    return zooms


def angled_doc() -> fitz.Document:
    """Pages where a word's upright box covers text that is not part of it (M208, #573).

    1. The page of #573: three lines "John Smith, account 4417-9902-5531", and a large grey "SAMPLE"
       drawn at 30 degrees across the lower two.
    2. Four lines "the quick brown fox jumps", and a large upright "WATERMARK" drawn over them.
    3. "Smithsonian Institute papers" three times: turned a quarter, upside down, and level.
    4. "SAMPLE TEXT", two words drawn at 30 degrees, over one level line "John Smith, account".
    """
    doc = fitz.open()
    page = doc.new_page()
    for y in (400, 430, 460):
        page.insert_text((72, y), "John Smith, account 4417-9902-5531", fontsize=12)
    page.insert_text((120, 480), "SAMPLE", fontsize=60, color=(0.8, 0.8, 0.8),
                     morph=(fitz.Point(120, 480), fitz.Matrix(-30)))
    page = doc.new_page()
    for y in (300, 330, 360, 390):
        page.insert_text((72, y), "the quick brown fox jumps", fontsize=12)
    page.insert_text((60, 370), "WATERMARK", fontsize=90, color=(0.85, 0.85, 0.85))
    page = doc.new_page()
    page.insert_text((100, 400), "Smithsonian Institute papers", fontsize=14, rotate=90)
    page.insert_text((400, 300), "Smithsonian Institute papers", fontsize=14, rotate=180)
    page.insert_text((72, 600), "Smithsonian Institute papers", fontsize=14)
    page = doc.new_page()
    page.insert_text((72, 430), "John Smith, account", fontsize=12)
    page.insert_text((120, 480), "SAMPLE TEXT", fontsize=60, color=(0.8, 0.8, 0.8),
                     morph=(fitz.Point(120, 480), fitz.Matrix(-30)))
    return fitz.open("pdf", doc.tobytes())


def respelled_doc(line: str, spelled: dict[str, str]) -> fitz.Document:
    """A page that draws ``line`` in Helvetica, and reads each letter of ``spelled`` back as the
    character it maps to, through the font's ``/ToUnicode`` map (M208).

    How a test puts characters on a page that no built-in font draws: a narrow no-break space, a
    control character, a letter written right to left. Each is drawn as the letter it replaces.
    """
    pairs = "".join(f"<{ord(a):02X}> <{ord(b):04X}>\n" for a, b in spelled.items())
    cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            "/CMapName /Respelled def /CMapType 2 def\n"
            "1 begincodespacerange <00> <FF> endcodespacerange\n"
            f"{len(spelled)} beginbfchar\n{pairs}endbfchar\n"
            "endcmap CMapName currentdict /CMap defineresource pop end end")
    doc = fitz.open()
    page = doc.new_page()
    unicode_map = doc.get_new_xref()
    doc.update_object(unicode_map, "<<>>")
    doc.update_stream(unicode_map, cmap.encode())
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                            f"/Encoding /WinAnsiEncoding /ToUnicode {unicode_map} 0 R >>")
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, f"BT /F1 12 Tf 72 700 Td ({line}) Tj ET".encode())
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
    return fitz.open("pdf", doc.tobytes())


def unsized_word_doc() -> fitz.Document:
    """A line "Patent Number United States 8,301 the end" whose "United States" has no width. Its
    letters are in the text and take no room on the page, and ``get_text("words")`` leaves them out.

    A bank's fee schedule has such letters (TC-059): its tags give the letters "No. US" the
    replacement text "Number United States", and PyMuPDF leaves "United States" with no width. This
    page gets letters with no width from its font instead."""
    widths = " ".join("0" if 128 <= code <= 137 else "556" for code in range(32, 256))
    doc = fitz.open()
    page = doc.new_page()
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type "
                            "/Encoding /BaseEncoding /WinAnsiEncoding /Differences [128 /U /n /i /t /e /d "
                            f"/space /S /a /s] >> /FirstChar 32 /LastChar 255 /Widths [{widths}] >>")
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, b"BT /F1 12 Tf 72 700 Td (Patent Number ) Tj <8081828384858687838883" +
                      b"8489> Tj ( 8,301 the end) Tj ET")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
    return fitz.open("pdf", doc.tobytes())


def _content_page(doc: fitz.Document, content: bytes, fonts: dict[str, int], extra: str = "") -> fitz.Page:
    """A new page of ``doc`` that runs ``content``, with ``fonts`` by name and ``extra`` resources."""
    page = doc.new_page()
    stream = doc.get_new_xref()
    doc.update_object(stream, "<<>>")
    doc.update_stream(stream, content)
    names = " ".join(f"/{name} {xref} 0 R" for name, xref in fonts.items())
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << {names} >> {extra} >>")
    doc.xref_set_key(page.xref, "Contents", f"{stream} 0 R")
    return page


def _unicode_map(doc: fitz.Document, pairs: dict[int, int], code_bytes: int) -> int:
    """A ``/ToUnicode`` map that reads each code of ``pairs`` as the character it gives."""
    width = 2 * code_bytes
    entries = "".join(f"<{code:0{width}X}> <{char:04X}>\n" for code, char in pairs.items())
    cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            "/CMapName /Replaced def /CMapType 2 def\n"
            f"1 begincodespacerange <{'00' * code_bytes}> <{'FF' * code_bytes}> endcodespacerange\n"
            f"{len(pairs)} beginbfchar\n{entries}endbfchar\n"
            "endcmap CMapName currentdict /CMap defineresource pop end end")
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, cmap.encode())
    return xref


def replaced_doc() -> fitz.Document:
    """Pages whose text the page does not show as it reads, each a shape from the owner's test
    folder (M209, #579). Each line is near the top of its page, in 12 pt type.

    1. #579's page: "Patent No. US 8,301,530B2.", whose tags give "No. US" the replacement text
       "Number United States", as page 18 of the bank's fee schedule does.
    2. "make withdrawals at an ATM or financial", whose "ATM" has the replacement text
       "A T M (ATM)", as page 6 of the same file does.
    3. "Invoice number 6KNSJA3E-0001", in a font that says nothing about the hyphen's shape, which
       has the replacement text "-": the invoice in the owner's test folder.
    4. "Chinese: 音 and 音", each "音" drawn with a shape the font reads as the look-alike symbol
       "⾳". The first has the replacement text "音", the second none: the Sony manual's page 116.
    5. "speciﬁed", with "fi" drawn as one joined shape and no replacement text: the Java page.
    6. "SEC Registration Fee 10,357,500", then the same line set to draw nothing, 0.9 pt lower and
       0.4 pt to the left: SpaceX's prospectus, page 60.
    7. A grey picture with "Stoneridge Customer" over it, set to draw nothing, and no drawn text: a
       scan with recognised text.
    8. "Member FDIC.", whose "FDIC" has the replacement text "F D I C", kept in a named resource
       rather than in the page's content.
    """
    doc = fitz.open()
    helvetica = doc.get_new_xref()
    doc.update_object(helvetica, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                                 "/Encoding /WinAnsiEncoding >>")
    fonts = {"F1": helvetica}
    _content_page(doc, b"BT /F1 12 Tf 72 700 Td (Patent ) Tj /Span <</ActualText (Number United States)>> BDC"
                       b" (No. US) Tj EMC ( 8,301,530B2.) Tj ET", fonts)
    _content_page(doc, b"BT /F1 12 Tf 72 700 Td (make withdrawals at an ) Tj /Span <</ActualText "
                       b"(A T M \\(ATM\\))>> BDC (ATM) Tj EMC ( or financial) Tj ET", fonts)
    # 3. PyMuPDF embeds the font with a map for every shape. The map is replaced by one that leaves
    # out the hyphen's shape, as the invoice's font leaves it out.
    page = doc.new_page()
    page.insert_font(fontname="F9", fontbuffer=fitz.Font("helv").buffer)
    page.insert_text((72, 100), "Invoice number 6KNSJA3E-0001", fontname="F9", fontsize=12)
    glyphs = re.findall(rb"<([0-9a-f]+)>", page.read_contents())[0].decode()
    codes = [int(glyphs[i:i + 4], 16) for i in range(0, len(glyphs), 4)]
    letters = dict(zip(codes, map(ord, "Invoice number 6KNSJA3E-0001"), strict=True))
    hyphen = codes["Invoice number 6KNSJA3E-0001".index("-")]
    type0 = page.get_fonts()[0][0]
    unicode_map = _unicode_map(doc, {code: char for code, char in letters.items() if code != hyphen}, 2)
    doc.xref_set_key(type0, "ToUnicode", f"{unicode_map} 0 R")
    split = glyphs.index(f"{hyphen:04x}")
    doc.update_stream(page.get_contents()[0], (
        f"BT /F9 12 Tf 72 700 Td <{glyphs[:split]}> Tj /Span <</ActualText <FEFF002D>>> BDC "
        f"<{hyphen:04x}> Tj EMC <{glyphs[split + 4:]}> Tj ET").encode())
    # 4. "A" is read as U+2FB3, the look-alike of U+97F3.
    lookalike = doc.get_new_xref()
    doc.update_object(lookalike, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding "
                                 f"/ToUnicode {_unicode_map(doc, {0x41: 0x2FB3}, 1)} 0 R >>")
    _content_page(doc, b"BT /F1 12 Tf 72 700 Td (Chinese: ) Tj /F2 12 Tf /Span <</ActualText <FEFF97F3>>> BDC"
                       b" (A) Tj EMC /F1 12 Tf ( and ) Tj /F2 12 Tf (A) Tj ET", {"F1": helvetica, "F2": lookalike})
    # 5. Code 174 drawn as the joined shape "fi", which reads as U+FB01.
    joined = doc.get_new_xref()
    doc.update_object(joined, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding "
                              "/BaseEncoding /WinAnsiEncoding /Differences [174 /fi] >> >>")
    _content_page(doc, b"BT /F1 12 Tf 72 700 Td (speci\\256ed) Tj ET", {"F1": joined})
    _content_page(doc, b"BT /F1 12 Tf 72 700 Td (SEC Registration Fee 10,357,500) Tj ET "
                       b"BT 3 Tr /F1 12 Tf 71.6 699.1 Td (SEC Registration Fee 10,357,500) Tj ET", fonts)
    page = doc.new_page()
    # A pixel a point, alternately dark and light: ink under every letter, as a scan has.
    grey = fitz.Pixmap(fitz.csGRAY, fitz.IRect(0, 0, 260, 25), False)
    grey.set_rect(grey.irect, (200,))
    for x in range(0, 260, 2):
        grey.set_rect(fitz.IRect(x, 0, x + 1, 25), (40,))
    page.insert_image(fitz.Rect(60, 80, 320, 105), pixmap=grey)
    page.insert_text((72, 100), "Stoneridge Customer", fontsize=12, render_mode=3)
    properties = doc.get_new_xref()
    doc.update_object(properties, "<< /ActualText (F D I C) >>")
    page = _content_page(doc, b"BT /F1 12 Tf 72 700 Td (Member ) Tj /Span /P0 BDC (FDIC) Tj EMC (.) Tj ET", fonts,
                         f"/Properties << /P0 {properties} 0 R >>")
    return fitz.open("pdf", doc.tobytes())


def _scan_page(doc: fitz.Document, lines: list[str]) -> fitz.Page:
    """A page that is a grey picture, with ``lines`` over it set to draw nothing: a scan with
    recognised text. A pixel a point, alternately dark and light, so there is ink under every
    letter."""
    page = doc.new_page()
    grey = fitz.Pixmap(fitz.csGRAY, fitz.IRect(0, 0, 400, 100), False)
    grey.set_rect(grey.irect, (200,))
    for x in range(0, 400, 2):
        grey.set_rect(fitz.IRect(x, 0, x + 1, 100), (40,))
    page.insert_image(fitz.Rect(60, 80, 460, 180), pixmap=grey)
    for i, line in enumerate(lines):
        page.insert_text((72, 100 + 14 * i), line, fontsize=12, render_mode=3)
    return page


#: A drawn line of :func:`copy_rule_doc`, and digits set to draw nothing in place of each of its
#: letters: in Courier, whose letters are all one width, each digit lies at a drawn letter's place.
NOTICE = "The quarterly notice is enclosed."
LETTER_FOR_LETTER = "".join(" " if c == " " else "0123456789"[i % 10] for i, c in enumerate(NOTICE))

#: The recognised text of :func:`copy_rule_doc`'s scans.
SCAN_LINES = ["Borrower: John Smith", "Account 4417-9902-5531", "Balance due: 12,450.00"]


def copy_rule_doc() -> fitz.Document:
    """Pages where text set to draw nothing lies on drawn text, and is or is not a copy of it
    (TC-060, M209).

    1. A scan of :data:`SCAN_LINES`, with a large drawn "PAID" stamp across them.
    2. The same scan, with a drawn footer "Signed in Dublin, California" 13 pt below its last line.
    3. A drawn "The quarterly notice is enclosed.", with "PIN 7731 wire to 5500-1234" over it, set
       to draw nothing: text that says something else.
    4. A drawn "the Company’s shares", with a copy of it set to draw nothing 0.9 pt lower, as
       SpaceX's prospectus holds one. The copy writes a straight quote where the page draws a curly
       one.
    5. :data:`NOTICE`, drawn, with :data:`LETTER_FOR_LETTER` over it, set to draw nothing: each of
       its digits at the place of a drawn letter, and none the same.
    """
    doc = fitz.open()
    page = _scan_page(doc, SCAN_LINES)
    page.insert_text((150, 140), "PAID", fontsize=72, color=(0.8, 0, 0))
    page = _scan_page(doc, SCAN_LINES)
    page.insert_text((72, 100 + 14 * 2 + 13), "Signed in Dublin, California", fontsize=10)
    page = doc.new_page()
    page.insert_text((72, 100), "The quarterly notice is enclosed.", fontsize=12)
    page.insert_text((72, 100), "PIN 7731 wire to 5500-1234", fontsize=12, render_mode=3)
    page = doc.new_page()
    page.insert_font(fontname="F9", fontbuffer=fitz.Font("helv").buffer)   # one that has a curly quote
    page.insert_text((72, 100), "the Company\u2019s shares", fontname="F9", fontsize=12)
    page.insert_text((71.6, 100.9), "the Company's shares", fontname="F9", fontsize=12, render_mode=3)
    page = doc.new_page()
    page.insert_text((72, 100), NOTICE, fontname="cour", fontsize=12)
    page.insert_text((72, 100), LETTER_FOR_LETTER, fontname="cour", fontsize=12, render_mode=3)
    return fitz.open("pdf", doc.tobytes())


def tagged_replacement_doc() -> fitz.Document:
    """#579's page as the bank's file holds it (M209): the page marks "No. US" with a tag number
    alone, and the file's tags give that tag the replacement text "Number United States"."""
    doc = fitz.open()
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    page = _content_page(doc, b"BT /F1 12 Tf 72 700 Td (Patent ) Tj /Span <</MCID 0>> BDC (No. US) Tj EMC"
                              b" ( 8,301,530B2.) Tj ET", {"F1": font})
    doc.xref_set_key(page.xref, "StructParents", "0")
    root, element = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(element, f"<< /Type /StructElem /S /Span /P {root} 0 R /Pg {page.xref} 0 R /K 0 "
                               "/ActualText (Number United States) >>")
    doc.update_object(root, f"<< /Type /StructTreeRoot /K [{element} 0 R] "
                            f"/ParentTree << /Nums [0 [{element} 0 R]] >> >>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    doc.xref_set_key(doc.pdf_catalog(), "MarkInfo", "<< /Marked true >>")
    return fitz.open("pdf", doc.tobytes())


def write_hidden_text_pdf(path: str) -> str:
    """Two pages that hold text they do not show (M200): :func:`cropped_doc`, then
    :func:`clipped_doc`."""
    doc = cropped_doc()
    doc.insert_pdf(clipped_doc())
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def awkward_form_pdf(tmp_path) -> str:
    """A form with the three properties a caller cannot guess and could not previously read.

    Everything here is copied from a real federal form rather than invented: a checkbox whose
    ticked value is ``"2"`` and not ``"Yes"``; a text field marked read-only that is form plumbing
    rather than something to offer a person; and a length-capped multiline field.
    """
    path = str(tmp_path / "awkward.pdf")
    doc = fitz.open()
    page = doc.new_page()
    for name, kind, rect, flags in (
        ("married", fitz.PDF_WIDGET_TYPE_CHECKBOX, (72, 72, 92, 92), 0),
        ("remarks", fitz.PDF_WIDGET_TYPE_TEXT, (72, 110, 500, 300),
         fitz.PDF_TX_FIELD_IS_MULTILINE),
        ("plumbing", fitz.PDF_WIDGET_TYPE_TEXT, (72, 320, 75, 324),
         fitz.PDF_FIELD_IS_READ_ONLY),
        ("ssn", fitz.PDF_WIDGET_TYPE_TEXT, (72, 340, 272, 360), fitz.PDF_FIELD_IS_REQUIRED),
    ):
        widget = fitz.Widget()
        widget.field_name = name
        widget.field_type = kind
        widget.rect = fitz.Rect(*rect)
        widget.field_flags = flags
        if name == "ssn":
            widget.text_maxlen = 9
        page.add_widget(widget)
    doc.save(path)
    doc.close()

    # The checkbox's on-state: PyMuPDF writes "Yes", real forms write whatever they like, and it is
    # the appearance-state name that decides. Renaming it in /AP/N is what makes this a fixture for
    # the bug rather than for the happy path.
    doc = fitz.open(path)
    page = doc[0]
    for widget in page.widgets():
        if widget.field_name == "married":
            _kind, appearances = doc.xref_get_key(widget.xref, "AP/N")
            doc.xref_set_key(widget.xref, "AP/N", appearances.replace("/Yes", "/2"))
    doc.save(path, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    doc.close()
    return path


def _xfa_packets(path: str, *, dynamic: bool) -> None:
    """Graft an XFA packet set onto ``path`` in place — an AcroForm form becomes an XFA one.

    Two packets is enough for what is being tested: ``config``, which is where ``dynamicRender``
    decides static vs dynamic, and ``datasets``, the value store that a fill leaves stale.
    """
    doc = fitz.open(path)
    render = "required" if dynamic else "forbidden"
    packets = {
        "config": (
            "<config xmlns='http://www.xfa.org/schema/xci/3.0/'><acrobat><acrobat7>"
            f"<dynamicRender>{render}</dynamicRender></acrobat7></acrobat></config>"
        ).encode(),
        "datasets": (
            b"<xfa:datasets xmlns:xfa='http://www.xfa.org/schema/xfa-data/1.0/'><xfa:data>"
            b"<topmostSubform><married/><remarks/></topmostSubform></xfa:data></xfa:datasets>"
        ),
    }
    references = []
    for name, data in packets.items():
        xref = doc.get_new_xref()
        doc.update_object(xref, "<<>>")
        doc.update_stream(xref, data)
        references.append(f"({name}) {xref} 0 R")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/XFA", "[" + " ".join(references) + "]")
    doc.save(path, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    doc.close()


@pytest.fixture
def static_xfa_pdf(awkward_form_pdf) -> str:
    """An XFA form Acrobat renders from its AcroForm appearances (``dynamicRender: forbidden``)."""
    _xfa_packets(awkward_form_pdf, dynamic=False)
    return awkward_form_pdf


@pytest.fixture
def dynamic_xfa_pdf(awkward_form_pdf) -> str:
    """An XFA form Acrobat builds from the XFA template (``dynamicRender: required``) — the case
    TC-002 flagged as untested and the likeliest hard failure."""
    _xfa_packets(awkward_form_pdf, dynamic=True)
    return awkward_form_pdf
