import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from orbit.core import Device
from orbit.recording import ENCODERS, Recording


class RecordingTests(unittest.TestCase):
    def test_native_unlimited_direct_stream_and_preview_safety(self):
        device = Device("test", "device", "Test")
        mirror = {
            "rate": "8M",
            "size": "1920",
            "fps": "60",
            "codec": "h265",
            "screen": True,
            "pad": True,
        }
        plan = Recording(Path("game.mp4"), 120, 0, 0, preview=False, phone_sound=True)
        args = plan.screen_args(device, mirror)
        self.assertFalse(plan.studio)
        self.assertEqual(
            args[2:],
            [
                "--video-bit-rate=120M",
                "--video-codec=h265",
                "--no-control",
                "--no-video-playback",
                "--audio-dup",
                "--no-audio-playback",
                "--audio-codec=aac",
                "--no-downsize-on-error",
                "--record=game.mp4",
            ],
        )
        self.assertEqual(mirror["fps"], "60")
        muted = plan.screen_args(device, dict(mirror, mute=True))
        self.assertIn("--no-audio", muted)
        self.assertNotIn("--audio-codec=aac", muted)
        self.assertNotIn("--audio-dup", muted)

    def test_quality_limits_and_hardware_encoder_selection(self):
        path = Path("game.mkv")
        for rate, size in [(0, 0), (121, 0), (40, 1), (40, 9000)]:
            with self.assertRaises(ValueError):
                Recording(path, rate, size, 60)
        for encoder in ENCODERS.values():
            plan = Recording(path, 48, 2400, 90, encoder=encoder)
            args = plan.export_args()
            self.assertEqual(args[args.index("-c:v") + 1], encoder)
            self.assertIn("-n", args)
            self.assertNotEqual(args[-1], str(path))
        with self.assertRaises(ValueError):
            Recording(path, 40, 0, 60, camera="cam")

    def test_local_input_arguments_and_wrong_device_rejection(self):
        def plan(camera, mic="PC mic"):
            return Recording(Path("game.mp4"), 40, 0, 60, mic=mic, camera=camera, encoder="libx264")

        self.assertIn("video=HD Camera:audio=PC mic", plan("HD Camera").input_args("win32"))
        self.assertIn("HD Camera:PC mic", plan("HD Camera").input_args("darwin"))
        linux = plan("/dev/video2", "default").input_args("linux")
        self.assertIn("1:a:0", linux)
        self.assertIn("0:v:0", linux)
        for platform, camera in [
            ("linux", "/tmp/path"),
            ("win32", "cam:audio=other"),
            ("darwin", "Capture screen 0"),
            ("darwin", "1"),
        ]:
            with self.assertRaises(ValueError):
                plan(camera).input_args(platform)

    @unittest.skipUnless(os.getenv("ORBIT_TEST_MEDIA"), "Requires the full test FFmpeg")
    def test_mix_separate_tracks_original_video_and_webcam_overlay(self):
        import imageio_ffmpeg

        def ff(*args):
            return subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", *args],
                capture_output=True,
                check=True,
                timeout=30,
            ).stdout

        def pixels(path):
            return ff(
                "-i",
                str(path),
                "-map",
                "0:v:0",
                "-frames:v",
                "1",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "-",
            )

        with tempfile.TemporaryDirectory() as root:
            for ext in (".mkv", ".mp4"):
                with self.subTest(ext=ext):
                    path = Path(root) / ("game test" + ext)
                    plan = Recording(path, 25, 0, 60, mic="test", mix=True)
                    for file, color, freq in [(path, "blue", 440), (plan.inputs, "red", 880)]:
                        ff(
                            "-f",
                            "lavfi",
                            "-i",
                            f"color=c={color}:s=640x360:r=60:d=1",
                            "-f",
                            "lavfi",
                            "-i",
                            f"sine=f={freq}:d=1",
                            "-c:v",
                            "libx264",
                            "-preset",
                            "ultrafast",
                            "-c:a",
                            "aac",
                            str(file),
                        )
                    original = path.read_bytes()
                    ff(*plan.export_args(0.1))
                    self.assertEqual(pixels(path), pixels(plan.edited))
                    for i in range(3):
                        audio = ff("-i", str(plan.edited), "-map", f"0:a:{i}", "-f", "s16le", "-")
                        self.assertTrue(any(audio))
                    plan.edited.unlink()
                    overlay = Recording(
                        path, 25, 0, 60, mic="test", camera="test", mix=True, encoder="libx264"
                    )
                    ff(*overlay.export_args())
                    frame = pixels(overlay.edited)
                    self.assertEqual(len(frame), 640 * 360 * 3)
                    self.assertGreater(frame[2], 200)
                    self.assertGreater(frame[(270 * 640 + 500) * 3], 200)
                    self.assertEqual(path.read_bytes(), original)
