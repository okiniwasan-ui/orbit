"""User-initiated transfers in Android shared storage and local capture."""

import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath

from PyQt6.QtCore import (
    QByteArray,
    QDataStream,
    QIODevice,
    QObject,
    QPoint,
    QSaveFile,
    QStandardPaths,
    QStringListModel,
    Qt,
    QThreadPool,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import QDesktopServices, QImageReader
from PyQt6.QtWidgets import QFileDialog, QProgressBar

from .media import reserve_capture
from .recorder import Recorder
from .style import ActionList, PathLink, WheelScroll, button, glyph, label, list_hint

ROOT = PurePosixPath("/sdcard")
DATA = Qt.ItemDataRole.UserRole


def listing_command(folder):
    # No interpolation of unquoted names. Android's shell supports printf and globs.
    if not folder.is_relative_to(ROOT) or ".." in folder.parts:
        raise ValueError("Not a shared storage directory")
    return (
        "cd "
        + shlex.quote(str(folder))
        + r""" && for f in * .[!.]* ..?*; do [ -e "$f" ] || continue; [ -L "$f" ] && continue; if [ -d "$f" ]; then printf 'd%s\000' "$f"; elif [ -f "$f" ]; then printf 'f%s\000' "$f"; fi; done"""
    )


def parse_listing(data):
    rows = []
    for entry in data.decode(errors="replace").split("\0"):
        name = entry[1:]
        if (
            name
            and entry[0] in "df"
            and name not in (".", "..")
            and "/" not in name
            and "\\" not in name
        ):
            rows.append((entry[0] == "d", name))
    return sorted(rows, key=lambda pair: (not pair[0], pair[1].casefold()))


class FileList(QStringListModel):
    """Serve visible rows directly from the parsed directory listing."""

    def __init__(self, parent):
        super().__init__(parent)
        self.folder_count = 0
        self.folder_icon = glyph("Folder", "#b3b5ff")
        self.file_icon = glyph("File")

    def replace(self, rows):
        # parse_listing places directories first. Let Qt handle row lookup
        # and layout without a Python callback for each offscreen entry.
        folders = sum(directory for directory, _ in rows)
        names = [name for _, name in rows]
        if (
            folders == self.folder_count
            and len(names) == self.rowCount()
            and names == self.stringList()
        ):
            return False
        self.folder_count = folders
        self.setStringList(names)
        return True

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return (
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemNeverHasChildren
        )

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= self.rowCount():
            return None
        directory = index.row() < self.folder_count
        if role == Qt.ItemDataRole.DecorationRole:
            return self.folder_icon if directory else self.file_icon
        if role == Qt.ItemDataRole.AccessibleTextRole:
            name = super().data(index)
            return f"Folder, {name}" if directory else f"File, {name}"
        if role == DATA:
            return directory, super().data(index)
        return super().data(index, role)


class DropList(ActionList):
    @staticmethod
    def local_file(event):
        urls = event.mimeData().urls()
        if (
            event.possibleActions() & Qt.DropAction.CopyAction
            and len(urls) == 1
            and urls[0].isLocalFile()
        ):
            return urls[0].toLocalFile()

    def dragEnterEvent(self, event):
        if self.local_file(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        # Upload runs asynchronously. Never let the source remove the original.
        file = self.local_file(event)
        if file and self.on_file(file):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()


def decode_screenshot(data):
    """Read a phone screenshot as PNG only, without trying other image plugins."""
    # Use Qt-owned buffers for both codecs. Python-owned QIODevices can
    # re-enter Python under Qt's image plugin lock and deadlock with a
    # simultaneous QPixmap load on the dashboard.
    source = QDataStream(data)
    reader = QImageReader(source.device(), b"png")
    reader.setAutoDetectImageFormat(False)
    return reader.read()


def save_screenshot(data, path):
    """Validate the phone's PNG and publish only a complete local image."""
    image = decode_screenshot(data)
    if image.isNull():
        return False
    png = QByteArray()
    output = QDataStream(png, QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(output.device(), "PNG"):
        return False
    if os.path.lexists(path):
        return False
    target = QSaveFile(str(path))
    return (
        target.open(QIODevice.OpenModeFlag.WriteOnly)
        and target.write(png) == png.size()
        and target.commit()
    )


def select_in_explorer(path):
    """Use a Windows shell item so commas, spaces and Unicode stay part of the name."""
    import ctypes

    ole = ctypes.windll.ole32
    shell = ctypes.windll.shell32
    if ole.CoInitialize(None) < 0:
        return False
    item = ctypes.c_void_p()
    try:
        if shell.SHParseDisplayName(str(path), None, ctypes.byref(item), 0, None) != 0:
            return False
        # With zero children, Windows opens the parent and selects this exact item.
        return shell.SHOpenFolderAndSelectItems(item, 0, None, 0) == 0
    finally:
        if item:
            ole.CoTaskMemFree(item)
        ole.CoUninitialize()


class Storage(QObject):
    listing_ready = pyqtSignal(int, object, bool)
    screenshot_finished = pyqtSignal(str, bool)
    explorer_finished = pyqtSignal(object, bool)

    def __init__(self, window):
        super().__init__(window)
        self.local_jobs = QThreadPool(self)
        self.listing_ready.connect(self.show_listing)
        self.shot_pending = False
        self.screenshot_finished.connect(self.finish_shot)
        self.explorer_finished.connect(self.explorer_result)
        self.w = window
        self.partial = None
        self.opening = False
        self.generation = 0
        self.w.add_page("Files", self.files)
        self.w.add_page("Capture", self.captures)
        self.reset()

    def files(self, layout):
        from .ui import row

        self.breadcrumb = label("", "subtitle", True)
        self.up_btn = self.w.needs_device("Up", self.up)
        self.reload_btn = self.w.needs_device("Reload", self.reload)
        row(
            layout,
            self.up_btn,
            self.breadcrumb,
            None,
            self.reload_btn,
        )
        self.items = DropList()
        self.listing = FileList(self.items)
        self.items.setModel(self.listing)
        self.items.setUniformItemSizes(True)
        self.items.setAccessibleName("Shared storage")
        self.hint = list_hint(self.items, "Files")
        self.items.on_file = lambda file: self.upload(self.w.device, file)
        self.items.setAcceptDrops(True)
        self.items.activated.connect(self.open_item)
        self.scroll = WheelScroll(self.items)
        layout.addWidget(self.items, 1)
        self.transfer = QProgressBar()
        self.transfer.setRange(0, 0)
        self.transfer.setFixedHeight(5)
        self.transfer.hide()
        layout.addWidget(self.transfer)
        self.download_btn = self.w.needs_device("Download", self.download)
        self.upload_btn = self.w.needs_device("Upload file", self.upload, True)
        self.items.selectionModel().selectionChanged.connect(self.update_actions)
        row(
            layout,
            label("Enter or double-click to open. Drop a file to upload.", "caption", True),
            self.download_btn,
            self.upload_btn,
        ).setStretch(0, 1)

    def update_actions(self):
        ready = bool(self.w.device and self.w.device.ready)
        self.up_btn.setEnabled(ready and self.path != ROOT and not self.loading)
        self.reload_btn.setEnabled(ready and not self.loading)
        self.reload_btn.setText("Loading…" if self.loading else "Reload")
        self.shot_btn.setEnabled(
            bool(self.w.device and self.w.device.ready and not self.shot_pending)
        )
        busy = self.recorder.phase
        self.record_btn.setEnabled(bool(self.w.device and self.w.device.ready and not busy))
        available = self.loaded and self.transfer.isHidden()
        item = self.items.selected_index().data(DATA)
        self.upload_btn.setEnabled(available)
        self.download_btn.setEnabled(bool(available and item and not item[0]))

    def reset(self):
        self.generation += 1
        self.loading = False
        self.path = ROOT
        self.loaded = False
        self.breadcrumb.setText(str(ROOT))
        self.listing.replace([])
        self.hint("Connect a phone to browse shared storage.")
        self.update_actions()

    def up(self, d):
        if self.path != ROOT:
            self.reload(d, folder=self.path.parent)

    def open_item(self, item):
        if not self.loaded or not item.isValid():
            return
        folder, name = item.data(DATA)
        if folder:
            self.reload(self.w.device, folder=self.path / name)
        else:
            self.download(self.w.device)

    def reload(self, device, *, announce=True, folder=None):
        if self.loading:
            return
        self.generation += 1
        token = self.generation
        # Keep the same folder scrollable while ADB responds. No actions on
        # these rows are allowed until the new listing has been checked.
        self.loaded = False
        self.loading = True
        if folder is not None and folder != self.path:
            self.path = folder
            self.listing.replace([])
        self.breadcrumb.setText(str(self.path))

        self.hint("" if self.listing.rowCount() else "Loading files…")
        self.update_actions()

        def display(ok, out, err):
            if token != self.generation:
                return
            if not ok:
                self.listing.replace([])
                self.loading = False
                self.update_actions()
                self.hint("Could not open this folder. Go up or reload.")
                self.w.say(err or "This directory cannot be read.", True)
                return
            self.local_jobs.start(
                lambda: self.listing_ready.emit(token, parse_listing(out), announce)
            )

        self.w.job("adb", ["-s", device.serial, "shell", "-T", listing_command(self.path)], display)

    def show_listing(self, token, rows, announce):
        # A device switch can also happen after ADB finishes, while sorting.
        if token != self.generation or self.w.closing:
            return
        bar = self.items.verticalScrollBar()
        position = bar.value() if self.listing.rowCount() else 0
        first = self.items.indexAt(QPoint(0, 0))
        anchor = first.data(DATA)
        offset = self.items.visualRect(first).top()
        if self.listing.replace(rows):
            self.scroll.motion.stop()
            if position and anchor in rows:
                index = self.listing.index(rows.index(anchor), 0)
                position = bar.value() + self.items.visualRect(index).top() - offset
            bar.setValue(position)
        self.loading = False
        self.loaded = True
        self.hint("" if rows else "This folder is empty.")
        self.update_actions()
        if announce and self.w.heading.text() == "Files":
            self.w.say(f"Loaded {len(rows)} items · {self.path}")

    def send(self, d, args, done):
        self.transfer.show()
        self.update_actions()

        def completed(ok, out, err):
            self.transfer.hide()
            self.update_actions()
            done(ok, err or out.decode(errors="replace"))

        self.w.say(f"Transferring · {d.model}")
        self.w.job("adb", ["-s", d.serial, *args], completed, 3600000)

    def upload(self, d, file=None):
        if not d or not self.loaded or not self.transfer.isHidden():
            self.w.say("Wait for a device and folder, or the current transfer to finish.", True)
            return
        token = self.generation
        file = file or QFileDialog.getOpenFileName(self.w, "Upload a file")[0]
        if not file or token != self.generation:
            self.w.say("Upload cancelled.")
            return
        # Qt file URLs and dialogs can return forward slashes on Windows.
        local = Path(file)
        if not local.is_file():
            self.w.say("Choose a single local file to upload.", True)
            return
        name = local.name
        if name in self.listing.stringList():
            self.w.say("An entry with that name exists. Rename the local file first.", True)
            return
        destination = str(self.path / name)
        if not self.w.confirm_action(
            "Upload",
            f"Upload {name}?\n{self.w.picker.currentText()} → {self.path}",
            "A file with the same name will be replaced.",
        ):
            self.w.say("Upload cancelled.")
            return
        if token != self.generation or d != self.w.device or self.w.closing:
            self.w.say("The folder changed. Choose the upload destination again.", True)
            return

        def done(ok, message):
            if ok and token == self.generation:
                self.reload(d, announce=False)
            self.w.say(f"Uploaded {name}" if ok else message, not ok)

        self.send(d, ["push", str(local), destination], done)
        return True

    def download(self, d):
        item = self.items.selected_index().data(DATA)
        if not self.loaded or not self.transfer.isHidden() or not item or item[0]:
            self.w.say("Select a file and wait for any active transfer to finish.", True)
            return
        token = self.generation
        name = item[1]
        source = str(self.path / name)
        target = QFileDialog.getSaveFileName(self.w, "Download file", name.replace(":", "_"))[0]
        if not target or d != self.w.device or token != self.generation:
            self.w.say("Download cancelled.")
            return
        try:
            fd, tmp = tempfile.mkstemp(prefix=".orbit-", dir=Path(target).parent)
            os.close(fd)
            self.partial = Path(tmp)
        except OSError as exc:
            self.w.say(exc, True)
            return

        def done(ok, message):
            try:
                if ok:
                    os.replace(tmp, target)
                    self.partial = None
                    self.w.say("Downloaded " + Path(target).name, path=target)
                else:
                    self.clear_partial()
                    self.w.say(message, True)
            except OSError as exc:
                self.clear_partial()
                self.w.say(exc, True)

        self.send(d, ["pull", source, tmp], done)

    def clear_partial(self):
        if self.partial:
            try:
                self.partial.unlink(missing_ok=True)
                self.partial = None
            except OSError as exc:
                self.w.say(f"Could not remove unfinished transfer: {exc}", True)

    def captures(self, layout):
        from .ui import Choice, card, row

        default = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.MoviesLocation
        ) or str(Path.home())
        self.folder = Path(self.w.settings.value("captures", str(Path(default) / "Orbit")))
        self.creator = None
        box = card(layout)
        self.mode = Choice()
        self.mode.setAccessibleName("Recording mode")
        self.mode.addItems(["Standard", "Creator"])
        self.mode.currentIndexChanged.connect(self.change_mode)
        row(box, label("Screen recording", "subtitle"), None, self.mode)
        self.standard = label(
            "Saves MKV with Mirror settings. Recording replaces this phone’s mirrors. "
            "Closing the new mirror won’t stop recording.",
            "caption",
            True,
        )
        box.addWidget(self.standard)
        self.settings_box = box
        self.warning = label("", "error", True)
        self.review = button("Review settings", self.review_settings)
        row(box, self.warning, self.review).setStretch(0, 1)
        self.state = label("", "online", True)
        self.state.hide()
        self.recorder = Recorder(self)
        self.cancel_export = button("Cancel export", self.recorder.cancel_processing)
        self.cancel_export.hide()
        self.record_btn = self.w.needs_device("Record screen", self.record, True)
        row(box, self.state, None, self.recorder.show_btn)
        row(
            box,
            None,
            self.cancel_export,
            self.recorder.discard,
            self.recorder.pause,
            self.recorder.stop,
            self.record_btn,
        )
        for key in ("mute", "screen", "readonly"):
            self.w.controls[key].toggled.connect(self.update_warning)
        self.update_warning()
        self.shot_btn = self.w.needs_device("Screenshot", self.shot)
        self.shot_btn.setIcon(glyph("Capture"))
        row(
            card(layout),
            label("Save the main display as a PNG in Screenshots.", "caption", True),
            None,
            self.shot_btn,
        ).setStretch(0, 1)
        box = card(layout)
        self.location = PathLink(self.open_folder)
        self.screenshots = PathLink(lambda: self.open_folder("Screenshots"))
        self.recordings = PathLink(lambda: self.open_folder("Recordings"))
        self.update_locations()
        self.change_btn = button("Change folder", self.choose_folder)
        row(
            box,
            label("Save to", "subtitle"),
            None,
            self.change_btn,
            button("Open folder", self.open_folder),
        )
        box.addWidget(self.location)
        row(box, label("Subfolders", "caption"), self.screenshots, self.recordings, None)
        layout.addStretch()

    def change_mode(self, index):
        if index and not self.creator:
            from .creator import Creator

            self.creator = Creator(self)
            self.settings_box.insertWidget(2, self.creator)
            self.creator.preview.toggled.connect(self.update_warning)
        self.standard.setVisible(not index)
        if self.creator:
            self.creator.setVisible(bool(index))
        self.update_warning()

    def update_warning(self):
        # Only describe the next recording. A running session has its own
        # settings even if another device profile is loaded while it runs.
        creator = self.creator if self.mode.currentIndex() else None
        options = self.w.options()
        notes = []
        if not self.recorder.phase:
            if options["mute"]:
                notes.append("Phone audio won’t be recorded.")
            if (
                options["screen"]
                and not options["readonly"]
                and (not creator or creator.preview.isChecked())
            ):
                notes.append("The phone screen will turn off.")
        message = " ".join(notes)
        self.warning.setText(message)
        self.record_btn.setAccessibleDescription(message)
        self.warning.setVisible(bool(message))
        self.review.setVisible(bool(message))

    def review_settings(self):
        self.w.go("Mirror")
        control = self.w.controls["mute" if self.w.options()["mute"] else "screen"]
        control.setFocus()
        self.w.stack.currentWidget().ensureWidgetVisible(control)

    def update_locations(self):
        self.location.display(self.folder, self.folder)
        self.screenshots.display("Screenshots", self.folder / "Screenshots")
        self.recordings.display("Recordings", self.folder / "Recordings")

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self.w, "Capture folder", str(self.folder))
        if path:
            self.folder = Path(path)
            self.update_locations()
            self.w.settings.setValue("captures", path)
            self.w.say(f"New captures will be saved to {path}.")
        else:
            self.w.say("Capture folder unchanged.")

    def open_folder(self, subfolder=""):
        path = self.folder / subfolder
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.w.say(exc, True)
            return
        self.reveal(path)

    def explorer_result(self, path, ok):
        self.opening = False
        if self.w.closing:
            return
        if ok:
            self.w.say(f"Showing {path.name} in {path.parent}.")
        else:
            self.open_directory(path.parent)

    def open_directory(self, folder):
        if folder.is_dir() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self.w.say(f"Opening folder · {folder}")
        else:
            self.w.say(f"Could not open {folder}.", True)

    def reveal(self, path):
        """Ask the file manager to select a file, never execute the saved file."""
        if self.opening:
            self.w.say("Waiting for the file manager…")
            return
        path = Path(path).absolute()
        if not path.exists():
            self.w.say(f"No longer available: {path}", True)
            return
        select = path.is_file()
        folder = path.parent if select else path
        self.w.say(f"Opening {folder}…")

        def fallback():
            # Some desktops associate directories with a search application.
            if sys.platform.startswith("linux") and (thunar := shutil.which("thunar")):
                proc = self.w.new_process()
                proc.setProgram(thunar)
                proc.setArguments([str(folder)])
                started, _ = proc.startDetached()
                proc.deleteLater()
                if started:
                    self.w.say(f"Opening folder · {folder}")
                    return
            self.open_directory(folder)

        if sys.platform.startswith("linux") and (program := shutil.which("gdbus")):
            service = "org.freedesktop.FileManager1"
            method = "ShowItems" if select else "ShowFolders"
            args = [
                "call",
                "--session",
                "--dest",
                service,
                "--object-path",
                "/org/freedesktop/FileManager1",
                "--method",
                f"{service}.{method}",
                f'["{path.as_uri()}"]',
                "",
            ]
        elif sys.platform == "darwin" and select:
            program, args = "/usr/bin/open", ["-R", str(path)]
        elif sys.platform == "win32" and select:

            def select_file():
                try:
                    ok = select_in_explorer(path)
                except OSError:
                    ok = False
                self.explorer_finished.emit(path, ok)

            self.opening = True
            self.local_jobs.start(select_file)
            return
        else:
            fallback()
            return

        def opened(ok, out, err):
            self.opening = False
            if ok:
                self.w.say(f"Showing {path.name} in {folder}." if select else f"Opened {folder}.")
            else:
                fallback()

        self.opening = True
        self.w.job(program, args, opened, 6000)

    def finish_shot(self, message, error):
        self.shot_lock = None
        self.shot_pending = False
        if not self.w.closing:
            self.shot_btn.setText("Screenshot")
            self.update_actions()
            self.w.say(message, error, path=None if error else self.shot_path)

    def shot(self, d):
        if self.shot_pending:
            return
        try:
            path, self.shot_lock = reserve_capture(self.folder, "screenshot", ".png")
        except OSError as exc:
            self.w.say(exc, True)
            return
        self.shot_path = path
        self.shot_pending = True
        self.shot_btn.setText("Capturing…")
        self.update_actions()

        def write(data):
            try:
                saved = save_screenshot(data, path)
            except (OSError, ValueError, RuntimeError):
                saved = False
            message = f"Saved {path.name}" if saved else "Could not save the screenshot."
            self.screenshot_finished.emit(message, not saved)

        def done(ok, out, err):
            if not ok:
                self.finish_shot(err or "Could not capture the screen.", True)
                return
            self.shot_btn.setText("Saving…")
            self.local_jobs.start(lambda: write(out))

        self.w.job("adb", ["-s", d.serial, "exec-out", "screencap", "-p"], done)

    def record(self, d):
        if self.recorder.phase:
            return
        creator = self.creator if self.mode.currentIndex() else None
        suffix = "." + creator.format.currentText().lower() if creator else ".mkv"
        try:
            path, lock = reserve_capture(self.folder, "recording", suffix)
        except OSError as exc:
            self.w.say(exc, True)
            return
        if creator and not creator.prepare(d, path):
            return
        self.recorder.start(d, path, lock, creator)
