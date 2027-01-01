# Release history

## Unreleased

- **Create shortcut** now lets you locate an existing shortcut before you rename or move it. New shortcuts from Python installations use the ADB and scrcpy paths selected at creation. Recreate old shortcuts to pick up those paths.
- **Files** keeps your place when you return from another tab. You can scroll while the folder refreshes. Upload and download stay disabled until it finishes, and a changed listing clears the selection.
- **Apps** keeps your place when Reload finishes, even if you scrolled away from the selected app. Orbit skips rebuilding unchanged lists.
- **Apps** opens one window per Enter press, even if you hold the key down. Clearing the selection in **Apps** or **Files** now disables actions for that row.
- **Apps** and **Files** stop scrolling immediately when you take over with the scrollbar, so the list stays where you put it.
- **Upload** and **Quit** now default to Cancel so pressing Enter won't send a file or interrupt active work. Upload shows the selected device as it appears in the device picker.
- **Widgets** lets you select and pin a region by keyboard or fine-tune a mouse selection. In the preview, press Space to select the center, arrows to move, Shift+arrows to resize, or Esc to clear. Tab to **Pin live widget** when ready.
- **Discard** on the floating timer and Capture page asks before deleting the current recording, including paused segments, PC inputs and edits.
- Fixed a startup race that could leave recording active without a mirror. Orbit waits for Android to clean up scrcpy’s first server file before starting the preview and retries a failed server connection once.
- **Record screen** replaces this phone’s existing Orbit mirrors with one live window. Pause, Resume and Stop & Save keep that window open. Closing the mirror leaves the recording running. Creator still lets you turn off Video preview.
- **Capture** keeps your chosen save folder and adds `Screenshots` and `Recordings` inside it. New files use names such as `orbit-screenshot-0001.png` and `orbit-recording-0001.mkv`. Saved replays go into `Recordings` as `orbit-replay-0001.mkv`. Existing files stay in place.
- **Replay** lets you switch pages or press **Stop replay** while FFmpeg starts. Changing phones or using **Stop all sessions** during startup cancels the pending mirror.
- **Files** sorts large folders in the background and identifies files and folders for screen readers. Switching phones discards pending results. Reloading a folder while choosing a save location cancels the download.
- **Replay** clears temporary video in the background after the writer exits. You can switch pages or start another replay while the previous buffer is being removed.
- **Widgets** prepares previews in the background and keeps only the thumbnail and screen dimensions after processing. Orbit now rounds the crop inward on all four edges, including when the preview has an odd width or height.

## 1.2.0 · Desktop recording controls

- **Pause, Resume and Stop & Save** are available in a floating timer and on the Capture page. Reopen the timer from Capture or Sessions. Resumed recordings are joined without re-encoding. Original segments are kept.
- **Creator** adds MP4, custom resolution, frame rate and bitrate, plus optional microphone and webcam capture. PC studio requires a full external FFmpeg installation. Pause stops the selected inputs; Resume restarts them.
- **Show in folder** locates saved recordings, screenshots, downloads and shortcuts in Explorer, Finder or the Linux file manager. Clicking the capture path opens the folder.
- **Activity** keeps the last 60 status messages and file locations until you quit. The dashboard shows progress, errors and cancellations across all eight pages.
- **Apple silicon** now has a native Mac download alongside the Intel edition. The Windows installer offers an optional desktop shortcut.

### Desktop and device fixes

- Connecting to a phone already listed over Wi-Fi selects it immediately. Background retries preserve the current selection.
- **Setup → Use software video decoding** helps with blank or frozen windows on PCs with graphics driver problems. It applies to new windows. Long error messages no longer widen the dashboard.
- Files accepts copy drops only. Cancelled drops leave the source alone. Enter opens the selected app or folder and starts the download dialog for a selected file.
- Apps ignores damaged favorites entries. Shortcuts from a Python installation use the selected scrcpy path and decoding preference at creation time.
- Stop All clears idle microphone, webcam and mix selections. Creator size buttons step between Native and valid dimensions.
- Replay keeps FFmpeg errors visible and publishes clips only after export succeeds.
- The Windows installer now offers **Create desktop shortcut**, checked by default on first install. Orbit stays in the Start menu either way.
- The Windows app retries early stop requests until the recording window is ready. Windows uses native shell selection for paths containing spaces, commas and Unicode.
- On narrow windows, the header makes room for the current device and active session count even with wide system fonts. Files normalizes dropped paths on Windows before sending them to ADB.
- Mac disk images include the Orbit icon, app version and microphone and camera permission descriptions. The build checks each bundled executable’s architecture and starts Orbit from the mounted disk image.
- Linux uses the file manager service to avoid sending folders to a search application. Orbit leaves file associations unchanged.

