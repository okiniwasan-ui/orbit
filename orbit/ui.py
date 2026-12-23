import sys
import json
import time
import re

from PyQt6.QtCore import QProcess, QProcessEnvironment, QSettings, Qt, QTimer
from PyQt6.QtGui import QIcon, QPainter, QColor, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QLineEdit,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .core import binary, parse_devices, mirror_args, endpoint
from .style import THEME, Phone, button, label, logo
from .storage import Storage
from .apps import Apps
from .widgets import Widgets
from .replay import Replay


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#abaac6"), 1.6))
        x, y = self.width() - 17, self.height() // 2
        painter.drawLine(x - 4, y - 2, x, y + 2)
        painter.drawLine(x, y + 2, x + 4, y - 2)
        painter.end()


def row(parent, *widgets):
    layout = QHBoxLayout()
    layout.setSpacing(10)
    parent.addLayout(layout)
    for w in widgets:
        if w is None:
            layout.addStretch()
        else:
            layout.addWidget(w)
    return layout


def card(parent):
    panel = QFrame()
    panel.setObjectName("card")
    parent.addWidget(panel)
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(20, 17, 20, 17)
    layout.setSpacing(13)
    return layout


class Orbit(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle("Orbit")
        self.setWindowIcon(QIcon(logo()))
        self.resize(1010, 710)
        self.settings = settings if settings is not None else QSettings("OrbitAndroid", "Orbit")
        self.devices = []
        self.jobs = set()
        self.sessions = {}
        self.scanning = self.closing = False
        self.actions = []
        self.nav = {}
        self.tools = {k: binary(k) for k in ("adb", "scrcpy", "ffmpeg")}
        self.device = None
        self.last = self.settings.value("last", "")
        self.frame = QWidget()
        self.setCentralWidget(self.frame)
        root = QHBoxLayout(self.frame)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        rail = QWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(185)
        root.addWidget(rail)
        self.sidebar = QVBoxLayout(rail)
        self.sidebar.setContentsMargins(15, 24, 15, 22)
        icon = label("")
        icon.setPixmap(
            logo().scaled(
                38,
                38,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        row(self.sidebar, icon, label("Orbit", "brand"), None)
        self.sidebar.addSpacing(25)
        self.sidebar.addWidget(label("  WORKSPACE", "kicker"))
        self.sidebar.addSpacing(8)
        body = QVBoxLayout()
        root.addLayout(body, 1)
        body.setContentsMargins(28, 24, 28, 18)
        body.setSpacing(17)
        self.heading = label("", "heading")
        self.picker = Choice()
        self.picker.setMinimumWidth(270)
        self.picker.setMaximumWidth(310)
        self.picker.currentIndexChanged.connect(self.select)
        row(body, self.heading, None, self.picker, button("Refresh", self.refresh))
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.status = label("Looking for devices…", "notice", True)
        self.status.setMinimumHeight(34)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(self.status)
        self.mirror_page()
        self.profiles = json.loads(self.settings.value("profiles", "{}"))
        self.profile_row.addWidget(self.needs_device("Save device profile", self.save_profile))
        self.retry_at = 0
        self.connecting = False
        self.add_page("Wireless", self.wireless)
        self.apps = Apps(self)
        self.storage = Storage(self)
        self.widgets = Widgets(self)
        self.replay = Replay(self)
        self.sidebar.addStretch()
        self.running = button("Sessions  ·  0", self.show_sessions)
        self.sidebar.addWidget(self.running)
        self.sidebar.addSpacing(12)
        self.add_page("Setup", self.setup)
        self.sidebar.addWidget(label("    Orbit   /   v" + __version__, "caption"))
        self.go("Mirror")
        self.select()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(3000)
        self.refresh()

    def add_page(self, name, builder):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(15)
        i = self.stack.addWidget(page)
        tab = button(name, lambda: self.go(name))
        tab.setCheckable(True)
        tab.setObjectName("nav")
        self.nav[name] = (i, tab)
        self.sidebar.addWidget(tab)
        builder(layout)

    def go(self, name):
        for page, (_, tab) in self.nav.items():
            tab.setChecked(page == name)
        self.stack.setCurrentIndex(self.nav[name][0])
        self.heading.setText(name)
        if name == "Files" and self.device and self.device.ready:
            self.storage.reload(self.device)
        if name == "Apps" and self.device and self.device.ready and not self.apps.listed:
            self.apps.refresh(self.device)

    def needs_device(self, text, action, primary=False):
        btn = button(
            text, lambda: self.device and self.device.ready and action(self.device), primary
        )
        self.actions.append(btn)
        return btn

    def setup(self, layout):
        box = card(layout)
        box.addWidget(label("Local tools", "subtitle"))
        for key, path in self.tools.items():
            name = "ffmpeg (Replay only)" if key == "ffmpeg" else key
            box.addWidget(label(f"{name}    ·    {path or 'Missing from PATH'}", "caption", True))
        box.addWidget(
            label(
                "Install scrcpy 5.2 and Android platform-tools, then restart Orbit. You can also set ORBIT_ADB and ORBIT_SCRCPY to executable paths.",
                "",
                True,
            )
        )
        steps = card(layout)
        steps.addWidget(label("Connect over USB", "subtitle"))
        for text in [
            "1   In Settings → About phone, tap Build number seven times to enable Developer options.",
            "2   Enable USB debugging and plug in a data-capable cable.",
            "3   Unlock the phone. Approve the debugging prompt only for a computer you trust.",
            "4   Choose your phone above and open Mirror. Close the mirror window to end control.",
        ]:
            steps.addWidget(label(text, "", True))
        steps.addWidget(
            label(
                "Shortcuts in the mirror: Alt + F  Fullscreen    ·    Alt + H  Home    ·    Alt + B  Back",
                "caption",
                True,
            )
        )
        layout.addStretch()

    def mirror_page(self):
        def build(layout):
            hero = card(layout)
            line = row(hero, Phone())
            column = QVBoxLayout()
            line.addLayout(column, 1)
            self.connection = label("", "kicker")
            self.model = label("", "subtitle", True)
            self.hint = label("", "caption", True)
            for w in (self.connection, self.model, self.hint):
                column.addWidget(w)
            column.addSpacing(4)
            row(
                column,
                self.needs_device("Start mirroring", self.mirror, True),
                button("Setup guide", lambda: self.go("Setup")),
                None,
            )
            prefs = card(layout)
            prefs.addWidget(label("Stream settings", "subtitle"))
            grid = QGridLayout()
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(9)
            prefs.addLayout(grid)
            self.controls = {}
            for i, (key, title, values) in enumerate(
                [
                    ("size", "Longest edge", ["1920", "1280", "1024", "2560", "3840", "Original"]),
                    ("fps", "Frame limit", ["60", "30", "90", "120", "Unlimited"]),
                    ("rate", "Bit rate", ["8M", "2M", "4M", "12M", "16M", "24M"]),
                    ("codec", "Video codec", ["h264", "h265", "av1"]),
                ]
            ):
                combo = Choice()
                for value in values:
                    combo.addItem(value, None if value in ("Original", "Unlimited") else value)
                grid.addWidget(label(title, "caption"), 0, i)
                grid.addWidget(combo, 1, i)
                self.controls[key] = combo
            toggles = QGridLayout()
            prefs.addLayout(toggles)
            for i, (key, title) in enumerate(
                [
                    ("mute", "Disable audio forwarding"),
                    ("top", "Always on top"),
                    ("screen", "Turn phone screen off"),
                    ("private", "Disable clipboard auto-sync"),
                ]
            ):
                self.controls[key] = QCheckBox(title)
                toggles.addWidget(self.controls[key], i // 2, i % 2)
            self.profile_row = row(prefs, label("Changes apply to new sessions.", "caption"), None)
            layout.addStretch()

        self.add_page("Mirror", build)

    def options(self):
        return {
            k: (w.isChecked() if isinstance(w, QCheckBox) else w.currentData())
            for k, w in self.controls.items()
        }

    def mirror(self, device):
        self.launch(device, "Mirror", mirror_args(device, self.options()))

    def save_profile(self, device):
        self.profiles[device.serial] = self.options()
        self.settings.setValue("profiles", json.dumps(self.profiles))
        self.say(f"Saved settings for {device.model} on {device.transport}.")

    def wireless(self, layout):
        box = card(layout)
        box.addWidget(label("Wireless debugging  ·  Android 11+", "subtitle"))
        box.addWidget(
            label(
                "On the same trusted Wi-Fi, enable Wireless debugging in Developer options. Open “Pair device with pairing code”.",
                "",
                True,
            )
        )
        self.host = QLineEdit()
        self.host.setPlaceholderText("Phone IP  ·  192.168.1.15")
        self.pair_port = QLineEdit()
        self.pair_port.setPlaceholderText("Pairing port")
        self.code = QLineEdit()
        self.code.setPlaceholderText("6-digit code")
        self.code.setMaxLength(6)
        self.code.setEchoMode(QLineEdit.EchoMode.Password)
        row(box, self.host, self.pair_port, self.code, button("Pair", self.pair))
        box = card(layout)
        box.addWidget(label("Connect a paired device", "subtitle"))
        box.addWidget(
            label(
                "Use the same IP above and the connection port on the main Wireless debugging screen. This is usually different from the pairing port.",
                "caption",
                True,
            )
        )
        self.port = QLineEdit()
        self.port.setPlaceholderText("Connection port")
        row(
            box,
            self.port,
            button("Connect", self.connect_wifi, True),
            button("Disconnect", self.disconnect_wifi),
        )
        self.remember = QCheckBox("Remember this address and retry while Orbit is open")
        box.addWidget(self.remember)
        self.saved = self.settings.value("wireless", "")
        if self.saved:
            host, _, port = self.saved.partition(":")
            self.host.setText(host)
            self.port.setText(port)
            self.remember.setChecked(True)
        self.remember.toggled.connect(lambda enabled: None if enabled else self.forget())
        box.addWidget(
            label(
                "Only successful connections can be remembered. Retry restores the ADB connection; start the mirror yourself. If the port changes, update it here.",
                "caption",
                True,
            )
        )
        layout.addStretch()

    def forget(self):
        self.saved = ""
        self.settings.remove("wireless")

    def pair(self):
        try:
            addr = endpoint(self.host.text(), self.pair_port.text())
        except ValueError as error:
            self.say(error, True)
            return
        code = self.code.text()
        self.code.clear()
        if not re.fullmatch("[0-9]{6}", code):
            self.say("Enter the six-digit code shown by Android.", True)
            return

        def paired(ok, out, err):
            if ok and b"successfully paired" in out.lower():
                self.say(
                    "Paired. Enter the connection port or choose the phone if it appeared automatically."
                )
            else:
                self.say(
                    "Pairing failed. Reopen the pairing dialog and check the address, port and code.",
                    True,
                )

        self.say("Pairing…")
        self.job("adb", ["pair", addr], paired, 20000, (code + "\n").encode())

    def connect_wifi(self, retry=False):
        if self.connecting:
            return
        try:
            addr = (
                endpoint(*self.saved.split(":", 1))
                if retry
                else endpoint(self.host.text(), self.port.text())
            )
        except (TypeError, ValueError) as error:
            self.say(error, True)
            return
        self.connecting = True
        self.retry_at = time.monotonic() + 30
        if not retry:
            self.say("Connecting…")

        def connected(ok, out, err):
            self.connecting = False
            if ok and out.strip().startswith((b"connected to ", b"already connected to ")):
                if self.remember.isChecked() and not retry:
                    self.saved = addr
                    self.settings.setValue("wireless", addr)
                if not retry:
                    self.last = addr
                self.say(f"Connected to {addr}.")
                self.refresh()
            elif not retry:
                self.say(err or out.decode(errors="replace") or "Connection failed.", True)

        self.job("adb", ["connect", addr], connected, 12000)

    def disconnect_wifi(self):
        try:
            addr = endpoint(self.host.text(), self.port.text())
        except ValueError as error:
            self.say(error, True)
            return
        self.remember.setChecked(False)
        self.job(
            "adb",
            ["disconnect", addr],
            lambda ok, out, err: self.say(err or out.decode(errors="replace"), not ok),
        )

    def say(self, msg, error=False):
        self.status.setText(str(msg)[-240:])
        self.status.setToolTip(str(msg)[-1800:])
        self.status.setObjectName("error" if error else "notice")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def new_process(self):
        proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        if self.tools["adb"]:
            env.insert("ADB", self.tools["adb"])
        if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
            # Don't shadow system libraries with PyInstaller's private copies.
            env.insert("LD_LIBRARY_PATH", env.value("LD_LIBRARY_PATH_ORIG", ""))
        proc.setProcessEnvironment(env)
        return proc

    def job(self, tool, args, done, timeout=15000, stdin=None):
        """Run one bounded job; preserve binary stdout (e.g. PNG) separately."""
        command = self.tools.get(tool)
        if not command:
            done(False, b"", f"{tool} missing. See Setup.")
            return
        proc = self.new_process()
        self.jobs.add(proc)
        timer = QTimer(proc)
        timer.setSingleShot(True)

        def finish(code):
            if proc not in self.jobs:
                return
            self.jobs.remove(proc)
            timer.stop()
            out = bytes(proc.readAllStandardOutput())
            err = bytes(proc.readAllStandardError()).decode(errors="replace").strip()
            proc.deleteLater()
            if not self.closing:
                done(code == 0, out, err or (proc.errorString() if code != 0 else ""))

        proc.finished.connect(
            lambda code, state: finish(code if state == QProcess.ExitStatus.NormalExit else -1)
        )
        proc.errorOccurred.connect(
            lambda error: finish(-1) if error == QProcess.ProcessError.FailedToStart else None
        )
        timer.timeout.connect(proc.kill)
        timer.start(timeout)
        proc.start(command, args)
        if stdin is not None:
            proc.write(stdin)
            proc.closeWriteChannel()

    def refresh(self):
        if self.scanning or self.closing:
            return
        self.scanning = True

        def updated(ok, out, err):
            self.scanning = False
            devices = parse_devices(out.decode(errors="replace")) if ok else []
            if not ok:
                self.say(err, True)
            elif (
                self.saved
                and time.monotonic() >= self.retry_at
                and not any(d.serial == self.saved and d.ready for d in devices)
            ):
                self.connect_wifi(True)
            if devices == self.devices and self.picker.count():
                return
            self.devices = devices
            self.picker.blockSignals(True)
            self.picker.clear()
            for d in devices:
                self.picker.addItem(f"{d.model}  ·  {d.transport}", d.serial)
                self.picker.setItemData(
                    self.picker.count() - 1, d.serial, Qt.ItemDataRole.ToolTipRole
                )
            if not devices:
                self.picker.addItem("No device")
            self.picker.setEnabled(bool(devices))
            self.picker.setCurrentIndex(max(0, self.picker.findData(self.last)))
            self.picker.blockSignals(False)
            self.select()
            if ok:
                self.say(
                    f"{len(devices)} connected"
                    if devices
                    else "Waiting for Android  ·  Automatically checks every 3 seconds"
                )

        self.job("adb", ["devices", "-l"], updated, 6000)

    def select(self):
        i = self.picker.currentIndex()
        previous = self.device
        d = self.device = self.devices[i] if 0 <= i < len(self.devices) else None
        if d and d != previous:
            profile = self.profiles.get(d.serial, {})
            for key, w in self.controls.items():
                if isinstance(w, QCheckBox):
                    w.setChecked(profile.get(key, False))
                else:
                    w.setCurrentIndex(max(0, w.findData(profile[key])) if key in profile else 0)
        if d:
            self.last = d.serial
            self.settings.setValue("last", d.serial)
        for btn in self.actions:
            btn.setEnabled(bool(d and d.ready))
        self.connection.setText(
            f"{d.transport.upper()}   /   {'CONNECTED' if d.ready else d.state.upper()}"
            if d
            else "GET STARTED"
        )
        self.model.setText(d.model if d else "Connect your Android device")
        hints = {
            "unauthorized": "Unlock your phone and approve the USB debugging prompt.",
            "no": "Check your user’s USB device permissions and udev rules.",
            "device": d.serial if d else "",
        }
        self.hint.setText(
            hints.get(d.state, "Device unavailable. Reconnect it and unlock the screen.")
            if d
            else "Enable USB debugging and connect a data cable. Your phone will appear here."
        )
        if previous != d:
            self.storage.reset()
            self.apps.reset()
            self.widgets.reset()
            if d and d.ready and self.heading.text() == "Apps":
                self.apps.refresh(d)
            if d and d.ready and self.heading.text() == "Files":
                self.storage.reload(d)

    def launch(self, device, title, args, on_end=None):
        if not self.tools["scrcpy"]:
            self.say("scrcpy missing. See Setup.", True)
            if on_end:
                on_end()
            return
        proc = self.new_process()
        name = f"{device.model}  ·  {title}"
        self.sessions[proc] = name
        self.running.setText(f"Sessions  ·  {len(self.sessions)}")
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        log = bytearray()

        def read():
            log.extend(bytes(proc.readAllStandardOutput()))
            del log[:-4000]

        def finish(code):
            if proc not in self.sessions:
                return
            read()
            self.sessions.pop(proc)
            self.running.setText(f"Sessions  ·  {len(self.sessions)}")
            if code and not proc.property("stopping"):
                self.say(log.decode(errors="replace").strip() or proc.errorString(), True)
            else:
                self.say(f"Ended: {name}")
            if on_end:
                on_end()
            proc.deleteLater()

        proc.readyReadStandardOutput.connect(read)
        proc.finished.connect(
            lambda code, state: finish(code if state == QProcess.ExitStatus.NormalExit else -1)
        )
        proc.errorOccurred.connect(
            lambda e: finish(-1) if e == QProcess.ProcessError.FailedToStart else None
        )
        self.say("Starting " + name)
        proc.start(self.tools["scrcpy"], args)
        return proc

    def show_sessions(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Orbit sessions")
        dialog.setMinimumWidth(400)
        layout = QVBoxLayout(dialog)
        if not self.sessions:
            layout.addWidget(label("No active sessions. Start a mirror to see it here."))
        for proc, name in self.sessions.items():

            def stop(p=proc):
                if p in self.sessions:
                    self.stop(p)
                dialog.accept()

            row(layout, label(name), None, button("Stop", stop))
        dialog.exec()

    def stop(self, proc):
        proc.setProperty("stopping", True)
        proc.terminate()
        QTimer.singleShot(3000, lambda: proc in self.sessions and proc.kill())

    def closeEvent(self, event):
        if (
            self.sessions
            and QMessageBox.question(self, "Quit Orbit", "End all mirroring sessions and quit?")
            != QMessageBox.StandardButton.Yes
        ):
            event.ignore()
            return
        self.closing = True
        for p in list(self.jobs):
            p.kill()
            p.waitForFinished(1000)
        for p in list(self.sessions):
            if p in self.sessions:
                self.stop(p)
                if not p.waitForFinished(3000):
                    p.kill()
                    p.waitForFinished(1000)
        self.replay.close()
        event.accept()


def application():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(THEME)
    return app


def main():
    app = application()
    window = Orbit()
    window.show()
    return app.exec()
