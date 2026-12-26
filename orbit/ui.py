import json
import os
import re
import sys
import time
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QProcess,
    QProcessEnvironment,
    QPropertyAnimation,
    QSettings,
    QSize,
    Qt,
    QTimer,
)
from PyQt6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .apps import Apps
from .core import (
    binary,
    bundled_tool,
    endpoint,
    external_environment,
    mirror_args,
    parse_devices,
    saved_mapping,
)
from .replay import Replay
from .storage import Storage
from .style import THEME, Phone, Switch, button, label, logo, nav_icon
from .widgets import Widgets

PRESETS = {
    "Low bandwidth": ("1024", "30", "2M"),
    "Balanced": ("1920", "60", "8M"),
    "High quality": ("2560", "60", "16M"),
}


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
        self.tools = {
            k: binary(k, self.settings.value("tools/" + k, "")) for k in ("adb", "scrcpy", "ffmpeg")
        }
        self.device = None
        self.last = self.settings.value("last", "")
        self.frame = QWidget()
        self.setCentralWidget(self.frame)
        root = QHBoxLayout(self.frame)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        rail = QWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(192)
        self.marker = QFrame(rail)
        self.marker.setObjectName("marker")
        self.marker.setFixedSize(4, 22)
        self.slide = QPropertyAnimation(self.marker, b"pos", self)
        self.slide.setDuration(175)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        root.addWidget(rail)
        self.sidebar = QVBoxLayout(rail)
        self.sidebar.setSpacing(6)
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
        self.picker.setAccessibleName("Android device")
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
        self.profiles = saved_mapping(self.settings, "profiles", dict)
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
        for keys, callback in [
            ("Ctrl+R", self.refresh),
            ("Ctrl+M", self.actions[0].click),
            ("Ctrl+Shift+P", self.stop_all),
            ("Ctrl+J", self.show_sessions),
        ]:
            QShortcut(QKeySequence(keys), self, activated=callback)
        for index, name in enumerate(self.nav, 1):
            QShortcut(
                QKeySequence(f"Ctrl+{index}"), self, activated=lambda page=name: self.go(page)
            )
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
        tab.setIcon(nav_icon(name))
        tab.setIconSize(QSize(27, 20))
        tab.setToolTip(
            f"{name}  ·  "
            + QKeySequence(f"Ctrl+{i + 1}").toString(QKeySequence.SequenceFormat.NativeText)
        )
        tab.setCheckable(True)
        tab.installEventFilter(self)
        tab.setObjectName("nav")
        self.nav[name] = (i, tab)
        self.sidebar.addWidget(tab)
        builder(layout)

    def animate_controls(self):
        return not self.reduced.isChecked() and self.style().styleHint(
            QStyle.StyleHint.SH_Widget_Animate
        )

    def eventFilter(self, obj, event):
        if (
            event.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show)
            and obj.isChecked()
        ):
            self.place_marker(obj, False)
        return super().eventFilter(obj, event)

    def place_marker(self, tab, animate):
        self.slide.stop()
        target = QPoint(0, tab.y() + (tab.height() - self.marker.height()) // 2)
        if animate and self.marker.isVisible() and self.animate_controls():
            self.slide.setStartValue(self.marker.pos())
            self.slide.setEndValue(target)
            self.slide.start()
        else:
            self.marker.move(target)

    def go(self, name):
        for page, (_, tab) in self.nav.items():
            tab.setChecked(page == name)
        if self.heading.text() == name:
            return
        self.place_marker(self.nav[name][1], True)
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
        row(box, label("Local tools", "subtitle"), None, button("Use defaults", self.reset_tools))
        self.paths = {}
        for key in self.tools:
            self.paths[key] = label("", "caption")
            self.show_path(key)
            row(
                box,
                self.paths[key],
                None,
                button("Locate " + key, lambda tool=key: self.pick_tool(tool)),
            )
        box.addWidget(
            label(
                "All tools are ready. Use Locate only if you want a different version."
                if all(self.tools.values())
                else "Locate any missing tools or reinstall the desktop package. FFmpeg is only needed for Replay.",
                "caption",
                True,
            )
        )
        steps = card(layout)
        steps.setSpacing(8)
        self.reduced = QCheckBox("Reduce motion")
        self.reduced.setChecked(self.settings.value("reduceMotion", False, type=bool))
        self.reduced.toggled.connect(self.set_reduced)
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
                "Orbit: Ctrl + M  Mirror    ·    Ctrl + J  Sessions    ·    Ctrl + Shift + P  Stop all\nMirror: Alt + F  Fullscreen    ·    Alt + H  Home    ·    Alt + B  Back",
                "caption",
                True,
            )
        )
        steps.addWidget(self.reduced)
        layout.addStretch()

    def set_reduced(self, enabled):
        self.settings.setValue("reduceMotion", enabled)
        if enabled:
            self.place_marker(self.nav[self.heading.text()][1], False)
            self.apps.scroll.motion.stop()
            self.storage.scroll.motion.stop()
            for switch in self.findChildren(Switch):
                switch.move_thumb(switch.isChecked())

    def show_path(self, key):
        path = self.tools[key]
        self.paths[key].setText(
            f"{key}    ·    "
            + (
                (
                    "Included with Orbit"
                    if path == bundled_tool(key)
                    else self.fontMetrics().elidedText(path, Qt.TextElideMode.ElideMiddle, 355)
                )
                if path
                else "Missing from PATH"
            )
        )
        self.paths[key].setToolTip(path or "")

    def pick_tool(self, key):
        path = QFileDialog.getOpenFileName(
            self, "Locate " + key, self.tools[key] or str(Path.home())
        )[0]
        if not path:
            return
        if (
            not os.access(path, os.X_OK)
            or not Path(path).is_file()
            or (os.name == "nt" and Path(path).suffix.lower() != ".exe")
        ):
            self.say("Choose an executable file.", True)
            return
        self.settings.setValue("tools/" + key, path)
        self.tools[key] = path
        self.show_path(key)
        self.say(f"Updated {key} for new sessions.")
        if key == "adb":
            self.refresh()

    def reset_tools(self):
        self.settings.remove("tools")
        for key in self.tools:
            self.tools[key] = binary(key)
            self.show_path(key)
        self.refresh()
        self.say("Restored automatic tool detection.")

    def mirror_page(self):
        def build(layout):
            hero = card(layout)
            hero.parentWidget().setObjectName("hero")
            line = row(hero)
            column = QVBoxLayout()
            line.addLayout(column, 1)
            self.connection = label("", "kicker")
            self.model = label("", "model", True)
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
            line.addWidget(Phone())
            prefs = card(layout)
            segments = QFrame()
            segments.setObjectName("segments")
            group = QHBoxLayout(segments)
            group.setSpacing(2)
            group.setContentsMargins(3, 3, 3, 3)
            self.presets = {}
            for name in PRESETS:
                option = button(name, lambda n=name: self.preset(n))
                option.setObjectName("preset")
                option.setCheckable(True)
                group.addWidget(option)
                self.presets[name] = option
            row(prefs, label("Stream settings", "subtitle"), None, segments)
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
                combo.setAccessibleName(title)
                grid.addWidget(label(title, "caption"), 0, i)
                grid.addWidget(combo, 1, i)
                self.controls[key] = combo
            for key in ("size", "fps", "rate"):
                self.controls[key].currentIndexChanged.connect(self.sync_presets)
            self.sync_presets()
            toggles = QGridLayout()
            toggles.setVerticalSpacing(10)
            prefs.addLayout(toggles)
            for i, (key, title) in enumerate(
                [
                    ("mute", "Disable audio forwarding"),
                    ("top", "Always on top"),
                    ("screen", "Turn phone screen off"),
                    ("private", "Disable clipboard auto-sync"),
                    ("pad", "Forward gamepad (UHID)"),
                    ("readonly", "View-only mirror"),
                ]
            ):
                self.controls[key] = Switch(title)
                toggles.addWidget(self.controls[key], i // 2, i % 2)
            self.controls["private"].setChecked(True)
            self.controls["readonly"].toggled.connect(self.view_only)
            self.profile_row = row(prefs, label("Changes apply to new sessions.", "caption"), None)
            layout.addStretch()

        self.add_page("Mirror", build)

    def view_only(self, enabled):
        for key in ("pad", "screen", "private"):
            self.controls[key].setEnabled(not enabled)

    def sync_presets(self):
        values = tuple(self.controls[k].currentText() for k in ("size", "fps", "rate"))
        for name, option in self.presets.items():
            option.setChecked(PRESETS[name] == values)

    def preset(self, name):
        for key, value in zip(("size", "fps", "rate"), PRESETS[name]):
            self.controls[key].setCurrentText(value)
        self.sync_presets()
        self.say(f"{name} · Applied size, frame rate and bit rate to new streams.")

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
        env = QProcessEnvironment()
        for key, value in external_environment(self.tools).items():
            env.insert(key, value)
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
        # Avoid repeatedly starting ADB at full frequency while minimized.
        interval = 12000 if self.isMinimized() else 3000
        if interval != self.timer.interval():
            self.timer.setInterval(interval)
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
                twin = sum(a.model == d.model and a.transport == d.transport for a in devices) > 1
                name = d.serial[-8:] if twin else d.model
                self.picker.addItem(f"{name}  ·  {d.transport}", d.serial)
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
                    w.setChecked(profile.get(key, key == "private") is True)
                else:
                    w.setCurrentIndex(max(0, w.findData(profile[key])) if key in profile else 0)
        if d:
            self.last = d.serial
            self.settings.setValue("last", d.serial)
        for btn in self.actions:
            btn.setEnabled(bool(d and d.ready))
        self.connection.setObjectName("online" if d and d.ready else "kicker")
        self.connection.style().unpolish(self.connection)
        self.connection.style().polish(self.connection)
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
        proc.started.connect(lambda: self.say("Running  ·  " + name))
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

    def stop_all(self):
        self.widgets.reset()
        self.controls["private"].setChecked(True)
        for proc in list(self.sessions):
            self.stop(proc)
        self.go("Mirror")
        self.say("Cleared the widget preview and requested all Orbit sessions to stop.")

    def closeEvent(self, event):
        if (
            self.sessions or not self.storage.transfer.isHidden() or self.replay.exporting
        ) and QMessageBox.question(
            self,
            "Quit Orbit",
            "End all sessions and quit? Active file transfers or clip exports may be incomplete.",
        ) != QMessageBox.StandardButton.Yes:
            event.ignore()
            return
        self.shutdown()
        event.accept()

    def shutdown(self):
        if self.closing:
            return
        self.closing = True
        self.timer.stop()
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
        self.storage.clear_partial()


def application():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(THEME)
    return app


def main():
    app = application()
    window = Orbit()
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    return app.exec()
