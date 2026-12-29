"""Rolling video using scrcpy -> private local pipe -> FFmpeg stream copy."""

import csv
import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from uuid import uuid4

from PyQt6.QtCore import QObject, QProcess, QTimer, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QCheckBox, QProgressBar

from .core import mirror_args
from .media import reserve_capture
from .style import button, divider, label


def segments(manifest, seconds):
    """The FFmpeg CSV lists only completed, independently decodable chunks."""
    rows = []
    for entry in csv.reader(manifest.splitlines()):
        if len(entry) != 3 or not re.fullmatch(r"part\d{3}\.mkv", entry[0]):
            continue
        try:
            start, end = float(entry[1]), float(entry[2])
        except ValueError:
            continue
        if math.isfinite(start) and math.isfinite(end) and start < end:
            rows.append((entry[0], start, end))
    if not rows:
        return [], 0
    selected = [r for r in rows if r[2] > rows[-1][2] - seconds]
    if not selected:
        return [], 0
    return [r[0] for r in selected], rows[-1][2] - selected[0][1]


class Replay(QObject):
    cleanup_failed = pyqtSignal(str)

    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.retiring = {}
        self.cleanup_failed.connect(self.report_cleanup_error)
        self.folder = None
        self.process = None
        self.writer = None
        self.server = None
        self.exporting = False
        self.staging = None
        self.failure = ""
        self.startup = QTimer(self)
        self.startup.setSingleShot(True)
        self.startup.timeout.connect(self.start_failed)
        self.timer = QTimer(w)
        self.timer.timeout.connect(self.progress)
        w.add_page("Replay", self.build)

    def build(self, layout):
        from .ui import Choice, card, row

        box = card(layout)
        box.setSpacing(18)
        self.duration = Choice()
        self.duration.setAccessibleName("Clip length")
        for seconds in (30, 60, 120):
            self.duration.addItem(f"Last {seconds} seconds", seconds)
        self.begin = self.w.needs_device("Start replay mirror", self.start, True)
        self.stop_btn = button("Stop replay", self.stop)
        self.stop_btn.hide()
        row(box, self.duration, self.begin, self.stop_btn)
        self.quality = QCheckBox("Use Creator size, frame limit and bit rate")
        self.quality.hide()
        self.w.storage.mode.currentIndexChanged.connect(self.show_quality)
        box.addWidget(self.quality)
        box.addWidget(
            label(
                "Replay keeps a rolling video on this computer without sound. Save a clip before closing the mirror.",
                "caption",
                True,
            )
        )
        box.addWidget(divider())
        self.indicator = label("Replay is off", "kicker", True)
        box.addWidget(self.indicator)
        self.buffer = QProgressBar()
        self.buffer.setAccessibleName("Recent video available")
        self.buffer.setTextVisible(False)
        self.buffer.setFixedHeight(6)
        self.buffer.setValue(0)
        box.addWidget(self.buffer)
        self.duration.currentIndexChanged.connect(self.update_length)
        self.save = button("Save recent clip", self.export, True)
        self.save.setEnabled(False)
        row(
            box,
            self.save,
            None,
            button("Open recordings", lambda: self.w.storage.open_folder("Recordings")),
        )
        box.addWidget(
            label(
                "Clips end at the last complete segment. A crash may leave temporary files on disk.",
                "caption",
                True,
            )
        )
        layout.addStretch()

    def show_quality(self, index):
        self.quality.setVisible(bool(index))
        self.quality.setChecked(False)

    def stream_options(self):
        settings = {
            "mute": True,
            "codec": "h264",
            "size": "1920",
            "fps": "30",
            "rate": "6M",
            "private": True,
        }
        if self.quality.isChecked():
            creator = self.w.storage.creator
            size = creator.long_side.value()
            if size and size < 320:
                raise ValueError("Choose Native or at least 320 px in Capture.")
            # Allow for 68 two-second segments and keyframe variation at high bit rates.
            rate = creator.rate.value()
            needed = rate * 1_000_000 * 160 // 8
            if shutil.disk_usage(tempfile.gettempdir()).free < needed:
                raise ValueError(
                    f"Free at least {needed / 1e9:.2f} GB of temporary space for this replay."
                )
            settings.update(size=size, fps=creator.fps.currentData(), rate=f"{rate}M")
        return settings

    def read(self):
        try:
            data = (Path(self.folder.name) / "index.csv").read_text()
        except OSError:
            return [], 0
        return segments(data, self.duration.currentData())

    def update_length(self):
        if self.folder and self.timer.isActive():
            self.progress()

    def progress(self):
        names, time = self.read()
        self.buffer.setMaximum(self.duration.currentData())
        self.buffer.setValue(min(self.buffer.maximum(), round(time)))
        self.indicator.setText(
            f"{self.model} · {time:.0f} s ready" if names else f"{self.model} · Waiting for video…"
        )
        self.save.setEnabled(bool(names) and not self.exporting)

    def start(self, d):
        if self.folder:
            self.w.say("Finish the current replay first.", True)
            return
        if not self.w.tools["ffmpeg"]:
            self.w.say("Choose FFmpeg in Setup before starting replay.", True)
            return
        self.failure = ""
        self.model = d.model
        try:
            args = mirror_args(d, self.stream_options())
            self.folder = tempfile.TemporaryDirectory(prefix="orbit-replay-")
            root = Path(self.folder.name)
            if os.name == "nt":
                self.server = QLocalServer(self.w)
                self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
                self.server.newConnection.connect(self.accept)
                if not self.server.listen("orbit-" + uuid4().hex):
                    raise OSError(self.server.errorString())
                destination = self.server.fullServerName()
                source = "pipe:0"
            else:
                destination = str(root / "stream")
                os.mkfifo(destination, 0o600)
                source = destination
        except (OSError, ValueError) as exc:
            self.close()
            self.w.say(exc, True)
            return
        if self.quality.isChecked():
            args.append("--no-downsize-on-error")
        args.extend(
            [
                "--record=" + destination,
                "--record-format=mkv",
                "--video-codec-options=i-frame-interval=1",
            ]
        )
        writer = self.writer = self.w.new_process()
        writer.setWorkingDirectory(str(root))
        writer.finished.connect(lambda code, status: self.writer_exit(writer, code))

        def ready():
            if writer is not self.writer:
                # A stop while Starting may precede creation of the OS process.
                if writer in self.retiring:
                    writer.kill()
                return
            self.startup.stop()
            if self.w.closing or d != self.w.device:
                self.close()
                return
            self.indicator.setText(f"{self.model} · Waiting for video…")
            self.timer.start(750)
            process = self.w.launch(d, "Replay", args, self.ended)
            # A missing scrcpy executable can call ended() during launch.
            if writer is self.writer:
                self.process = process

        def error(reason):
            # FailedToStart does not emit finished, even after cancellation.
            if reason == QProcess.ProcessError.FailedToStart:
                if writer is self.writer:
                    self.start_failed()
                elif writer in self.retiring:
                    self.writer_exit(writer, -1)

        writer.started.connect(ready)
        writer.errorOccurred.connect(error)
        self.indicator.setText("Starting replay…")
        self.begin.hide()
        self.stop_btn.show()
        self.stop_btn.setEnabled(True)
        self.quality.setEnabled(False)
        # On Windows started or errorOccurred can fire inside start().
        self.startup.start(1500)
        writer.start(
            self.w.tools["ffmpeg"],
            [
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "matroska",
                "-i",
                source,
                "-map",
                "0:v:0",
                "-c:v",
                "copy",
                "-f",
                "segment",
                "-segment_time",
                "2",
                "-segment_list",
                "index.csv",
                "-segment_list_size",
                "64",
                "-segment_wrap",
                "68",
                "-reset_timestamps",
                "1",
                "part%03d.mkv",
            ],
        )

    def start_failed(self):
        self.close()
        self.w.say("FFmpeg failed to start.", True)

    def cancel_start(self):
        if self.startup.isActive():
            self.close()
            self.w.say("Replay start cancelled.")

    def accept(self):
        # Windows: FFmpeg reads stdin because both programs normally open a pipe as clients.
        socket = self.server.nextPendingConnection()
        self.server.close()
        writer = self.writer

        # Apply backpressure instead of filling RAM when FFmpeg or the disk is slow.
        # Resume on bytesWritten even if the pipe sends no more readyRead signals.
        socket.setReadBufferSize(512 * 1024)
        closed = False

        def drain():
            if (
                not closed
                and writer is self.writer
                and socket.bytesAvailable()
                and writer.bytesToWrite() < 2 * 1024 * 1024
            ):
                writer.write(socket.readAll())

        def finish_input():
            nonlocal closed
            if not closed and writer is self.writer:
                closed = True
                if socket.bytesAvailable():
                    writer.write(socket.readAll())
                writer.closeWriteChannel()

        writer.bytesWritten.connect(drain)
        socket.readyRead.connect(drain)
        if socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
            finish_input()
        else:
            socket.disconnected.connect(finish_input)
            drain()

    def writer_exit(self, writer, code):
        if writer in self.retiring:
            self.remove_buffer(self.retiring.pop(writer))
            writer.deleteLater()
            return
        if writer is self.writer and code:
            error = bytes(writer.readAllStandardError()).decode(errors="replace").strip()
            self.failure = "Replay stopped: " + (error[-180:] or "FFmpeg failed.")
            self.indicator.setText(self.failure)
            self.timer.stop()
            self.save.setEnabled(False)
            self.stop()

    def export(self):
        if not self.folder or self.exporting:
            return
        names, _ = self.read()
        if not names:
            self.w.say("Wait for a complete segment.", True)
            return
        manifest = Path(self.folder.name) / "snapshot.txt"
        try:
            path, lock = reserve_capture(self.w.storage.folder, "replay", ".mkv")
            manifest.write_text("".join("file '" + name + "'\n" for name in names))
            self.staging = tempfile.TemporaryDirectory(prefix=".orbit-replay-", dir=path.parent)
        except OSError as exc:
            self.w.say(exc, True)
            return
        staged = Path(self.staging.name) / path.name
        self.exporting = True
        self.w.say(f"Saving the last {self.duration.currentData()} seconds available…")
        self.save.setText("Saving…")
        self.save.setEnabled(False)

        def complete(ok, out, err):
            self.exporting = False
            self.save.setText("Save recent clip")
            try:
                with self.staging:
                    if not ok or not staged.stat().st_size:
                        raise OSError(err or "Replay export did not produce a clip.")
                    if path.exists():
                        raise FileExistsError(f"File already exists: {path.name}")
                    staged.rename(path)
                self.w.say("Saved " + path.name, path=path)
            except OSError as exc:
                self.w.say(exc, True)
            lock.unlock()
            self.staging = None
            if not self.process:
                self.close()

        self.w.job(
            "ffmpeg",
            [
                "-loglevel",
                "error",
                "-n",
                "-f",
                "concat",
                "-safe",
                "1",
                "-i",
                str(manifest),
                "-c",
                "copy",
                str(staged),
            ],
            complete,
            60000,
        )

    def stop(self):
        if self.startup.isActive():
            self.cancel_start()
        elif self.process in self.w.sessions:
            self.stop_btn.setEnabled(False)
            self.indicator.setText("Stopping replay…")
            self.w.stop(self.process)

    def ended(self):
        self.process = None
        if not self.exporting:
            self.close()
        if self.failure:
            self.w.say(self.failure, True)

    def close(self):
        self.startup.stop()
        self.timer.stop()
        self.save.setEnabled(False)
        self.stop_btn.hide()
        self.begin.show()
        self.quality.setEnabled(True)
        self.buffer.setValue(0)
        self.indicator.setText("Replay is off")
        if self.staging:
            try:
                self.staging.cleanup()
            except OSError as exc:
                self.w.say(f"Could not remove unfinished clip: {exc}", True)
            self.staging = None
            self.exporting = False
            self.save.setText("Save recent clip")
        if self.server:
            self.server.close()
            self.server.deleteLater()
            self.server = None
        writer, self.writer = self.writer, None
        folder, self.folder = self.folder, None
        # Retain the buffer until this writer exits or fails to start,
        # even if another replay starts immediately.
        if writer and writer.state() != QProcess.ProcessState.NotRunning:
            self.retiring[writer] = folder
            writer.kill()
        else:
            if writer:
                writer.deleteLater()
            self.remove_buffer(folder)
        if self.w.closing:
            # Shutdown drains local_jobs after this, before destroying Qt.
            for pending in list(self.retiring):
                pending.waitForFinished(1500)

    def remove_buffer(self, folder):
        if not folder:
            return

        def cleanup():
            try:
                folder.cleanup()
            except OSError as exc:
                self.cleanup_failed.emit(str(exc))

        self.w.storage.local_jobs.start(cleanup)

    def report_cleanup_error(self, error):
        if not self.w.closing:
            self.w.say(f"Could not remove temporary replay files: {error}", True)
