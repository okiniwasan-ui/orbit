import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orbit.core import Device, binary, endpoint, external_environment, mirror_args, parse_devices


class CoreTests(unittest.TestCase):
    def test_bundled_tools_without_path(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "executable", str(Path(folder) / "Orbit")),
            patch.dict(os.environ, {"PATH": "", "ORBIT_ADB": "", "ORBIT_SCRCPY": ""}),
        ):
            tools = Path(folder).resolve() / "tools"
            tools.mkdir()
            for name in ("adb", "scrcpy"):
                file = tools / (name + ".exe" if os.name == "nt" else name)
                file.touch()
                file.chmod(0o755)
                self.assertEqual(binary(name), str(file))
                self.assertEqual(binary(name, "/missing/previous-choice"), str(file))
            env = external_environment({key: binary(key) for key in ("adb", "scrcpy")})
            self.assertEqual(env["ADB"], binary("adb"))
            self.assertEqual(env["SCRCPY_SERVER_PATH"], str(tools / "scrcpy-server"))

    def test_endpoint(self):
        self.assertEqual(endpoint("192.168.0.22", "12345"), "192.168.0.22:12345")
        for host, port in [
            ("bad", "1234"),
            ("10.1.1.1", "0"),
            ("10.1.1.1", "66000"),
            ("1.2.3.4", "1234"),
        ]:
            with self.assertRaises(ValueError):
                endpoint(host, port)

    def test_states(self):
        data = "List of devices attached\n* daemon started *\nab device product:x model:Pixel_8\nc offline\n3 unauthorized\n"
        devices = parse_devices(data)
        self.assertEqual(devices[0], Device("ab", "device", "Pixel 8"))
        self.assertEqual([d.ready for d in devices], [True, False, False])

    def test_settings(self):
        args = mirror_args(
            Device("usb test", "device", "Demo"),
            {"size": None, "top": True, "mute": False, "fps": "60"},
        )
        self.assertEqual(
            args,
            ["--serial=usb test", "--window-title=Orbit · Demo", "--max-fps=60", "--always-on-top"],
        )
