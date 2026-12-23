# Orbit

[Download Orbit](https://github.com/okiniwasan-ui/orbit/releases/latest) · [Troubleshooting](docs/guide.md) · [Release history](CHANGELOG.md) · [Build status](https://github.com/okiniwasan-ui/orbit/actions/workflows/desktop.yml)

Mirror an Android phone, open its apps in separate windows, pin interactive controls to your desktop, or save the last minute of a demo. Orbit is an independent Qt desktop app powered by [scrcpy](https://github.com/Genymobile/scrcpy). It runs locally without accounts, telemetry or a cloud service.

![Orbit connected to an Android 14 emulator, showing mirror controls and stream presets](docs/mirror.png)

## Start in three steps

1. Install [scrcpy 5.2](https://github.com/Genymobile/scrcpy/releases) and [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) (ADB). Install [FFmpeg](https://ffmpeg.org/download.html) if you want instant replay. Orbit's downloads do **not** bundle these tools.
2. Extract the [desktop archive](https://github.com/okiniwasan-ui/orbit/releases/latest) for your OS. Keep all the files together. In Orbit, open **Setup** and locate any tool marked missing.
3. Enable USB debugging in Android Developer options. Use a data cable, unlock your phone, and approve only your own computer. Pick the device in **Mirror** and click **Start mirroring**. Close the mirror window to finish.

| Platform | Archive | Start |
| --- | --- | --- |
| Linux x86-64 | `linux-x86_64.tar.gz` | Run `./Orbit/Orbit` inside the extracted directory. Built on Ubuntu 24.04. |
| Windows x64 | `windows-x86_64.zip` | Open `Orbit\Orbit.exe`. |
| macOS Intel | `darwin-x86_64.tar.gz` | Open `Orbit.app`. |
| macOS Apple silicon | Python wheel | Use [Python installation](docs/guide.md#python-installation) with native Python and Qt. |

The desktop packages include Python and Qt. Windows and macOS builds have no publisher certificate or notarization; your OS may block them. The [Python installation](docs/guide.md#python-installation) also works on systems with compatible Qt wheels. See the release page for checksums and actual builds available.

## Mirroring

The presets set the longest edge, frame limit and bit rate. Try **Low bandwidth** for Wi-Fi, **Balanced** for everyday use or **High quality** over USB. These settings are fixed for the session. The default H.264 codec has broad support. Audio forwarding needs Android 11+. Android, your hardware and the active app determine the actual frame rate.

**View-only mirror** disables input for new main-display mirrors and recordings. **Forward gamepad** passes a physical controller through scrcpy's UHID support on compatible devices. **Sessions** lists the windows launched from Orbit and lets you stop each independently.

## Wireless and profiles

Use **Wireless** on Android 11+ on a trusted private IPv4 network. Enter the pairing port and code shown in Developer options, then the main connection port. The optional retry setting retries a saved address about every 30 seconds while disconnected. Uncheck it to forget the endpoint. ADB stores its own trusted device pairings; remove the computer in Android settings to revoke access. Reconnection restores ADB access; start a new mirror manually.

Click **Save device profile** to remember stream options for the selected ADB serial. USB and wireless identifiers can differ.

## Android apps on the desktop

Open **Apps**, search by name and double-click a row. Orbit requests a resizable virtual display from scrcpy. Some manufacturers and Android apps restrict this. Save favorites per device or export a desktop shortcut. The shortcut launches scrcpy directly, with audio and clipboard auto-sync disabled. It requires `scrcpy` on `PATH` and the same connected ADB serial. Some Linux desktops require “Allow Launching” on new shortcuts.

## Files and capture

Use **Files** to browse shared storage, drop one file into the current folder, or download a selected file. Android may restrict some directories. Uploads copy APKs as files. Check the phone and destination before confirming. **Capture** saves PNG screenshots and MKV recordings to the chosen local folder. Close the scrcpy window normally to finalize a recording.

## Live widgets

In **Widgets**, get a preview, drag over a region, then choose **Pin live widget**. The always-on-top crop accepts clicks and key presses through scrcpy, with audio and automatic clipboard sync off. The preview stays in memory. This follows coordinates on the main display, so changing screens can expose different content. Re-select after rotating. A device must report its display orientation to ADB.

<img src="docs/widgets.png" width="70%" alt="Selecting the Android stopwatch on Orbit's Widgets page"> <img src="docs/stopwatch.png" width="24%" alt="The pinned, running stopwatch after a click from the desktop">

## Instant replay

Install [FFmpeg](https://ffmpeg.org/download.html) on `PATH` or set `ORBIT_FFMPEG` and restart. In **Replay**, start a dedicated mirror. Choose a 30, 60 or 120 second target and press **Save recent clip** to copy the latest complete segments to the capture folder. Short sessions will yield shorter clips. Screen activity and keyframes affect the exact length and end time. Sound is off. FFmpeg remuxes H.264 without re-encoding it.

Replay uses a private temporary directory and reuses 68 segment names, targeting two seconds each. This rolling window is independent of the clip length selector. Stopping the session removes unsaved segments on normal exit; a crash may leave `orbit-replay-*` files in your OS temp folder. Avoid mirroring sensitive content.

## Privacy

ADB authorization gives a computer extensive access. Use only your own trusted computer and devices, turn off debugging when finished, and keep clipboard auto-sync disabled when handling private content. It defaults to off for new profiles. Some Android apps intentionally prevent capture. Orbit respects those restrictions.

With the **Orbit dashboard focused**, press **Ctrl+Shift+P** (Command+Shift+P on macOS) to end all Orbit sessions and clear the widget preview. This includes recordings. Desktop shortcuts launch scrcpy separately. [Review what gets saved locally](docs/guide.md#local-data).

## Development

See [installation, building and testing](docs/guide.md#development). Python and Qt handle the desktop UI. ADB and scrcpy run as separate processes, using the selected serial explicitly. Orbit is [GPL-3.0-only](LICENSE). [Third-party software and source links](THIRD_PARTY.md).
