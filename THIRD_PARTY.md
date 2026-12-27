# Runtime and build dependencies

Orbit is distributed under [GPL-3.0-only](LICENSE). Source and build scripts for each release are available in [the matching Git tag](https://github.com/okiniwasan-ui/orbit/tags). The Python wheel depends on PyQt6. Desktop archives include a Python interpreter, PyQt6, the Qt modules used by Orbit, and the PyInstaller bootloader. See `licenses/` inside the archive for dependency notices and versions.

| Component | License / source |
| --- | --- |
| CPython | [PSF License and additional notices](https://docs.python.org/3/license.html) · [source releases](https://www.python.org/downloads/source/) |
| PyQt6 | [GPL v3, Riverbank Computing](https://www.riverbankcomputing.com/software/pyqt/license) · [source package](https://pypi.org/project/PyQt6/6.11.0/#files) |
| PyQt6-sip | [SIP runtime source and license](https://pypi.org/project/PyQt6-sip/13.13.2/#files) |
| Qt 6 | [Qt open-source licenses](https://doc.qt.io/qt-6/licensing.html) · [Qt 6.11.2 source archives](https://download.qt.io/archive/qt/6.11/6.11.2/submodules/) · [third-party notices](https://doc.qt.io/qt-6/licenses-used-in-qt.html) |
| PyInstaller | [GPL with bootloader exception and Apache-2.0 components](https://pyinstaller.org/en/stable/license.html) · [source](https://github.com/pyinstaller/pyinstaller/tree/v6.22.3) |

Orbit loads the included Qt libraries dynamically. You may replace or rebuild them under the applicable licenses. Platform-specific system libraries remain under their original licenses.

## Included tools

Desktop packages contain independent executables. Orbit calls them as child processes. The Python wheel does not contain these binaries.

- **scrcpy 5.2** by Romain Vimont and contributors, Apache-2.0. Orbit ships the scrcpy executable, matching Android server, Android Debug Bridge (ADB), and supporting libraries and icons from the [official desktop distributions](https://github.com/Genymobile/scrcpy/releases/tag/v5.2). See `tools/LICENSE` or `tools/LICENSE.txt`, the [scrcpy source](https://github.com/Genymobile/scrcpy/tree/v5.2), [release build scripts](https://github.com/Genymobile/scrcpy/tree/v5.2/release) and [ADB source](https://android.googlesource.com/platform/packages/modules/adb/). Android Debug Bridge is part of the Android Open Source Project. The scrcpy builds use [SDL](https://github.com/libsdl-org/SDL), [libusb](https://github.com/libusb/libusb) and [FFmpeg](https://ffmpeg.org/).
- **FFmpeg 8.1.4** for replay and joining recording segments, LGPL-2.1-or-later. See `tools/FFmpeg-LGPL-2.1.txt`, the [exact source](https://github.com/FFmpeg/FFmpeg/tree/b591b1fc0f69af869a2462963b96ef8aeeb456b6) and [compilation options](tools/vendor.py). No source modifications. Network protocols are disabled. This build is for local video remuxing.
- **AppImage** includes the [Type 2 runtime](https://github.com/AppImage/type2-runtime/tree/fedfad51acc2860b2916a1eef32ba4a500ff31ef); see `licenses/AppImage.txt` in the image.
- **Windows installer** uses [Inno Setup](https://jrsoftware.org/isinfo.php) by Jordan Russell and Martijn Laan.

Orbit is independent of the maintainers of these projects.
