# Orbit guide

## Desktop downloads

Use the [download table](../README.md#download-orbit) to choose **one** package for your system. The desktop builds include the phone tools and the Python/Qt runtime. Before upgrading, choose **Stop & Save**, wait for any exports and quit Orbit. Your settings and captures are kept across upgrades.

- **Windows:** Run the installer as the same user. It creates a Start menu entry and offers a desktop shortcut. Uninstall from Installed apps.
- **macOS 13 or later:** Check **Apple menu → About This Mac** and choose the Apple silicon (`arm64`) or Intel (`x86_64`) disk image. Open it, drag Orbit into Applications, replace the older app if prompted and eject the disk image. Windows and Mac packages do not carry a publisher certificate. Download from this repository and verify the checksum.
- **Linux:** DEB, RPM and Arch packages install under `/opt/orbit` and add an application menu entry. Install the new package using the same package manager. For a portable installation, replace the complete program folder. Keep any personal files outside it.

If the desktop opens an archive viewer, use **Open With → Software Install** or choose the AppImage. If FUSE is unavailable, extract the portable tarball and launch the `Orbit` executable inside the folder. Keep the supporting files together. The downloads target 64-bit Intel/AMD Linux desktops with glibc 2.35 or newer. They do not target musl, ARM Linux or older glibc releases.

Optional command-line installation from your download folder:

| Linux family | Command |
| --- | --- |
| Debian / Ubuntu | `sudo apt install ./orbit-android_1.2.0_amd64.deb` |
| Fedora | `sudo dnf install ./orbit-android-1.2.0-1.x86_64.rpm` |
| openSUSE Tumbleweed | `sudo zypper install ./orbit-android-1.2.0-1.x86_64.rpm` |
| Arch Linux | `sudo pacman -U ./orbit-android-1.2.0-1-x86_64.pkg.tar.zst` |

Only install packages you trust. Compare downloads to the [release checksums](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/SHA256SUMS).

## Python installation

The Python wheel and source checkout require **separate** [scrcpy 5.2](https://github.com/Genymobile/scrcpy/releases), [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) and, for Replay and joining recordings, [FFmpeg](https://ffmpeg.org/download.html). Use Python 3.10+ in a virtual environment. From the folder with the [downloaded wheel](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/orbit_android-1.2.0-py3-none-any.whl), run:

```sh
python -m venv .venv
source .venv/bin/activate  # PowerShell: .venv\Scripts\Activate.ps1
python -m pip install orbit_android-1.2.0-py3-none-any.whl
python -m orbit
```

For a source checkout, use `python -m pip install .` in the repository root in place of the wheel install. The `orbit` command is also installed in the virtual environment. The desktop archives run without a Python installation.

## Tools for manual installations

- **Linux:** Download the official Linux release of scrcpy, extract the entire directory and use **Setup → Locate scrcpy**. A distribution package may be older. On Ubuntu, `sudo apt install adb ffmpeg` supplies the other two tools. The desktop package uses the system GLib libraries for compatibility with your file manager. If Qt reports a missing xcb plugin, install `libxcb-cursor0`, `libxkbcommon-x11-0` and the dependencies listed in the [build workflow](../.github/workflows/desktop.yml).
- **Windows:** Extract the complete official scrcpy zip. Select `scrcpy.exe` and `adb.exe` from the same folder if present. Otherwise use Google's platform-tools for ADB. Some phones require an OEM USB driver.
- **macOS:** With Homebrew, `brew install scrcpy ffmpeg` and `brew install --cask android-platform-tools` provide the tools. Orbit also checks `/opt/homebrew/bin` and `/usr/local/bin`.

Selected paths override the `ORBIT_ADB`, `ORBIT_SCRCPY` and `ORBIT_FFMPEG` environment variables. Orbit then uses the included tools if present, followed by automatic detection. **Setup → Use defaults** removes the manual choices. Only point Orbit to executables you trust. Changes apply to new processes. Launching from a desktop icon may provide a different `PATH` than launching from a shell.

## Connection problems

| Symptom | Check |
| --- | --- |
| No phone | Verify `adb devices -l`. Use a data cable and enable USB debugging. On Linux, check USB permissions and udev rules. On Windows, verify the driver. |
| Unauthorized | Unlock the phone and verify the prompt before accepting. If it never appears, revoke USB debugging authorizations in Developer options and reconnect. This revokes other computers too. |
| Offline | Disconnect and reconnect the phone. Ensure Orbit and scrcpy use the same ADB installation. |
| Wireless pairing fails | Android 11+: enable Wireless debugging, tap **Pair device with pairing code**, use the private IPv4 address, pairing port and six-digit code. Keep this dialog open during pairing. Both devices must be on the same trusted network. |
| Paired but disconnected | Use the connection port from the **main** Wireless debugging screen. Android can change it when the network changes. Orbit retries one saved address; it does not scan the network. Some guest networks isolate clients. |
| Wrong profile | Device profiles use the ADB identifier. USB, Wi-Fi and new Wi-Fi ports can have different identifiers for the same phone. Check the device and serial on Mirror. |
| Black or stalled video | Start with H.264 at 1024, 30 fps and 2M. If recordings look fine but the window is blank, try **Setup → Use software video decoding** and reopen the mirror. Protected screens can be blank. Check `scrcpy --version` and `scrcpy --list-encoders`. |
| Recording controls hidden | Click **Capture → Show controls** or open **Sessions**. Use **Stop & Save** to finalize the recording, including while paused. |
| No joined video | Check **Activity** for the error. Open **Capture → Recordings** to find the segments. Ensure that FFmpeg is available in Setup and that the drive has room for an additional copy. |
| No audio | Audio requires Android 11+. Unlock Android 11 before connecting. Widgets and instant replay explicitly disable audio. |
| Missing app or failed launch | The **Apps** page lists launchable apps reported by `scrcpy --list-apps`. Some devices restrict secondary displays, and some apps cannot run in a virtual display. Turn off view-only mode for app launches. |
| Desktop shortcut stopped working | Shortcuts target the ADB identifier used at creation. Switching phones, moving between USB and Wi-Fi, or changing Wi-Fi ports can change that identifier. Select the intended connection and test **Apps → Open in window**. Move or rename the old shortcut before choosing **Create shortcut** again. Orbit uses one filename per app and won't overwrite it. Some Linux desktops require **Allow Launching**. |
| Replay waiting | Use modern FFmpeg with Matroska, H.264 and the segment muxer. Animate the phone screen and wait for complete keyframes. Rotation or encoder resets can disrupt recordings. Avoid rotating during a clip. |
| Widget region moved | Get a fresh preview after rotating or switching apps. The crop follows the phone's screen coordinates. Each pinned window uses another encoder session. |
| Transfer fails | Check free space and folder permissions. Only single files in accessible shared storage are supported. Pick a new name to avoid collisions. |

## Keyboard shortcuts

| Focus | Keys | Action |
| --- | --- | --- |
| Orbit | Ctrl+1 through Ctrl+8 | Switch pages in sidebar order |
| Orbit | Ctrl+M | Start a mirror |
| Orbit | Ctrl+R | Refresh devices |
| Orbit | Ctrl+J | Show sessions |
| Orbit | Ctrl+Shift+P | End sessions started in Orbit and clear the preview |
| scrcpy | Alt+F / Alt+H / Alt+B | Fullscreen / Android Home / Back |

Use Command for Orbit shortcuts on macOS. Orbit shortcuts are local to the dashboard. See [scrcpy controls](https://github.com/Genymobile/scrcpy/blob/master/doc/shortcuts.md) for other mirror shortcuts.

**Widget selection (unreleased, main branch only).** In Widgets, activate **Get preview**. With the preview focused, press Space to select the center or drag a box. Arrows move the box one preview pixel. Shift+arrows adjust its right or bottom edge. Hold Ctrl (Command on Mac) for eight-pixel steps. Esc clears the box. Check the displayed crop size, then press Tab and Space to pin. The v1.2.0 installer uses mouse selection.

## Local data

**Activity** shows the last 60 updates, errors and saved locations in memory. Select an entry with a saved file and choose **Show in folder**. Orbit asks Explorer, Finder or the Linux file manager to select the file or opens its parent directory if selection is unsupported. Click the **Save to** path in Capture to open the current folder. Setup paths also open the file manager. These actions leave system file associations unchanged.

Orbit uses Qt's native settings store under `OrbitAndroid/Orbit`. This stores selected tool paths, the last device ID, saved profiles and favorites, the capture folder and an optional wireless endpoint. Pairing codes go to ADB over standard input and are not saved in these preferences. Unchecking the retry box forgets the saved endpoint. ADB manages its own trust records independently.

**Capture → Change folder** sets the parent folder, normally `Videos/Orbit` or `Movies/Orbit`. Use the **Screenshots** and **Recordings** links to open its subfolders. Orbit leaves earlier files where they are.

- `Screenshots/orbit-screenshot-0001.png` starts the screenshot sequence.
- `Recordings/orbit-recording-0001.mkv` starts the recording sequence. Creator MP4 uses the same sequence. Segments, inputs and edits keep the recording number.
- `Recordings/orbit-replay-0001.mkv` starts the replay sequence.

Each sequence continues after the highest matching number in that folder. Delete files with your file manager. A desktop shortcut contains the device identifier and package. Replay keeps temporary, silent video segments under `orbit-replay-*` until you stop; if Orbit crashes, remove leftover directories after closing all sessions. A cropped window can show unrelated content if the phone changes screens. Turning the physical display off does not lock the device.

## Development

From a clean checkout and virtual environment:

```sh
python -m pip install -r tools/build-requirements.txt imageio-ffmpeg==0.8.2 .
python -m unittest discover -s tests -v
ORBIT_TEST_MEDIA=1 python -m unittest discover -s tests -v
python tools/vendor.py
python tools/package.py
```

`tools/vendor.py` builds a local FFmpeg CLI using a C toolchain and Make. On Windows, use the workflow's cross-build on Linux (`python3 tools/vendor.py --windows` with MinGW-w64), transfer `dist/media` and package with Inno Setup 6. Linux requires `dpkg-deb`, RPM, desktop-file-utils, zstd and squashfs-tools. The [workflow](../.github/workflows/desktop.yml) specifies the complete build environment. The tool archives are fetched at build time and checked against pinned digests. The AppImage runtime is a rolling upstream release; review the upstream version and refresh its digest and license together if it changes.

In PowerShell, set `$env:ORBIT_TEST_MEDIA='1'` before running tests. The media test generates a 156-second synthetic video at accelerated speed, exercises the native pipe, wraps the segment buffer, exports a two-minute clip, decodes a frame and verifies cleanup. It uses the test-only `imageio-ffmpeg` package. The normal suite uses isolated preferences and simulated devices. Packaging freezes a desktop app, renders every page offscreen in the packaged executable and archives the result under `dist/packages`. Build once per target OS.

For end-to-end testing, use a disposable emulator or an authorized test device. Verify that a mirror starts and closes, a small text file survives upload and download, PNG and MKV captures open, a supported app starts in a resizable display, a pinned stopwatch responds to clicks, and a replay saves and clears correctly. Use physical hardware to verify Wi-Fi pairing, controller compatibility, USB permissions and manufacturer-specific restrictions.

Report issues with the OS, Android version, Orbit version, `scrcpy --version` and steps to reproduce. Remove private file paths, serials, network addresses, pairing codes and private screens from attachments.
