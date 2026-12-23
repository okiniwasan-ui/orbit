import unittest
from pathlib import PurePosixPath

from orbit.storage import ROOT, listing_command, parse_listing


class StorageTests(unittest.TestCase):
    def test_listing(self):
        self.assertEqual(
            parse_listing(b"fphoto 1.jpg\0dPictures\0d..\0f/a\0fnew\nline\0"),
            [(True, "Pictures"), (False, "new\nline"), (False, "photo 1.jpg")],
        )

    def test_directory(self):
        self.assertTrue(listing_command(ROOT / "my notes").startswith("cd '/sdcard/my notes' &&"))
        for invalid in (ROOT / "..", PurePosixPath("/")):
            with self.assertRaises(ValueError):
                listing_command(invalid)
