import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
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
