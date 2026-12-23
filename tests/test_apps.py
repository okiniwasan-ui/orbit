import unittest

from orbit.apps import parse_apps, shortcut


class AppTests(unittest.TestCase):
    def test_parser(self):
        data = (
            "INFO: list of apps\n * Settings      com.android.settings\n - Long app name\n"
            + " " * 34
            + "app.some.example\n - Unusable     bad name!\n"
        )
        self.assertEqual(
            parse_apps(data),
            {"com.android.settings": "Settings", "app.some.example": "Long app name"},
        )

    def test_shortcut(self):
        for osname, extension in (("linux", ".desktop"), ("win32", ".cmd"), ("darwin", ".command")):
            ext, body = shortcut("10.0.0.1:34567", "org.demo", osname)
            self.assertEqual(ext, extension)
            self.assertIn("--start-app=org.demo", body)
        for device, pkg in (("a b", "org.demo"), ("phone", "org.app\nextra"), ("x", "-option")):
            with self.assertRaises(ValueError):
                shortcut(device, pkg, "linux")

    def test_packaged_shortcuts(self):
        for system, path in [
            ("linux", "/opt/Orbit client/Orbit"),
            ("win32", r"C:\Orbit app\Orbit.exe"),
            ("darwin", "/Applications/Orbit.app/Contents/MacOS/Orbit"),
        ]:
            _, body = shortcut("192.168.1.10:44368", "org.demo", system, path)
            self.assertIn(path, body)
            self.assertIn("--launch-app 192.168.1.10:44368 org.demo", body)
            self.assertNotIn("scrcpy ", body)
