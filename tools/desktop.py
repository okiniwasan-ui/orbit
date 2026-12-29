"""Entry point shared by the packaged app and its CI startup check."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QSettings

from orbit.apps import app_args
from orbit.core import Device, binary, bundled_tool, external_environment
from orbit.ui import Orbit, application, main


def smoke():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    for tool in ("ADB", "SCRCPY", "FFMPEG"):
        os.environ.pop("ORBIT_" + tool, None)
    for name, flag in (("adb", "version"), ("scrcpy", "--version"), ("ffmpeg", "-version")):
        path = bundled_tool(name)
        if not path or binary(name) != path:
            raise RuntimeError(f"Missing bundled {name}")
        subprocess.run([path, flag], check=True, timeout=15, capture_output=True)

    class OfflineWindow(Orbit):
        def refresh(self):
            # Packaging checks must never enumerate devices on the build host.
            pass

        def launch(self, *args, **kwargs):
            # Exercise the packaged controls without opening scrcpy or any inputs.
            return self.new_process()

    app = application()
    with tempfile.TemporaryDirectory() as folder:
        window = OfflineWindow(
            QSettings(str(Path(folder) / "prefs.ini"), QSettings.Format.IniFormat)
        )
        window.show()
        for page in window.nav:
            window.go(page)
            app.processEvents()
            if window.grab().isNull() or window.heading.text() != page:
                raise RuntimeError(f"Unable to render {page}")
        window.go("Capture")
        storage = window.storage
        storage.folder = Path(folder)
        storage.record(Device("test", "device", "Offline device"))
        recorder = storage.recorder
        recorder.path.write_bytes(b"simulated clip")
        recorder.tick()
        app.processEvents()
        if not recorder.floating_pause.isEnabled() or recorder.toolbar.grab().isNull():
            raise RuntimeError("Unable to render recording controls")
        recorder.floating_pause.click()
        recorder.ended(True)
        if recorder.phase != "Paused" or not recorder.floating_stop.isEnabled():
            raise RuntimeError("Unable to pause a recording")
        recorder.floating_stop.click()
        if recorder.phase or window.result_path != recorder.path or window.reveal_btn.isHidden():
            raise RuntimeError("Unable to finish a paused recording")
        window.storage.mode.setCurrentIndex(1)
        window.storage.creator.studio.setChecked(True)
        app.processEvents()
        if not window.storage.creator.encoder.isVisible() or window.grab().isNull():
            raise RuntimeError("Unable to render Creator settings")
        window.close()


def launch_shortcut(serial, package):
    settings = QSettings("OrbitAndroid", "Orbit")
    tools = {k: binary(k, settings.value("tools/" + k, "")) for k in ("scrcpy", "adb")}
    if not tools["scrcpy"] or not tools["adb"]:
        return 1
    return subprocess.run(
        [
            tools["scrcpy"],
            "--serial=" + serial,
            *app_args(package),
            "--no-audio",
            "--no-clipboard-autosync",
            *(["--hwdec=disabled"] if settings.value("softwareDecode", False, type=bool) else []),
        ],
        env=external_environment(tools),
        check=False,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    ).returncode


if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-test"]:
        smoke()
    elif os.name == "nt" and sys.argv[1:2] == ["--record-worker"]:
        from orbit.win_record import run

        raise SystemExit(run(sys.argv[2:]))
    elif sys.argv[1:2] == ["--launch-app"] and len(sys.argv) == 4:
        raise SystemExit(launch_shortcut(*sys.argv[2:]))
    else:
        raise SystemExit(main())
