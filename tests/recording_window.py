"""A small stand-in for scrcpy that finalizes its file only on a graceful close."""

import os
import signal
import sys
import time
from pathlib import Path


def main():
    path = Path(next(arg.split("=", 1)[1] for arg in sys.argv if arg.startswith("--record=")))
    if os.name == "nt":
        # A real HWND is required for QProcess.terminate() to deliver WM_CLOSE.
        # Delay the window until after Orbit notices the recording has begun.
        from PyQt6.QtCore import QTimer
        from PyQt6.QtWidgets import QApplication, QWidget

        app = QApplication(["recorder", "-platform", "windows"])
        window = QWidget()
        window.setWindowOpacity(0)
        path.write_bytes(b"started")
        time.sleep(0.4)
        window.show()
        QTimer.singleShot(10000, lambda: app.exit(1))
        if app.exec() != 0:
            return 1
    else:
        from threading import Event

        stopped = Event()
        signal.signal(signal.SIGTERM, lambda *_: stopped.set())
        path.write_bytes(b"started")
        if not stopped.wait(10):
            return 1
    path.write_bytes(b"finalized")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
