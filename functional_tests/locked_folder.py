"""A folder where the person may not make files, for the functional tests (M237)."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

#: "Everyone", by the number that Windows gives it. Its name is another word on a German computer.
_EVERYONE = "*S-1-1-0"


@contextmanager
def no_new_files(folder: Path) -> Iterator[None]:
    """Take away the right to make files in ``folder``, and give it back at the end.

    On Windows, a folder that is marked "read-only" still takes new files, so the right itself is denied.
    """
    icacls = shutil.which("icacls")   # the program that does this on Windows
    if icacls:
        subprocess.run([icacls, folder, "/deny", f"{_EVERYONE}:(WD,AD)"], check=True, capture_output=True)
    else:
        folder.chmod(0o555)
    try:
        _check(folder)
        yield
    finally:
        if icacls:
            subprocess.run([icacls, folder, "/remove:d", _EVERYONE], check=True, capture_output=True)
        else:
            folder.chmod(0o755)


def _check(folder: Path) -> None:
    """Fail when the folder still takes a file. An administrator on Linux may write everywhere."""
    new = folder / "new.txt"
    try:
        new.touch()
    except PermissionError:
        return
    new.unlink()
    raise AssertionError(f"{folder} still takes new files. Run this case as an ordinary user, and not as root.")
