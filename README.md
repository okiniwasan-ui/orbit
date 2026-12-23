# Orbit

A desktop companion for Android, built with Qt and powered by [scrcpy](https://github.com/Genymobile/scrcpy). Orbit runs locally and has no account, cloud service, or telemetry. This is an independent project.

## Get started

1. Install [scrcpy 5.2](https://github.com/Genymobile/scrcpy/releases) and [Android platform-tools](https://developer.android.com/tools/releases/platform-tools). Check `scrcpy --version` and `adb version` from a terminal.
2. Download the wheel from [Releases](https://github.com/okiniwasan-ui/orbit/releases) and install it in a virtual environment with Python 3.10 or later. For a source checkout:

   ```sh
   python -m venv .venv
   source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
   python -m pip install .
   python -m orbit
   ```

3. On your Android device enable USB debugging in Developer options. Connect a data cable, unlock your phone and approve your own computer. Choose the phone in Orbit, adjust stream settings and click **Start mirroring**.

If the tools are outside your `PATH`, set `ORBIT_ADB` and `ORBIT_SCRCPY` to their executable paths. Audio requires Android 11+. Start with H.264 if a codec fails. Close the mirror window to finish a session, or use **Sessions** in Orbit.

## Wireless and profiles

Use **Wireless** on Android 11+ on a trusted private IPv4 network. Enter the pairing port and code shown in Developer options, then the main connection port. The optional retry setting reconnects to the last successful saved address every 30 seconds while disconnected. Uncheck it to forget the endpoint. ADB stores its own trusted device pairings; remove the computer in Android settings to revoke access.

Click **Save device profile** to remember stream options for the selected ADB serial. USB and wireless identifiers can differ.

## Android apps on the desktop

Open **Apps**, search by name and double-click a row. Orbit requests a resizable virtual display from scrcpy. Some manufacturers and Android apps restrict this. Save favorites per device or export a desktop shortcut. The shortcut launches scrcpy directly, with audio and clipboard auto-sync disabled. It requires `scrcpy` on `PATH` and the same connected ADB serial. Some Linux desktops require “Allow Launching” on new shortcuts.

## Files and capture

Use **Files** to browse shared storage, drop one file into the current folder, or download a selected file. Android may restrict some directories. Uploads copy APKs as files. Check the phone and destination before confirming. **Capture** saves PNG screenshots and MKV recordings to the chosen local folder. Close the scrcpy window normally to finalize a recording.

## Live widgets

In **Widgets**, get a preview, drag over a region, then choose **Pin live widget**. The always-on-top crop accepts clicks and key presses through scrcpy, with audio and automatic clipboard sync off. The preview stays in memory. This follows coordinates on the main display, so changing screens can expose different content. Re-select after rotating. A device must report its display orientation to ADB.

## Instant replay

Install [FFmpeg](https://ffmpeg.org/download.html) on `PATH` or set `ORBIT_FFMPEG` and restart. In **Replay**, start a dedicated mirror. Choose a 30, 60 or 120 second target and press **Save recent clip** to copy the latest complete segments to the capture folder. Short sessions will yield shorter clips. Screen activity and keyframes affect the exact length and end time. Sound is off. FFmpeg remuxes H.264 without re-encoding it.

Replay uses a private temporary directory and reuses 68 segment names, targeting two seconds each. This rolling window is independent of the clip length selector. Stopping the session removes unsaved segments on normal exit; a crash may leave `orbit-replay-*` files in your OS temp folder. Avoid mirroring sensitive content.

## Privacy

ADB authorization gives a computer extensive access. Use only your own trusted computer and devices, turn off debugging when finished, and disable clipboard auto-sync when handling private content. Some Android apps intentionally prevent capture. Orbit respects those restrictions.

## Development

Run `python -m unittest discover -s tests`. Python and Qt handle the desktop UI. ADB and scrcpy run as separate processes, using the selected serial explicitly. Orbit is GPL-3.0-only; external tools are distributed separately under their own licenses.
