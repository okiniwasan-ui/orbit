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

    def test_shortcut_adb_is_one_literal_value(self):
        adb = "/My tools/100% & $adb"
        for platform, expected in (
            ("linux", r'Exec=/usr/bin/env "ADB=/My tools/100%% & \\$adb" scrcpy '),
            ("win32", 'set "ADB=/My tools/100%% & $adb"\r\nscrcpy '),
            ("darwin", "export ADB='/My tools/100% & $adb'\nexec scrcpy "),
        ):
            with self.subTest(platform=platform):
                _, body = shortcut("phone", "org.demo", platform, adb=adb)
                self.assertIn(expected, body)
                with self.assertRaises(ValueError):
                    shortcut("phone", "org.demo", platform, adb="bad\npath")
        with self.assertRaises(ValueError):
            shortcut("phone", "org.demo", "win32", adb='bad"path')

    def test_packaged_shortcuts(self):
        for system, path in [
            ("linux", "/opt/Orbit client/Orbit"),
            ("win32", r"C:\Orbit app\Orbit.exe"),
            ("darwin", "/Applications/Orbit.app/Contents/MacOS/Orbit"),
        ]:
            _, body = shortcut("192.168.1.10:44368", "org.demo", system, path, adb="/old/adb")
            self.assertNotIn("/old/adb", body)
            self.assertIn(path, body)
            self.assertIn("--launch-app 192.168.1.10:44368 org.demo", body)
            self.assertNotIn("scrcpy ", body)
