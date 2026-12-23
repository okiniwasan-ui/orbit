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

[scrcpy](https://github.com/Genymobile/scrcpy), [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) and [FFmpeg](https://ffmpeg.org/) are installed separately. Orbit is independent of the maintainers of those projects.
