import errno
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event, get_ident
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import (
    QBuffer,
    QEvent,
    QIODevice,
    QMimeData,
    QPoint,
    QPointF,
    QProcess,
    QSettings,
    QSize,
    Qt,
    QTimer,
    QUrl,
)
from PyQt6.QtGui import QDropEvent, QImage, QKeyEvent, QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QListWidget, QMessageBox, QPushButton

from orbit.storage import parse_listing, save_screenshot
from orbit.ui import Orbit, application


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()
        cls.config = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.config.cleanup()
        except OSError as exc:
            # macOS CI saw a late file between the directory scan and rmdir.
            # Rescan only this test directory once. Persistent errors still fail.
            if exc.errno != errno.ENOTEMPTY or exc.filename != cls.config.name:
                raise
            shutil.rmtree(cls.config.name)

    def setUp(self):
        settings = QSettings(self.config.name + "/prefs.ini", QSettings.Format.IniFormat)
        settings.clear()
        with (
            patch("orbit.ui.QSettings", return_value=settings),
            patch("orbit.ui.binary", return_value=None),
        ):
            self.window = Orbit()
        self.window.timer.stop()
        # Cleanups run in reverse order. Flush deferred preference writes
        # after shutdown and close, before the shared test folder is removed.
        self.addCleanup(settings.sync)
        self.addCleanup(self.window.close)
        # A failed assertion can leave a simulated transfer or recording active.
        # Avoid blocking the test runner on an invisible quit confirmation.
        self.addCleanup(self.window.shutdown)

    def connect(self, data):
        def fake(tool, args, done, *a, **kw):
            done(True, data, b"")

        with patch.object(self.window, "job", side_effect=fake):
            self.window.refresh()

    def test_controls_at_compact_size_and_long_tool_errors(self):
        w = self.window
        w.resize(800, 580)
        w.show()
        self.connect(b"demo device model:Phone")
        self.app.processEvents()
        original = w.width()
        message = "Cannot open: " + "x" * 225
        w.say(message, True)
        for name, (_, tab) in w.nav.items():
            with self.subTest(page=name), patch.object(w, "job"):
                tab.click()
                self.app.processEvents()
                self.assertFalse(w.grab().isNull())
                self.assertEqual(
                    w.width(),
                    original,
                    [
                        (ctrl.objectName(), ctrl.width(), ctrl.minimumSizeHint().width())
                        for ctrl in (
                            w.heading,
                            w.picker,
                            w.refresh_btn,
                            w.running,
                            w.stack,
                            w.status,
                        )
                    ],
                )
                self.assertLessEqual(w.header.minimumSize().width(), w.stack.width())
                self.assertGreaterEqual(w.heading.width(), w.heading.minimumSizeHint().width())
                self.assertGreaterEqual(w.running.width(), w.running.minimumSizeHint().width())
                self.assertEqual(w.status.toolTip(), message)

    def test_all_mirror_choices_round_trip_and_launch(self):
        w = self.window
        self.connect(b"demo device\nother device")
        for key, flag in (
            ("size", "max-size"),
            ("fps", "max-fps"),
            ("codec", "video-codec"),
            ("rate", "video-bit-rate"),
        ):
            box = w.controls[key]
            for i in range(box.count()):
                box.setCurrentIndex(i)
                value = box.currentData()
                with self.subTest(key=key, value=value), patch.object(w, "launch") as launch:
                    w.start.click()
                    prefix = f"--{flag}="
                    args = [a for a in launch.call_args.args[2] if a.startswith(prefix)]
                    self.assertEqual(args, [prefix + value] if value else [])
        for name in ("Low bandwidth", "Balanced", "High quality"):
            w.presets[name].click()
            self.assertEqual([n for n, b in w.presets.items() if b.isChecked()], [name])
        w.controls["size"].setCurrentText("Original")
        w.controls["fps"].setCurrentText("Unlimited")
        for key in ("mute", "top", "screen", "private", "pad"):
            w.controls[key].click()
        before = w.options()
        next(b for b in w.actions if b.text() == "Save device profile").click()
        w.picker.setCurrentIndex(1)
        self.assertTrue(w.options()["private"])
        w.picker.setCurrentIndex(0)
        self.assertEqual(w.options(), before)
        with patch.object(w, "launch") as launch:
            w.start.click()
        args = launch.call_args.args[2]
        for flag in ("--no-audio", "--always-on-top", "--turn-screen-off", "--gamepad=uhid"):
            self.assertIn(flag, args)
        self.assertNotIn("--no-clipboard-autosync", args)

    def test_compact_header_fits_wide_titles_with_active_sessions(self):
        w = self.window
        self.connect(b"demo device model:Phone")
        w.resize(800, 580)
        w.show()
        w.go("Wireless")
        # Reserve space for the wide heading observed on the Windows runner.
        w.heading.setMinimumWidth(218)
        w.tools["scrcpy"] = "fake"
        with patch.object(w, "new_process", return_value=Mock()):
            w.start.click()
        QTest.qWait(30)
        self.assertEqual(w.width(), 800)
        self.assertIn("Sessions", w.running.accessibleName())
        self.assertIn("1", w.running.text())
        self.assertGreaterEqual(w.running.width(), w.running.minimumSizeHint().width())
        self.assertGreaterEqual(w.picker.width(), 125)
        self.assertLess(w.picker.geometry().right(), w.refresh_btn.geometry().left())
        self.assertLess(w.refresh_btn.geometry().right(), w.running.geometry().left())
        compact = w.heading.font().pixelSize()
        w.resize(1040, 716)
        self.app.processEvents()
        self.assertGreater(w.heading.font().pixelSize(), compact)
        self.assertIn("Sessions", w.running.text())
        w.sessions.clear()

    def test_software_decoding_only_for_new_windows(self):
        w = self.window
        self.connect(b"demo device")
        w.tools["scrcpy"] = "fake"
        with patch.object(w, "new_process", side_effect=[Mock(), Mock()]):
            w.start.click()
            w.software.click()
            w.start.click()
        before, after = w.sessions
        self.assertNotIn("--hwdec=disabled", before.start.call_args.args[1])
        self.assertIn("--hwdec=disabled", after.start.call_args.args[1])
        self.assertTrue(w.settings.value("softwareDecode", False, type=bool))
        w.sessions.clear()

    def test_app_shortcut_uses_selected_tool_and_keeps_existing_file(self):
        w = self.window
        self.connect(b"demo device")
        w.tools["scrcpy"] = "/example tools/scrcpy"
        w.tools["adb"] = "/example tools/adb"
        w.software.click()
        a = w.apps
        a.listed = {"org.demo": "Demo"}
        a.render()
        a.items.setCurrentIndex(a.results.index(0, 0))
        with patch("orbit.apps.QStandardPaths.writableLocation", return_value=self.config.name):
            a.shortcut.click()
            link = next(Path(self.config.name).glob("Orbit-org.demo.*"))
            body = link.read_text(encoding="utf-8")
            self.assertIn(w.tools["scrcpy"], body)
            self.assertIn(w.tools["adb"], body)
            self.assertIn("--hwdec=disabled", body)
            self.assertIn("--no-clipboard-autosync", body)
            w.software.click()
            a.shortcut.click()
            self.assertEqual(link.read_text(encoding="utf-8"), body)
            self.assertEqual(w.status.objectName(), "error")
            self.assertIn("rename", w.status.text().lower())
            self.assertEqual(w.result_path, link)
            with patch.object(w.storage, "reveal") as reveal:
                w.reveal_btn.click()
                reveal.assert_called_once_with(link)

    def test_recreating_a_shortcut_for_another_phone_keeps_the_original(self):
        w = self.window
        self.connect(b"first device\nsecond device")
        a = w.apps
        with tempfile.TemporaryDirectory() as desktop, patch(
            "orbit.apps.QStandardPaths.writableLocation", return_value=desktop
        ):
            for phone in (0, 1):
                w.picker.setCurrentIndex(phone)
                a.listed = {"org.demo": "Demo"}
                a.render()
                a.items.setCurrentIndex(a.results.index(0, 0))
                a.shortcut.click()
            link = w.result_path
            self.assertIn("--serial=first", link.read_text(encoding="utf-8"))
            self.assertNotIn("second", w.status.text())
            original = link.rename(link.with_stem("old"))
            a.shortcut.click()
            self.assertIn("--serial=second", link.read_text(encoding="utf-8"))
            self.assertIn("--serial=first", original.read_text(encoding="utf-8"))

    def test_malformed_favorites_are_ignored_without_losing_valid_ones(self):
        w = self.window
        w.settings.setValue("favorites", '{"demo":[{}, [], "org.demo"]}')
        with patch("orbit.ui.binary", return_value=None):
            other = Orbit(w.settings)
        self.addCleanup(other.close)
        self.assertEqual(other.apps.favorites, {"demo": ["org.demo"]})

    def request_preview(self, data, orientation=0):
        w = self.window
        with patch.object(w, "job") as job:
            w.widgets.capture(w.device)
            job.call_args.args[2](True, f"mCurrentOrientation={orientation}".encode(), "")
            job.call_args.args[2](True, data, "")

    def preview_png(self, width, height):
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.blue)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        self.assertTrue(image.save(buffer, "PNG"))
        return bytes(buffer.data())

    def finish_local_jobs(self):
        self.assertTrue(self.window.storage.local_jobs.waitForDone(5000))
        self.app.processEvents()

    def test_widget_preview_drag_pin_and_clear(self):
        w = self.window
        self.connect(b"demo device")
        w.go("Widgets")
        w.show()
        self.app.processEvents()
        widget = w.widgets
        preview = widget.preview
        self.request_preview(self.preview_png(1280, 720), orientation=1)
        self.finish_local_jobs()
        start = preview.area.topLeft() + QPoint(10, 20)
        for width in (3, 99):
            end = start + QPoint(width, 49)
            QTest.mousePress(preview, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(preview, end)
            QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, pos=end)
            self.assertEqual(widget.pin_btn.isEnabled(), width == 99)
        with patch.object(w, "launch") as launch:
            widget.pin_btn.click()
        args = launch.call_args.args[2]
        for flag in (
            "--crop=200:400:80:40",
            "--no-audio",
            "--always-on-top",
            "--no-clipboard-autosync",
        ):
            self.assertIn(flag, args)
        w.stop_all()
        self.assertIsNone(preview.source_size)
        self.assertFalse(widget.pin_btn.isEnabled())

    def test_widget_keyboard_selection_pin_and_reset(self):
        w = self.window
        self.connect(b"demo device")
        w.go("Widgets")
        w.show()
        self.app.processEvents()
        widget = w.widgets
        p = widget.preview
        widget.preview_btn.setFocus()
        self.request_preview(self.preview_png(1280, 720), orientation=1)
        self.finish_local_jobs()
        self.assertIs(w.focusWidget(), p)
        self.assertFalse(widget.pin_btn.isEnabled())
        QTest.keyClick(p, Qt.Key.Key_Space)
        self.assertEqual(widget.spec, "360:640:180:320")
        QTest.keyClick(p, Qt.Key.Key_Right)
        QTest.keyClick(p, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(widget.spec, "356:640:180:324")
        self.assertIn("324", p.accessibleDescription())
        QTest.keyClick(p, Qt.Key.Key_Tab)
        self.assertIs(w.focusWidget(), widget.pin_btn)
        with patch.object(w, "launch") as launch:
            QTest.keyClick(widget.pin_btn, Qt.Key.Key_Space)
        self.assertIn("--crop=356:640:180:324", launch.call_args.args[2])
        QTest.keyClick(widget.pin_btn, Qt.Key.Key_Backtab)
        self.assertIs(w.focusWidget(), p)
        QTest.keyClick(p, Qt.Key.Key_Escape)
        self.assertTrue(p.band.isHidden())
        self.assertFalse(widget.pin_btn.isEnabled())
        QTest.keyClick(p, Qt.Key.Key_Space)
        self.connect(b"other device")
        QTest.keyClick(p, Qt.Key.Key_Space)
        self.assertIsNone(widget.spec)
        self.assertFalse(widget.pin_btn.isEnabled())
        self.assertNotIn("324", p.accessibleDescription())

    def test_widget_keyboard_trims_mouse_selection_without_crossing_preview(self):
        w = self.window
        self.connect(b"demo device")
        w.go("Widgets")
        w.show()
        self.app.processEvents()
        self.request_preview(self.preview_png(820, 1640))
        self.finish_local_jobs()
        p = w.widgets.preview
        start = p.area.bottomRight() - QPoint(15, 15)
        QTest.mousePress(p, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseRelease(p, Qt.MouseButton.LeftButton, pos=p.area.bottomRight())
        QTest.keyClick(p, Qt.Key.Key_Right)
        QTest.keyClick(p, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(w.widgets.spec, "64:64:756:1576")
        QTest.keyClick(p, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
        self.assertFalse(w.widgets.pin_btn.isEnabled())
        QTest.keyClick(p, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClick(p, Qt.Key.Key_Left, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(w.widgets.spec, "64:64:724:1576")

    def test_widget_crop_stays_inside_fractional_edges_of_centered_thumbnail(self):
        w = self.window
        self.connect(b"demo device")
        w.go("Widgets")
        w.show()
        self.app.processEvents()
        self.request_preview(self.preview_png(1084, 2400))
        self.finish_local_jobs()
        p = w.widgets.preview
        self.assertEqual(p.source_size, QSize(1084, 2400))
        self.assertEqual(p.pixmap().size(), QSize(185, 410))
        self.assertEqual(p.area.left(), 68)
        # The drag spans [14, 46) on the thumbnail, or [82.03, 269.54)
        # on the phone. Even encoder boundaries must stay inside both edges.
        start = QPoint(68 + 14, 41)
        QTest.mousePress(p, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseRelease(p, Qt.MouseButton.LeftButton, pos=start + QPoint(31, 40))
        self.assertEqual(w.widgets.spec, "184:240:84:240")

    def test_slow_widget_preview_allows_navigation_and_cannot_undo_stop_all(self):
        w = self.window
        self.connect(b"demo device")
        w.go("Widgets")
        started, resume = Event(), Event()
        threads = []

        def slow_decode(data):
            threads.append(get_ident())
            started.set()
            resume.wait(5)
            return QImage.fromData(data, "PNG")

        with patch("orbit.widgets.decode_screenshot", side_effect=slow_decode):
            try:
                self.request_preview(self.preview_png(800, 480))
                self.assertTrue(started.wait(3))
                self.assertNotEqual(threads, [get_ident()])
                self.assertFalse(w.widgets.preview_btn.isEnabled())
                w.go("Mirror")
                self.app.processEvents()
                self.assertEqual(w.heading.text(), "Mirror")
                w.stop_all()
                message = w.status.text()
            finally:
                resume.set()
                self.finish_local_jobs()
        self.assertIsNone(w.widgets.preview.source_size)
        self.assertTrue(w.widgets.preview.pixmap().isNull())
        self.assertFalse(w.widgets.pin_btn.isEnabled())
        self.assertEqual(w.status.text(), message)

    def test_invalid_widget_preview_can_be_retried(self):
        w = self.window
        self.connect(b"demo device")
        w.go("Widgets")
        w.show()
        self.app.processEvents()
        w.widgets.preview_btn.setFocus()
        self.request_preview(b"bad screenshot")
        self.finish_local_jobs()
        self.assertIn("unavailable", w.widgets.details.text())
        self.assertTrue(w.widgets.preview_btn.isEnabled())
        self.assertIs(w.focusWidget(), w.widgets.preview_btn)
        self.request_preview(self.preview_png(720, 1280))
        self.finish_local_jobs()
        self.assertEqual(w.widgets.preview.source_size, QSize(720, 1280))
        self.assertFalse(w.widgets.pin_btn.isEnabled())

    def test_sessions_stop_only_the_selected_process(self):
        w = self.window
        self.connect(b"demo device")
        first, second = Mock(), Mock()
        w.sessions = {first: "Mirror", second: "Widget"}

        def stop_second():
            dialog = self.app.activeModalWidget()
            buttons = [b for b in dialog.findChildren(QPushButton) if b.text() == "Stop"]
            buttons[1].click()

        QTimer.singleShot(0, stop_second)
        w.running.click()
        first.terminate.assert_not_called()
        second.terminate.assert_called_once()
        w.sessions.clear()

    def test_switch_to_already_connected_wireless_phone(self):
        w = self.window
        devices = b"usb device\n10.0.0.2:31337 device"
        self.connect(devices)
        w.host.setText("10.0.0.2")
        w.port.setText("31337")
        with patch.object(w, "job") as job:
            w.connect_wifi()
            job.call_args.args[2](True, b"already connected to 10.0.0.2:31337", "")
            job.call_args.args[2](True, devices, "")
        self.assertEqual(w.device.serial, "10.0.0.2:31337")
        self.assertEqual(w.settings.value("last"), w.device.serial)
        w.picker.setCurrentIndex(0)
        w.saved = "10.0.0.2:31337"
        with patch.object(w, "job") as job:
            w.connect_wifi(True)
            job.call_args.args[2](True, b"connected to 10.0.0.2:31337", "")
            job.call_args.args[2](True, devices, "")
        self.assertEqual(w.device.serial, "usb")

    def test_wireless_connect_during_scan_and_disconnect_refresh(self):
        w = self.window
        self.connect(b"usb device")
        w.host.setText("192.168.1.7")
        w.port.setText("30555")
        w.remember.click()
        with patch.object(w, "job") as job:
            w.refresh()
            first = job.call_args.args[2]
            w.connect_wifi()
            job.call_args.args[2](True, b"connected to 192.168.1.7:30555", "")
            first(True, b"old device", "")
            self.assertEqual(w.device.serial, "usb")
            self.assertEqual(job.call_args.args[1], ["devices", "-l"])
            job.call_args.args[2](True, b"usb device\n192.168.1.7:30555 device", "")
            self.assertEqual(w.device.serial, w.saved)
            w.disconnect_wifi()
            job.call_args.args[2](True, b"disconnected", "")
            self.assertEqual(job.call_args.args[1], ["devices", "-l"])
            job.call_args.args[2](True, b"usb device", "")
        self.assertFalse(w.saved)
        self.assertEqual(w.device.serial, "usb")

    def test_wireless_buttons_validate_and_handle_pairing(self):
        w = self.window
        w.go("Wireless")
        buttons = {b.text(): b for b in w.stack.currentWidget().findChildren(QPushButton)}
        with patch.object(w, "job") as job:
            for name in ("Connect", "Pair", "Disconnect"):
                buttons[name].click()
                self.assertEqual(w.status.objectName(), "error")
            w.host.setText("192.168.0.42")
            w.pair_port.setText("1234")
            w.code.setText("123")
            buttons["Pair"].click()
            job.assert_not_called()
            for success in (True, False):
                w.code.setText("012345")
                buttons["Pair"].click()
                args = job.call_args.args
                self.assertEqual(args[1], ["pair", "192.168.0.42:1234"])
                self.assertEqual(args[4], b"012345\n")
                self.assertEqual(w.code.text(), "")
                args[2](success, b"Successfully paired" if success else b"", "")
                self.assertEqual(w.status.objectName(), "notice" if success else "error")
            w.port.setText("12345")
            buttons["Connect"].click()
            job.call_args.args[2](True, b"failed to connect", "")
            self.assertEqual(w.status.objectName(), "error")
            self.assertFalse(w.connecting)

    def respond_to_prompt(self, trigger, action, *, key=None):
        observed = []
        timeout = QTimer()
        timeout.setSingleShot(True)

        def answer():
            prompt = self.app.activeModalWidget()
            if not isinstance(prompt, QMessageBox):
                return
            cancel = prompt.button(QMessageBox.StandardButton.Cancel)
            button = next((b for b in prompt.buttons() if b.text() == action), None)
            observed.append(
                (
                    prompt.text(),
                    prompt.informativeText(),
                    prompt.textFormat(),
                    cancel is not None and prompt.defaultButton() is cancel,
                    cancel is not None and prompt.escapeButton() is cancel,
                    prompt.buttonRole(button) if button else None,
                )
            )
            # Qt animates the Escape button on macOS. Let the modal event loop
            # finish that click, but fail and unblock CI if the dialog sticks.
            timeout.timeout.connect(prompt.reject)
            timeout.start(2000)
            if key is not None:
                QTest.keyClick(prompt, key)
            elif button:
                button.click()

        QTimer.singleShot(0, answer)
        trigger()
        self.assertEqual(len(observed), 1)
        self.assertTrue(timeout.isActive(), f"{action} did not close with {key}")
        timeout.stop()
        message, details, fmt, safe_default, safe_escape, role = observed[0]
        self.assertTrue(safe_default)
        self.assertTrue(safe_escape)
        self.assertIsNotNone(role)
        return message, details, fmt, role

    def test_upload_needs_explicit_choice_and_identifies_destination(self):
        w = self.window
        self.connect(b"sim-one device model:Phone\nsim-two device model:Phone")
        files = w.storage
        files.loaded = True
        file = Path(self.config.name) / "notes & tips.txt"
        file.write_bytes(b"example")

        def upload():
            files.upload(w.device, str(file))

        with patch.object(w, "job") as job:
            for key in (Qt.Key.Key_Return, Qt.Key.Key_Escape):
                message, details, fmt, _ = self.respond_to_prompt(upload, "Upload", key=key)
                job.assert_not_called()
                self.assertIn(file.name, message)
                self.assertIn(w.picker.currentText(), message)
                self.assertIn("/sdcard", message)
                self.assertIn("replace", details)
                self.assertEqual(fmt, Qt.TextFormat.PlainText)
            self.respond_to_prompt(upload, "Upload")
            self.assertEqual(
                job.call_args.args[1], ["-s", "sim-one", "push", str(file), "/sdcard/" + file.name]
            )

    def test_switching_phones_during_upload_confirmation_cancels_send(self):
        w = self.window
        self.connect(b"first device model:Phone\nsecond device model:Phone")
        w.storage.loaded = True
        file = Path(self.config.name) / "another.txt"
        file.write_bytes(b"example")

        def switch_phone(*args):
            w.picker.setCurrentIndex(1)
            return True

        with patch.object(w, "job") as job, patch.object(w, "confirm_action", switch_phone):
            self.assertFalse(w.storage.upload(w.device, str(file)))
            job.assert_not_called()
        self.assertEqual(w.device.serial, "second")

    def test_quit_during_transfer_requires_explicit_confirmation(self):
        w = self.window
        w.show()
        w.storage.transfer.show()
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Escape):
            _, details, _, role = self.respond_to_prompt(w.close, "Quit", key=key)
            self.assertIn("transfers", details)
            self.assertEqual(role, QMessageBox.ButtonRole.DestructiveRole)
            self.assertFalse(w.closing)
            self.assertTrue(w.isVisible())
        self.respond_to_prompt(w.close, "Quit")
        self.assertTrue(w.closing)

    def test_drop_never_moves_source_and_cancel_rejects_drop(self):
        self.connect(b"demo device")
        w = self.window
        files = w.storage
        files.loaded = True
        file = Path(self.config.name) / "test file.txt"
        file.write_bytes(b"example")
        mime = QMimeData()
        url = QUrl.fromLocalFile(str(file))
        mime.setUrls([url])

        def drop(actions=Qt.DropAction.CopyAction | Qt.DropAction.MoveAction):
            event = QDropEvent(
                QPointF(10, 10),
                actions,
                mime,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.ShiftModifier,
            )
            files.items.dropEvent(event)
            return event

        with patch.object(w, "job") as job, patch.object(w, "confirm_action") as ask:
            ask.return_value = False
            self.assertFalse(drop().isAccepted())
            self.assertFalse(drop(Qt.DropAction.MoveAction).isAccepted())
            mime.setUrls([url, url])
            self.assertFalse(drop().isAccepted())
            job.assert_not_called()
            mime.setUrls([url])
            ask.return_value = True
            files.listing.replace([(False, file.name)])
            self.assertFalse(drop().isAccepted())
            job.assert_not_called()
            files.listing.replace([])
            event = drop()
            self.assertTrue(event.isAccepted())
            self.assertEqual(event.dropAction(), Qt.DropAction.CopyAction)
            self.assertEqual(job.call_args.args[1][-2:], [str(file), "/sdcard/test file.txt"])
            job.call_args.args[2](False, b"", "failed")
            self.assertEqual(file.read_bytes(), b"example")
            self.assertTrue(files.transfer.isHidden())

    def test_failed_download_preserves_existing_file_and_removes_partial(self):
        self.connect(b"demo device")
        w = self.window
        s = w.storage
        target = Path(self.config.name) / "received.txt"
        target.write_bytes(b"original")
        with (
            patch.object(w, "job") as job,
            patch("orbit.storage.QFileDialog.getSaveFileName", return_value=(str(target), "")),
        ):
            s.reload(w.device)
            job.call_args.args[2](True, b"ffile.txt\0", "")
            self.finish_local_jobs()
            s.items.setCurrentIndex(s.listing.index(0, 0))
            for ok in (False, True):
                s.download_btn.click()
                part = s.partial
                part.write_bytes(b"new")
                job.call_args.args[2](ok, b"", "" if ok else "disconnected")
                self.assertFalse(part.exists())
                self.assertIsNone(s.partial)
                self.assertEqual(target.read_bytes(), b"new" if ok else b"original")

    def test_stop_all_disarms_idle_creator_and_size_steps_stay_valid(self):
        c = self.open_creator()
        c.long_side.setValue(322)
        c.long_side.stepDown()
        self.assertEqual(c.long_side.value(), 320)
        c.long_side.stepDown()
        self.assertEqual(c.long_side.value(), 0)
        c.long_side.stepUp()
        self.assertEqual(c.long_side.value(), 320)
        c.studio.click()
        c.mic.click()
        c.mix.click()
        c.camera.click()
        self.window.stop_all()
        for control in (c.camera, c.mic, c.mix):
            self.assertFalse(control.isChecked())
        self.assertFalse(c.voice.isEnabled())
        self.assertFalse(c.video.isEnabled())

    def test_replay_failed_export_cleans_partial_and_writer_error_survives_stop(self):
        w = self.window
        r = w.replay
        w.storage.folder = Path(self.config.name) / "failed-replay"
        r.folder = tempfile.TemporaryDirectory()
        Path(r.folder.name, "index.csv").write_text("part000.mkv,0,2\n")
        r.process = Mock()
        with patch.object(w, "job") as job:
            r.export()
            args = job.call_args.args
            partial = Path(args[1][-1])
            partial.write_bytes(b"incomplete")
            args[2](False, b"", "out of space")
        self.assertFalse(partial.exists())
        self.assertFalse(partial.parent.exists())
        self.assertFalse(list(w.storage.folder.glob("Recordings/orbit-replay-*.mkv")))
        self.assertFalse(r.exporting)
        r.writer = Mock()
        r.writer.state.return_value = QProcess.ProcessState.NotRunning
        r.writer.readAllStandardError.return_value = b"disk error"
        r.writer_exit(r.writer, 1)
        w.say("Ended")
        r.ended()
        self.assertIn("disk error", w.status.text())
        self.assertEqual(w.status.objectName(), "error")

    def test_mirror_offers_setup_until_phone_is_ready(self):
        w = self.window
        w.show()
        self.app.processEvents()
        self.assertTrue(w.guide.isVisible())
        self.assertTrue(w.wifi.isVisible())
        self.assertFalse(w.start.isVisible())
        w.wifi.click()
        self.assertEqual(w.heading.text(), "Wireless")
        w.go("Mirror")
        self.connect(b"a unauthorized")
        self.assertTrue(w.hint.isVisible())
        self.assertFalse(w.start.isEnabled())
        self.connect(b"a device model:Phone")
        self.assertTrue(w.start.isVisible())
        self.assertFalse(w.guide.isVisible())
        self.assertFalse(w.picker.isVisible())
        self.connect(b"a device model:Phone\nb device model:Tablet")
        self.assertTrue(w.picker.isVisible())
        w.picker.setCurrentIndex(1)
        self.assertEqual(w.model.text(), "Tablet")
        self.connect(b"")
        self.assertFalse(w.start.isVisible())
        self.assertTrue(w.guide.isVisible())

    def test_display_units_stay_out_of_mirror_flags(self):
        w = self.window
        self.connect(b"a device")
        w.preset("High quality")
        self.assertEqual(w.controls["rate"].currentText(), "16 Mbps")
        self.assertEqual(w.controls["size"].currentText(), "2560 px")
        with patch.object(w, "launch") as launch:
            w.start.click()
        args = launch.call_args.args[2]
        for flag in (
            "--max-size=2560",
            "--max-fps=60",
            "--video-bit-rate=16M",
            "--video-codec=h264",
        ):
            self.assertIn(flag, args)
        w.controls["size"].setCurrentText("Original")
        w.controls["fps"].setCurrentText("Unlimited")
        self.assertIsNone(w.options()["size"])
        self.assertIsNone(w.options()["fps"])
        self.assertFalse(any(btn.isChecked() for btn in w.presets.values()))

    def test_app_and_widget_actions_require_a_selection(self):
        w = self.window
        self.connect(b"a device")
        a = w.apps
        a.listed = {"org.alpha": "Alpha"}
        a.render()
        self.assertFalse(a.open.isEnabled())
        a.items.setCurrentIndex(a.results.index(0, 0))
        self.assertTrue(a.open.isEnabled())
        a.star.click()
        self.assertEqual(a.star.text(), "Unfavorite")
        a.search.setText("Other")
        self.assertFalse(a.open.isEnabled())
        self.assertFalse(a.shortcut.isEnabled())
        self.assertFalse(w.widgets.pin_btn.isEnabled())
        w.widgets.rotated = False
        w.widgets.selection((0, 0, 100, 120))
        self.assertTrue(w.widgets.pin_btn.isEnabled())
        self.connect(b"b device")
        self.assertFalse(w.widgets.pin_btn.isEnabled())

    def test_screenshot_saves_off_ui_thread_and_keeps_original_destination(self):
        w = self.window
        self.connect(b"a device")
        storage = w.storage
        storage.folder = Path(self.config.name) / "captures"
        w.show()
        w.go("Capture")
        image = QImage(64, 120, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.blue)
        png = QBuffer()
        png.open(QIODevice.OpenModeFlag.WriteOnly)
        self.assertTrue(image.save(png, "PNG"))
        png.close()
        started, resume = Event(), Event()
        worker_threads = []

        def slow_save(data, path):
            worker_threads.append(get_ident())
            started.set()
            resume.wait(5)
            return save_screenshot(data, path)

        with (
            patch.object(w, "job") as job,
            patch("orbit.storage.save_screenshot", side_effect=slow_save),
        ):
            storage.shot_btn.click()
            self.assertFalse(storage.shot_btn.isEnabled())
            self.assertEqual(job.call_args.args[1], ["-s", "a", "exec-out", "screencap", "-p"])
            try:
                job.call_args.args[2](True, bytes(png.data()), "")
                self.assertTrue(started.wait(3))
                self.assertNotEqual(worker_threads[0], get_ident())
                self.assertFalse(storage.shot_btn.isEnabled())
                storage.shot_btn.click()
                job.assert_called_once()
                w.go("Mirror")
                self.app.processEvents()
                self.assertEqual(w.heading.text(), "Mirror")
                storage.folder = Path(self.config.name) / "other"
                self.connect(b"")
            finally:
                resume.set()
                self.assertTrue(storage.local_jobs.waitForDone(5000))
        self.app.processEvents()
        self.assertFalse(storage.shot_btn.isEnabled())
        self.assertTrue(w.status.text().startswith("Saved "))
        target = Path(self.config.name) / "captures/Screenshots/orbit-screenshot-0001.png"
        self.assertEqual(w.result_path, target)
        self.assertEqual(QImage(str(target)).pixelColor(0, 0), image.pixelColor(0, 0))
        self.connect(b"b device")
        self.assertTrue(storage.shot_btn.isEnabled())

    def test_screenshot_recovers_after_failed_or_invalid_capture(self):
        w = self.window
        self.connect(b"a device")
        storage = w.storage
        storage.folder = Path(self.config.name) / "failed"
        for ok, data, error in [(False, b"", "Phone offline"), (True, b"invalid", "")]:
            with patch.object(w, "job") as job:
                storage.shot_btn.click()
                job.call_args.args[2](ok, data, error)
                self.assertTrue(storage.local_jobs.waitForDone(5000))
                self.app.processEvents()
                self.assertTrue(storage.shot_btn.isEnabled())
                self.assertEqual(storage.shot_btn.text(), "Screenshot")
                self.assertEqual(w.status.text(), error or "Could not save the screenshot.")
                self.assertEqual(list((storage.folder / "Screenshots").iterdir()), [])

    def test_interrupted_png_write_discards_partial_output(self):
        path = Path(self.config.name) / "partial.png"

        def fail_after_header(target, fmt):
            target.write(b"partial")
            return False

        with patch("orbit.storage.QImageReader") as reader:
            image = reader.return_value.read.return_value
            image.isNull.return_value = False
            image.save.side_effect = fail_after_header
            self.assertFalse(save_screenshot(b"input", path))
            image.save.assert_called_once()
        self.assertFalse(path.exists())

    def test_switch_phone_during_background_folder_sort(self):
        self.connect(b"a device\nb device")
        w = self.window
        files = w.storage
        started, resume = Event(), Event()
        workers = []

        def slow_listing(data):
            workers.append(get_ident())
            started.set()
            resume.wait(5)
            return parse_listing(data)

        with patch.object(w, "job") as job, patch("orbit.storage.parse_listing", slow_listing):
            w.go("Files")
            try:
                job.call_args.args[2](True, b"fprivate.txt\0", "")
                self.assertTrue(started.wait(3))
                self.assertNotEqual(workers[0], get_ident())
                self.assertTrue(files.loading)
                self.assertFalse(files.upload_btn.isEnabled())
                w.go("Mirror")
                w.picker.setCurrentIndex(1)
            finally:
                resume.set()
                self.finish_local_jobs()
            self.assertFalse(files.loading)
            self.assertFalse(files.loaded)
            self.assertFalse(files.download_btn.isEnabled())
            self.assertEqual(files.listing.rowCount(), 0)

    def test_large_folder_keyboard_navigation_and_accessible_names(self):
        self.connect(b"demo device")
        w = self.window
        w.show()
        files = w.storage
        photos = b"".join(f"fIMG_{i:05}.jpg\0".encode() for i in reversed(range(20000)))
        with patch.object(w, "job") as job:
            w.go("Files")
            job.call_args.args[2](True, photos + b"dPictures\0", "")
            self.finish_local_jobs()
            self.assertEqual(files.listing.rowCount(), 20001)
            folder = files.listing.index(0, 0)
            last = files.listing.index(20000, 0)
            self.assertEqual(folder.data(Qt.ItemDataRole.AccessibleTextRole), "Folder, Pictures")
            self.assertEqual(last.data(Qt.ItemDataRole.AccessibleTextRole), "File, IMG_19999.jpg")
            self.assertFalse(last.flags() & Qt.ItemFlag.ItemIsEditable)
            files.items.setCurrentIndex(last)
            self.assertTrue(files.download_btn.isEnabled())
            files.items.setCurrentIndex(folder)
            QTest.keyClick(files.items, Qt.Key.Key_Return)
            self.assertEqual(str(files.path), "/sdcard/Pictures")
            self.assertFalse(files.download_btn.isEnabled())
            self.assertEqual(files.listing.rowCount(), 0)
            job.call_args.args[2](True, b"", "")
            self.finish_local_jobs()
            self.assertTrue(files.loaded)
            self.assertTrue(files.up_btn.isEnabled())

    def test_files_tab_refresh_keeps_position_and_blocks_stale_actions(self):
        self.connect(b"demo device")
        w = self.window
        w.show()
        files = w.storage
        data = b"dPictures\0" + b"".join(f"fPhoto{i:03}.jpg\0".encode() for i in range(200))
        with (
            patch.object(w, "job") as job,
            patch("orbit.storage.QFileDialog.getSaveFileName") as save,
        ):
            w.go("Files")
            job.call_args.args[2](True, data, "")
            self.finish_local_jobs()
            files.items.setCurrentIndex(files.listing.index(90, 0))
            bar = files.items.verticalScrollBar()
            position = bar.value()
            self.assertGreater(position, 0)
            reset = Mock()
            files.listing.modelReset.connect(reset)
            w.go("Mirror")
            w.go("Files")
            self.app.processEvents()
            self.assertTrue(files.loading)
            self.assertEqual(files.listing.rowCount(), 201)
            self.assertFalse(files.upload_btn.isEnabled())
            self.assertFalse(files.download_btn.isEnabled())
            QTest.keyClick(files.items, Qt.Key.Key_Return)
            save.assert_not_called()
            files.open_item(files.listing.index(0, 0))
            self.assertEqual(str(files.path), "/sdcard")
            self.assertEqual(job.call_count, 2)
            job.call_args.args[2](True, data, "")
            self.finish_local_jobs()
            reset.assert_not_called()
            self.assertEqual(bar.value(), position)
            self.assertEqual(files.items.selected_index().data(), "Photo089.jpg")
            self.assertTrue(files.download_btn.isEnabled())

    def test_files_refresh_tracks_visible_name_and_clears_changed_or_failed_selection(self):
        self.connect(b"demo device")
        w = self.window
        w.show()
        files = w.storage
        data = b"".join(f"fPhoto{i:03}.jpg\0".encode() for i in range(200))
        with patch.object(w, "job") as job:
            w.go("Files")
            job.call_args.args[2](True, data, "")
            self.finish_local_jobs()
            files.items.setCurrentIndex(files.listing.index(2, 0))
            files.reload_btn.click()
            files.items.verticalScrollBar().setValue(1234)
            point = QPoint(10, 0)
            first = files.items.indexAt(point)
            self.assertTrue(first.isValid())
            name, top = first.data(), files.items.visualRect(first).top()
            job.call_args.args[2](True, b"dNew\0" + data, "")
            self.finish_local_jobs()
            visible = files.items.indexAt(point)
            self.assertEqual(visible.data(), name)
            self.assertEqual(files.items.visualRect(visible).top(), top)
            self.assertFalse(files.items.selected_index().isValid())
            self.assertFalse(files.download_btn.isEnabled())
            files.reload_btn.click()
            job.call_args.args[2](False, b"", "Access denied")
            self.assertEqual(files.listing.rowCount(), 0)
            self.assertFalse(files.upload_btn.isEnabled())

    def test_refresh_clears_old_files_on_type_change_and_phone_switch(self):
        self.connect(b"a device\nb device")
        w = self.window
        files = w.storage
        with patch.object(w, "job") as job:
            w.go("Files")
            job.call_args.args[2](True, b"fPhotos\0", "")
            self.finish_local_jobs()
            files.items.setCurrentIndex(files.listing.index(0, 0))
            self.assertTrue(files.download_btn.isEnabled())
            files.reload_btn.click()
            job.call_args.args[2](True, b"dPhotos\0", "")
            self.finish_local_jobs()
            self.assertFalse(files.download_btn.isEnabled())
            self.assertEqual(
                files.listing.index(0, 0).data(Qt.ItemDataRole.UserRole), (True, "Photos")
            )
            files.reload_btn.click()
            old = job.call_args.args[2]
            w.picker.setCurrentIndex(1)
            self.assertEqual(files.listing.rowCount(), 0)
            old(True, b"fprivate.txt\0", "")
            job.call_args.args[2](True, b"fsecond.txt\0", "")
            self.finish_local_jobs()
            self.assertEqual(files.listing.stringList(), ["second.txt"])

    def test_reload_during_save_dialog_cancels_download(self):
        self.connect(b"demo device")
        w = self.window
        files = w.storage

        def change_folder(*args):
            files.reload(w.device)
            return str(Path(self.config.name) / "cancelled.txt"), ""

        with (
            patch.object(w, "job") as job,
            patch("orbit.storage.QFileDialog.getSaveFileName", side_effect=change_folder),
        ):
            files.reload(w.device)
            job.call_args.args[2](True, b"fnote.txt\0", "")
            self.finish_local_jobs()
            files.items.setCurrentIndex(files.listing.index(0, 0))
            job.reset_mock()
            files.download_btn.click()
            self.assertEqual(job.call_count, 1)
            self.assertIn("shell", job.call_args.args[1])
            self.assertTrue(files.transfer.isHidden())

    def test_file_actions_only_enable_when_ready(self):
        self.connect(b"a device")
        w = self.window
        files = w.storage
        with patch.object(w, "job") as job:
            files.reload(w.device)
            self.assertFalse(files.upload_btn.isEnabled())
            job.call_args.args[2](True, b"dPictures\0fnote.txt\0", "")
            self.finish_local_jobs()
            self.assertTrue(files.upload_btn.isEnabled())
            files.items.setCurrentIndex(files.listing.index(0, 0))
            self.assertFalse(files.download_btn.isEnabled())
            files.items.setCurrentIndex(files.listing.index(1, 0))
            self.assertTrue(files.download_btn.isEnabled())
            files.send(w.device, ["pull"], lambda ok, err: None)
            self.assertFalse(files.download_btn.isEnabled())
            self.assertFalse(files.upload_btn.isEnabled())
            job.call_args.args[2](True, b"", "")
            self.assertTrue(files.download_btn.isEnabled())
        self.connect(b"")
        self.assertFalse(files.upload_btn.isEnabled())

    def test_replay_bar_shows_available_video_and_resets(self):
        r = self.window.replay
        r.model = "Demo"
        r.folder = tempfile.TemporaryDirectory()
        try:
            Path(r.folder.name, "index.csv").write_text("part001.mkv,0,8\npart002.mkv,8,16\n")
            r.timer.start(750)
            r.duration.setCurrentIndex(1)
            self.assertEqual(r.buffer.maximum(), 60)
            self.assertEqual(r.buffer.value(), 16)
            self.assertTrue(r.save.isEnabled())
        finally:
            r.close()
        self.assertFalse(r.save.isEnabled())
        self.assertEqual(r.buffer.value(), 0)

    def test_replay_start_allows_navigation_before_writer_is_ready(self):
        w = self.window
        self.connect(b"demo device")
        w.tools["ffmpeg"] = sys.executable
        w.show()
        w.go("Replay")
        r = w.replay
        writer = w.new_process()
        with (
            patch.object(w, "new_process", return_value=writer),
            patch.object(writer, "start"),
            patch.object(writer, "waitForStarted") as wait,
            patch.object(w, "launch") as launch,
        ):
            r.begin.click()
            wait.assert_not_called()
            launch.assert_not_called()
            self.assertTrue(r.stop_btn.isVisible())
            self.assertFalse(r.save.isEnabled())
            self.assertFalse(r.timer.isActive())
            w.nav["Mirror"][1].click()
            self.app.processEvents()
            self.assertEqual(w.heading.text(), "Mirror")
            writer.started.emit()
            launch.assert_called_once()
            device, title, flags, _ = launch.call_args.args
            self.assertEqual(device, w.device)
            self.assertEqual(title, "Replay")
            self.assertIn("--no-audio", flags)
            self.assertIn("--no-clipboard-autosync", flags)
            self.assertTrue(r.timer.isActive())
            self.assertFalse(r.startup.isActive())
            r.ended()

    def test_cancel_pending_replay_ignores_old_writer_after_restart(self):
        w = self.window
        self.connect(b"a device\nb device")
        w.tools["ffmpeg"] = sys.executable
        r = w.replay
        for action in ("stop", "stop_all", "switch", "timeout"):
            with self.subTest(action=action), patch.object(w, "launch") as launch:
                old, new = w.new_process(), w.new_process()
                with (
                    patch.object(w, "new_process", side_effect=[old, new]),
                    patch.object(old, "start"),
                    patch.object(new, "start"),
                    patch.object(old, "state", return_value=QProcess.ProcessState.Starting),
                    patch.object(old, "kill") as kill,
                    patch.object(old, "waitForFinished") as wait,
                ):
                    r.start(w.device)
                    root = Path(r.folder.name)
                    if action == "stop":
                        r.stop_btn.click()
                    elif action == "stop_all":
                        w.stop_all()
                    elif action == "switch":
                        w.picker.setCurrentIndex(1)
                    else:
                        r.startup.timeout.emit()
                        self.assertIn("FFmpeg failed", w.status.text())
                    wait.assert_not_called()
                    self.assertIsNone(r.folder)
                    self.assertIn(old, r.retiring)
                    r.start(w.device)
                    if action == "timeout":
                        old.errorOccurred.emit(QProcess.ProcessError.FailedToStart)
                    else:
                        kill.reset_mock()
                        old.started.emit()
                        kill.assert_called_once()
                        old.finished.emit(1, QProcess.ExitStatus.CrashExit)
                    launch.assert_not_called()
                    self.assertNotIn(old, r.retiring)
                    self.assertTrue(r.startup.isActive())
                    new.started.emit()
                    launch.assert_called_once()
                    self.assertEqual(launch.call_args.args[0], w.device)
                    self.finish_local_jobs()
                    self.assertFalse(root.exists())
                    self.assertTrue(Path(r.folder.name).exists())
                    r.ended()

    def test_missing_replay_executable_restores_controls_without_launch(self):
        w = self.window
        self.connect(b"demo device")
        w.tools["ffmpeg"] = str(Path(self.config.name) / "missing-ffmpeg")
        r = w.replay
        with patch.object(w, "launch") as launch:
            r.start(w.device)
            for _ in range(100):
                if not r.folder:
                    break
                QTest.qWait(10)
            launch.assert_not_called()
            self.assertIsNone(r.folder)
            self.assertFalse(r.startup.isActive())
            self.assertFalse(r.begin.isHidden())
            self.assertTrue(r.quality.isEnabled())
            self.assertIn("FFmpeg failed", w.status.text())

    def test_replay_cleanup_leaves_navigation_and_new_buffer_alone(self):
        w = self.window
        r = w.replay
        w.go("Replay")
        w.show()
        self.app.processEvents()
        old = r.folder = tempfile.TemporaryDirectory()
        writer = r.writer = Mock()
        writer.state.return_value = QProcess.ProcessState.Running
        started, resume = Event(), Event()
        threads = []
        cleanup = old.cleanup

        def delayed_cleanup():
            threads.append(get_ident())
            started.set()
            resume.wait(5)
            cleanup()

        with patch.object(old, "cleanup", side_effect=delayed_cleanup):
            try:
                r.ended()
                writer.kill.assert_called_once()
                writer.waitForFinished.assert_not_called()
                self.assertIn(writer, r.retiring)
                self.assertFalse(started.is_set())
                self.assertIsNone(r.folder)
                self.assertTrue(r.begin.isVisible())
                current = r.folder = tempfile.TemporaryDirectory()
                part = Path(current.name, "part000.mkv")
                part.write_bytes(b"new session")
                r.writer_exit(writer, 1)
                self.assertTrue(started.wait(3))
                self.assertNotEqual(threads[0], get_ident())
                w.nav["Capture"][1].click()
                self.app.processEvents()
                self.assertEqual(w.heading.text(), "Capture")
                self.assertTrue(Path(old.name).exists())
            finally:
                resume.set()
                self.assertTrue(w.storage.local_jobs.waitForDone(5000))
        self.assertFalse(Path(old.name).exists())
        self.assertFalse(r.retiring)
        self.assertFalse(r.failure)
        self.assertEqual(part.read_bytes(), b"new session")

    def test_replay_cleanup_reports_files_left_on_disk(self):
        w = self.window
        folder = w.replay.folder = Mock()
        folder.cleanup.side_effect = OSError("folder locked")
        w.replay.close()
        self.assertTrue(w.storage.local_jobs.waitForDone(5000))
        self.app.processEvents()
        self.assertIn("temporary replay files", w.status.text())
        self.assertIn("folder locked", w.status.text())
        self.assertEqual(w.status.objectName(), "error")

    def test_shutdown_drains_stopping_replay_writer_and_deletes_buffer(self):
        w = self.window
        r = w.replay
        self.connect(b"demo device")
        w.tools["ffmpeg"] = sys.executable
        # Stand in for FFmpeg with an idle child. No phone or desktop capture.
        writer = w.new_process()
        start = writer.start

        def start_idle_child(*_):
            start(sys.executable, ["-c", "import time; time.sleep(15)"])

        with (
            patch.object(w, "new_process", return_value=writer),
            patch.object(writer, "start", side_effect=start_idle_child),
            patch.object(w, "launch"),
        ):
            r.start(w.device)
            for _ in range(100):
                if r.process:
                    break
                QTest.qWait(10)
            self.assertIsNotNone(r.process)
        root = Path(r.folder.name)
        r.ended()
        w.shutdown()
        self.assertFalse(r.retiring)
        self.assertFalse(root.exists())

    def test_app_actions_require_selection_and_held_enter_launches_once(self):
        self.connect(b"demo device")
        w = self.window
        apps = w.apps
        apps.listed = {"org.demo": "Demo"}
        apps.render()
        view = apps.items
        view.setCurrentIndex(apps.results.index(0, 0))
        self.assertTrue(apps.open.isEnabled())
        view.clearSelection()
        self.assertTrue(view.currentIndex().isValid())
        for button in (apps.open, apps.star, apps.shortcut):
            self.assertFalse(button.isEnabled())
        with patch.object(w, "launch") as launch:
            apps.launch(w.device)
            launch.assert_not_called()
            # Focus alone must not become a selection after reloading the list.
            apps.render()
            self.assertFalse(view.selectedIndexes())
            view.setCurrentIndex(apps.results.index(0, 0))
            view.clearSelection()
            QTest.keyClick(view, Qt.Key.Key_Return)
            for _ in range(3):
                repeat = QKeyEvent(
                    QEvent.Type.KeyPress,
                    Qt.Key.Key_Return,
                    Qt.KeyboardModifier.NoModifier,
                    "\r",
                    True,
                )
                self.app.sendEvent(view, repeat)
            launch.assert_called_once()
            self.assertIn("--start-app=org.demo", launch.call_args.args[2])
            self.assertTrue(apps.open.isEnabled())
            QTest.keyClick(view, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)
            self.assertEqual(launch.call_count, 2)

    def test_download_requires_selection_but_enter_activates_focused_file(self):
        self.connect(b"demo device")
        w = self.window
        files = w.storage
        files.loaded = True
        files.listing.replace([(False, "demo.txt")])
        files.items.setCurrentIndex(files.listing.index(0, 0))
        self.assertTrue(files.download_btn.isEnabled())
        files.items.clearSelection()
        self.assertFalse(files.download_btn.isEnabled())
        with patch("orbit.storage.QFileDialog.getSaveFileName", return_value=("", "")) as save:
            files.download(w.device)
            save.assert_not_called()
            QTest.keyClick(files.items, Qt.Key.Key_Return)
            save.assert_called_once_with(w, "Download file", "demo.txt")
            self.assertTrue(files.download_btn.isEnabled())

    def test_live_filter_and_favorite_keep_package_identity(self):
        w = self.window
        self.connect(b"a device")
        apps = w.apps
        apps.listed = {"org.alpha": "Alpha", "org.beta": "Straße", "org.gamma": "Gamma"}
        apps.render()
        apps.items.setCurrentIndex(apps.results.index(1, 0))
        self.assertEqual(apps.selected(), "org.gamma")
        with patch.object(apps, "render") as render:
            apps.search.setText("ORG.G")
            self.assertEqual(apps.matches.text(), "1 of 3")
            self.assertEqual(apps.selected(), "org.gamma")
            apps.search.setText("STRASSE")
            self.assertFalse(apps.items.currentIndex().isValid())
            apps.search.setText("org.*")
            self.assertEqual(apps.results.rowCount(), 0)
            apps.search.clear()
            render.assert_not_called()
        apps.items.setCurrentIndex(apps.results.index(2, 0))
        apps.favorite(w.device)
        self.assertEqual(apps.selected(), "org.beta")
        self.assertEqual(apps.items.currentIndex().row(), 0)
        with patch.object(w, "launch") as launch:
            apps.launch(w.device)
            self.assertIn("--start-app=org.beta", launch.call_args.args[2])

    def test_favorite_moves_one_app_without_resetting_filtered_results(self):
        w = self.window
        self.connect(b"a device")
        a = w.apps
        a.listed = {"org.alpha": "Clock", "org.beta": "Clock", "org.gamma": "Calculator"}
        a.favorites["a"] = ["org.gamma"]
        a.render()
        a.search.setText("clock")
        a.items.setCurrentIndex(a.results.index(1, 0))
        self.assertEqual(a.selected(), "org.beta")
        reset = Mock()
        a.source.modelReset.connect(reset)
        a.results.modelReset.connect(reset)
        for position, action in [(0, "Unfavorite"), (1, "Favorite")]:
            a.star.click()
            reset.assert_not_called()
            self.assertEqual(a.selected(), "org.beta")
            self.assertEqual(a.items.currentIndex().row(), position)
            self.assertEqual(a.star.text(), action)
            self.assertEqual(a.items.currentIndex().data().startswith("★"), position == 0)
            self.assertEqual(a.matches.text(), "2 of 3")
        a.search.clear()
        self.assertEqual(a.results.index(0, 0).data(Qt.ItemDataRole.UserRole), "org.gamma")
        self.assertEqual(a.selected(), "org.beta")

    def test_favorite_is_visible_after_moving_beyond_viewport(self):
        w = self.window
        self.connect(b"a device")
        a = w.apps
        a.listed = {f"org.app{i}": f"App {i:03}" for i in range(100)}
        a.render()
        w.show()
        w.go("Apps")
        self.app.processEvents()
        a.items.setCurrentIndex(a.results.index(99, 0))
        for row in (0, 99):
            a.star.click()
            self.app.processEvents()
            self.assertEqual(a.selected(), "org.app99")
            self.assertEqual(a.items.currentIndex().row(), row)
            self.assertTrue(
                a.items.viewport().rect().contains(a.items.visualRect(a.items.currentIndex()))
            )

    def test_unchanged_app_reload_keeps_rows_and_scroll_position(self):
        w = self.window
        self.connect(b"a device")
        a = w.apps
        data = [f"* Clock {i:03} org.clock{i}".encode() for i in range(100)]
        w.show()
        with patch.object(w, "job") as job:
            w.go("Apps")
            job.call_args.args[2](True, b"\n".join(data), "")
            self.app.processEvents()
            reset = Mock()
            a.results.modelReset.connect(reset)
            a.reload.click()
            self.assertFalse(a.reload.isEnabled())
            a.items.setCurrentIndex(a.results.index(2, 0))
            bar = a.items.verticalScrollBar()
            bar.setValue(1003)
            job.call_args.args[2](True, b"\n".join(reversed(data)), "")
            self.app.processEvents()
            reset.assert_not_called()
            self.assertEqual(bar.value(), 1003)
            self.assertEqual(a.selected(), "org.clock2")
            self.assertTrue(a.reload.isEnabled())

    def test_changed_app_reload_keeps_visible_package_and_independent_selection(self):
        w = self.window
        self.connect(b"a device")
        a = w.apps
        data = b"\n".join(f"* Clock {i:03} org.clock{i}".encode() for i in range(100))
        w.show()
        with patch.object(w, "job") as job:
            w.go("Apps")
            job.call_args.args[2](True, data, "")
            a.search.setText("clock")
            self.app.processEvents()
            a.items.setCurrentIndex(a.results.index(2, 0))
            a.reload.click()
            # Scroll while waiting. A new matching app sorts above the viewport.
            a.items.verticalScrollBar().setValue(1003)
            point = QPoint(10, 0)
            first = a.items.indexAt(point)
            name, top = first.data(), a.items.visualRect(first).top()
            self.assertTrue(first.isValid())
            job.call_args.args[2](True, data + b"\n* Alarm Clock org.alarm\n* Maps org.maps", "")
            self.app.processEvents()
            visible = a.items.indexAt(point)
            self.assertEqual(visible.data(), name)
            self.assertEqual(a.items.visualRect(visible).top(), top)
            self.assertEqual(a.matches.text(), "101 of 102")
            self.assertEqual(a.selected(), "org.clock2")

            # Removing the selection must not transfer actions to its successor.
            a.reload.click()
            job.call_args.args[2](True, data.replace(b"* Clock 002 org.clock2", b""), "")
            self.app.processEvents()
            self.assertFalse(a.open.isEnabled())
            self.assertFalse(a.shortcut.isEnabled())
            self.assertEqual(a.items.indexAt(point).data(), name)

    def test_rapid_navigation_shares_app_request_until_device_changes(self):
        w = self.window
        self.connect(b"a device\nb device")
        with patch.object(w, "job") as job:
            w.go("Apps")
            w.go("Mirror")
            w.go("Apps")
            w.apps.search.setText("clock")
            job.assert_called_once()
            old = job.call_args.args[2]
            w.picker.setCurrentIndex(1)
            self.assertEqual(job.call_count, 2)
            old(True, b"* Clock org.clock", "")
            self.assertTrue(w.apps.loading)
            self.assertEqual(w.apps.search.text(), "")
            job.call_args.args[2](True, b"* Maps org.maps", "")
            self.assertEqual(w.apps.listed, {"org.maps": "Maps"})
            w.apps.search.setText("map")
            w.apps.refresh(w.device)
            self.assertEqual(w.apps.results.rowCount(), 1)
            job.call_args.args[2](True, b"* Maps org.maps\n* Other org.other", "")
            self.assertEqual(w.apps.matches.text(), "1 of 2")

    def test_active_preset_tracks_custom_settings_and_profiles(self):
        w = self.window
        self.connect(b"a device\nb device")
        high = w.presets["High quality"]
        self.assertTrue(w.presets["Balanced"].isChecked())
        high.click()
        high.click()
        self.assertTrue(high.isChecked())
        w.save_profile(w.device)
        w.controls["fps"].setCurrentText("90 fps")
        self.assertFalse(any(btn.isChecked() for btn in w.presets.values()))
        w.picker.setCurrentIndex(1)
        self.assertTrue(w.presets["Balanced"].isChecked())
        w.picker.setCurrentIndex(0)
        self.assertTrue(high.isChecked())

    def test_motion_never_delays_state_or_queues_old_destinations(self):
        w = self.window
        w.show()
        self.app.processEvents()
        switch = w.controls["mute"]
        with patch.object(w, "animate_controls", return_value=True):
            switch.click()
            self.assertTrue(w.options()["mute"])
            switch.motion.setCurrentTime(50)
            self.assertTrue(0 < switch.position < 1)
            switch.click()
            self.assertFalse(w.options()["mute"])
            w.go("Wireless")
            w.slide.setCurrentTime(50)
            w.go("Replay")
            self.assertEqual(w.heading.text(), "Replay")
        w.reduced.setChecked(True)
        self.assertTrue(w.settings.value("reduceMotion", type=bool))
        self.assertEqual(switch.position, 0)
        w.go("Mirror")
        self.assertEqual(w.slide.state(), w.slide.State.Stopped)
        self.assertAlmostEqual(
            w.marker.geometry().center().y(), w.nav["Mirror"][1].geometry().center().y(), delta=1
        )
        QTest.keyClick(switch, Qt.Key.Key_Space)
        self.assertEqual(switch.position, 1)

    def test_mouse_wheel_accumulates_and_touchpad_stays_native(self):
        w = self.window
        w.show()
        w.go("Files")
        view = w.storage.items
        w.storage.listing.replace([(False, str(i)) for i in range(300)])
        self.app.processEvents()
        motion = w.storage.scroll.motion

        def wheel(y, pixel=0, *, target=None):
            event = QWheelEvent(
                QPointF(10, 10),
                QPointF(10, 10),
                QPoint(0, pixel),
                QPoint(0, y),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            self.app.sendEvent(target if target is not None else view.viewport(), event)

        with patch.object(w, "animate_controls", return_value=True):
            wheel(-120)
            first = motion.endValue()
            self.assertGreater(first, 0)
            wheel(-120)
            self.assertEqual(motion.endValue(), 2 * first)
            motion.setCurrentTime(70)
            value = view.verticalScrollBar().value()
            wheel(120)
            self.assertLess(motion.endValue(), value)
            wheel(-120, -4)
            self.assertEqual(motion.state(), motion.State.Stopped)

            # Direct scrollbar input must win even while a list notch is easing.
            bar = view.verticalScrollBar()
            for action in ("page", "wheel"):
                with self.subTest(action=action):
                    bar.setValue(bar.maximum() // 2)
                    wheel(-120)
                    motion.setCurrentTime(50)
                    self.assertEqual(motion.state(), motion.State.Running)
                    before = bar.value()
                    if action == "page":
                        bar.triggerAction(bar.SliderAction.SliderPageStepAdd)
                        self.assertGreater(bar.value(), before)
                    else:
                        wheel(120, target=bar)
                        self.assertLess(bar.value(), before)
                    self.assertEqual(motion.state(), motion.State.Stopped)
        w.reduced.setChecked(True)
        wheel(-120)
        self.assertEqual(motion.state(), motion.State.Stopped)

    def test_select(self):
        w = self.window
        self.assertFalse(w.actions[0].isEnabled())
        self.connect(b"aaa unauthorized\nbbb device model:Tablet\n")
        self.assertFalse(w.actions[0].isEnabled())
        w.picker.setCurrentIndex(1)
        self.assertTrue(w.actions[0].isEnabled())
        self.assertEqual(w.device.model, "Tablet")
        with patch.object(w, "launch") as launch:
            w.actions[0].click()
            self.assertIn("--serial=bbb", launch.call_args.args[2])
        self.connect(b"")
        self.assertIsNone(w.device)
        self.assertFalse(w.actions[0].isEnabled())

    def test_navigation(self):
        for name, (index, tab) in self.window.nav.items():
            tab.click()
            self.assertEqual(self.window.stack.currentIndex(), index)
            self.assertEqual(self.window.heading.text(), name)

    def test_profiles(self):
        w = self.window
        self.connect(b"a device\nb device")
        w.controls["rate"].setCurrentIndex(2)
        w.controls["mute"].setChecked(True)
        w.save_profile(w.device)
        w.picker.setCurrentIndex(1)
        self.assertFalse(w.options()["mute"])
        w.picker.setCurrentIndex(0)
        self.assertEqual(w.options()["rate"], "4M")
        self.assertTrue(w.options()["mute"])

    def test_view_only_and_presets(self):
        w = self.window
        self.connect(b"abc device")
        self.assertTrue(w.options()["private"])
        w.preset("Low bandwidth")
        w.controls["pad"].setChecked(True)
        w.controls["readonly"].setChecked(True)
        self.assertFalse(w.controls["pad"].isEnabled())
        with patch.object(w, "launch") as launch:
            w.mirror(w.device)
        args = launch.call_args.args[2]
        self.assertIn("--max-size=1024", args)
        self.assertIn("--video-bit-rate=2M", args)
        self.assertIn("--no-control", args)
        self.assertNotIn("--gamepad=uhid", args)

    def test_stale_results(self):
        w = self.window
        self.connect(b"abc device\nxyz device")
        with patch.object(w, "job") as job:
            w.storage.reload(w.device)
            storage_done = job.call_args.args[2]
            w.widgets.capture(w.device)
            orientation_done = job.call_args.args[2]
            w.apps.refresh(w.device)
            apps_done = job.call_args.args[2]
            w.picker.setCurrentIndex(1)
            job.reset_mock()
            storage_done(True, b"ftest\0", "")
            apps_done(True, b"* Demo com.demo", "")
            orientation_done(True, b"mCurrentOrientation=0", "")
            job.assert_not_called()
        self.assertEqual(w.storage.listing.rowCount(), 0)
        self.assertEqual(w.apps.items.model().rowCount(), 0)
        self.assertFalse(w.storage.loaded)

    def test_retry_only_when_missing(self):
        w = self.window
        w.saved = "10.0.0.2:33221"
        with patch.object(w, "connect_wifi") as connect:
            self.connect(b"10.0.0.2:33221 device")
            connect.assert_not_called()
            self.connect(b"")
            connect.assert_called_once_with(True)

    def test_replay_pipe_drains_before_eof_and_ignores_old_disconnects(self):
        r = self.window.replay
        for stale in (False, True):
            r.server = Mock()
            socket = r.server.nextPendingConnection.return_value
            socket.readAll.side_effect = [b"video", b"tail"]
            writer = r.writer = Mock()
            writer.bytesToWrite.return_value = 0
            r.accept()
            finish = socket.disconnected.connect.call_args.args[0]
            if stale:
                r.writer = Mock()
            finish()
            if stale:
                writer.closeWriteChannel.assert_not_called()
                r.writer.closeWriteChannel.assert_not_called()
                r.writer.write.assert_not_called()
            else:
                self.assertEqual(
                    [c[0] for c in writer.method_calls if c[0] in ("write", "closeWriteChannel")],
                    ["write", "write", "closeWriteChannel"],
                )
                writer.write.assert_called_with(b"tail")
            r.writer = r.server = None

    def test_slow_replay_writer_pauses_and_resumes_without_losing_tail(self):
        r = self.window.replay
        r.server = Mock()
        socket = r.server.nextPendingConnection.return_value
        socket.readAll.side_effect = [b"video", b"tail"]
        writer = r.writer = Mock()
        writer.bytesToWrite.return_value = 2 * 1024 * 1024
        r.accept()
        socket.setReadBufferSize.assert_called_once_with(512 * 1024)
        socket.readAll.assert_not_called()
        writer.bytesToWrite.return_value = 0
        resume = writer.bytesWritten.connect.call_args.args[0]
        resume()
        writer.write.assert_called_once_with(b"video")
        socket.disconnected.connect.call_args.args[0]()
        resume()
        self.assertEqual(writer.write.call_count, 2)
        writer.write.assert_called_with(b"tail")
        writer.closeWriteChannel.assert_called_once()
        r.writer = r.server = None

    def open_creator(self):
        self.connect(b"demo device model:Test")
        w = self.window
        w.storage.folder = Path(self.config.name) / "game capture"
        w.go("Capture")
        w.storage.mode.setCurrentIndex(1)
        self.app.processEvents()
        return w.storage.creator

    def test_capture_warns_about_effective_mirror_settings_before_recording(self):
        w = self.window
        w.profiles["demo"] = {"mute": True, "screen": True}
        self.connect(b"demo device model:Test")
        w.go("Capture")
        w.show()
        w.resize(800, 580)
        self.app.processEvents()
        storage = w.storage
        self.assertIsNone(storage.creator)
        self.assertTrue(storage.warning.isVisible())
        self.assertIn("audio", storage.warning.text())
        self.assertIn("screen", storage.warning.text())
        self.assertEqual(storage.record_btn.accessibleDescription(), storage.warning.text())
        storage.review.click()
        self.assertEqual(w.heading.text(), "Mirror")
        self.assertIs(w.focusWidget(), w.controls["mute"])
        self.assertTrue(w.options()["mute"])
        w.controls["mute"].click()
        w.go("Capture")
        storage.mode.setCurrentIndex(1)
        creator = storage.creator
        self.assertNotIn("audio", storage.warning.text())
        storage.review.click()
        self.assertIs(w.focusWidget(), w.controls["screen"])
        w.go("Capture")
        w.controls["readonly"].click()
        self.assertTrue(storage.warning.isHidden())
        w.controls["readonly"].click()
        self.assertIn("screen", storage.warning.text())
        creator.preview.click()
        self.assertTrue(storage.review.isHidden())
        self.assertEqual(storage.record_btn.accessibleDescription(), "")
        w.controls["mute"].click()
        self.app.processEvents()
        self.assertIn("audio", storage.warning.text())
        self.assertNotIn("screen", storage.warning.text())
        self.assertEqual(w.stack.currentWidget().horizontalScrollBar().maximum(), 0)
        storage.mode.setCurrentIndex(0)
        self.assertIn("screen", storage.warning.text())
        storage.mode.setCurrentIndex(1)
        storage.folder = Path(self.config.name)
        with patch.object(w, "launch") as launch:
            storage.record_btn.click()
            args = launch.call_args.args[2]
            self.assertIn("--no-audio", args)
            self.assertNotIn("--turn-screen-off", args)
            self.assertTrue(storage.warning.isHidden())
            self.connect(b"other device")
            launch.call_args.kwargs["on_result"](False)
        self.assertTrue(storage.warning.isHidden())
        self.connect(b"demo device model:Test")
        self.assertIn("audio", storage.warning.text())
        self.assertNotIn("screen", storage.warning.text())

    def test_standard_stays_light_and_creator_does_not_modify_mirror(self):
        w = self.window
        self.connect(b"demo device model:Test")
        w.storage.folder = Path(self.config.name)
        self.assertIsNone(w.storage.creator)
        with patch.object(w, "launch") as launch:
            w.storage.record_btn.click()
            args = launch.call_args.args[2]
            self.assertIn("--video-bit-rate=8M", args)
            self.assertTrue(args[-1].endswith(".mkv"))
            launch.call_args.kwargs["on_result"](False)
        creator = self.open_creator()
        w.show()
        w.resize(800, 580)
        creator.rate.setValue(120)
        creator.fps.setCurrentText("120 fps")
        creator.format.setCurrentText("MP4")
        creator.preview.click()
        creator.studio.click()
        self.app.processEvents()
        page = w.stack.currentWidget()

        def check_fit():
            from PyQt6.QtWidgets import QWidget

            # The Creator grid and the scroll area resize in separate layout passes.
            QTest.qWait(30)
            self.assertEqual(
                page.horizontalScrollBar().maximum(),
                0,
                [
                    (
                        widget.objectName() or widget.accessibleName() or type(widget).__name__,
                        widget.minimumSizeHint().width(),
                        widget.width(),
                    )
                    for widget in page.widget().findChildren(QWidget)
                    if widget.isVisible()
                ],
            )

        check_fit()
        self.assertGreater(creator.rate.y(), creator.long_side.y())
        w.resize(1180, 720)
        self.app.processEvents()
        self.assertEqual(creator.rate.y(), creator.long_side.y())
        self.assertEqual(creator.rate.value(), 120)
        w.resize(800, 580)
        self.app.processEvents()
        check_fit()
        with patch.object(w, "launch") as launch:
            w.storage.record_btn.click()
            args = launch.call_args.args[2]
            self.assertIn("--video-bit-rate=120M", args)
            self.assertIn("--max-fps=120", args)
            self.assertIn("--no-window", args)
            self.assertTrue(args[-1].endswith(".mp4"))
            self.assertIsNone(creator.worker)
            self.assertFalse(w.storage.record_btn.isEnabled())
            w.go("Mirror")
            self.connect(b"other device")
            self.assertFalse(w.storage.record_btn.isEnabled())
            self.assertEqual(w.options()["rate"], "8M")
            creator.plan.path.write_bytes(b"demo")
            w.storage.recorder.tick()
            launch.assert_called_once()
            launch.call_args.kwargs["on_result"](True)
        self.assertIsNone(creator.plan)
        self.assertTrue(w.storage.record_btn.isEnabled())
        self.assertTrue(w.status.text().startswith("Saved"))

    def test_capture_fits_compact_windows_with_wide_studio_controls(self):
        w = self.window
        creator = self.open_creator()
        creator.studio.click()
        # The Windows offscreen font needs 538 px for the PC export row alone.
        creator.setMinimumWidth(538)
        w.show()
        page = w.stack.currentWidget()
        original = w.storage.settings_box.contentsMargins()
        for width in (800, 1040, 790, 1040):
            with self.subTest(width=width):
                w.resize(width, 580)
                QTest.qWait(30)
                self.assertEqual(w.width(), width)
                self.assertEqual(page.horizontalScrollBar().maximum(), 0)
                self.assertGreaterEqual(creator.width(), 538)
                if width == 1040:
                    self.assertEqual(w.storage.settings_box.contentsMargins(), original)

    def test_replay_quality_requires_opt_in_and_checks_space(self):
        w = self.window
        creator = self.open_creator()
        creator.rate.setValue(120)
        creator.long_side.setValue(2400)
        self.assertEqual(w.replay.stream_options()["rate"], "6M")
        w.replay.quality.click()
        with patch("orbit.replay.shutil.disk_usage") as usage:
            usage.return_value.free = 1
            with self.assertRaises(ValueError):
                w.replay.stream_options()
            usage.return_value.free = 5_000_000_000
            options = w.replay.stream_options()
        self.assertEqual(options["rate"], "120M")
        self.assertEqual(options["size"], 2400)
        self.assertEqual(options["codec"], "h264")
        self.assertTrue(options["mute"])
        w.storage.mode.setCurrentIndex(0)
        self.assertFalse(w.replay.quality.isChecked())

    def test_creator_mix_requires_fresh_opt_in(self):
        from PyQt6.QtWidgets import QMessageBox

        w = self.window
        c = self.open_creator()
        w.tools["ffmpeg"] = "/simulated/ffmpeg"
        c.studio.click()
        c.voice.setText("default")
        c.mic.click()
        c.mix.click()
        self.assertTrue(c.make_plan(Path("test.mkv")).mix)
        c.mic.click()
        self.assertFalse(c.mix.isChecked())
        c.mic.click()
        self.assertFalse(c.make_plan(Path("test.mkv")).mix)
        c.mix.click()
        with patch(
            "orbit.creator.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes
        ) as prompt:
            w.storage.record_btn.click()
        self.assertIn("default", prompt.call_args.args[2])
        self.assertIsNone(c.plan)  # Simulated scrcpy startup failure.
        self.assertFalse(c.mix.isChecked())
        c.mic.click()
        self.assertFalse(c.make_plan(Path("test.mkv")).mix)
        c.mix.click()
        c.camera.click()
        c.studio.click()
        c.studio.click()
        self.assertFalse(c.mic.isChecked())
        self.assertFalse(c.camera.isChecked())
        self.assertFalse(c.mix.isChecked())
        c.preview.click()
        self.assertIn("other apps", c.hint.text())

    def test_creator_inputs_require_consent_and_a_working_screen(self):
        from PyQt6.QtWidgets import QMessageBox

        w = self.window
        creator = self.open_creator()
        creator.studio.click()
        creator.mic.click()
        creator.voice.setText("default")
        with patch.object(w, "launch") as launch:
            w.storage.record_btn.click()
            launch.assert_not_called()
            self.assertIn("FFmpeg", w.status.text())
        w.tools["ffmpeg"] = "/simulated/ffmpeg"
        with (
            patch("orbit.creator.QMessageBox.question", return_value=QMessageBox.StandardButton.No),
            patch.object(w, "launch") as launch,
        ):
            w.storage.record_btn.click()
            launch.assert_not_called()
            self.assertFalse(creator.watch.isActive())
        with patch(
            "orbit.creator.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes
        ):
            w.storage.record_btn.click()
        self.assertIn("scrcpy missing", w.status.text())
        self.assertIsNone(creator.worker)
        self.assertIsNone(creator.plan)
        self.assertFalse(creator.mic.isChecked())
        self.assertTrue(w.storage.mode.isEnabled())

    def test_creator_recovers_on_failure_and_stop_all_disarms_inputs(self):
        from PyQt6.QtWidgets import QMessageBox

        w = self.window
        creator = self.open_creator()
        creator.studio.click()
        creator.voice.setText("default")
        w.tools["ffmpeg"] = str(Path(self.config.name) / "missing")
        with (
            patch(
                "orbit.creator.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes
            ),
            patch.object(w, "launch") as launch,
        ):
            creator.mic.click()
            w.storage.record_btn.click()
            w.stop_all()
            self.assertFalse(creator.watch.isActive())
            launch.call_args.kwargs["on_result"](False)
            creator.mic.click()
            w.storage.record_btn.click()
            original = creator.plan.path
            original.write_bytes(b"game")
            creator.check_screen()
            for _ in range(100):
                if not creator.worker:
                    break
                QTest.qWait(20)
            self.assertIsNone(creator.worker)
            self.assertIn("PC inputs", w.status.text())
            launch.call_args.kwargs["on_result"](True)
            self.assertEqual(original.read_bytes(), b"game")
            self.assertTrue(w.storage.record_btn.isEnabled())
            self.assertFalse(creator.mic.isChecked())

    def test_creator_failed_export_keeps_original_and_cleans_staging(self):
        w = self.window
        creator = self.open_creator()
        w.tools["ffmpeg"] = str(Path(self.config.name) / "missing")
        creator.studio.click()
        creator.encoder.setCurrentText("NVIDIA NVENC")
        with patch.object(w, "launch") as launch:
            w.storage.record_btn.click()
            plan = creator.plan
            plan.path.write_bytes(b"original")
            launch.call_args.kwargs["on_result"](True)
        for _ in range(100):
            if not creator.plan:
                break
            QTest.qWait(20)
        self.assertIsNone(creator.plan)
        self.assertFalse(creator.staged.parent.exists())
        self.assertFalse(plan.edited.exists())
        self.assertEqual(plan.path.read_bytes(), b"original")
        self.assertIn("Original kept", w.status.text())

    def test_replay_without_ffmpeg(self):
        w = self.window
        self.connect(b"abc device")
        w.replay.start(w.device)
        self.assertIsNone(w.replay.folder)
        self.assertIn("FFmpeg", w.status.text())

    def test_toolbar_pause_stops_one_capture_and_can_save_while_disconnected(self):
        w = self.window
        self.connect(b"demo device model:Test")
        w.show()
        w.go("Capture")
        s = w.storage
        s.folder = Path(self.config.name)
        r = s.recorder
        other = Mock()
        with patch.object(w, "launch") as launch, patch.object(w, "mirror") as preview:
            s.record_btn.click()
            s.record_btn.click()
            launch.assert_called_once()
            self.assertFalse(r.pause.isEnabled())
            self.assertTrue(r.toolbar.isVisible())
            r.path.write_bytes(b"frame")
            r.tick()
            r.started -= 62
            r.tick()
            self.assertIn("00:01:02", r.clock.text())
            r.toolbar.close()
            self.assertTrue(r.show_btn.isVisible())
            r.show_btn.click()
            self.assertTrue(r.toolbar.isVisible())
            w.go("Setup")
            w.sessions[other] = "Mirror"
            r.floating_pause.click()
            r.floating_pause.click()
            launch.return_value.terminate.assert_called_once()
            preview.assert_called_once()
            preview.return_value.terminate.assert_not_called()
            other.terminate.assert_not_called()
            w.sessions.clear()
            launch.call_args.kwargs["on_result"](True)
            self.assertEqual(r.phase, "Paused")
            self.assertFalse(r.timer.isActive())
            self.connect(b"other device model:Other")
            r.floating_pause.click()
            self.assertIn("Reconnect", w.status.text())
            launch.assert_called_once()
            self.connect(b"")
            r.floating_stop.click()
            self.assertFalse(r.phase)
            self.assertFalse(r.toolbar.isVisible())
            self.assertEqual(w.result_path, r.path)
            self.assertFalse(s.record_btn.isEnabled())
            self.assertTrue(s.change_btn.isEnabled())

    def test_recording_replaces_only_same_device_mirrors_and_preserves_manual_close(self):
        w = self.window
        self.connect(b"demo device model:Test\nother device model:Test")
        w.tools["scrcpy"] = "fake"
        s = w.storage
        s.folder = Path(self.config.name)
        r = s.recorder
        w.controls["screen"].setChecked(True)
        w.controls["pad"].setChecked(True)
        w.controls["top"].setChecked(True)

        def fake_process():
            proc = QProcess(w)
            proc.start = Mock()
            proc.terminate = Mock()
            proc.readAllStandardOutput = Mock(return_value=b"")
            return proc

        def ended(proc):
            proc.finished.emit(0, QProcess.ExitStatus.NormalExit)

        with patch.object(w, "new_process", side_effect=fake_process):
            old = [w.mirror(w.device), w.mirror(w.device)]
            other = w.mirror(w.devices[1])
            app = w.launch(w.device, "Mirror", ["--new-display"])
            replay = w.launch(w.device, "Replay", [])
            widget = w.launch(w.device, "Live widget", [])
            s.mode.setCurrentIndex(1)
            s.creator.rate.setValue(120)
            s.record_btn.click()
            for proc in old:
                proc.terminate.assert_called_once()
            for proc in (other, app, replay, widget):
                proc.terminate.assert_not_called()
            ended(old[0])
            r.tick()
            self.assertIsNone(r.session)
            ended(old[1])
            w.controls["pad"].setChecked(False)
            r.tick()
            first = r.session
            args = first.start.call_args.args[1]
            self.assertIn("--no-window", args)
            self.assertIn("--no-control", args)
            self.assertIn("--video-bit-rate=120M", args)
            self.assertNotIn("--no-audio", args)
            r.path.write_bytes(b"clip")
            r.tick()
            mirror = next(reversed(w.sessions))
            flags = mirror.start.call_args.args[1]
            self.assertEqual(mirror.property("mirrorSerial"), w.device.serial)
            self.assertIn("--no-audio", flags)
            self.assertIn("--video-bit-rate=8M", flags)
            self.assertFalse(any(flag.startswith("--record") for flag in flags))
            for flag in ("--gamepad=uhid", "--always-on-top", "--turn-screen-off"):
                self.assertIn(flag, flags)
                self.assertNotIn(flag, args)
            ended(mirror)
            self.assertEqual(r.phase, "Recording")
            first.terminate.assert_not_called()
            r.pause.click()
            ended(first)
            r.pause.click()
            r.path.write_bytes(b"next")
            r.tick()
            self.assertEqual(set(w.sessions), {other, app, replay, widget, r.session})
            w.stop(r.session)
            ended(r.session)
            self.assertFalse(r.phase)
            self.assertEqual(set(w.sessions), {other, app, replay, widget})
            for proc in list(w.sessions):
                ended(proc)

    def test_stop_all_during_mirror_replacement_cancels_pending_recording(self):
        w = self.window
        self.connect(b"demo device")
        w.storage.folder = Path(self.config.name)
        proc = QProcess(w)
        proc.setProperty("mirrorSerial", w.device.serial)
        w.sessions[proc] = "Mirror"
        with patch.object(w, "launch") as launch:
            w.storage.record_btn.click()
            self.assertTrue(w.storage.recorder.phase)
            w.stop_all()
            w.sessions.clear()
            self.assertFalse(w.storage.recorder.timer.isActive())
            self.assertFalse(w.storage.recorder.phase)
            launch.assert_not_called()

    def test_preview_waits_for_android_cleanup_and_only_retries_failed_handshake(self):
        w = self.window
        self.connect(b"demo device")
        w.tools.update(scrcpy="fake", adb="fake")
        w.storage.folder = Path(self.config.name) / "android cleanup"
        r = w.storage.recorder

        def process():
            proc = QProcess(w)
            proc.start = Mock()
            proc.terminate = Mock()
            proc.readAllStandardOutput = Mock(return_value=b"")
            return proc

        with patch.object(w, "new_process", side_effect=process), patch.object(w, "job") as job:
            w.storage.record_btn.click()
            r.path.write_bytes(b"screen")
            r.tick()
            self.assertEqual(list(w.sessions), [r.session])
            tool, args, done, _ = job.call_args.args
            self.assertEqual(tool, "adb")
            self.assertEqual(args[:3], ["-s", "demo", "shell"])
            self.assertIn("/data/local/tmp/scrcpy-server.jar", args[3])
            done(True, b"", "")
            failed = next(reversed(w.sessions))
            self.assertIsNot(failed, r.session)
            failed.readAllStandardOutput.return_value = b"Aborted\nERROR: Server connection failed"
            with patch("orbit.recorder.QTimer.singleShot") as retry:
                failed.finished.emit(1, QProcess.ExitStatus.NormalExit)
                retry.assert_called_once()
                retry.call_args.args[1]()
                mirror = next(reversed(w.sessions))
                self.assertIsNot(mirror, r.session)
                self.assertEqual(mirror.property("mirrorSerial"), "demo")
                mirror.finished.emit(0, QProcess.ExitStatus.NormalExit)
                retry.assert_called_once()
            self.assertEqual(list(w.sessions), [r.session])
            r.session.finished.emit(0, QProcess.ExitStatus.NormalExit)
            self.assertFalse(r.phase)

    def confirm_discard(self, button, accept):
        # macOS omits message box titles. Check the warning users actually see.
        r = self.window.storage.recorder
        name = r.base.name
        studio = bool(r.creator and r.creator.plan.studio)
        message, details, _, role = self.respond_to_prompt(
            button.click, "Discard", key=None if accept else Qt.Key.Key_Return
        )
        self.assertEqual(message, f"Permanently delete {name} and all its segments?")
        self.assertIn("won’t close the mirror", details)
        self.assertEqual("PC inputs and edits" in details, studio)
        self.assertEqual(role, QMessageBox.ButtonRole.DestructiveRole)

    def test_discard_confirmation_covers_all_parts_but_keeps_mirror_and_other_files(self):
        w = self.window
        self.connect(b"demo device")
        s = w.storage
        s.folder = Path(self.config.name) / "discard"
        r = s.recorder
        with patch.object(w, "launch") as launch, patch.object(w, "mirror") as mirror:
            s.record_btn.click()
            r.path.write_bytes(b"first")
            r.tick()
            self.confirm_discard(r.floating_discard, False)
            self.assertEqual(r.phase, "Recording")
            launch.return_value.terminate.assert_not_called()
            self.assertTrue(r.base.is_file())
            r.pause.click()
            launch.call_args.kwargs["on_result"](True)
            r.pause.click()
            r.path.write_bytes(b"second")
            r.tick()
            unrelated = r.base.with_suffix(".edited.mkv")
            unrelated.write_bytes(b"keep")
            self.confirm_discard(r.discard, True)
            self.assertEqual(r.phase, "Discarding…")
            self.assertTrue(r.path.is_file())
            launch.call_args.kwargs["on_result"](True)
            self.assertFalse(r.phase)
            self.assertFalse(r.toolbar.isVisible())
            self.assertTrue(s.record_btn.isEnabled())
            self.assertEqual(list(unrelated.parent.iterdir()), [unrelated])
            self.assertEqual(w.status.text(), "Recording discarded.")
            self.assertIsNone(w.result_path)
            mirror.assert_called_once()
            mirror.return_value.terminate.assert_not_called()

    def test_discard_paused_creator_removes_inputs_and_edits_but_keeps_replaced_file(self):
        w = self.window
        c = self.open_creator()
        w.storage.folder = Path(self.config.name) / "discard studio"
        r = w.storage.recorder
        w.tools["ffmpeg"] = "fake"
        c.studio.click()
        c.voice.setText("default")
        c.mic.click()
        inputs, export = Mock(), Mock()
        for proc in (inputs, export):
            proc.readAllStandardError.return_value = b""
        with (
            patch(
                "orbit.creator.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes
            ),
            patch.object(w, "launch") as launch,
            patch.object(w, "mirror"),
            patch.object(w, "new_process", side_effect=[inputs, export]),
        ):
            w.storage.record_btn.click()
            plan = c.plan
            r.path.write_bytes(b"screen")
            r.tick()
            c.check_screen()
            plan.inputs.write_bytes(b"studio")
            r.pause.click()
            inputs.finished.connect.call_args.args[0](0, QProcess.ExitStatus.NormalExit)
            launch.call_args.kwargs["on_result"](True)
            c.staged.write_bytes(b"edit")
            export.finished.connect.call_args.args[0](0, QProcess.ExitStatus.NormalExit)
            self.assertEqual(r.phase, "Paused")
            self.confirm_discard(r.discard, False)
            self.assertTrue(plan.edited.exists())
            replacement = r.path.with_name("replacement.mkv")
            replacement.write_bytes(b"mine")
            replacement.replace(r.path)
            self.confirm_discard(r.floating_discard, True)
            self.assertEqual(r.path.read_bytes(), b"mine")
            self.assertFalse(plan.edited.exists() or plan.inputs.exists())
            self.assertIsNone(c.plan)
            self.assertFalse(r.phase)
            self.assertIn("Could not discard", w.status.text())

    def test_discard_waits_for_live_input_and_does_not_start_export(self):
        w = self.window
        c = self.open_creator()
        w.storage.folder = Path(self.config.name) / "active studio"
        r = w.storage.recorder
        w.tools["ffmpeg"] = "fake"
        c.studio.click()
        c.voice.setText("default")
        c.mic.click()
        inputs = Mock()
        inputs.readAllStandardError.return_value = b""
        with (
            patch(
                "orbit.creator.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes
            ),
            patch.object(w, "launch") as launch,
            patch.object(w, "mirror"),
            patch.object(w, "new_process", return_value=inputs) as process,
        ):
            w.storage.record_btn.click()
            plan = c.plan
            r.path.write_bytes(b"screen")
            r.tick()
            c.check_screen()
            plan.inputs.write_bytes(b"studio")
            self.confirm_discard(r.floating_discard, True)
            inputs.write.assert_called_once_with(b"q\n")
            launch.call_args.kwargs["on_result"](True)
            self.assertTrue(plan.path.is_file() and plan.inputs.is_file())
            inputs.finished.connect.call_args.args[0](0, QProcess.ExitStatus.NormalExit)
            process.assert_called_once()
            self.assertFalse(r.phase)
            self.assertFalse(plan.path.exists() or plan.inputs.exists() or plan.edited.exists())

    def test_late_screen_file_after_stop_all_cannot_open_a_mirror(self):
        w = self.window
        self.connect(b"demo device")
        w.storage.folder = Path(self.config.name) / "late"
        r = w.storage.recorder
        with patch.object(w, "launch") as launch:
            w.storage.record_btn.click()
            w.stop_all()
            r.path.touch()
            r.tick()
            launch.assert_called_once()
            launch.call_args.kwargs["on_result"](False)
        self.assertFalse(r.phase)

    def test_capture_folder_error_keeps_existing_files_and_mirror(self):
        w = self.window
        self.connect(b"demo device")
        s = w.storage
        s.folder = Path(self.config.name) / "blocked"
        s.folder.mkdir()
        for name in ("Recordings", "Screenshots"):
            (s.folder / name).write_bytes(b"keep")
        with patch.object(w, "launch") as launch, patch.object(w, "job") as job:
            s.record_btn.click()
            s.shot_btn.click()
            launch.assert_not_called()
            job.assert_not_called()
        self.assertEqual(w.status.objectName(), "error")
        self.assertFalse(s.recorder.phase)
        self.assertTrue(all(p.read_bytes() == b"keep" for p in s.folder.iterdir()))

    def test_pause_resume_and_save_keep_the_same_native_mirror_process(self):
        w = self.window
        self.connect(b"demo device")
        w.tools["scrcpy"] = sys.executable
        w.storage.folder = Path(self.config.name) / "recording #1"
        recorder = w.storage.recorder
        launch = w.launch
        script = str(Path(__file__).with_name("recording_window.py").resolve())

        def start(device, name, args, **kw):
            return launch(device, name, [script, *args], **kw)

        def wait_for(phase):
            deadline = time.monotonic() + 8
            while recorder.phase != phase and time.monotonic() < deadline:
                QTest.qWait(30)
            self.assertEqual(recorder.phase, phase, w.status.text())

        with patch.object(w, "launch", side_effect=start):
            w.storage.record_btn.click()
            wait_for("Recording")
            mirror = next(p for p in w.sessions if p is not recorder.session)
            self.assertTrue(mirror.waitForStarted(3000))
            pid = mirror.processId()
            recorder.floating_pause.click()
            wait_for("Paused")
            self.assertEqual(recorder.path.read_bytes(), b"finalized")
            self.assertEqual(list(w.sessions), [mirror])
            recorder.pause.click()
            wait_for("Recording")
            self.assertEqual(set(w.sessions), {mirror, recorder.session})
            recorder.floating_stop.click()
            wait_for("")
            self.assertEqual(recorder.path.read_bytes(), b"finalized")
            self.assertEqual(list(w.sessions), [mirror])
            self.assertEqual(mirror.processId(), pid)
            mirror.kill()
            self.assertTrue(mirror.waitForFinished(3000))

    def test_recording_missing_executable_clears_the_session_and_toolbar(self):
        w = self.window
        self.connect(b"demo device")
        w.tools["scrcpy"] = str(Path(self.config.name) / "missing-scrcpy")
        w.storage.folder = Path(self.config.name)
        w.storage.record_btn.click()
        deadline = time.monotonic() + 3
        while w.sessions and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertIsNone(w.storage.recorder.session)
        self.assertFalse(w.storage.recorder.phase)
        self.assertFalse(w.storage.recorder.toolbar.isVisible())
        self.assertTrue(w.storage.record_btn.isEnabled())
        self.assertEqual(w.status.objectName(), "error")

    def test_recording_error_or_empty_file_is_never_reported_as_saved(self):
        w = self.window
        self.connect(b"demo device")
        w.storage.folder = Path(self.config.name)
        for ok in (False, True):
            with patch.object(w, "launch") as launch:
                w.storage.record_btn.click()
                r = w.storage.recorder
                r.path.touch()
                w.stop(r.session)
                launch.return_value.terminate.assert_called_once()
                launch.call_args.kwargs["on_result"](ok)
                self.assertFalse(r.phase)
                self.assertEqual(w.status.objectName(), "error")
                self.assertIsNone(w.result_path)
                self.assertTrue(w.storage.record_btn.isEnabled())

    def test_join_failure_preserves_both_clips_and_removes_partial(self):
        w = self.window
        self.connect(b"demo device")
        w.tools["ffmpeg"] = "simulated"
        w.storage.folder = Path(self.config.name)
        r = w.storage.recorder
        with (
            patch.object(w, "launch") as launch,
            patch.object(w, "mirror"),
            patch.object(w, "job") as job,
        ):
            w.storage.record_btn.click()
            for i in (1, 2):
                r.path.write_bytes(bytes([i]))
                r.tick()
                if i == 1:
                    r.pause.click()
                    launch.call_args.kwargs["on_result"](True)
                    w.controls["mute"].click()
                    r.pause.click()
                    self.assertNotIn("--no-audio", launch.call_args.args[2])
                else:
                    r.stop.click()
                    launch.call_args.kwargs["on_result"](True)
            self.assertEqual(r.phase, "Joining…")
            tmp = Path(r.staging.name)
            manifest = r.manifest
            (tmp / "partial.mkv").write_bytes(b"partial")
            job.call_args.args[2](False, b"", "disk full")
            self.assertFalse(tmp.exists() or manifest.exists())
            self.assertIn("disk full", w.status.text())
            self.assertEqual([p.read_bytes() for p in r.parts], [b"\1", b"\2"])
            self.assertTrue(w.storage.record_btn.isEnabled())

    def test_join_cancel_or_missing_ffmpeg_keeps_parts(self):
        w = self.window
        self.connect(b"demo device")
        w.storage.folder = Path(self.config.name)
        r = w.storage.recorder
        for tool in ("simulated", None):
            w.tools["ffmpeg"] = tool
            with (
                patch.object(w, "launch") as launch,
                patch.object(w, "mirror"),
                patch.object(w, "job") as job,
            ):
                w.storage.record_btn.click()
                for index in (0, 1):
                    r.path.write_bytes(b"clip")
                    r.tick()
                    r.floating_pause.click()
                    launch.call_args.kwargs["on_result"](True)
                    if not index:
                        r.pause.click()
                r.stop.click()
                if tool:
                    self.assertEqual(r.floating_cancel.text(), "Cancel join")
                    r.floating_cancel.click()
                    job.return_value.kill.assert_called_once()
                    job.call_args.args[2](False, b"", "killed")
                    self.assertIn("cancelled", w.status.text())
                else:
                    job.assert_not_called()
                    self.assertIn("separate parts", w.status.text())
                self.assertFalse(r.phase)
                self.assertEqual(len(r.parts), 2)
                self.assertTrue(all(p.read_bytes() == b"clip" for p in r.parts))
                self.assertIsNone(r.staging)

    def test_pausing_stops_local_inputs_before_scrcpy_exits(self):
        w = self.window
        c = self.open_creator()
        r = w.storage.recorder
        w.tools["ffmpeg"] = "simulated"
        c.studio.click()
        c.voice.setText("default")
        c.mic.click()
        inputs, export = Mock(), Mock()
        inputs.readAllStandardError.return_value = b""
        export.readAllStandardError.return_value = b""
        with (
            patch(
                "orbit.creator.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes
            ),
            patch.object(w, "launch") as launch,
            patch.object(w, "mirror"),
            patch.object(w, "new_process", side_effect=[inputs, export]),
        ):
            w.storage.record_btn.click()
            r.path.write_bytes(b"screen")
            r.tick()
            c.check_screen()
            r.pause.click()
            inputs.write.assert_called_once_with(b"q\n")
            inputs.finished.connect.call_args.args[0](0, QProcess.ExitStatus.NormalExit)
            self.assertIsNone(c.worker)
            self.assertFalse(c.failed)
            self.assertFalse(c.exporting)
            launch.call_args.kwargs["on_result"](True)
            self.assertTrue(c.exporting)
            self.assertTrue(r.floating_cancel.isEnabled())
            r.floating_cancel.click()
            export.kill.assert_called_once()
            export.finished.connect.call_args.args[0](1, QProcess.ExitStatus.CrashExit)
            self.assertIsNone(c.plan)
            self.assertFalse(c.mic.isChecked())
            self.assertFalse(r.phase)
            self.assertEqual(w.result_path.read_bytes(), b"screen")

    def test_busy_wireless_controls_recover_and_empty_disconnect_has_feedback(self):
        w = self.window
        self.connect(b"demo device")
        w.host.setText("192.168.1.9")
        w.port.setText("34445")
        with patch.object(w, "job") as job:
            w.connect_btn.click()
            w.connect_btn.click()
            w.disconnect_btn.click()
            job.assert_called_once()
            self.assertFalse(w.disconnect_btn.isEnabled())
            job.call_args.args[2](False, b"", "timed out")
            self.assertTrue(w.connect_btn.isEnabled())
            self.assertEqual(w.status.text(), "timed out")
            w.disconnect_btn.click()
            self.assertFalse(w.connect_btn.isEnabled())
            job.call_args.args[2](True, b"", "")
            job.call_args.args[2](True, b"demo device", "")
            self.assertIn("Disconnected", w.status.text())
            self.assertTrue(w.disconnect_btn.isEnabled())

    def test_setup_and_capture_paths_dispatch_to_the_current_destination(self):
        w = self.window
        root = Path(self.config.name)
        destination = root / "Folder & 'one'"
        with (
            patch("orbit.storage.QFileDialog.getExistingDirectory", return_value=str(destination)),
            patch.object(w.storage, "reveal") as show,
        ):
            w.storage.change_btn.click()
            self.assertIn("&amp;", w.storage.location.text())
            self.assertIn("&#x27;one&#x27;", w.storage.location.text())
            w.storage.location.linkActivated.emit("show")
            show.assert_called_once_with(destination)
            for link, folder in (
                (w.storage.screenshots, "Screenshots"),
                (w.storage.recordings, "Recordings"),
            ):
                link.linkActivated.emit("show")
                show.assert_called_with(destination / folder)
                self.assertTrue((destination / folder).is_dir())
                self.assertIn(str(destination / folder), link.toolTip())
            w.tools["adb"] = str(root / "adb")
            w.show_path("adb")
            w.paths["adb"].linkActivated.emit("show")
            show.assert_called_with(w.tools["adb"])

    def test_slow_command_reports_timeout_and_finishes_once(self):
        w = self.window
        done = Mock()
        proc = w.job(sys.executable, ["-c", "import time; time.sleep(15)"], done, timeout=100)
        deadline = time.monotonic() + 4
        while proc in w.jobs and time.monotonic() < deadline:
            QTest.qWait(20)
        done.assert_called_once()
        self.assertFalse(done.call_args.args[0])
        self.assertIn("timed out", done.call_args.args[2])

    def test_file_manager_uses_encoded_absolute_path_and_never_runs_a_download(self):
        w = self.window
        s = w.storage
        s.folder = Path(self.config.name) / "folder #1 ü"
        with (
            patch("orbit.storage.sys.platform", "linux"),
            patch(
                "orbit.storage.shutil.which",
                side_effect=lambda name: "/bin/gdbus" if name == "gdbus" else None,
            ),
            patch.object(w, "job") as job,
            patch("orbit.storage.QDesktopServices.openUrl", return_value=False) as fallback,
        ):
            s.open_folder()
            s.open_folder()
            job.assert_called_once()
            self.assertIn("org.freedesktop.FileManager1.ShowFolders", job.call_args.args[1])
            job.call_args.args[2](True, b"()", "")
            target = s.folder / "x 'quoted' #1.exe"
            target.touch()
            w.say("Downloaded", path=target)
            w.reveal_btn.click()
            args = job.call_args.args[1]
            self.assertIn("org.freedesktop.FileManager1.ShowItems", args)
            self.assertEqual(args[-2], f'["{target.as_uri()}"]')
            job.call_args.args[2](False, b"", "unavailable")
            fallback.assert_called_once_with(QUrl.fromLocalFile(str(s.folder)))
            self.assertEqual(w.status.objectName(), "error")
            target.unlink()
            s.reveal(target)
            self.assertIn("No longer available", w.status.text())
            self.assertEqual(job.call_count, 2)

    def test_finder_selects_the_file_and_falls_back_to_its_parent(self):
        w = self.window
        path = Path(self.config.name) / "Screenshot, #1 'ü'.png"
        path.touch()
        with (
            patch("orbit.storage.sys.platform", "darwin"),
            patch.object(w, "job") as job,
            patch("orbit.storage.QDesktopServices.openUrl", return_value=True) as fallback,
        ):
            w.storage.reveal(path)
            self.assertEqual(job.call_args.args[:2], ("/usr/bin/open", ["-R", str(path)]))
            job.call_args.args[2](True, b"", "")
            self.assertIn(path.name, w.status.text())
            fallback.assert_not_called()
            w.storage.reveal(path)
            job.call_args.args[2](False, b"", "Failed")
            fallback.assert_called_once_with(QUrl.fromLocalFile(str(path.parent)))
            self.assertFalse(w.storage.opening)

    def test_explorer_selection_runs_once_and_only_opens_parent_on_failure(self):
        w = self.window
        path = Path(self.config.name) / "File, #1 'ü'.exe"
        path.touch()
        with (
            patch("orbit.storage.sys.platform", "win32"),
            patch("orbit.storage.select_in_explorer", side_effect=[True, OSError()]) as select,
            patch("orbit.storage.QDesktopServices.openUrl", return_value=True) as fallback,
        ):
            w.storage.reveal(path)
            w.storage.reveal(path)
            self.assertTrue(w.storage.local_jobs.waitForDone(5000))
            self.app.processEvents()
            select.assert_called_once_with(path)
            self.assertIn(path.name, w.status.text())
            fallback.assert_not_called()
            w.storage.reveal(path)
            self.assertTrue(w.storage.local_jobs.waitForDone(5000))
            self.app.processEvents()
            self.assertFalse(w.storage.opening)
            fallback.assert_called_once_with(QUrl.fromLocalFile(str(path.parent)))

    @unittest.skipUnless(os.name == "nt", "requires Windows shell APIs")
    def test_windows_shell_resolves_real_file_before_requesting_selection(self):
        import ctypes

        from orbit.storage import select_in_explorer

        path = Path(self.config.name) / "Demo, #1 ü.txt"
        path.touch()
        with patch.object(
            ctypes.windll.shell32, "SHOpenFolderAndSelectItems", return_value=0
        ) as show:
            self.assertTrue(select_in_explorer(path))
            show.assert_called_once()
            self.assertTrue(show.call_args.args[0].value)
            self.assertEqual(show.call_args.args[1:], (0, None, 0))

    def test_activity_keeps_original_destination_across_navigation_and_new_status(self):
        w = self.window
        self.connect(b"demo device")
        target = Path(self.config.name) / "saved.png"
        w.say("Saved image", path=target)
        w.go("Setup")
        w.software.click()
        self.assertIn("decoding", w.status.text())
        self.assertTrue(w.reveal_btn.isHidden())

        def select_file():
            box = self.app.activeModalWidget()
            items = box.findChild(QListWidget)
            items.setCurrentRow(1)
            next(b for b in box.findChildren(QPushButton) if b.text() == "Show in folder").click()
            box.reject()

        with patch.object(w.storage, "reveal") as reveal:
            QTimer.singleShot(0, select_file)
            w.show_activity()
            reveal.assert_called_once_with(target)
        for i in range(75):
            w.say(f"Status {i}")
        self.assertEqual(len(w.activity), 60)

    def test_refresh_reload_and_preview_have_pending_and_finished_feedback(self):
        w = self.window
        self.connect(b"demo device")
        with patch.object(w, "job") as job:
            w.refresh_btn.click()
            w.refresh_btn.click()
            job.assert_called_once()
            self.assertIn("Refreshing", w.status.text())
            job.call_args.args[2](True, b"demo device", "")
            self.assertIn("1 ready", w.status.text())
            self.assertTrue(w.refresh_btn.isEnabled())
            w.go("Apps")
            self.assertFalse(w.apps.reload.isEnabled())
            job.call_args.args[2](True, b"* Clock org.clock", "")
            self.assertTrue(w.apps.reload.isEnabled())
            self.assertIn("Loaded 1", w.status.text())
            w.go("Files")
            self.assertFalse(w.storage.reload_btn.isEnabled())
            job.call_args.args[2](False, b"", "Access denied")
            self.assertTrue(w.storage.reload_btn.isEnabled())
            self.assertEqual(w.status.text(), "Access denied")
            w.go("Widgets")
            w.widgets.preview_btn.click()
            self.assertFalse(w.widgets.preview_btn.isEnabled())
            job.call_args.args[2](False, b"", "offline")
            self.assertTrue(w.widgets.preview_btn.isEnabled())
            self.assertIn("unavailable", w.widgets.details.text())
            self.assertEqual(w.status.text(), "offline")

    @unittest.skipUnless(os.getenv("ORBIT_TEST_MEDIA"), "requires FFmpeg")
    def test_pause_resume_real_mkv_mp4_stream_copy_in_special_folder(self):
        import imageio_ffmpeg

        w = self.window
        self.connect(b"demo device")
        s = w.storage
        r = s.recorder
        s.folder = Path(self.config.name) / "Phone #1 'ü'"
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        w.tools["ffmpeg"] = os.environ.get("ORBIT_REPLAY_TEST_BINARY") or ffmpeg
        for mode in (0, 1):
            s.mode.setCurrentIndex(mode)
            if mode:
                s.creator.format.setCurrentText("MP4")
                s.creator.preview.click()
            with patch.object(w, "launch") as launch, patch.object(w, "mirror") as preview:
                s.record_btn.click()
                for i, color in enumerate(("red", "blue")):
                    subprocess.run(
                        [
                            ffmpeg,
                            "-v",
                            "error",
                            "-f",
                            "lavfi",
                            "-i",
                            f"color=c={color}:s=160x120:r=10:d=1",
                            "-f",
                            "lavfi",
                            "-i",
                            "sine=frequency=600:duration=1",
                            "-c:v",
                            "libx264",
                            "-c:a",
                            "aac" if mode else "libopus",
                            str(r.path),
                        ],
                        check=True,
                        timeout=15,
                    )
                    r.tick()
                    (r.pause if not i else r.stop).click()
                    launch.call_args.kwargs["on_result"](True)
                    if not i:
                        self.assertEqual(r.phase, "Paused")
                        r.floating_pause.click()
                deadline = time.monotonic() + 10
                while r.phase and time.monotonic() < deadline:
                    QTest.qWait(30)
                self.assertFalse(r.phase, w.status.text())
                self.assertEqual(preview.call_count, 0 if mode else 1)
                name = "orbit-recording-0002.mp4" if mode else "orbit-recording-0001.mkv"
                self.assertEqual(w.result_path, s.folder / "Recordings" / name)
                self.assertEqual(
                    [p.name for p in r.parts],
                    [name.replace(".", "-part001."), name.replace(".", "-part002.")],
                )
                self.assertTrue(all(p.is_file() for p in r.parts))
                reader = imageio_ffmpeg.read_frames(str(w.result_path))
                try:
                    info = next(reader)
                    self.assertAlmostEqual(info["duration"], 2, delta=0.2)
                    self.assertTrue(info["audio_codec"])
                    self.assertGreater(next(reader)[0], 200)
                    for _ in range(14):
                        next(reader)
                    self.assertGreater(next(reader)[2], 200)
                finally:
                    reader.close()

    def test_setup_path(self):
        import sys

        w = self.window
        with patch("orbit.ui.QFileDialog.getOpenFileName", return_value=(sys.executable, "")):
            w.pick_tool("ffmpeg")
        self.assertEqual(w.tools["ffmpeg"], sys.executable)
        self.assertEqual(w.settings.value("tools/ffmpeg"), sys.executable)

    @unittest.skipUnless(
        os.getenv("ORBIT_TEST_MEDIA"), "Set ORBIT_TEST_MEDIA=1 with imageio-ffmpeg installed"
    )
    def test_replay_end_to_end(self):
        """Feed a synthetic recording through the native pipe until the ring has wrapped."""
        import imageio_ffmpeg

        w = self.window
        self.connect(b"demo device")
        r = w.replay
        w.tools["ffmpeg"] = (
            os.environ.get("ORBIT_REPLAY_TEST_BINARY") or imageio_ffmpeg.get_ffmpeg_exe()
        )
        w.storage.folder = Path(self.config.name)
        r.duration.setCurrentIndex(2)

        def send_video(device, title, flags, ended):
            pipe = next(
                arg.removeprefix("--record=") for arg in flags if arg.startswith("--record=")
            )
            return subprocess.Popen(
                [
                    imageio_ffmpeg.get_ffmpeg_exe(),
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=s=160x120:r=5:d=156",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-g",
                    "5",
                    "-bf",
                    "0",
                    "-f",
                    "matroska",
                    pipe,
                ]
            )

        def until(predicate):
            deadline = time.monotonic() + 25
            while not predicate() and time.monotonic() < deadline:
                QTest.qWait(30)
            self.assertTrue(predicate(), r.indicator.text() + " " + w.status.text())

        with patch.object(w, "launch", side_effect=send_video):
            r.start(w.device)
            until(lambda: r.process is not None)
        source = r.process
        self.assertIsNotNone(source, w.status.text())
        tmp = Path(r.folder.name)
        try:
            until(lambda: source.poll() is not None)
            self.assertEqual(source.returncode, 0)
            # The synthetic source can finish while FFmpeg is still wrapping
            # the ring and rewriting index.csv. Inspect a finalized snapshot.
            until(lambda: r.writer.state() == QProcess.ProcessState.NotRunning)
            self.assertEqual(r.writer.exitCode(), 0, r.indicator.text())
            duration = r.read()[1]
            self.assertGreaterEqual(duration, 119)
            self.assertLessEqual(len(list(tmp.glob("part*.mkv"))), 68)
            self.assertLess(duration, 124)
            for index, length in enumerate((30, 60, 120)):
                r.duration.setCurrentIndex(index)
                r.progress()
                before = set(w.storage.folder.glob("Recordings/orbit-replay-*.mkv"))
                r.save.click()
                until(lambda: not r.exporting)
                clips = set(w.storage.folder.glob("Recordings/orbit-replay-*.mkv")) - before
                self.assertEqual(len(clips), 1, w.status.text())
                reader = imageio_ffmpeg.read_frames(str(clips.pop()))
                try:
                    meta = next(reader)
                    self.assertTrue(length - 2 <= meta["duration"] <= length + 4, meta)
                    self.assertEqual(len(next(reader)), 160 * 120 * 3)
                finally:
                    reader.close()
        finally:
            if source.poll() is None:
                source.kill()
            source.wait(timeout=5)
            r.ended()
            self.assertTrue(w.storage.local_jobs.waitForDone(5000))
        self.assertFalse(tmp.exists())

    def test_wireless(self):
        w = self.window
        w.host.setText("10.0.0.1")
        w.pair_port.setText("12345")
        w.code.setText("000000")
        with patch.object(w, "job") as job:
            w.pair()
            self.assertEqual(job.call_args.args[1], ["pair", "10.0.0.1:12345"])
            self.assertEqual(w.code.text(), "")
            w.port.setText("33221")
            w.remember.setChecked(True)
            w.connect_wifi()
            job.call_args.args[2](True, b"connected to 10.0.0.1:33221", "")
            self.assertEqual(w.saved, "10.0.0.1:33221")
            w.disconnect_wifi()
            self.assertFalse(w.saved)