### Capture and replay

- Creator edits now mark one audio track for default playback. Phone audio and PC mic stay separate unless you opt into an additional mix for that recording. Turning off PC studio disarms the mic and webcam.
- Capture warns when Mirror settings would exclude phone audio or turn off the phone screen. Choose **Review settings** to jump to the relevant switch.
- [Creator recording](docs/creator.md) adds native or custom size, a 1–120 Mbps video target, frame limits up to 120 fps or unlimited, MKV or MP4, and a preview switch to skip desktop video decoding. Standard recording remains the default.
- Optional PC studio saves commentary and webcam footage separately and can export an audio mix or webcam overlay after the session. This requires a full external FFmpeg build. The original screen file stays intact.
- Replay can use Creator quality with a temporary space check. On Windows, a slow replay writer now puts backpressure on the video pipe to limit queued memory.
- Capture saves screenshots in the background so you can keep using the dashboard. The Screenshot button shows progress and becomes available again when the save finishes.

### Dashboard

- Marking an app as a favorite moves just that row and keeps it visible, even during a search.
- Mirror offers USB setup and Wi-Fi pairing until a phone is ready. With one phone connected, start mirroring directly. With more than one, use the device picker.
- Stream settings show pixels, frames per second and Mbps. Apps and Files now explain empty lists and enable actions as you select items.
- Replay shows how much video is available for the selected clip length. Find the keyboard shortcuts in Setup.
- Apps filters the current list as you type. Reloading keeps your search, and switching tabs during a scan reuses the same request.
- The Mirror page highlights the preset that matches your size, frame limit and bit rate. Custom combinations leave all three presets unselected.
- Navigation, switches and mouse-wheel scrolling in Apps and Files now ease into place. Choose **Setup → Reduce motion** to turn these animations off.

![Orbit's updated Mirror dashboard with a simulated device and Balanced selected](docs/mirror.png)

## 1.1.0

The desktop downloads now include scrcpy 5.2, its matching Android server, ADB and a small FFmpeg build for replay. Orbit discovers them automatically. Windows gets a per-user EXE installer with a Start menu entry, Intel Macs get a DMG, and Linux users can choose DEB, RPM, Arch, AppImage or a portable tarball. New desktop shortcuts can use Orbit's included tools. The Python wheel still uses external tools.

## 1.0.0

Orbit's first desktop release brings the five previews together. It adds stream presets, optional gamepad forwarding, view-only mirrors, a local tool picker and keyboard shortcuts. New profiles disable clipboard auto-sync by default. Orbit reduces device checks while minimized and clears unfinished downloads on normal shutdown.

Install scrcpy 5.2 and Android platform-tools separately; FFmpeg is optional for silent instant replay. Desktop builds include Python and Qt. The Windows and macOS builds have no publisher signing certificate. Validation includes the Linux desktop and Android 14 emulator; physical device compatibility, Wi-Fi pairing and controller behavior remain hardware-dependent.

## 0.5.0

Select an interactive region of the primary display and pin it on top. Save recent video from an opt-in rolling buffer with 30/60/120-second targets. Replay requires FFmpeg, produces silent MKV clips and follows device keyframes. Validated cropping, replay export, decoding and cleanup on Linux with an Android 14 emulator. Windows and macOS device testing pending.

## 0.4.0

Launch supported Android apps in resizable virtual displays. Search launchable apps, favorite them per device, and export Linux, macOS or Windows shortcuts. Android app and manufacturer restrictions apply.

## 0.3.0

Shared-storage browser, single-file upload and download, drag and drop, PNG screenshots and MKV screen recording. Use the scrcpy window close button to finalize recordings.

## 0.2.0

Android 11+ wireless pairing and connection, optional retry for a saved private IPv4 address, and stream profiles per ADB identifier. The pairing code stays out of command arguments and settings. Physical Wi-Fi testing pending.

## 0.1.0

USB device discovery, authorization guidance, mirror controls and session management. Requires Python 3.10+, PyQt6, scrcpy 5.2 and ADB. Early preview; Android hardware validation pending.
