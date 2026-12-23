import unittest

from orbit.core import Device, parse_devices, mirror_args


class CoreTests(unittest.TestCase):
    def test_states(self):
        data = "List of devices attached\n* daemon started *\nab device product:x model:Pixel_8\nc offline\n3 unauthorized\n"
        devices = parse_devices(data)
        self.assertEqual(devices[0],Device("ab","device","Pixel 8"))
        self.assertEqual([d.ready for d in devices],[True,False,False])

    def test_settings(self):
        args = mirror_args(Device("usb test","device","Demo"),{"size":None,"top":True,"mute":False,"fps":"60"})
        self.assertEqual(args,["--serial=usb test","--window-title=Orbit · Demo","--max-fps=60","--always-on-top"])
