"""Desktop recording controls shared by Standard and Creator."""

import os
import stat
import tempfile
import time
from pathlib import Path

from PyQt6.QtCore import QFile, QProcess, Qt, QTimer
from PyQt6.QtWidgets import QDialog, QMessageBox, QVBoxLayout

from .recording import capture_args
from .style import button, label


class Recorder:
    def __init__(self, storage):
        from .ui import row

        self.storage = storage
        self.w = storage.w
        self.session = self.creator = self.staging = self.manifest = None
        self.join_job = None
        self.phase = ""
        self.timer = QTimer(storage)
        self.timer.timeout.connect(self.tick)
        self.pause = button("Pause", self.toggle)
        self.discard = button("Discard", self.ask_discard)
        self.stop = button("Stop && Save", self.save, True)
        self.show_btn = button("Show controls", self.show)
        self.toolbar = QDialog(None, Qt.WindowType.WindowStaysOnTopHint)
        self.toolbar.setWindowIcon(self.w.windowIcon())
        self.toolbar.setWindowTitle("Orbit · Recording controls")
        self.toolbar.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.toolbar.finished.connect(self.hidden)
        layout = QVBoxLayout(self.toolbar)
        layout.setContentsMargins(14, 12, 14, 12)
        self.clock = label("", "subtitle")
        self.info = label("", "caption")
        self.floating_pause = button("Pause", self.toggle)
        self.floating_discard = button("Discard", self.ask_discard)
        self.floating_stop = button("Stop && Save", self.save, True)
        self.floating_cancel = button("Cancel export", self.cancel_processing)
        self.folder = button("Open folder", lambda: storage.reveal(self.path.parent))
        row(layout, self.clock, None, self.folder)
        layout.addWidget(self.info)
        row(
            layout,
            self.floating_discard,
            self.floating_pause,
            self.floating_stop,
            self.floating_cancel,
        )
        for control in (self.discard, self.pause, self.stop, self.show_btn):
            control.hide()

    def show(self):
        self.show_btn.hide()
        self.toolbar.showNormal()
        self.toolbar.raise_()

    def hidden(self):
        if self.phase:
            self.show_btn.show()
            self.w.say("Recording controls hidden. Reopen them from Capture.")

    def start(self, device, path, lock, creator=None):
        self.device, self.base, self.path, self.creator = device, path, path, creator
        self.lock = lock
        self.options = self.w.options()
        self.preview = not creator or creator.plan.preview
        self.parts = []
        self.outputs = {}
        self.discarding = False
        self.elapsed = 0
        self.started = None
        self.pausing = False
        self.storage.mode.setEnabled(False)
        self.storage.change_btn.setEnabled(False)
        self.storage.record_btn.hide()
        self.pause.show()
        self.stop.show()
        self.w.nav["Capture"][1].setText("Capture  ●")
        self.replacing = {
            proc for proc in self.w.sessions if proc.property("mirrorSerial") == device.serial
        }
        if self.replacing:
            # Let scrcpy release its encoder and restore the phone's screen
            # before starting the capture. Keep Stop and Stop All responsive.
            self.set_phase("Replacing mirror…")
            self.storage.update_actions()
            self.storage.update_warning()
            self.timer.start(200)
            for proc in self.replacing:
                self.w.terminate(proc)
        else:
            self.launch(path)
        if self.phase:
            self.show()
            self.toolbar.adjustSize()
            area = self.w.screen().availableGeometry()
            self.toolbar.move(area.right() - self.toolbar.width() - 24, area.top() + 48)

    def launch(self, path):
        # Consent and mirror shutdown may have taken time. scrcpy would
        # truncate a file that appeared while we were waiting.
        if os.path.lexists(path):
            self.finish(f"File already exists: {path.name}. Check the Recordings folder.", True)
            return
        self.path = path
        self.pausing = False
        self.part_duration = 0
        self.progress = None
        if self.creator:
            self.creator.prepare_part(path)
            args = self.creator.plan.screen_args(self.device, self.options)
        else:
            args = [*capture_args(self.device, self.options), f"--record={path}"]
        self.set_phase("Starting…")
        self.storage.update_actions()
        self.storage.update_warning()
        self.timer.start(200)
        session = self.w.launch(
            self.device,
            "Creator recording" if self.creator else "Recording",
            args,
            on_result=self.ended,
        )
        # A missing executable can report FailedToStart inside QProcess.start().
        if not self.phase:
            return
        self.session = session
        if self.creator and self.session:
            self.creator.session = self.session
            self.creator.watch.start()

    def set_phase(self, text):
        self.phase = text
        processing = text in ("Exporting…", "Joining…")
        for control in (self.floating_cancel, self.storage.cancel_export):
            control.setVisible(processing)
            control.setEnabled(processing)
            control.setText("Cancel join" if text == "Joining…" else "Cancel export")
        for control in (self.pause, self.floating_pause):
            control.setVisible(not processing)
            control.setText("Resume" if text == "Paused" else "Pause")
            control.setEnabled(text in ("Recording", "Paused"))
        for control in (self.discard, self.floating_discard):
            control.setVisible(not processing)
            control.setEnabled(text in ("Recording", "Paused"))
        for control in (self.stop, self.floating_stop):
            control.setVisible(not processing)
            control.setEnabled(text in ("Recording", "Paused", "Starting…", "Replacing mirror…"))
        self.tick()

    def tick(self):
        if self.phase == "Replacing mirror…" and self.replacing.isdisjoint(self.w.sessions):
            if self.w.closing or self.device != self.w.device:
                self.finish("Recording cancelled. The selected device changed.")
            else:
                self.launch(self.base)
            return
        if self.phase == "Starting…" and self.path.is_file():
            self.track_output(self.path, writing=True)
            self.started = time.monotonic()
            self.set_phase("Recording")
            self.w.say(f"Recording {self.device.model} · {self.path.name}")
            if self.preview and not self.parts:
                self.start_preview()
            return
        duration = self.elapsed
        if self.started is not None:
            duration += time.monotonic() - self.started
        minutes, seconds = divmod(int(duration), 60)
        hours, minutes = divmod(minutes, 60)
        if self.phase == "Exporting…" and self.progress is not None:
            text = f"Exporting · {self.progress}%"
        else:
            text = f"{self.phase}  {hours:02}:{minutes:02}:{seconds:02}"
        self.clock.setText(text)
        self.storage.state.setText(text)
        self.storage.state.show()
        self.w.setWindowTitle("Orbit · " + text)
        detail = f"{self.device.model} · {self.path.name}"
        if self.creator and self.creator.inputs_label and self.phase in ("Recording", "Paused"):
            inputs = self.creator.inputs_label
            if self.creator.failed:
                inputs = "PC inputs unavailable"
            elif self.phase == "Paused":
                inputs += " off until resume"
            detail = f"{inputs} · {detail}"
        self.info.setText(
            self.info.fontMetrics().elidedText(detail, Qt.TextElideMode.ElideRight, 355)
        )
        self.info.setToolTip(str(self.path))

    def start_preview(self):
        # Both scrcpy clients push the same JAR. The recorder's Android cleanup
        # process can still unlink it *after* the recording file appears. Wait
        # for that unlink before the mirror pushes its own copy.
        base = self.base

        def current():
            return (
                self.base is base
                and self.preview
                and not self.w.closing
                and (
                    self.phase in ("Recording", "Starting…", "Pausing…", "Paused")
                    or (self.pausing and self.phase in ("Finishing inputs…", "Exporting…"))
                )
            )

        def launch(retry=True):
            if not current():
                return
            self.w.mirror(
                self.device,
                dict(self.options, mute=True),
                on_server_failure=lambda: failed(retry),
            )

        def failed(retry):
            # Only retry a failed server handshake, never a window the user closed.
            if not current():
                return
            if retry:
                self.w.say("Mirror could not connect. Retrying the preview…")
                QTimer.singleShot(600, lambda: launch(False))
            else:
                self.w.say("Mirror unavailable. Recording controls are still active.", True)

        if not self.w.tools["adb"]:
            launch()
            return
        wait = (
            "i=0; while [ -e /data/local/tmp/scrcpy-server.jar ] && [ $i -lt 40 ]; "
            "do sleep 0.05; i=$((i+1)); done"
        )
        self.w.job("adb", ["-s", self.device.serial, "shell", wait], lambda *_: launch(), 3500)

    def toggle(self):
        if self.phase == "Recording":
            self.pausing = True
            self.request_end()
        elif self.phase == "Paused":
            if self.device != self.w.device or not self.device.ready:
                self.w.say(f"Reconnect and select {self.device.model} to resume.", True)
                return
            path = self.base.with_name(
                f"{self.base.stem}-part{len(self.parts) + 1:03d}{self.base.suffix}"
            )
            if os.path.lexists(path):
                self.w.say(f"File already exists: {path.name}. Stop and save first.", True)
                return
            self.launch(path)

    def track_output(self, path, *, writing=False):
        # Remember only files produced by this recording. Matching the numbered
        # prefix would also catch unrelated files copied into the folder later.
        try:
            info = path.lstat()
        except OSError:
            return
        previous = self.outputs.get(path)
        if previous and not os.path.samestat(previous[0], info):
            return
        if stat.S_ISREG(info.st_mode):
            self.outputs[path] = info, writing

    def ask_discard(self):
        if self.phase not in ("Recording", "Paused"):
            return
        base = self.base
        prompt = QMessageBox(self.toolbar if self.toolbar.isVisible() else self.w)
        prompt.setWindowTitle("Discard recording?")
        prompt.setIcon(QMessageBox.Icon.Warning)
        prompt.setText(f"Permanently delete {base.name} and all its segments?")
        details = "This won’t close the mirror."
        if self.creator and self.creator.plan.studio:
            details = "This also deletes this recording’s PC inputs and edits. " + details
        prompt.setInformativeText(details)
        cancel = prompt.addButton(QMessageBox.StandardButton.Cancel)
        discard = prompt.addButton("Discard", QMessageBox.ButtonRole.DestructiveRole)
        prompt.setDefaultButton(cancel)
        prompt.setEscapeButton(cancel)
        prompt.exec()
        confirmed = prompt.clickedButton() is discard
        prompt.deleteLater()
        # Device failure or shutdown can end a session inside the modal loop.
        if not confirmed or self.base is not base or self.w.closing:
            return
        if self.phase == "Paused":
            self.discard_files()
        elif self.phase == "Recording":
            self.discarding = True
            self.request_end()

    def discard_files(self):
        # Called only after scrcpy and any PC input writer have exited.
        failed = []
        for path, saved in self.outputs.items():
            if saved is None:
                failed.append(path.name)
                continue
            original, writing = saved
            try:
                current = path.lstat()
                if not os.path.samestat(original, current) or (
                    not writing
                    and (original.st_mtime_ns, original.st_size)
                    != (current.st_mtime_ns, current.st_size)
                ):
                    failed.append(path.name)
                    continue
                path.unlink()
            except FileNotFoundError:
                continue
            except OSError:
                failed.append(path.name)
        if failed:
            self.finish(f"Could not discard {', '.join(failed)}. Check Recordings.", True)
        else:
            self.finish("Recording discarded.")

    def save(self):
        if self.phase == "Replacing mirror…":
            self.finish("Recording cancelled.")
        elif self.phase == "Paused":
            self.save_parts()
        elif self.phase in ("Recording", "Starting…"):
            self.request_end()

    def request_end(self):
        proc = self.session
        if proc is None:
            return
        if self.discarding:
            self.set_phase("Discarding…")
        else:
            self.set_phase("Pausing…" if self.pausing else "Saving…")
        self.w.say(self.phase)
        if self.creator:
            self.creator.end_inputs()
        # SDL handles SIGTERM / Ctrl+C and writes the container trailer. A
        # forced kill or Creator.cancel() would discard the normal export path.
        if proc.state() == QProcess.ProcessState.Starting:
            proc.started.connect(lambda: self.w.request_stop(proc))
        else:
            self.w.request_stop(proc)

        def slow():
            if self.session is proc:
                self.w.say("Still waiting for scrcpy to stop recording.", True)

        QTimer.singleShot(6000, slow)

    def cancel_processing(self):
        if self.phase == "Joining…" and self.join_job:
            self.w.say("Cancelling join…")
            self.join_cancelled = True
            self.join_job.kill()
        elif self.phase == "Exporting…" and self.creator:
            self.w.say("Cancelling export…")
            self.creator.cancel()

    def abort(self):
        # Stop All can arrive after scrcpy starts but before its first frame.
        self.preview = False
        self.pausing = False
        if self.phase == "Replacing mirror…":
            self.finish("Recording cancelled.")
        elif self.phase == "Paused":
            self.finish("Stopped. Saved segments are in the capture folder.", path=self.parts[-1])
        elif self.phase == "Joining…":
            self.cancel_processing()
        elif self.creator:
            self.creator.cancel()

    def ended(self, ok):
        self.timer.stop()
        self.session = None
        if self.started is not None:
            self.part_duration = time.monotonic() - self.started
            self.elapsed += self.part_duration
            self.started = None
        if self.creator:
            self.creator.screen_ended(ok)
            return
        if self.discarding:
            self.discard_files()
            return
        try:
            saved = ok and self.path.stat().st_size > 0
        except OSError:
            saved = False
        if saved:
            self.part_saved(self.path)
        else:
            self.finish("Recording interrupted. Check the capture folder for partial files.", True)

    def part_saved(self, path):
        self.track_output(self.path)
        if path != self.path:
            self.track_output(path)
        self.parts.append(path)
        if self.pausing and not self.w.closing:
            self.set_phase("Paused")
            self.w.say("Paused · Segment saved. Resume or stop to finish.", path=path)
        else:
            self.save_parts()

    def save_parts(self):
        first = self.parts[0]
        if len(self.parts) == 1:
            self.finish(
                ("Exported " if self.creator and self.creator.plan.studio else "Saved ")
                + first.name,
                path=first,
            )
            return
        if not self.w.tools["ffmpeg"]:
            self.finish(
                "Saved separate parts. Locate FFmpeg in Setup to join future recordings.",
                True,
                first,
            )
            return
        # Keep originals for recovery, including when a device rotates or the
        # set of audio tracks changes between captures. Only generated names
        # go in the manifest; the user-selected directory may contain quotes.
        # Keep the numbered name for the finished video. QFile.rename refuses
        # to overwrite a part the user already has in the folder.
        target = first
        part = first.with_name(first.name.replace(self.base.stem, self.base.stem + "-part001", 1))
        if not QFile.rename(str(first), str(part)):
            self.finish("Cannot rename the first segment. Original parts kept.", True, first)
            return
        first = self.parts[0] = part
        self.set_phase("Joining…")
        self.w.say(f"Joining {len(self.parts)} recording segments…")
        try:
            self.staging = tempfile.TemporaryDirectory(prefix=".orbit-", dir=first.parent)
            staged = Path(self.staging.name) / target.name
            with tempfile.NamedTemporaryFile(mode="w", dir=first.parent, delete=False) as manifest:
                self.manifest = Path(manifest.name)
                for part in self.parts:
                    if not part.is_file():
                        raise FileNotFoundError(part.name)
                    manifest.write(f"file '{part.name}'\n")
        except OSError as exc:
            self.finish(f"Cannot join recording. Parts kept. {exc}", True, first)
            return

        def complete(ok, out, err):
            self.join_job = None
            if self.join_cancelled:
                self.finish("Join cancelled. Original parts kept.", path=first)
                return
            try:
                if not ok or err or not staged.stat().st_size:
                    raise OSError(err or "No output from FFmpeg.")
                if target.exists():
                    raise FileExistsError(target.name)
                staged.rename(target)
            except OSError as exc:
                self.finish(f"Join failed. Parts kept. {exc}", True, first)
                return
            self.finish(f"Saved {target.name} · Original parts kept.", path=target)

        # FFmpeg resolves relative concat entries as URLs. A '#' or '?' in
        # the directory can truncate an absolute manifest path during lookup.
        # Let FFmpeg adjust overlapping AAC priming timestamps at MP4 joins.
        # Still reject output for any errors emitted at loglevel error.
        self.join_cancelled = False
        self.join_job = self.w.job(
            "ffmpeg",
            [
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-n",
                "-f",
                "concat",
                "-safe",
                "1",
                "-i",
                self.manifest.name,
                "-map",
                "0",
                "-c",
                "copy",
                str(staged.relative_to(first.parent)),
            ],
            complete,
            3600000,
            cwd=first.parent,
        )

    def cleanup(self):
        if self.manifest:
            self.manifest.unlink(missing_ok=True)
            self.manifest = None
        if self.staging:
            self.staging.cleanup()
            self.staging = None

    def finish(self, message, error=False, path=None):
        self.phase = ""
        self.lock = None
        self.storage.cancel_export.hide()
        self.timer.stop()
        self.toolbar.hide()
        if self.creator:
            self.creator.reset()
            self.creator = None
        self.w.nav["Capture"][1].setText("Capture")
        self.w.setWindowTitle("Orbit")
        for control in (self.discard, self.pause, self.stop, self.show_btn, self.storage.state):
            control.hide()
        self.storage.mode.setEnabled(True)
        self.storage.change_btn.setEnabled(True)
        self.storage.record_btn.show()
        self.storage.update_actions()
        self.storage.update_warning()
        try:
            self.cleanup()
        except OSError as exc:
            message += f" Could not remove temporary files: {exc}"
            error = True
        if not self.w.closing:
            self.w.say(message, error, path=path)
