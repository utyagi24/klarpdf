"""A PDF's lock: its passwords and its limits (M202.2).

A lock is a file's encryption. A file can have two passwords. The opening password opens it. The
owner password also lifts its limits on printing, copying and changes. A file can also open freely
and still have an owner password and limits. The limits are a number in the encryption dictionary,
``/P``. In an AES-256 lock they are there twice: as ``/P``, and as a second copy locked with the
file's key, ``/Perms``, so a reader can check the number was not altered.

This module does three things PyMuPDF has no call for:

* **Read the limits written in the file** (:func:`written_limits`). ``Document.permissions``
  answers what the password that unlocked the file allows. After the owner password that is
  everything, so a file opened with its owner password read as having no limits: the Password
  Protection window ticked every box (#544), and the bridge's ``get_info`` reported every
  permission as ``true`` (#550). ``/P`` is the same whichever password opened the file.
* **Write new limits into an AES-256 lock** (:func:`write_limits`), so both passwords keep working.
  The entries that check the two passwords and hold the file's key under each of them (``O``,
  ``U``, ``OE``, ``UE``) do not depend on the limits (ISO 32000-2, Algorithm 2.B). Either password
  gives the file's key, and so does the empty one of a file that opens freely. With the key the
  limits and their second copy are written, and the file is saved with ``PDF_ENCRYPT_KEEP``. In an
  RC4 or AES-128 lock the key is made from the limits too (ISO 32000-1, Algorithm 2), so new
  limits there need a new lock.
* **Find the opening password of an RC4 or AES-128 file from its owner password**
  (:func:`opening_password`). Such a lock keeps the opening password inside ``O``, encrypted with a
  key made from the owner password (ISO 32000-1, Algorithm 7), and every reader recovers it this
  way. A new lock with new limits then keeps the opening password the reader did not change.

Measured on PyMuPDF 1.27.2.3, on files PyMuPDF and pypdf wrote: MuPDF, pypdf and Poppler read the
new limits, and both passwords open the copy (``docs/milestones/M202.md``).

Model-layer (uses PyMuPDF, no GUI) and headless-testable. ``cryptography`` is imported only when
new limits are written into an AES-256 lock.
"""

from __future__ import annotations

import hashlib
import os
import re
import struct
import unicodedata

import pymupdf as fitz

from klarpdf.model.pymupdf_constants import (
    PDF_PERM_ACCESSIBILITY,
    PDF_PERM_ANNOTATE,
    PDF_PERM_ASSEMBLE,
    PDF_PERM_COPY,
    PDF_PERM_FORM,
    PDF_PERM_MODIFY,
    PDF_PERM_PRINT,
    PDF_PERM_PRINT_HQ,
)

#: The eight limits a PDF names, as bits of ``/P``.
ALL_LIMITS = int(
    PDF_PERM_PRINT | PDF_PERM_MODIFY | PDF_PERM_COPY | PDF_PERM_ANNOTATE
    | PDF_PERM_FORM | PDF_PERM_ACCESSIBILITY | PDF_PERM_ASSEMBLE | PDF_PERM_PRINT_HQ
)

#: ``/P`` has 32 bits. The ones that name no limit are written as 1, and the lowest two as 0
#: (ISO 32000-1, Table 22).
_UNUSED_BITS = 0xFFFFF0C0
_LOWEST_TWO = 0x3

#: The 32 bytes a short password is filled out with in an RC4 or AES-128 lock (ISO 32000-1, 7.6.3.3).
_PADDING = bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")


def limits_value(flags: int) -> int:
    """``flags`` as the model holds limits: ``-1`` for none, else the number ``/P`` holds.

    Every way limits arrive is brought to one form, so two that mean the same compare equal:
    PyMuPDF writes ``/P`` -3388 for printing and screen readers, pypdf writes 516 for the same, and
    the Password Protection window builds them from its boxes. The unused bits are set and the
    lowest two cleared, as the standard asks, and the result is read as a signed 32-bit number,
    which is what PyMuPDF's ``save`` takes.
    """
    if flags & ALL_LIMITS == ALL_LIMITS:
        return -1
    return _p_number(flags)


