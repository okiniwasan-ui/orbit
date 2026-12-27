import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event, get_ident
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QBuffer, QIODevice, QPoint, QPointF, QProcess, QSettings, Qt
from PyQt6.QtGui import QImage, QWheelEvent
from PyQt6.QtTest import QTest

from orbit.storage import save_screenshot
from orbit.ui import Orbit, application


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()
        cls.config = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.config.cleanup()

    def setUp(self):
        settings = QSettings(self.config.name + "/prefs.ini", QSettings.Format.IniFormat)
        settings.clear()
        with (
            patch("orbit.ui.QSettings", return_value=settings),
            patch("orbit.ui.binary", return_value=None),
        ):
            self.window = Orbit()
        self.window.timer.stop()
        self.addCleanup(self.window.close)

    def connect(self, data):
        def fake(tool, args, done, *a, **kw):
            done(True, data, b"")

        with patch.object(self.window, "job", side_effect=fake):
            self.window.refresh()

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
                self.assertTrue(storage.screenshots.waitForDone(5000))
        self.app.processEvents()
        self.assertFalse(storage.shot_btn.isEnabled())
        self.assertTrue(w.status.text().startswith("Saved "))
        target = Path(self.config.name) / "captures" / w.status.text()[6:]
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
                self.assertTrue(storage.screenshots.waitForDone(5000))
                self.app.processEvents()
                self.assertTrue(storage.shot_btn.isEnabled())
                self.assertEqual(storage.shot_btn.text(), "Screenshot")
                self.assertEqual(w.status.text(), error or "Could not save the screenshot.")
                self.assertEqual(list(storage.folder.iterdir()), [])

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

    def test_file_actions_only_enable_when_ready(self):
        self.connect(b"a device")
        w = self.window
        files = w.storage
        with patch.object(w, "job") as job:
            files.reload(w.device)
            self.assertFalse(files.upload_btn.isEnabled())
            job.call_args.args[2](True, b"dPictures\0fnote.txt\0", "")
            self.assertTrue(files.upload_btn.isEnabled())
            files.items.setCurrentRow(0)
            self.assertFalse(files.download_btn.isEnabled())
            files.items.setCurrentRow(1)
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
        view.addItems([str(i) for i in range(300)])
        self.app.processEvents()
        motion = w.storage.scroll.motion

        def wheel(y, pixel=0):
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
            self.app.sendEvent(view.viewport(), event)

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
        self.assertEqual(w.storage.items.count(), 0)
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
            self.assertIn("--no-video-playback", args)
            self.assertTrue(args[-1].endswith(".mp4"))
            self.assertIsNone(creator.worker)
            self.assertFalse(w.storage.record_btn.isEnabled())
            w.go("Mirror")
            self.connect(b"other device")
            self.assertFalse(w.storage.record_btn.isEnabled())
            self.assertEqual(w.options()["rate"], "8M")
            creator.plan.path.write_bytes(b"demo")
            launch.call_args.kwargs["on_result"](True)
        self.assertIsNone(creator.plan)
        self.assertTrue(w.storage.record_btn.isEnabled())
        self.assertTrue(w.status.text().startswith("Saved"))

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
        self.assertTrue(c.make_plan().mix)
        c.mic.click()
        self.assertFalse(c.mix.isChecked())
        c.mic.click()
        self.assertFalse(c.make_plan().mix)
        c.mix.click()
        with patch(
            "orbit.creator.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes
        ) as prompt:
            w.storage.record_btn.click()
        self.assertIn("default", prompt.call_args.args[2])
        self.assertIsNone(c.plan)  # Simulated scrcpy startup failure.
        self.assertFalse(c.mix.isChecked())
        c.mic.click()
        self.assertFalse(c.make_plan().mix)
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
            r.export()
            until(lambda: not r.exporting)
            clip = next(w.storage.folder.glob("*-replay.mkv"))
            reader = imageio_ffmpeg.read_frames(str(clip))
            try:
                meta = next(reader)
                self.assertTrue(118 <= meta["duration"] <= 124, meta)
                self.assertEqual(len(next(reader)), 160 * 120 * 3)
            finally:
                reader.close()
        finally:
            if source.poll() is None:
                source.kill()
            source.wait(timeout=5)
            r.ended()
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
