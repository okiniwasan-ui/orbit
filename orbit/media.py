"""Number new captures within the selected save folder."""

import os
import re

from PyQt6.QtCore import QLockFile


def reserve_capture(root, kind, suffix):
    """Keep a number until the capture finishes, even across Orbit instances."""
    folder = root / ("Screenshots" if kind == "screenshot" else "Recordings")
    folder.mkdir(parents=True, exist_ok=True)
    # Count both video formats, segments and edits, even if the original
    # has moved. Four digits is a minimum, so 9999 is followed by 10000.
    pattern = re.compile(rf"orbit-{kind}-([0-9]+)(?:[.-]|$)", re.IGNORECASE)
    number = 1
    with os.scandir(folder) as entries:
        for entry in entries:
            if match := pattern.match(entry.name):
                number = max(number, int(match[1]) + 1)
    while True:
        stem = f"orbit-{kind}-{number:04d}"
        path = folder / (stem + suffix)
        lock = QLockFile(str(folder / f".{stem}.lock"))
        if lock.tryLock(0):
            if not os.path.lexists(path):
                return path, lock
            lock.unlock()
        elif lock.error() != QLockFile.LockError.LockFailedError:
            raise OSError(f"Cannot reserve a file in {folder}. Check folder permissions.")
        number += 1
