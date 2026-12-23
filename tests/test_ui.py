import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtTest import QTest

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
        self.assertEqual(w.apps.items.count(), 0)
        self.assertFalse(w.storage.loaded)

    def test_retry_only_when_missing(self):
        w = self.window
        w.saved = "10.0.0.2:33221"
        with patch.object(w, "connect_wifi") as connect:
            self.connect(b"10.0.0.2:33221 device")
            connect.assert_not_called()
            self.connect(b"")
            connect.assert_called_once_with(True)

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
            until(lambda: r.read()[1] >= 119)
            self.assertLessEqual(len(list(tmp.glob("part*.mkv"))), 68)
            self.assertLess(r.read()[1], 124)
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