def _p_number(flags: int) -> int:
    """``flags`` as the number ``/P`` holds: unused bits set, the lowest two clear, signed.

    No limits is -4 here. The model's -1 means the same, but it has the lowest two bits set, so it
    is never written into a file.
    """
    value = (flags | _UNUSED_BITS) & ~_LOWEST_TWO & 0xFFFFFFFF
    return value - (1 << 32) if value & 0x80000000 else value


def written_limits(doc: fitz.Document) -> int:
    """The limits written in ``doc``'s file, whichever password opened it; ``-1`` for none.

    Read from ``/P``, not from ``Document.permissions``, which answers for the password that
    unlocked the file: after the owner password, everything (#544, #550). A file with no lock has
    no limits.
    """
    kind, value = doc.xref_get_key(-1, "Encrypt/P")
    if kind != "int":
        return -1
    return limits_value(int(value))


def _encrypt_target(doc: fitz.Document) -> tuple[int, str]:
    """Where ``doc``'s encryption dictionary is: an object number and a key prefix.

    PyMuPDF writes the dictionary inside the trailer, and pypdf and many other programs write it as
    an object of its own. ``xref_set_key(-1, "Encrypt/P", …)`` works for the first and, measured,
    writes a placeholder over the value for the second, so the second is written by its number.
    """
    kind, value = doc.xref_get_key(-1, "Encrypt")
    if kind == "xref":
        return int(value.split()[0]), ""
    return -1, "Encrypt/"


def _entry(doc: fitz.Document, key: str) -> bytes:
    """The bytes of one string in ``doc``'s encryption dictionary.

    Read from the dictionary's text with binary strings written in hex (``ascii=True``), because
    MuPDF's own string call stops at the first zero byte: measured, 12 of 83 entries came back cut
    short. Every entry of every test file printed as hex this way.
    """
    xref, _prefix = _encrypt_target(doc)
    text = doc.xref_object(xref, ascii=True) if xref != -1 else doc.pdf_trailer(ascii=True)
    found = re.search(rf"/{key}\s*<([0-9A-Fa-f\s]*)>", text)
    if found is None:
        raise ValueError(f"cannot read /{key} of this file's lock")
    return bytes.fromhex(re.sub(r"\s", "", found.group(1)))


def _revision(doc: fitz.Document) -> int:
    kind, value = doc.xref_get_key(-1, "Encrypt/R")
    return int(value) if kind == "int" else 0


def limits_change_in_place(doc: fitz.Document) -> bool:
    """Can new limits be written into ``doc``'s lock, keeping both passwords? AES-256 only.

    True for the standard lock at revision 6, the method of PDF 2.0, and at revision 5, the one
    Acrobat 9 wrote before it. Both keep the limits a second time in ``/Perms``.
    """
    return (
        doc.xref_get_key(-1, "Encrypt/Filter")[1] == "/Standard"
        and _revision(doc) in (5, 6)
    )


def _aes_cbc(key: bytes, iv: bytes, data: bytes, *, decrypt: bool = False) -> bytes:
    """AES in CBC mode, with no padding: every input here is whole blocks."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    worker = cipher.decryptor() if decrypt else cipher.encryptor()
    return worker.update(data) + worker.finalize()


def _aes_ecb(key: bytes, block: bytes) -> bytes:
    """AES on one block, for the second copy of the limits."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    worker = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return worker.update(block) + worker.finalize()


