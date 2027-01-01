"""Document encryption — set / change / remove / carry-through (PLAN.md, M54 ⭐).

One save-path capability, four verbs, AES-256 only (real cryptography, user password) with
optional advisory restriction flags. Cross-engine verification is an **independent PyMuPDF
reopen** (pypdf can't do AES without a dev-only ``cryptography`` extra — PLAN.md's NB); the
M32 carry-through/open tests live in ``test_encrypted.py``. Passwords are memory-only: the
model holds them until a save writes the encrypted output.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import QLabel

from app import PdfApp
from edit_commands import LockChange, SetEncryptionCommand
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.pdf_lock import limits_value
from klarpdf.model.virtual_document import VirtualDocument
from main_window import MainWindow
from store.settings import Settings
from tests.conftest import A_TEXT, LOCK_LIMITS, lock_entries, write_locked_pdf
from ui.asking import start
from ui.encrypt_dialog import PasswordDialog


def _materialized(vdoc, tmp_path, name="out.pdf") -> str:
    out = str(tmp_path / name)
    PyMuPDFEngine().materialize(vdoc, out)
    return out


# ---- set: save → reopen round-trips under the password -----------------------


def test_set_password_round_trips_on_both_open_paths(a_pdf, tmp_path):
    v = VirtualDocument.from_path(a_pdf)
    v.set_opening_password("pw-A")
    out = _materialized(v, tmp_path)

    # Open path 1: the independent PyMuPDF reopen (the cross-engine check).
    doc = fitz.open(out)
    try:
        assert doc.needs_pass and not doc.authenticate("wrong")
        assert doc.authenticate("pw-A")
        assert A_TEXT[0] in doc[0].get_text()
    finally:
        doc.close()

    # Open path 2: our own model open via the password provider (what the GUI prompt drives).
    reopened = VirtualDocument.from_path(out, password_provider=lambda p, retry: "pw-A")
    assert reopened.page_count == 3
    assert reopened.password == "pw-A"            # and the carry-through is armed again


def test_set_password_keeps_edits_metadata_and_outline(a_pdf, tmp_path):
    v = VirtualDocument.from_path(a_pdf)
    v.rotate_pages([0], 90)
    values = v.effective_metadata()
    values["title"] = "Locked Title"
    v.set_metadata_override(values)
    v.set_opening_password("pw-B")
    out = _materialized(v, tmp_path)
    doc = fitz.open(out)
    try:
        assert doc.authenticate("pw-B")
        assert doc[0].rotation == 90
        assert doc.metadata["title"] == "Locked Title"
        assert [e[1] for e in doc.get_toc()] == ["Chapter 1", "Section 1.1", "Chapter 2"]
    finally:
        doc.close()


# ---- change / remove ---------------------------------------------------------


def test_change_password_invalidates_the_old_one(a_pdf, tmp_path):
    v = VirtualDocument.from_path(a_pdf)
    v.set_opening_password("old-pw")
    first = _materialized(v, tmp_path, "first.pdf")
    reopened = VirtualDocument.from_path(first, password_provider=lambda p, r: "old-pw")
    reopened.set_opening_password("new-pw")       # Change
    second = _materialized(reopened, tmp_path, "second.pdf")
    doc = fitz.open(second)
    try:
        assert not doc.authenticate("old-pw")     # the old password is dead
        assert doc.authenticate("new-pw")
    finally:
        doc.close()


def test_remove_password_saves_unencrypted(a_pdf, tmp_path):
    v = VirtualDocument.from_path(a_pdf)
    v.set_opening_password("pw-C")
    v.set_opening_password(None)                  # Remove
    assert v.permissions == -1                    # no limits were set, so no lock is left
    out = _materialized(v, tmp_path)
    with fitz.open(out) as doc:
        assert not doc.needs_pass


# ---- advisory restriction flags ----------------------------------------------


def test_restriction_flags_are_written_and_read_back(a_pdf, tmp_path):
    v = VirtualDocument.from_path(a_pdf)
    no_print = fitz.PDF_PERM_ACCESSIBILITY | fitz.PDF_PERM_COPY
    v.set_opening_password("pw-D")
    v.set_limits(no_print)
    out = _materialized(v, tmp_path)
    doc = fitz.open(out)
    try:
        assert doc.authenticate("pw-D") == 2      # user authentication, not owner —
        # a shared owner password would authenticate readers as owner and void the flags.
        assert not doc.permissions & fitz.PDF_PERM_PRINT
        assert doc.permissions & fitz.PDF_PERM_COPY
        assert doc.permissions & fitz.PDF_PERM_ACCESSIBILITY
    finally:
        doc.close()


def test_no_restrictions_means_full_permissions(a_pdf, tmp_path):
    v = VirtualDocument.from_path(a_pdf)
    v.set_opening_password("pw-E")                # no limits set: everything allowed
    out = _materialized(v, tmp_path)
    doc = fitz.open(out)
    try:
        assert doc.authenticate("pw-E")
        assert doc.permissions & fitz.PDF_PERM_PRINT and doc.permissions & fitz.PDF_PERM_MODIFY
    finally:
        doc.close()


# ---- carry-through of the *origin's* restrictions (M94) ----------------------


def _restricted(tmp_path, name, **encryption) -> tuple[str, int]:
    """A one-page document that denies MODIFY, COPY and ASSEMBLE, and its permission bits."""
    path = str(tmp_path / name)
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "restricted", fontsize=20)
    keep = (fitz.PDF_PERM_PRINT | fitz.PDF_PERM_PRINT_HQ | fitz.PDF_PERM_ANNOTATE
            | fitz.PDF_PERM_FORM | fitz.PDF_PERM_ACCESSIBILITY)
    doc.save(path, permissions=keep, **encryption)
    doc.close()
    return path, keep


@pytest.mark.parametrize(
    "name, encryption, password",
    [
        ("owner.pdf", {"encryption": fitz.PDF_ENCRYPT_AES_128, "owner_pw": "owner"}, None),
        ("user.pdf", {"encryption": fitz.PDF_ENCRYPT_AES_256, "user_pw": "pw",
                      "owner_pw": "owner"}, "pw"),
    ],
)
def test_a_restricted_document_saves_back_restricted(tmp_path, name, encryption, password):
    """Both kinds of protection keep their restrictions across a save (M94).

    M93 fixed the **owner-password** case, where the source is never decrypted and its bits read
    straight off it. The **user-password** case still lost them: the source is decrypted at open
    (M32) and the decrypted copy grants everything, so a document forbidding copying came back
    permitting it — measured -1052 in, -4 out — while the password itself carried through fine.
    Same defect as M93, one door further along, and invisible because the file still *looks*
    protected: it asks for the password, then allows what it used to forbid.
    """
    path, keep = _restricted(tmp_path, name, **encryption)
    provider = (lambda _p, retry: None if retry else password) if password else None

    v = VirtualDocument.from_path(path, password_provider=provider)
    for denied in (fitz.PDF_PERM_MODIFY, fitz.PDF_PERM_COPY, fitz.PDF_PERM_ASSEMBLE):
        assert not v.permissions & denied, "the model read a restriction as a permission"

    out = _materialized(v, tmp_path)
    doc = fitz.open(out)
    try:
        if password:
            assert doc.authenticate(password)
        assert doc.metadata["encryption"], "the output lost its encryption"
        for denied in (fitz.PDF_PERM_MODIFY, fitz.PDF_PERM_COPY, fitz.PDF_PERM_ASSEMBLE):
            assert not doc.permissions & denied, "the save lifted a restriction"
        for allowed in (fitz.PDF_PERM_PRINT, fitz.PDF_PERM_ANNOTATE, fitz.PDF_PERM_FORM):
            assert doc.permissions & allowed, "the save withdrew a permission"
    finally:
        doc.close()


def test_the_origin_encryption_is_reported_for_both_kinds_of_protection(tmp_path):
    """``origin_encryption`` answers about the *file*, which ``is_encrypted`` does not: it is False
    for anything that opened without a password, and the in-memory copy of a user-password document
    is not encrypted at all."""
    owner, _ = _restricted(tmp_path, "o.pdf", encryption=fitz.PDF_ENCRYPT_AES_128, owner_pw="own")
    user, _ = _restricted(tmp_path, "u.pdf", encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="pw")
    plain = str(tmp_path / "p.pdf")
    doc = fitz.open()
    doc.new_page()
    doc.save(plain)
    doc.close()

    assert "AES" in VirtualDocument.from_path(owner).origin_encryption()
    assert "AES" in VirtualDocument.from_path(
        user, password_provider=lambda _p, retry: None if retry else "pw"
    ).origin_encryption()
    assert VirtualDocument.from_path(plain).origin_encryption() is None


def test_a_reload_keeps_the_restrictions_of_an_owner_password_document(tmp_path):
    """``reload_from_file`` (the redaction commit's point of no return) re-baselines from the file
    it reloads. Zeroing the flags whenever no password came back was right for a file that is no
    longer encrypted and wrong for an owner-password one, which opens without a password and still
    forbids copying — M93's defect re-entered through the reload door."""
    path, _ = _restricted(tmp_path, "r.pdf", encryption=fitz.PDF_ENCRYPT_AES_128, owner_pw="own")
    v = VirtualDocument.from_path(path)
    v.reload_from_file(path)
    assert not v.permissions & fitz.PDF_PERM_COPY
    assert v.permissions & fitz.PDF_PERM_PRINT


# ---- model state -------------------------------------------------------------


def test_encryption_rides_the_undo_stack(a_pdf):
    v = VirtualDocument.from_path(a_pdf)
    stack = QUndoStack()
    stack.push(SetEncryptionCommand(v, LockChange(-1, password="pw-1")))
    assert stack.undoText() == "Set password" and v.password == "pw-1"
    stack.push(SetEncryptionCommand(v, LockChange(-1, password="pw-2")))
    assert stack.undoText() == "Change password"
    stack.push(SetEncryptionCommand(v, LockChange(int(fitz.PDF_PERM_PRINT))))
    assert stack.undoText() == "Change limits" and v.password == "pw-2"
    assert not v.permissions & fitz.PDF_PERM_COPY
    stack.push(SetEncryptionCommand(v, LockChange(v.permissions, remove_password=True)))
    assert stack.undoText() == "Remove password" and v.password is None
    assert not v.permissions & fitz.PDF_PERM_COPY  # the limits stay (M202.2)
    stack.undo()
    assert v.password == "pw-2"
    stack.undo()
    assert v.permissions == -1
    stack.undo()
    stack.undo()
    assert v.password is None                     # back to the unprotected origin


# ---- the dialog --------------------------------------------------------------


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    return qapp


def test_set_mode_requires_matching_passwords_twice(qapp, a_pdf):
    v = VirtualDocument.from_path(a_pdf)
    dialog = PasswordDialog(v)
    dialog._set.setChecked(True)                  # Add a password
    dialog._new.setText("abc")
    dialog._confirm.setText("abd")
    dialog._validate_and_accept()
    assert dialog.staged() is None                # mismatch → stays open, nothing staged
    assert "do not match" in dialog._error.text()
    dialog._confirm.setText("abc")
    dialog._validate_and_accept()
    assert dialog.staged() == LockChange(-1, password="abc")


def test_set_mode_rejects_an_empty_password(qapp, a_pdf):
    dialog = PasswordDialog(VirtualDocument.from_path(a_pdf))
    dialog._set.setChecked(True)
    dialog._validate_and_accept()
    assert dialog.staged() is None and "Enter a password" in dialog._error.text()


def test_flags_uncheck_stages_restricted_permissions(qapp, a_pdf):
    dialog = PasswordDialog(VirtualDocument.from_path(a_pdf))
    dialog._set.setChecked(True)
    dialog._new.setText("pw")
    dialog._confirm.setText("pw")
    dialog._flags[0].setChecked(False)            # disallow printing
    dialog._validate_and_accept()
    staged = dialog.staged()
    password, permissions = staged.password, staged.limits
    assert password == "pw"
    assert not permissions & fitz.PDF_PERM_PRINT
    assert permissions & fitz.PDF_PERM_COPY and permissions & fitz.PDF_PERM_ACCESSIBILITY


def test_remove_requires_the_current_password(qapp, a_pdf):
    v = VirtualDocument.from_path(a_pdf)
    v.set_opening_password("right-pw")
    dialog = PasswordDialog(v)
    dialog._remove.setChecked(True)
    dialog._current.setText("wrong-pw")
    dialog._validate_and_accept()
    assert dialog.staged() is None                # the Done-when: Remove needs the current password
    assert "not correct" in dialog._error.text()
    dialog._current.setText("right-pw")
    dialog._validate_and_accept()
    assert dialog.staged() == LockChange(-1, remove_password=True)


def test_change_requires_the_current_password_too(qapp, a_pdf):
    v = VirtualDocument.from_path(a_pdf)
    v.set_opening_password("right-pw")
    dialog = PasswordDialog(v)
    dialog._set.setChecked(True)                  # Change the password
    dialog._current.setText("wrong-pw")
    dialog._new.setText("next")
    dialog._confirm.setText("next")
    dialog._validate_and_accept()
    assert dialog.staged() is None and "not correct" in dialog._error.text()
    dialog._current.setText("right-pw")
    dialog._validate_and_accept()
    assert dialog.staged() == LockChange(-1, password="next")


# ---- the menu wiring + the full GUI save loop --------------------------------


def test_password_action_pushes_one_undoable_command(app, a_pdf, monkeypatch):
    win = MainWindow(app, a_pdf, app.settings)
    import ui.encrypt_dialog as ed

    monkeypatch.setattr(ed.PasswordDialog, "exec", lambda self: 1)
    monkeypatch.setattr(ed.PasswordDialog, "staged", lambda self: LockChange(-1, password="ui-pw"))
    win._password_protection()
    assert win.vdoc.password == "ui-pw"
    assert not win.undo_stack.isClean()
    win.undo_stack.undo()
    assert win.vdoc.password is None


def test_gui_save_writes_encrypted_and_reopens_via_prompt(app, a_pdf, monkeypatch):
    import main_window as mw

    win = MainWindow(app, a_pdf, app.settings)
    win.undo_stack.push(SetEncryptionCommand(win.vdoc, LockChange(-1, password="gui-pw")))
    assert win.save()                             # in-place save carries the encryption
    with fitz.open(a_pdf) as doc:
        assert doc.needs_pass                     # the on-disk file is protected now

    monkeypatch.setattr(mw, "_ask_pdf_password", lambda path, retry: "gui-pw")
    win2 = MainWindow(app, a_pdf, app.settings)   # the second open path: the GUI prompt
    assert win2.vdoc.page_count == 3
    assert win2.vdoc.password == "gui-pw"         # carry-through armed for the next save


def test_an_untouched_flag_group_keeps_the_documents_own_bits(qapp, tmp_path):
    """A checkbox covers several PDF permission bits, and the two directions are not symmetric: it
    ticks when *any* bit is set but grants *all* of them when applied. So a document allowing
    annotation and form filling while denying modification and assembly — a real SSA form did
    exactly that — arrived with the box ticked and left with two restrictions silently lifted, from
    a dialog nobody had touched (M93, owner-reported 2026-08-14).
    """
    path = str(tmp_path / "restricted.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "restricted", fontsize=20)
    keep = (fitz.PDF_PERM_PRINT | fitz.PDF_PERM_PRINT_HQ | fitz.PDF_PERM_ANNOTATE
            | fitz.PDF_PERM_FORM | fitz.PDF_PERM_ACCESSIBILITY)   # denies MODIFY, COPY, ASSEMBLE
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_128, owner_pw="owner", permissions=keep)
    doc.close()

    v = VirtualDocument.from_path(path)
    dialog = PasswordDialog(v)
    dialog._set.setChecked(True)
    dialog._new.setText("pw")
    dialog._confirm.setText("pw")
    dialog._validate_and_accept()
    permissions = dialog.staged().limits
    for denied in (fitz.PDF_PERM_MODIFY, fitz.PDF_PERM_COPY, fitz.PDF_PERM_ASSEMBLE):
        assert not permissions & denied, "accepting the dialog unchanged lifted a restriction"
    for allowed in (fitz.PDF_PERM_ANNOTATE, fitz.PDF_PERM_FORM, fitz.PDF_PERM_PRINT):
        assert permissions & allowed, "accepting the dialog unchanged withdrew a permission"


def test_unticking_a_group_still_denies_all_of_it(qapp, tmp_path):
    """Carrying untouched bits through must not make a *deliberate* toggle a half-measure."""
    path = str(tmp_path / "plain.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "plain", fontsize=20)
    doc.save(path)
    doc.close()

    v = VirtualDocument.from_path(path)
    dialog = PasswordDialog(v)
    dialog._set.setChecked(True)
    dialog._new.setText("pw")
    dialog._confirm.setText("pw")
    dialog._flags[1].setChecked(False)          # "Allow copying text and images" — off
    dialog._validate_and_accept()
    permissions = dialog.staged().limits
    assert not permissions & fitz.PDF_PERM_COPY
    assert permissions & fitz.PDF_PERM_PRINT and permissions & fitz.PDF_PERM_MODIFY


# ---- M202.2: the password to open and the limits, each on its own (#544, #545) -----------------


ON, PART, OFF = Qt.CheckState.Checked, Qt.CheckState.PartiallyChecked, Qt.CheckState.Unchecked


def _notes(dialog) -> str:
    return " ".join(label.text() for label in dialog.findChildren(QLabel))


def _open(path, password):
    return VirtualDocument.from_path(
        path, password_provider=(lambda _p, retry: None if retry else password) if password else None
    )


def _k1(tmp_path, opening="openpw", owner="ownerpw"):
    """The issue's K1: AES-256, printing and screen readers only."""
    return write_locked_pdf(str(tmp_path / "k1.pdf"), method=fitz.PDF_ENCRYPT_AES_256,
                            opening=opening, owner=owner)


@pytest.mark.parametrize(
    "opening, owner, opened_with",
    [("openpw", "ownerpw", "openpw"), ("openpw", "ownerpw", "ownerpw"),
     ("samepw", "samepw", "samepw"), (None, "ownerpw", None)],
)
def test_the_boxes_show_the_limits_written_in_the_file(qapp, tmp_path, opening, owner, opened_with):
    """#544: opened with the owner password, every box was ticked. The boxes now show the file's
    limits whichever password opened it, and the window accepted as shown changes nothing. K1
    allows printing but not at high quality, so its printing box shows half-ticked (TC-053, P1)."""
    dialog = PasswordDialog(_open(_k1(tmp_path, opening, owner), opened_with))
    assert [box.checkState() for box in dialog._flags] == [PART, OFF, OFF]
    dialog._validate_and_accept()
    assert dialog.staged() is None


def test_a_password_changed_with_the_boxes_left_keeps_the_limits(app, tmp_path, monkeypatch):
    """#544's steps, through the app: open K1 with the owner password, change the password and
    leave the boxes, save. The copy kept no limits."""
    import main_window as mw

    path = _k1(tmp_path)
    monkeypatch.setattr(mw, "_ask_pdf_password", lambda _path, retry: None if retry else "ownerpw")
    win = MainWindow(app, path, app.settings)
    dialog = PasswordDialog(win.vdoc)
    dialog._set.setChecked(True)
    dialog._current.setText("ownerpw")
    dialog._new.setText("newpw")
    dialog._confirm.setText("newpw")
    dialog._validate_and_accept()
    win.undo_stack.push(SetEncryptionCommand(win.vdoc, dialog.staged()))
    out = str(tmp_path / "copy.pdf")
    assert start(win._write_to(out))
    with fitz.open(out) as doc:
        assert doc.authenticate("newpw") == 2
        assert limits_value(int(doc.xref_get_key(-1, "Encrypt/P")[1])) == limits_value(LOCK_LIMITS)


def test_limits_need_no_password(qapp, tmp_path):
    """#545: a file that opens freely can get limits, or lose them, with no password. The window
    offers no current password to type, and the change it stages has no password."""
    dialog = PasswordDialog(_open(_k1(tmp_path, opening=None), None))
    assert dialog._current is None and dialog._remove is None
    assert dialog._keep.text() == "No password" and dialog._set.text() == "Add a password"
    dialog._flags[1].setChecked(True)                 # allow copying
    dialog._validate_and_accept()
    staged = dialog.staged()
    assert staged.password is None and not staged.remove_password
    assert staged.limits == limits_value(LOCK_LIMITS | fitz.PDF_PERM_COPY)


def test_limits_on_a_file_with_a_password_need_no_current_password(qapp, tmp_path):
    """The owner, 2026-12-06: passwords and limits change "independent of each other"."""
    dialog = PasswordDialog(_open(_k1(tmp_path), "openpw"))
    assert not dialog._current.isEnabled()
    dialog._flags[0].setChecked(False)                # no printing either
    dialog._validate_and_accept()
    staged = dialog.staged()
    assert staged.password is None and not staged.remove_password
    assert not staged.limits & fitz.PDF_PERM_PRINT


def test_removing_the_password_keeps_the_limits_the_boxes_show(app, tmp_path):
    """#545: Remove password used to remove the limits too."""
    v = _open(_k1(tmp_path), "openpw")
    dialog = PasswordDialog(v)
    dialog._remove.setChecked(True)
    dialog._current.setText("ownerpw")                # either password counts as the current one
    dialog._validate_and_accept()
    assert dialog.staged() == LockChange(limits_value(LOCK_LIMITS), remove_password=True)
    stack = QUndoStack()
    stack.push(SetEncryptionCommand(v, dialog.staged()))
    out = _materialized(v, tmp_path)
    with fitz.open(out) as doc:
        assert not doc.needs_pass
    assert lock_entries(out)["P"] == str(limits_value(LOCK_LIMITS))


def test_a_new_password_without_limits_has_one_password_for_both(qapp, tmp_path, a_pdf):
    """With no limits, the new lock's owner password is the password to open (M54): one secret."""
    dialog = PasswordDialog(VirtualDocument.from_path(a_pdf))
    assert dialog._keep.isChecked() and not dialog._new.isEnabled()
    dialog._set.setChecked(True)
    assert dialog._new.isEnabled() and dialog._confirm.isEnabled()
    dialog._new.setText("pw")
    dialog._confirm.setText("pw")
    dialog._validate_and_accept()
    assert dialog.staged() == LockChange(-1, password="pw")


@pytest.mark.parametrize("opening", [None, "openpw"])
def test_ticking_every_box_removes_every_limit_the_boxes_cover(qapp, tmp_path, opening):
    """TC-053, P1: K1 and K3 allow printing but not at high quality. Their printing box showed
    ticked, so ticking every box left high-quality printing denied, and a file that opens freely
    kept a lock the reader had asked to remove."""
    v = _open(_k1(tmp_path, opening=opening), opening)
    dialog = PasswordDialog(v)
    assert "allows only part of it" in _notes(dialog)
    for box in dialog._flags:
        box.setCheckState(ON)
    dialog._validate_and_accept()
    assert dialog.staged().limits == -1
    QUndoStack().push(SetEncryptionCommand(v, dialog.staged()))
    out = _materialized(v, tmp_path)
    if opening is None:
        assert lock_entries(out) == {}, "nothing is left to lock"
    else:
        assert lock_entries(out)["P"] == "-4"
    again = PasswordDialog(v)
    assert [box.checkState() for box in again._flags] == [ON, ON, ON]


def test_a_half_ticked_box_ticks_and_then_turns_on_and_off(qapp, tmp_path):
    """A click on a half-ticked box ticks it; it never goes back to half-ticked."""
    dialog = PasswordDialog(_open(_k1(tmp_path), "openpw"))
    box = dialog._flags[0]
    box.click()
    assert box.checkState() == ON
    box.click()
    assert box.checkState() == OFF
    box.click()
    assert box.checkState() == ON


def _no_screen_readers(tmp_path, opening):
    """Like the tester's K7 and K8: printing allowed, screen readers denied."""
    return write_locked_pdf(str(tmp_path / "k8.pdf"), method=fitz.PDF_ENCRYPT_AES_256,
                            opening=opening, owner="ownerpw", limits=int(fitz.PDF_PERM_PRINT))


def test_ticking_every_box_also_allows_screen_readers(qapp, tmp_path):
    """TC-053, P1: no box covers screen readers (M54), so a file that denied them kept a lock
    after every box was ticked. New limits now always allow them (the owner, 2026-12-08)."""
    v = _open(_no_screen_readers(tmp_path, None), None)
    dialog = PasswordDialog(v)
    assert "screen readers" not in _notes(dialog)
    for box in dialog._flags:
        box.setCheckState(ON)
    dialog._validate_and_accept()
    assert dialog.staged().limits == -1
    QUndoStack().push(SetEncryptionCommand(v, dialog.staged()))
    assert lock_entries(_materialized(v, tmp_path)) == {}


def test_a_file_left_unchanged_keeps_its_screen_reader_limit(qapp, tmp_path):
    """Allowing them is part of writing new limits. OK with no box changed writes nothing new."""
    path = _no_screen_readers(tmp_path, "openpw")
    v = _open(path, "openpw")
    dialog = PasswordDialog(v)
    dialog._validate_and_accept()
    assert dialog.staged() is None
    assert lock_entries(_materialized(v, tmp_path)) == lock_entries(path)


def test_a_new_password_allows_screen_readers(qapp, tmp_path):
    """A new password writes a new lock, so its limits allow screen readers too."""
    v = _open(_no_screen_readers(tmp_path, "openpw"), "openpw")
    dialog = PasswordDialog(v)
    dialog._set.setChecked(True)
    dialog._current.setText("openpw")
    dialog._new.setText("newpw")
    dialog._confirm.setText("newpw")
    dialog._validate_and_accept()
    QUndoStack().push(SetEncryptionCommand(v, dialog.staged()))
    out = _materialized(v, tmp_path)
    written = int(lock_entries(out)["P"])
    assert written & fitz.PDF_PERM_ACCESSIBILITY and written & fitz.PDF_PERM_PRINT
    assert not written & fitz.PDF_PERM_COPY


def test_no_note_for_a_file_without_such_limits(qapp, a_pdf):
    notes = _notes(PasswordDialog(VirtualDocument.from_path(a_pdf)))
    assert "allows only part of it" not in notes and "screen readers" not in notes


def test_the_undo_entry_names_both_changes(qapp, tmp_path):
    """TC-053, note 3: a new password and new limits in one OK read as "Change password"."""
    v = _open(_k1(tmp_path), "openpw")
    stack = QUndoStack()
    stack.push(SetEncryptionCommand(v, LockChange(-1, password="newpw")))
    assert stack.undoText() == "Change password and change limits"
    stack.push(SetEncryptionCommand(v, LockChange(-1, password="other")))
    assert stack.undoText() == "Change password"
