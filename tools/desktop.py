"""Entry point shared by the packaged app and its CI startup check."""

import os
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QSettings

from orbit.ui import Orbit, application, main


def smoke():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    for tool in ("ADB", "SCRCPY", "FFMPEG"):
        os.environ["ORBIT_" + tool] = str(Path.cwd() / "unavailable-orbit-tool")
    app = application()
    with tempfile.TemporaryDirectory() as folder:
        window = Orbit(QSettings(str(Path(folder) / "prefs.ini"), QSettings.Format.IniFormat))
        window.show()
        for page in window.nav:
            window.go(page)
            app.processEvents()
            if window.grab().isNull() or window.heading.text() != page:
                raise RuntimeError(f"Unable to render {page}")
        window.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-test"]:
        smoke()
    else:
        raise SystemExit(main())