def _hash(revision: int, password: bytes, salt: bytes, user_key: bytes) -> bytes:
    """The hash an AES-256 lock checks a password with and makes its key from.

    Revision 5 takes one SHA-256. Revision 6 repeats rounds of AES and SHA-2 until a condition on
    the last round holds, at least 64 times (ISO 32000-2, Algorithm 2.B). ``user_key`` is the first
    48 bytes of ``U`` for the owner password, and empty for the opening one.
    """
    digest = hashlib.sha256(password + salt + user_key).digest()
    if revision == 5:
        return digest
    # Rounds are counted from 1, as qpdf and pypdf count them. Counted from 0 with the same test,
    # the hash ended one round late whenever the last byte equalled the bound: about 4% of
    # passwords and salts, which failed CI's runs at random (M202.2).
    round_number = 0
    while True:
        round_number += 1
        block = (password + digest + user_key) * 64
        encrypted = _aes_cbc(digest[:16], digest[16:32], block)
        choose = (hashlib.sha256, hashlib.sha384, hashlib.sha512)[sum(encrypted[:16]) % 3]
        digest = choose(encrypted).digest()
        if round_number >= 64 and encrypted[-1] <= round_number - 32:
            return digest[:32]


def _password_bytes(password: str) -> list[bytes]:
    """The ways an AES-256 lock may hold ``password``: UTF-8, then its compatibility form.

    The standard asks for the password prepared by SASLprep (RFC 4013), which for most passwords
    is the password itself. Python has no SASLprep, so the compatibility form (NFKC) is tried next;
    a password neither matches is refused rather than guessed.
    """
    forms = [password, unicodedata.normalize("NFKC", password)]
    return [form.encode("utf-8")[:127] for form in dict.fromkeys(forms)]


def _file_key(doc: fitz.Document, password: str) -> bytes:
    """The key of ``doc``'s AES-256 lock, from either password or the empty one."""
    revision = _revision(doc)
    user, owner = _entry(doc, "U"), _entry(doc, "O")
    for candidate in _password_bytes(password):
        if _hash(revision, candidate, user[32:40], b"") == user[:32]:
            wrapping, wrapped = _hash(revision, candidate, user[40:48], b""), _entry(doc, "UE")
        elif _hash(revision, candidate, owner[32:40], user[:48]) == owner[:32]:
            wrapping, wrapped = _hash(revision, candidate, owner[40:48], user[:48]), _entry(doc, "OE")
        else:
            continue
        return _aes_cbc(wrapping, b"\0" * 16, wrapped, decrypt=True)
    raise ValueError("the password that opened this file does not unlock its lock")


def write_limits(doc: fitz.Document, password: str, limits: int) -> None:
    """Write ``limits`` into ``doc``'s AES-256 lock, keeping both passwords.

    ``password`` is the one that opened the file, ``""`` for a file that opens freely. ``/P`` takes
    the new limits, and ``/Perms`` their second copy, locked with the file's key: the limits, four
    bytes of ``0xFF``, ``T`` or ``F`` for whether the document details are encrypted, ``adb`` and
    four random bytes (ISO 32000-2, Algorithm 10). Save the document with ``PDF_ENCRYPT_KEEP``.
    Only for a lock :func:`limits_change_in_place` accepts.
    """
    key = _file_key(doc, password)
    value = _p_number(limits)
    metadata = doc.xref_get_key(-1, "Encrypt/EncryptMetadata")[1] != "false"
    block = struct.pack("<i", value) + b"\xff" * 4 + (b"T" if metadata else b"F") + b"adb"
    second_copy = _aes_ecb(key, block + os.urandom(4))
    xref, prefix = _encrypt_target(doc)
    doc.xref_set_key(xref, prefix + "P", str(value))
    doc.xref_set_key(xref, prefix + "Perms", "<" + second_copy.hex() + ">")


