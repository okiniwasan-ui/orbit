import tempfile
import unittest
from pathlib import Path, PurePosixPath

from orbit.media import reserve_capture
from orbit.storage import ROOT, listing_command, parse_listing


class StorageTests(unittest.TestCase):
    def test_media_numbers_per_folder_and_type_include_edits_and_active_captures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Orbit #1"
            video, lock = reserve_capture(root, "recording", ".mkv")
            self.assertEqual(video, root / "Recordings/orbit-recording-0001.mkv")
            second, other = reserve_capture(root, "recording", ".mp4")
            self.assertEqual(second.name, "orbit-recording-0002.mp4")
            video.write_bytes(b"original")
            second.touch()
            other.unlock()
            lock.unlock()
            shot, lock = reserve_capture(root, "screenshot", ".png")
            self.assertEqual(shot, root / "Screenshots/orbit-screenshot-0001.png")
            shot.touch()
            lock.unlock()
            path, lock = reserve_capture(root, "screenshot", ".png")
            self.assertEqual(path.name, "orbit-screenshot-0002.png")
            lock.unlock()
            path, lock = reserve_capture(root, "recording", ".mkv")
            self.assertEqual(path.name, "orbit-recording-0003.mkv")
            lock.unlock()
            (video.parent / "orbit-recording-9999-part002.edited.mp4").touch()
            path, lock = reserve_capture(root, "recording", ".mkv")
            self.assertEqual(path.name, "orbit-recording-10000.mkv")
            lock.unlock()
            self.assertEqual(video.read_bytes(), b"original")
            path, lock = reserve_capture(root / "Other", "recording", ".mp4")
            self.assertEqual(path.name, "orbit-recording-0001.mp4")
            lock.unlock()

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
