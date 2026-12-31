import json
import os
import re
import sys
import time
from collections import deque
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
from PyQt6.QtGui import QColor, QFontDatabase, QIcon, QKeySequence, QPainter, QPen, QShortcut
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
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .apps import Apps
from .banner import Banner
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
from .style import THEME, PathLink, Switch, button, divider, glyph, label, logo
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
        self.resize(1040, 716)
        self.settings = settings if settings is not None else QSettings("OrbitAndroid", "Orbit")
        self.devices = []
        self.jobs = set()
        self.sessions = {}
        self.scanning = self.closing = False
        self.rescan = False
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
        rail.setFixedWidth(190)
        self.marker = QFrame(rail)
        self.marker.setObjectName("marker")
        self.marker.setFixedSize(4, 22)
        self.slide = QPropertyAnimation(self.marker, b"pos", self)
        self.slide.setDuration(175)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        root.addWidget(rail)
        self.sidebar = QVBoxLayout(rail)
        self.sidebar.setSpacing(5)
        self.sidebar.setContentsMargins(14, 25, 14, 22)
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
        self.sidebar.addSpacing(27)
        self.body = body = QVBoxLayout()
        root.addLayout(body, 1)
        body.setContentsMargins(30, 25, 30, 10)
        body.setSpacing(16)
        self.heading = label("", "heading")
        self.picker = Choice()
        self.picker.setAccessibleName("Android device")
        self.picker.setObjectName("picker")
        self.picker.setMinimumWidth(125)
        self.picker.setMaximumWidth(245)
        self.picker.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.picker.setMinimumContentsLength(18)
        self.picker.currentIndexChanged.connect(self.select)
        self.refresh_btn = refresh = button("", self.manual_refresh)
        self.refresh_requested = False
        refresh.setIcon(glyph("Refresh"))
        refresh.setObjectName("square")
        refresh.setAccessibleName("Refresh devices")
        refresh.setToolTip(
            "Refresh devices  ·  "
            + QKeySequence("Ctrl+R").toString(QKeySequence.SequenceFormat.NativeText)
        )
        self.running = button("Sessions", self.show_sessions)
        self.running.setIcon(glyph("Sessions", nav=True))
        self.running.setIconSize(QSize(24, 17))
        self.running.setObjectName("sessions")
        self.header = row(body, self.heading, None, self.picker, refresh, self.running)
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(540)
        # A full-width heading must not block the resize event that switches
        # to the compact header, even when the current page has a long title.
        self.setMinimumSize(790, 580)
        body.addWidget(self.stack, 1)
        self.status = label("Looking for devices…", "notice", True)
        # A long path or tool error must not force the window wider than the display.
        policy = self.status.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
        self.status.setSizePolicy(policy)
        self.status.setMinimumHeight(20)
        self.status.setAccessibleName("Status")
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.activity = deque(maxlen=60)
        self.scan_status = True
        self.reveal_btn = button("Show in folder", lambda: self.storage.reveal(self.result_path))
        self.reveal_btn.hide()
        self.result_path = None
        activity = button("Activity", self.show_activity)
        activity.setToolTip("Recent actions and saved files · this session only")
        for control in (self.reveal_btn, activity):
            control.setObjectName("compact")
        row(body, self.status, self.reveal_btn, activity).setStretch(0, 1)
        self.mirror_page()
        self.profiles = saved_mapping(self.settings, "profiles", dict)
        save = self.needs_device("Save device profile", self.save_profile)
        save.setToolTip("Remember these settings for this device and connection")
        save.setIcon(glyph("Save", nav=True))
        save.setIconSize(QSize(24, 17))
        self.profile_row.addWidget(save)
        self.retry_at = 0
        self.connecting = False
        self.add_page("Wireless", self.wireless)
        self.sidebar.addSpacing(7)
        self.sidebar.addWidget(divider())
        self.sidebar.addSpacing(7)
        self.apps = Apps(self)
        self.storage = Storage(self)
        self.widgets = Widgets(self)
        self.replay = Replay(self)
        self.sidebar.addStretch()
        self.sidebar.addWidget(divider())
        self.sidebar.addSpacing(6)
        self.add_page("Setup", self.setup)
        self.sidebar.addWidget(label("    v" + __version__, "version"))
        self.panel_margins = [
            (panel.layout(), panel.layout().contentsMargins())
            for panel in self.stack.findChildren(QFrame, "card")
        ]
        self.go("Mirror")
        self.select()
        for keys, callback in [
            ("Ctrl+R", self.manual_refresh),
            ("Ctrl+M", self.start_mirror),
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
        # Short laptop screens and larger system text can exceed the available
        # height. Leave list pages to scroll their own viewports.
        if name in ("Apps", "Files"):
            i = self.stack.addWidget(page)
        else:
            scroll = QScrollArea()
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            i = self.stack.addWidget(scroll)
        tab = button(name, lambda: self.go(name))
        tab.setIcon(glyph(name, nav=True))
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
        self.update_picker()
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

    def start_mirror(self):
        if self.start.isEnabled():
            self.start.click()
        else:
            self.say("Connect and authorize a device before starting a mirror.", True)

    def setup(self, layout):
        steps = card(layout)
        steps.setSpacing(10)
        steps.addWidget(label("Connect over USB", "subtitle"))
        for i, text in enumerate(
            [
                "In Settings → About phone, tap Build number seven times.",
                "Turn on USB debugging in Developer options. Connect a data cable.",
                "Unlock your phone. Approve the prompt only if you trust this computer.",
            ],
            1,
        ):
            row(steps, label(str(i), "kicker"), label(text, "", True)).setStretch(1, 1)
        box = card(layout)
        box.setSpacing(9)
        row(box, label("Local tools", "subtitle"), None, button("Use defaults", self.reset_tools))
        self.paths = {}
        for key, title in (("adb", "ADB"), ("scrcpy", "scrcpy"), ("ffmpeg", "FFmpeg")):
            self.paths[key] = PathLink(lambda tool=key: self.storage.reveal(self.tools[tool]))
            self.show_path(key)
            locate = button("Locate", lambda tool=key: self.pick_tool(tool))
            locate.setAccessibleName("Locate " + title)
            locate.setToolTip("Choose the " + title + " executable")
            tool_name = label(title)
            tool_name.setFixedWidth(80)
            row(box, tool_name, self.paths[key], None, locate)

        footer = card(layout)
        self.software = QCheckBox("Use software video decoding")
        self.software.setToolTip("Try this for blank or frozen video. Applies to new windows.")
        self.software.setChecked(self.settings.value("softwareDecode", False, type=bool))
        self.software.toggled.connect(
            lambda enabled: self.settings.setValue("softwareDecode", enabled)
        )
        self.software.clicked.connect(
            lambda enabled: self.say(
                f"{'Software' if enabled else 'Automatic'} video decoding for new windows."
            )
        )
        footer.addWidget(self.software)
        self.reduced = QCheckBox("Reduce motion")
        self.reduced.setChecked(self.settings.value("reduceMotion", False, type=bool))
        self.reduced.toggled.connect(self.set_reduced)
        row(footer, self.reduced, None, button("Keyboard shortcuts", self.show_shortcuts))
        layout.addStretch()

    def show_shortcuts(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Keyboard shortcuts")
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        for name, shortcuts in (
            (
                "Orbit",
                [
                    ("Start mirroring", "Ctrl+M"),
                    ("Refresh devices", "Ctrl+R"),
                    ("Sessions", "Ctrl+J"),
                    ("Stop all sessions", "Ctrl+Shift+P"),
                ],
            ),
            ("Mirror window", [("Full screen", "Alt+F"), ("Home", "Alt+H"), ("Back", "Alt+B")]),
        ):
            layout.addWidget(label(name, "subtitle"))
            for title, keys in shortcuts:
                key = QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)
                row(layout, label(title), None, label(key, "kicker"))
        row(layout, None, button("Close", dialog.accept))
        dialog.exec()
        dialog.deleteLater()

    def set_reduced(self, enabled):
        self.settings.setValue("reduceMotion", enabled)
        self.say("Reduced motion on." if enabled else "Animations enabled.")
        if enabled:
            self.place_marker(self.nav[self.heading.text()][1], False)
            self.apps.scroll.motion.stop()
            self.storage.scroll.motion.stop()
            for switch in self.findChildren(Switch):
                switch.move_thumb(switch.isChecked())

    def show_path(self, key):
        path = self.tools[key]
        if not path:
            text = "Missing · needed for replay and joining clips" if key == "ffmpeg" else "Missing"
        elif path == bundled_tool(key):
            text = "Included with Orbit"
        else:
            text = self.fontMetrics().elidedText(path, Qt.TextElideMode.ElideMiddle, 280)
        self.paths[key].display(text, path)

    def pick_tool(self, key):
        path = QFileDialog.getOpenFileName(
            self, "Locate " + key, self.tools[key] or str(Path.home())
        )[0]
        if not path:
            self.say(f"Kept the current {key} setting.")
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
            self.refresh_after_change()

    def reset_tools(self):
        self.settings.remove("tools")
        for key in self.tools:
            self.tools[key] = binary(key)
            self.show_path(key)
        self.refresh_after_change()
        self.say("Restored automatic tool detection.")

    def mirror_page(self):
        def build(layout):
            banner = Banner()
            layout.addWidget(banner)
            self.banner = banner
            banner.setMinimumHeight(182)
            line = QHBoxLayout(banner)
            line.setContentsMargins(24, 20, 20, 20)
            column = QVBoxLayout()
            column.setSpacing(6)
            line.addLayout(column, 2)
            line.addStretch(1)
            self.model = label("", "model", True)
            self.model.ensurePolished()
            self.connection = label("", "online")
            self.hint = label("", "hint", True)
            column.addStretch()
            column.addWidget(self.model)
            column.addWidget(self.connection)
            column.addWidget(self.hint)
            column.addSpacing(12)
            self.start = self.needs_device("Start mirroring", self.mirror, True)
            self.start.setIcon(glyph("Play", "#15182b", nav=True))
            self.start.setIconSize(QSize(23, 17))
            self.start.setToolTip(
                QKeySequence("Ctrl+M").toString(QKeySequence.SequenceFormat.NativeText)
            )
            self.guide = button("USB setup", lambda: self.go("Setup"), True)
            self.wifi = button("Use Wi-Fi", lambda: self.go("Wireless"))
            row(column, self.start, self.guide, self.wifi, None)
            column.addStretch()
            prefs = card(layout)
            self.stream_panel = prefs
            prefs.setContentsMargins(22, 18, 22, 18)
            prefs.setSpacing(15)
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
            row(prefs, label("Stream quality", "subtitle"), None, segments)
            grid = QGridLayout()
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(9)
            prefs.addLayout(grid)
            self.controls = {}
            for i, (key, title, values) in enumerate(
                [
                    ("size", "Longest side", ["1920", "1280", "1024", "2560", "3840", "Original"]),
                    ("fps", "Frame limit", ["60", "30", "90", "120", "Unlimited"]),
                    ("rate", "Bit rate", ["8M", "2M", "4M", "12M", "16M", "24M"]),
                    ("codec", "Codec", ["h264", "h265", "av1"]),
                ]
            ):
                combo = Choice()
                combo.setMinimumWidth(105)
                for value in values:
                    display = value
                    if value.isdigit():
                        display += " px" if key == "size" else " fps"
                    elif key == "rate":
                        display = value[:-1] + " Mbps"
                    elif key == "codec":
                        display = {"h264": "H.264", "h265": "H.265", "av1": "AV1"}[value]
                    combo.addItem(display, None if value in ("Original", "Unlimited") else value)
                combo.setAccessibleName(title)
                combo.textActivated.connect(
                    lambda text, name=title: self.say(f"{name}: {text} · Applies to new sessions.")
                )
                grid.addWidget(label(title, "caption"), 0, i)
                grid.addWidget(combo, 1, i)
                self.controls[key] = combo
                grid.setColumnStretch(i, 1)
            for key in ("size", "fps", "rate"):
                self.controls[key].currentIndexChanged.connect(self.sync_presets)
            self.sync_presets()
            prefs.addWidget(divider())
            toggles = QGridLayout()
            toggles.setHorizontalSpacing(40)
            toggles.setVerticalSpacing(12)
            toggles.setColumnStretch(0, 1)
            toggles.setColumnStretch(1, 1)
            prefs.addLayout(toggles)
            for i, (key, title) in enumerate(
                [
                    ("mute", "Mute mirror audio"),
                    ("top", "Always on top"),
                    ("screen", "Turn off phone screen"),
                    ("private", "Block clipboard auto-sync"),
                    ("pad", "Forward gamepad"),
                    ("readonly", "View-only mirror"),
                ]
            ):
                self.controls[key] = Switch(title)
                self.controls[key].clicked.connect(
                    lambda enabled, name=title: self.say(
                        f"{name}: {'on' if enabled else 'off'} · Applies to new sessions."
                    )
                )
                toggles.addWidget(self.controls[key], i // 2, i % 2)
            self.controls["pad"].setToolTip("Pass a controller through to Android using UHID")
            self.controls["private"].setToolTip("Disable automatic clipboard sync in scrcpy")
            self.controls["private"].setChecked(True)
            self.controls["readonly"].toggled.connect(self.view_only)
            prefs.addWidget(divider())
            self.profile_row = row(prefs, label("Changes apply to new sessions.", "caption"), None)
            layout.addStretch()

        self.add_page("Mirror", build)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = self.width() < 900
        if narrow != getattr(self, "narrow", False):
            self.narrow = narrow
            # Keep the same minimum window width, giving compact pages the
            # space normally reserved for the outer and inner margins.
            side = 12 if narrow else 30
            self.body.setContentsMargins(side, 25, side, 10)
            self.stack.setMinimumWidth(600 - 2 * side)
            for layout, margins in self.panel_margins:
                if narrow:
                    layout.setContentsMargins(12, margins.top(), 12, margins.bottom())
                else:
                    layout.setContentsMargins(margins)
            self.heading.setStyleSheet("font-size: 22px;" if narrow else "")
            self.update_sessions_button()
        compact = self.height() < 700
        self.banner.setMinimumHeight(150 if compact else 182)
        self.stream_panel.setSpacing(11 if compact else 15)

    def view_only(self, enabled):
        for key in ("pad", "screen", "private"):
            self.controls[key].setEnabled(not enabled)

    def sync_presets(self):
        values = tuple(self.controls[k].currentData() for k in ("size", "fps", "rate"))
        for name, option in self.presets.items():
            option.setChecked(PRESETS[name] == values)

    def preset(self, name):
        for key, value in zip(("size", "fps", "rate"), PRESETS[name]):
            self.controls[key].setCurrentIndex(self.controls[key].findData(value))
        self.sync_presets()
        self.say(f"{name} selected for new sessions. Save the profile to remember it.")

    def options(self):
        return {
            k: (w.isChecked() if isinstance(w, QCheckBox) else w.currentData())
            for k, w in self.controls.items()
        }

    def mirror(self, device, options=None, *, on_server_failure=None):
        args = mirror_args(device, self.options() if options is None else options)
        return self.launch(device, "Mirror", args, mirror=True, on_server_failure=on_server_failure)

    def save_profile(self, device):
        self.profiles[device.serial] = self.options()
        self.settings.setValue("profiles", json.dumps(self.profiles))
        self.say(f"Saved settings for {device.model} on {device.transport}.")

    def wireless(self, layout):
        box = card(layout)
        row(box, label("Pair your phone", "subtitle"), None, label("Android 11+", "caption"))
        box.addWidget(
            label(
                "On the same trusted Wi-Fi, open Developer options → Wireless debugging → Pair device with pairing code.",
                "caption",
                True,
            )
        )
        self.host = QLineEdit()
        self.pair_port = QLineEdit()
        self.code = QLineEdit()
        self.code.setMaxLength(6)
        self.code.setEchoMode(QLineEdit.EchoMode.Password)
        fields = QGridLayout()
        fields.setSpacing(10)
        box.addLayout(fields)
        for i, (field, title, example) in enumerate(
            [
                (self.host, "Phone IP address", "192.168.1.15"),
                (self.pair_port, "Pairing port", "Port"),
                (self.code, "Pairing code", "6 digits"),
            ]
        ):
            field.setPlaceholderText(example)
            field.setAccessibleName(title)
            fields.addWidget(label(title, "caption"), 0, i)
            fields.addWidget(field, 1, i)
        fields.setColumnStretch(0, 3)
        fields.setColumnStretch(1, 2)
        fields.setColumnStretch(2, 2)
        self.pair_btn = button("Pair", self.pair)
        fields.addWidget(self.pair_btn, 1, 3)
        box = card(layout)
        box.addWidget(label("Connection port", "subtitle"))
        box.addWidget(
            label(
                "Keep the IP address above. Use the port on the main Wireless debugging screen. It usually differs from the pairing port.",
                "caption",
                True,
            )
        )
        self.port = QLineEdit()
        self.port.setPlaceholderText("Port")
        self.port.setAccessibleName("Connection port")
        self.connect_btn = button("Connect", self.connect_wifi, True)
        self.disconnect_btn = button("Disconnect", self.disconnect_wifi)
        row(box, self.port, self.connect_btn, self.disconnect_btn)
        box.addWidget(divider())
        self.remember = QCheckBox("Remember this address and reconnect while Orbit is open")
        box.addWidget(self.remember)
        self.saved = self.settings.value("wireless", "")
        if self.saved:
            host, _, port = self.saved.partition(":")
            self.host.setText(host)
            self.port.setText(port)
            self.remember.setChecked(True)
        self.remember.toggled.connect(lambda enabled: None if enabled else self.forget())
        self.remember.clicked.connect(
            lambda enabled: self.say(
                "Connect to save this address for retries." if enabled else "Auto-reconnect off."
            )
        )
        box.addWidget(
            label(
                "Reconnecting won’t start a mirror. Update the port here if it changes.",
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
            self.pair_btn.setEnabled(True)
            self.pair_btn.setText("Pair")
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
        self.pair_btn.setEnabled(False)
        self.pair_btn.setText("Pairing…")
        self.job("adb", ["pair", addr], paired, 20000, (code + "\n").encode())

    def wireless_busy(self, action=""):
        self.connecting = bool(action)
        self.connect_btn.setEnabled(not action)
        self.disconnect_btn.setEnabled(not action)
        self.connect_btn.setText(action if action in ("Connecting…", "Retrying…") else "Connect")
        self.disconnect_btn.setText(action if action == "Disconnecting…" else "Disconnect")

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
        self.wireless_busy("Retrying…" if retry else "Connecting…")
        self.retry_at = time.monotonic() + 30
        if not retry:
            self.say("Connecting…")

        def connected(ok, out, err):
            self.wireless_busy()
            if ok and out.strip().startswith((b"connected to ", b"already connected to ")):
                if self.remember.isChecked() and not retry:
                    self.saved = addr
                    self.settings.setValue("wireless", addr)
                if not retry:
                    self.last = addr
                    # ADB may already list this phone, in which case refresh
                    # can skip rebuilding the picker entirely.
                    index = self.picker.findData(addr)
                    if index >= 0:
                        self.picker.setCurrentIndex(index)
                self.say(f"Connected to {addr}.")
                self.refresh_after_change()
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
        self.wireless_busy("Disconnecting…")
        self.say(f"Disconnecting from {addr}…")

        def disconnected(ok, out, err):
            self.wireless_busy()
            message = (err or out.decode(errors="replace")).strip()
            if ok and not message.lower().startswith(("failed", "error", "no such")):
                self.say(f"Disconnected from {addr}.")
                self.refresh_after_change()
            else:
                self.say(message or "Could not disconnect.", True)

        self.job("adb", ["disconnect", addr], disconnected)

    def say(self, msg, error=False, *, path=None):
        self.scan_status = False
        text = str(msg).strip() or ("Action failed." if error else "Ready.")
        self.result_path = Path(path) if path else None
        self.reveal_btn.setVisible(bool(path))
        self.reveal_btn.setToolTip(str(path or ""))
        detail = text + ("\n" + str(path) if path else "")
        self.activity.appendleft(
            (time.strftime("%H:%M:%S"), detail[:1800], error, self.result_path)
        )
        short = " ".join(text.split())
        self.status.setText(short if len(short) <= 160 else short[:85] + " … " + short[-70:])
        self.status.setToolTip(detail[:1800])
        self.status.setObjectName("error" if error else "notice")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def show_activity(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Orbit · Activity")
        dialog.resize(610, 420)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("Recent actions · This session", "subtitle"))
        items = QListWidget()
        items.setWordWrap(True)
        items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(items)
        for when, detail, error, path in self.activity:
            item = QListWidgetItem(f"{when}   {detail}", items)
            if error:
                item.setForeground(QColor("#ffb3ab"))
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(detail)

        def reveal():
            path = items.currentItem().data(Qt.ItemDataRole.UserRole)
            dialog.accept()
            self.storage.reveal(path)

        show = button("Show in folder", reveal)
        show.setEnabled(False)
        items.currentItemChanged.connect(
            lambda item: show.setEnabled(bool(item and item.data(Qt.ItemDataRole.UserRole)))
        )
        items.setCurrentRow(0)
        row(layout, show, None, button("Close", dialog.accept))
        dialog.exec()
        dialog.deleteLater()

    def new_process(self):
        proc = QProcess(self)
        env = QProcessEnvironment()
        for key, value in external_environment(self.tools).items():
            env.insert(key, value)
        proc.setProcessEnvironment(env)
        return proc

    def job(self, tool, args, done, timeout=15000, stdin=None, *, cwd=None):
        """Run one bounded job; preserve binary stdout (e.g. PNG) separately."""
        command = tool if os.path.isabs(tool) else self.tools.get(tool)
        if not command:
            done(False, b"", f"{tool} missing. See Setup.")
            return
        proc = self.new_process()
        if cwd is not None:
            proc.setWorkingDirectory(str(cwd))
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
                if proc.property("timedOut"):
                    done(False, b"", f"{Path(command).name} timed out after {timeout / 1000:g} s.")
                else:
                    done(code == 0, out, err or (proc.errorString() if code != 0 else ""))

        proc.finished.connect(
            lambda code, state: finish(code if state == QProcess.ExitStatus.NormalExit else -1)
        )
        proc.errorOccurred.connect(
            lambda error: finish(-1) if error == QProcess.ProcessError.FailedToStart else None
        )

        def expired():
            proc.setProperty("timedOut", True)
            proc.kill()

        timer.timeout.connect(expired)
        timer.start(timeout)
        proc.start(command, args)
        if stdin is not None:
            proc.write(stdin)
            proc.closeWriteChannel()
        return proc

    def refresh_after_change(self):
        if self.scanning:
            self.rescan = True
        else:
            self.refresh()

    def manual_refresh(self):
        self.refresh_requested = True
        self.refresh_btn.setEnabled(False)
        self.say("Refreshing devices…")
        self.refresh()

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
            if self.rescan:
                self.rescan = False
                self.refresh()
                return
            devices = parse_devices(out.decode(errors="replace")) if ok else []
            manual = self.refresh_requested
            self.refresh_requested = False
            self.refresh_btn.setEnabled(True)
            if not ok:
                if (
                    manual
                    or self.devices
                    or not self.picker.count()
                    or (self.scan_status and self.status.objectName() != "error")
                ):
                    self.say(err or "Could not refresh devices.", True)
                    self.scan_status = True
            elif (
                self.saved
                and time.monotonic() >= self.retry_at
                and not any(d.serial == self.saved and d.ready for d in devices)
            ):
                self.connect_wifi(True)
            if ok and (
                manual
                or (
                    self.scan_status
                    and (
                        not self.picker.count()
                        or devices != self.devices
                        or self.status.objectName() == "error"
                    )
                )
            ):
                count = sum(d.ready for d in devices)
                self.say(f"Devices refreshed · {count} ready." if devices else "No devices found.")
                self.scan_status = True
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

        self.job("adb", ["devices", "-l"], updated, 6000)

    def update_picker(self):
        # Mirror already identifies the current device. Show the switcher there
        # only when there is a real choice.
        self.picker.setVisible(len(self.devices) > 1 or self.heading.text() != "Mirror")
        self.update_sessions_button()

    def update_sessions_button(self):
        count = len(self.sessions)
        text = f"Sessions  ·  {count}" if count else "Sessions"
        self.running.setText(text)
        self.running.setAccessibleName(text)
        shortcut = QKeySequence("Ctrl+J").toString(QKeySequence.SequenceFormat.NativeText)
        self.running.setToolTip(f"{text}  ·  {shortcut}")
        # Wide system fonts can push the device picker off a small screen.
        # Keep the sessions icon and count when the full label would not fit.
        if self.width() < 900:
            self.header.invalidate()
            if self.header.minimumSize().width() > self.stack.minimumWidth():
                self.running.setText(str(count) if count else "")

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
        self.storage.update_actions()
        self.apps.update_actions()
        self.widgets.update_pin()
        self.update_picker()
        ready = bool(d and d.ready)
        self.start.setVisible(ready)
        self.guide.setVisible(not ready)
        self.wifi.setVisible(not ready)
        # Device names can be long unbroken ADB identifiers.
        self.model.setText(
            self.model.fontMetrics().elidedText(d.model, Qt.TextElideMode.ElideMiddle, 304)
            if d
            else "Connect your phone"
        )
        self.model.setToolTip(f"Device: {d.model} · {d.serial}" if d else "")
        self.connection.setVisible(ready)
        self.hint.setVisible(not ready)
        if ready:
            self.connection.setText(
                f"●  Connected via {d.transport}"
                if d.transport != "Emulator"
                else "●  Emulator connected"
            )
        elif d:
            hints = {
                "unauthorized": "Unlock your phone. Allow debugging only if you trust this computer.",
                "recovery": "Restart Android to leave recovery mode.",
                "no": "Check USB permissions and udev rules on this computer.",
            }
            self.hint.setText(
                hints.get(d.state, "Device offline. Unlock your phone and reconnect.")
            )
        else:
            self.hint.setText("Enable USB debugging and connect a data cable.")
        if previous != d:
            self.replay.cancel_start()
            self.storage.reset()
            self.apps.reset()
            self.widgets.reset()
            if d and d.ready and self.heading.text() == "Apps":
                self.apps.refresh(d)
            if d and d.ready and self.heading.text() == "Files":
                self.storage.reload(d)

    def launch(
        self,
        device,
        title,
        args,
        on_end=None,
        *,
        on_result=None,
        mirror=False,
        on_server_failure=None,
    ):
        if not self.tools["scrcpy"]:
            if on_result:
                on_result(False)
            self.say("scrcpy missing. See Setup.", True)
            if on_end:
                on_end()
            return
        proc = self.new_process()
        # Session labels are for display only: phones can share a model and
        # an Android app can itself be called "Mirror".
        if mirror:
            proc.setProperty("mirrorSerial", device.serial)
        name = f"{device.model}  ·  {title}"
        self.sessions[proc] = name
        self.update_sessions_button()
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
            self.update_sessions_button()
            if on_result:
                on_result(
                    not code
                    and not proc.property("stopping")
                    and b"Recording failed to " not in log
                )
            if code and not proc.property("stopping"):
                self.say(log.decode(errors="replace").strip() or proc.errorString(), True)
                if on_server_failure and b"Server connection failed" in log:
                    on_server_failure()
            elif not on_result:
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
        if self.software.isChecked():
            args = [*args, "--hwdec=disabled"]
        if sys.platform == "win32" and "--no-window" in args:
            worker = (
                ["--record-worker"] if getattr(sys, "frozen", False) else ["-m", "orbit.win_record"]
            )
            proc.setProperty("recordWorker", True)
            proc.start(sys.executable, [*worker, self.tools["scrcpy"], *args])
        else:
            proc.start(self.tools["scrcpy"], args)
        return proc

    def show_sessions(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Orbit sessions")
        dialog.setMinimumWidth(400)
        layout = QVBoxLayout(dialog)
        recorder = self.storage.recorder
        if not self.sessions and not recorder.phase:
            layout.addWidget(label("No active sessions. Start a mirror to see it here."))
        if recorder.phase:

            def controls():
                dialog.accept()
                if recorder.phase:
                    recorder.show()

            row(layout, label(recorder.clock.text()), None, button("Show controls", controls))
        for proc, name in self.sessions.items():

            def stop(p=proc):
                if p in self.sessions:
                    self.stop(p)
                dialog.accept()

            title = "Stop && Save" if proc is recorder.session else "Stop"
            row(layout, label(name), None, button(title, stop))
        dialog.exec()
        dialog.deleteLater()

    def stop(self, proc):
        if proc is self.storage.recorder.session and not self.closing:
            self.storage.recorder.save()
            return
        self.terminate(proc)

    def terminate(self, proc):
        self.say("Stopping " + self.sessions[proc] + "…")
        proc.setProperty("stopping", True)
        self.request_stop(proc)
        QTimer.singleShot(3000, lambda: proc in self.sessions and proc.kill())

    @staticmethod
    def request_stop(proc):
        if proc.property("recordWorker") is True:
            proc.closeWriteChannel()
        else:
            proc.terminate()

    def stop_all(self):
        self.replay.cancel_start()
        self.storage.recorder.abort()
        if self.storage.creator:
            self.storage.creator.mic.setChecked(False)
            self.storage.creator.camera.setChecked(False)
        self.widgets.reset()
        self.controls["private"].setChecked(True)
        for proc in list(self.sessions):
            self.terminate(proc)
        self.go("Mirror")
        self.say("Cleared the widget preview and requested all Orbit sessions to stop.")

    def confirm_action(self, action, message, details, *, destructive=False):
        prompt = QMessageBox(self)
        prompt.setWindowTitle(action)
        prompt.setIcon(QMessageBox.Icon.Warning if destructive else QMessageBox.Icon.Question)
        # Device labels, filenames and folders must be displayed literally.
        prompt.setTextFormat(Qt.TextFormat.PlainText)
        prompt.setText(message)
        prompt.setInformativeText(details)
        cancel = prompt.addButton(QMessageBox.StandardButton.Cancel)
        role = QMessageBox.ButtonRole
        proceed = prompt.addButton(action, role.DestructiveRole if destructive else role.AcceptRole)
        prompt.setDefaultButton(cancel)
        prompt.setEscapeButton(cancel)
        prompt.exec()
        confirmed = prompt.clickedButton() is proceed
        prompt.deleteLater()
        return confirmed

    def closeEvent(self, event):
        if self.closing:
            event.accept()
            return
        if (
            self.sessions
            or self.storage.recorder.phase
            or not self.storage.transfer.isHidden()
            or self.replay.exporting
            or (self.storage.creator and self.storage.creator.plan)
        ) and not self.confirm_action(
            "Quit",
            "End all sessions and quit Orbit?",
            "Active transfers, recordings or exports may be incomplete.",
            destructive=True,
        ):
            event.ignore()
            return
        self.shutdown()
        event.accept()

    def shutdown(self):
        if self.closing:
            return
        self.closing = True
        self.storage.recorder.abort()
        self.storage.recorder.toolbar.hide()
        self.storage.recorder.timer.stop()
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
        if self.storage.creator:
            self.storage.creator.close_workers()
        try:
            self.storage.recorder.cleanup()
        except OSError:
            pass
        self.replay.close()
        self.storage.clear_partial()
        self.storage.local_jobs.waitForDone()


def application():
    app = QApplication(sys.argv)
    app.setApplicationName("Orbit")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    # Use locally installed faces only. Keep the desktop default as a fallback.
    font = app.font()
    available = set(QFontDatabase.families())
    for family in ("Inter", "Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Noto Sans"):
        if family in available:
            font.setFamily(family)
            app.setFont(font)
            break
    app.setStyleSheet(THEME)
    return app


def main():
    if sys.argv[1:] == ["--version"]:
        if sys.stdout is not None:
            print(f"Orbit {__version__}")
        return 0
    app = application()
    window = Orbit()
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    return app.exec()