def _rc4(key: bytes, data: bytes) -> bytes:
    """RC4, for the 32 bytes of ``O``. Too short to need anything faster."""
    state = list(range(256))
    swap = 0
    for index in range(256):
        swap = (swap + state[index] + key[index % len(key)]) % 256
        state[index], state[swap] = state[swap], state[index]
    out = bytearray()
    index = swap = 0
    for byte in data:
        index = (index + 1) % 256
        swap = (swap + state[index]) % 256
        state[index], state[swap] = state[swap], state[index]
        out.append(byte ^ state[(state[index] + state[swap]) % 256])
    return bytes(out)


def _key_lengths(doc: fitz.Document) -> list[int]:
    """The key lengths, in bytes, an RC4 or AES-128 lock may use, the likeliest first.

    ``/Length`` names it, in bits, but the standard makes it optional when the lock uses crypt
    filters (revision 4, ISO 32000-1, Table 20), and an AES-128 key is then 16 bytes whatever it
    says. Some programs write it in bytes; MuPDF reads a number below 40 as bytes, and so does
    this. Each length is tried and the answer checked by opening the file
    (:func:`opening_password`), so a wrong guess costs a try, not a wrong password (TC-053, P2).
    """
    if _revision(doc) == 2:
        return [5]
    lengths = []
    stream_filter = doc.xref_get_key(-1, "Encrypt/StmF")[1].lstrip("/")
    for key in ("Encrypt/Length", f"Encrypt/CF/{stream_filter}/Length"):
        kind, value = doc.xref_get_key(-1, key)
        if kind == "int":
            bits = int(value) * 8 if int(value) < 40 else int(value)
            lengths.append(bits // 8)
    return list(dict.fromkeys([*lengths, 16, 5]))


def _opening_from_owner(doc: fitz.Document, owner: str, length: int) -> str | None:
    """The opening password inside an RC4 or AES-128 lock, from its owner password, for a key of
    ``length`` bytes (:func:`_key_lengths`).

    ISO 32000-1, Algorithm 7: a key is made from the owner password as for ``O`` (Algorithm 3), and
    ``O`` is decrypted with it, once at revision 2 and twenty times at 3 and 4. What comes out is
    the opening password filled out with :data:`_PADDING`.
    """
    revision = _revision(doc)
    digest = hashlib.md5((owner.encode("latin-1", "replace") + _PADDING)[:32]).digest()
    if revision >= 3:
        for _ in range(50):
            digest = hashlib.md5(digest[:length]).digest()
    key = digest[:length]
    data = _entry(doc, "O")
    if revision == 2:
        data = _rc4(key, data)
    else:
        for step in range(19, -1, -1):
            data = _rc4(bytes(byte ^ step for byte in key), data)
    for size in range(33):
        if data[size:32] == _PADDING[: 32 - size]:
            return data[:size].decode("latin-1")
    return None


def opening_password(data: bytes, password: str | None) -> str | None:
    """The opening password of the file ``data``, which ``password`` opened; ``None`` for none.

    ``password`` is the one the reader gave, ``None`` for a file that opened freely. When it is the
    opening password, it is the answer. When it is only the owner password, the opening password
    is found from it in an RC4 or AES-128 lock (:func:`_opening_from_owner`) and checked by opening
    the file with it. An AES-256 lock keeps no copy of it, and this raises: new limits there are
    written into the lock instead (:func:`write_limits`).
    """
    doc = fitz.open(stream=data, filetype="pdf")
    try:
        if not doc.needs_pass:
            return None
        unlocked = doc.authenticate(password or "")
        if unlocked & 2:
            return password
        if unlocked & 4 and _revision(doc) in (2, 3, 4):
            for length in _key_lengths(doc):
                found = _opening_from_owner(doc, password or "", length)
                if found is None:
                    continue
                check = fitz.open(stream=data, filetype="pdf")
                try:
                    if check.authenticate(found) & 2:
                        return found
                finally:
                    check.close()
    finally:
        doc.close()
    raise ValueError(
        "KlarPDF could not find this file's password to open from the password it was opened "
        "with. Open the file with its password to open, then change its limits."
    )
