import errno
import subprocess
import unittest
from pathlib import Path
from unittest.mock import call, patch

from tools.package import detach_image


class MacImageTests(unittest.TestCase):
    def test_busy_image_retries_normal_detach_on_the_same_mount(self):
        mount = Path("build/mounted-image")
        busy = subprocess.CalledProcessError(errno.EBUSY, "hdiutil")
        with (
            patch("tools.package.subprocess.run", side_effect=[busy, None]) as run,
            patch("tools.package.time.sleep") as sleep,
        ):
            detach_image(mount)
        sleep.assert_called_once_with(1)
        self.assertEqual(
            run.call_args_list, [call(["hdiutil", "detach", mount], check=True, timeout=60)] * 2
        )

    def test_persistent_busy_and_other_errors_still_fail_packaging(self):
        for code, attempts in ((errno.EBUSY, 4), (errno.EPERM, 1)):
            error = subprocess.CalledProcessError(code, "hdiutil")
            with (
                self.subTest(code=code),
                patch("tools.package.subprocess.run", side_effect=error) as run,
                patch("tools.package.time.sleep") as sleep,
            ):
                with self.assertRaises(subprocess.CalledProcessError) as caught:
                    detach_image(Path("build/mounted-image"))
                self.assertIs(caught.exception, error)
                self.assertEqual(run.call_count, attempts)
                self.assertEqual(sleep.call_count, attempts - 1)
