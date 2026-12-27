import unittest

from orbit.replay import segments
from orbit.widgets import crop_spec


class ReplayTests(unittest.TestCase):
    def test_crop(self):
        self.assertEqual(crop_spec(9, 20, 111, 100, False), "110:100:10:20")
        self.assertEqual(crop_spec(9, 20, 111, 100, True), "100:110:20:10")
        for bad in [(2, 0, 10, 20), (-1, 1, 100, 100), (1, 1, 64, 64)]:
            with self.assertRaises(ValueError):
                crop_spec(*bad, False)

    def test_wrapped_manifest(self):
        data = "part066.mkv,132,134\npart067.mkv,134,136\npart000.mkv,136,138\npart001."
        self.assertEqual(segments(data, 4), (["part067.mkv", "part000.mkv"], 4))
        self.assertEqual(segments(data, 30)[1], 6)
        self.assertEqual(
            segments("part001.mkv,10,12\n../part001.mkv,12,14\nbad", 30), (["part001.mkv"], 2)
        )
        self.assertEqual(segments("", 30), ([], 0))
        self.assertEqual(
            segments("part000.mkv,0,2\npart001.mkv,2,inf\npart002.mkv,4,3\n", 30),
            (["part000.mkv"], 2),
        )
