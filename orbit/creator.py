"""Opt-in Creator controls and a single, bounded recording lifecycle."""

import sys
import tempfile
import time
from pathlib import Path

from PyQt6.QtCore import QProcess, Qt, QTimer
from PyQt6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .core import bundled_tool
from .recording import ENCODERS, Recording
from .style import button, label


class Dimension(QSpinBox):
    def stepBy(self, steps):
        # Native (0) sits directly below the smallest usable custom size.
        if self.value() < 320 and steps > 0:
            self.setValue(320)
        elif self.value() <= 320 and steps < 0:
            self.setValue(0)
        elif self.value() > 320 and self.value() + steps * self.singleStep() < 320:
            self.setValue(320)
        else:
            super().stepBy(steps)


class Creator(QWidget):
    def __init__(self, storage):
        from .ui import Choice, row

        super().__init__()
        self.storage = storage
        self.w = storage.w
        self.session = None
        self.worker = None
        self.plan = None
        self.exporting = False
        self.watch = QTimer(self)
        self.watch.setInterval(100)
        self.watch.timeout.connect(self.check_screen)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.long_side = Dimension()
        self.long_side.setRange(0, 8192)
        self.long_side.setSingleStep(8)
        self.long_side.setToolTip("0 for Native, or type a longest side from 320 to 8192 px")
        self.long_side.setSpecialValueText("Native")
        self.long_side.setSuffix(" px")
        self.rate = QSpinBox()
        self.rate.setRange(1, 120)
        self.rate.setSuffix(" Mbps")
        self.rate.setValue(40)
        for value in (self.long_side, self.rate):
            value.setButtonSymbols(QSpinBox.ButtonSymbols.PlusMinus)
        self.fps = Choice()
        for value in (60, 90, 120, 30, 0):
            self.fps.addItem(f"{value} fps" if value else "Unlimited", value)
        self.format = Choice()
        self.format.addItems(["MKV", "MP4"])
        # Start narrow so a scroll area can shrink before the first resize.
        self.quality = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.quality.setSpacing(10)
        layout.addLayout(self.quality)
        for i, (title, control) in enumerate(
            [
                ("Longest side", self.long_side),
                ("Frame limit", self.fps),
                ("Target rate", self.rate),
                ("Format", self.format),
            ]
        ):
            if i % 2 == 0:
                grid = QGridLayout()
                grid.setSpacing(9)
                self.quality.addLayout(grid, 1)
            control.setAccessibleName(title)
            grid.addWidget(label(title, "caption"), 0, i % 2)
            grid.addWidget(control, 1, i % 2)
            grid.setColumnStretch(i % 2, 1)

        self.preview = QCheckBox("Video preview")
        self.preview.setChecked(True)
        self.phone = QCheckBox("Play audio on phone")
        self.phone.setToolTip("Android 13+ · Keep sound on the phone. Apps can block recording.")
        self.phone.toggled.connect(self.summary)
        self.studio = QCheckBox("PC studio")
        self.estimate = label("", "kicker")
        self.estimate.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.toggles = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        layout.addLayout(self.toggles)
        for left, right in ((self.preview, self.phone), (self.studio, self.estimate)):
            pair = QHBoxLayout()
            pair.setSpacing(9)
            pair.addWidget(left, 1)
            pair.addWidget(right, 1)
            self.toggles.addLayout(pair, 1)
        self.hint = label("", "caption", True)
        layout.addWidget(self.hint)
        self.rate.valueChanged.connect(self.summary)
        self.preview.toggled.connect(self.summary)
        self.summary()

        self.extras = QWidget()
        self.extras.hide()
        self.studio.toggled.connect(self.studio_changed)
        layout.addWidget(self.extras)
        tools = QVBoxLayout(self.extras)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(10)
        self.encoder = Choice()
        self.encoder.setAccessibleName("PC export encoder")
        self.encoder.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.encoder.setMinimumContentsLength(10)
        for name, codec in ENCODERS.items():
            self.encoder.addItem(name, codec)
        row(
            tools,
            label("Export"),
            self.encoder,
            button("Locate FFmpeg", lambda: self.w.pick_tool("ffmpeg")),
        ).setStretch(1, 1)
        self.mic = QCheckBox("PC mic")
        self.camera = QCheckBox("Webcam")
        self.voice = QLineEdit()
        self.video = QLineEdit()
        hints = {
            "win32": ("DirectShow microphone name", "DirectShow camera name"),
            "darwin": ("AVFoundation microphone name", "AVFoundation camera name"),
        }.get(sys.platform, ("PulseAudio source", "Video device"))
        for i, (toggle, field) in enumerate(((self.mic, self.voice), (self.camera, self.video))):
            field.setAccessibleName(hints[i])
            field.setPlaceholderText(hints[i])
            if sys.platform.startswith("linux"):
                field.setText(("default", "/dev/video0")[i])
            field.setEnabled(False)
            toggle.toggled.connect(field.setEnabled)
            row(tools, toggle, field)
        self.mix = QCheckBox("Mix phone audio and PC mic")
        detail = "Play the mix by default and keep both separate tracks."
        self.mix.setToolTip(detail)
        self.mix.setAccessibleDescription(detail)
        self.mix.setEnabled(False)
        self.mic.toggled.connect(self.mic_changed)
        tools.addWidget(self.mix)
        tools.addWidget(
            label(
                "Use a full FFmpeg build. PC inputs save separately. Orbit keeps the original and exports after recording.",
                "caption",
                True,
            )
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Base the breakpoint on the actual font and control widths. Reflow
        # the existing widgets so focus, text selection and tab order survive.
        # A wide minimum size can exceed the viewport while shrinking.
        available = min(event.size().width(), self.w.stack.width() - 52)
        for group in (self.quality, self.toggles):
            needed = max(group.itemAt(i).minimumSize().width() for i in (0, 1)) * 2
            direction = (
                QBoxLayout.Direction.LeftToRight
                if available >= max(600, needed + group.spacing())
                else QBoxLayout.Direction.TopToBottom
            )
            if group.direction() != direction:
                group.setDirection(direction)

    def studio_changed(self, enabled):
        self.extras.setVisible(enabled)
        if not enabled:
            self.mic.setChecked(False)
            self.camera.setChecked(False)

    def mic_changed(self, enabled):
        self.mix.setEnabled(enabled)
        if not enabled:
            self.mix.setChecked(False)

    def summary(self):
        self.estimate.setText(f"≈ {self.rate.value() * 7.5:.0f} MB/min")
        notes = ["Android encodes the video. Phone audio can include other apps."]
        if self.phone.isChecked():
            notes.append("Playback on the phone needs Android 13+.")
        if not self.preview.isChecked():
            notes.append("PC video preview and controls off.")
        self.hint.setText(" ".join(notes))

    def make_plan(self):
        effects = self.studio.isChecked()
        mic = effects and self.mic.isChecked()
        cam = effects and self.camera.isChecked()
        if (mic and not self.voice.text().strip()) or (cam and not self.video.text().strip()):
            raise ValueError("Enter the name of each enabled PC input.")
        plan = Recording(
            self.storage.output("." + self.format.currentText().lower()),
            self.rate.value(),
            self.long_side.value(),
            self.fps.currentData(),
            self.preview.isChecked(),
            mic=self.voice.text().strip() if mic else "",
            camera=self.video.text().strip() if cam else "",
            mix=mic and self.mix.isChecked(),
            encoder=self.encoder.currentData() if effects else "copy",
            phone_sound=self.phone.isChecked(),
        )
        if (plan.mix or plan.phone_sound) and self.w.options()["mute"]:
            raise ValueError("Turn off Mute mirror audio to capture phone audio.")
        if plan.studio:
            ffmpeg = self.w.tools["ffmpeg"]
            if not ffmpeg or ffmpeg == bundled_tool("ffmpeg"):
                raise ValueError(
                    "Locate a full FFmpeg executable for PC studio. The replay build only copies video."
                )
        if mic or cam:
            plan.input_args()
        return plan

    def start(self, device):
        if self.plan:
            return
        try:
            plan = self.make_plan()
        except ValueError as exc:
            self.w.say(exc, True)
            return
        self.ffmpeg = self.w.tools["ffmpeg"]
        sources = []
        if plan.mic:
            sources.append("PC microphone")
        if plan.camera:
            sources.append("webcam")
        if sources:
            details = "A separate local inputs file will be kept."
            if plan.mix:
                details += " The edit will play phone audio and PC mic together by default."
            elif plan.mic:
                details += " The edited video includes the PC mic as a separate track."
            answer = QMessageBox.question(
                self.w,
                "Record PC inputs?",
                f"Record your {' and '.join(sources)} alongside this screen? {details}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if (
                answer != QMessageBox.StandardButton.Yes
                or self.w.closing
                or device != self.w.device
            ):
                return
        self.plan = plan
        self.failed = self.cancelled = self.screen_done = False
        self.offset = None
        self.storage.mode.setEnabled(False)
        self.setEnabled(False)
        self.storage.update_actions()
        self.storage.update_warning()
        self.indicate("Starting…")
        self.session = self.w.launch(
            device,
            "Creator recording",
            plan.screen_args(device, self.w.options()),
            on_result=self.screen_ended,
        )
        if self.plan and self.session:
            self.inputs_label = " + ".join(sources)
            self.deadline = time.monotonic() + 15
            self.watch.start()

    def indicate(self, text):
        self.storage.state.setText(text)
        self.storage.state.setVisible(bool(text))
        self.w.nav["Capture"][1].setText("Capture  ●" if text else "Capture")
        self.w.setWindowTitle("Orbit · " + text if text else "Orbit")

    def check_screen(self):
        # Do not open live inputs while scrcpy is still trying to connect.
        if self.plan.path.is_file():
            self.watch.stop()
            if not self.inputs_label:
                self.indicate("Recording · Close the scrcpy window to save")
                return
            self.started = time.monotonic()
            self.indicate("Recording · " + self.inputs_label)
            self.run(self.plan.input_args())
        elif time.monotonic() >= self.deadline:
            self.watch.stop()
            self.indicate("Waiting for screen · Check scrcpy")
            if self.inputs_label:
                self.failed = True
                self.w.say("No screen file after 15 seconds. PC inputs stayed off.", True)

    def run(self, args):
        proc = self.worker = self.w.new_process()
        log = bytearray()

        def read():
            log.extend(bytes(proc.readAllStandardError()))
            del log[:-1500]

        def progress():
            while proc.canReadLine():
                line = bytes(proc.readLine())
                if self.offset is None and line.startswith(b"out_time_us="):
                    try:
                        elapsed = int(line.partition(b"=")[2]) / 1_000_000
                    except ValueError:
                        continue
                    self.offset = max(0, time.monotonic() - self.started - elapsed)

        def finished(ok):
            if self.worker is not proc:
                return
            read()
            self.worker = None
            proc.deleteLater()
            if self.exporting:
                self.exporting = False
                self.complete_export(ok, log)
            elif not self.screen_done:
                self.input_error(self.error(log))
            else:
                self.failed |= not ok
                self.finalize()

        proc.readyReadStandardError.connect(read)
        if not self.exporting:
            proc.readyReadStandardOutput.connect(progress)
        proc.finished.connect(
            lambda code, status: finished(code == 0 and status == QProcess.ExitStatus.NormalExit)
        )
        proc.errorOccurred.connect(
            lambda error: finished(False) if error == QProcess.ProcessError.FailedToStart else None
        )
        proc.start(self.ffmpeg, args)

    def error(self, log):
        return (
            log.decode(errors="replace").strip()[-150:]
            or "Check FFmpeg and the selected devices or encoder."
        )

    def input_error(self, reason):
        self.failed = True
        self.indicate("Screen only · PC inputs stopped")
        self.w.say("PC inputs unavailable. " + reason, True)

    def screen_ended(self, ok):
        self.watch.stop()
        self.session = None
        self.screen_done = True
        try:
            self.screen_ok = ok and self.plan.path.stat().st_size > 0
        except OSError:
            self.screen_ok = False
        if self.worker:
            self.indicate("Finishing PC inputs…")
            self.stop_worker()
        else:
            if self.plan.mic or self.plan.camera:
                self.failed = True
            self.finalize()

    def stop_worker(self):
        proc = self.worker
        if self.exporting:
            proc.kill()
        else:
            proc.write(b"q\n")
            QTimer.singleShot(2500, lambda: self.worker is proc and proc.kill())

    def cancel(self):
        if self.plan and not self.cancelled:
            self.cancelled = True
            self.watch.stop()
            if self.worker:
                self.stop_worker()

    def finalize(self):
        if not self.screen_ok or self.cancelled or self.w.closing:
            self.finish(
                "Recording interrupted. Check the capture folder for incomplete files.", True
            )
        elif self.failed:
            self.finish("Screen saved without PC edits. Check the input devices and FFmpeg.", True)
        elif self.plan.studio:
            try:
                self.temp = tempfile.TemporaryDirectory(prefix=".orbit-", dir=self.plan.path.parent)
            except OSError as exc:
                self.finish(f"Original saved. Cannot start export: {exc}", True)
                return
            self.staged = Path(self.temp.name) / self.plan.edited.name
            self.exporting = True
            self.indicate("Exporting · Original saved")
            self.storage.cancel_export.show()
            self.run(self.plan.export_args(self.offset or 0, self.staged))
        else:
            self.finish("Saved " + self.plan.path.name)

    def complete_export(self, ok, log):
        try:
            with self.temp:
                if self.cancelled:
                    self.finish("Export cancelled. Original kept.")
                    return
                if not ok or not self.staged.stat().st_size:
                    self.finish("Export failed. Original kept. " + self.error(log), True)
                    return
                if self.plan.edited.exists():
                    raise FileExistsError(self.plan.edited.name)
                self.staged.rename(self.plan.edited)
        except OSError as exc:
            self.finish(f"Original kept. Check the export folder: {exc}", True)
            return
        self.finish("Exported " + self.plan.edited.name)

    def finish(self, message, error=False):
        self.plan = None
        self.indicate("")
        self.storage.cancel_export.hide()
        self.setEnabled(True)
        self.mic.setChecked(False)
        self.camera.setChecked(False)
        self.storage.mode.setEnabled(True)
        self.storage.update_actions()
        self.storage.update_warning()
        if not self.w.closing:
            self.w.say(message, error)

    def close_workers(self):
        self.cancel()
        proc = self.worker
        if proc and not proc.waitForFinished(2500) and self.worker is proc:
            proc.kill()
            proc.waitForFinished(1000)
