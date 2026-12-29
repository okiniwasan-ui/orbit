# Orbit

[Download Orbit](https://github.com/okiniwasan-ui/orbit/releases/latest) · [Troubleshooting](docs/guide.md) · [Release history](CHANGELOG.md) · [Build status](https://github.com/okiniwasan-ui/orbit/actions/workflows/desktop.yml)

Mirror your Android phone, open apps in desktop windows, record a demo or save the last minute of gameplay. Orbit runs locally without accounts or telemetry.

[Connect an Android phone](#connect-your-phone) · [Record your screen](#files-and-capture) · [Pin a stopwatch](#pin-a-stopwatch) · [Open an app in its own window](#android-apps-on-the-desktop) · [Save a recent clip](#instant-replay)

## Download Orbit

**Pick one file.** Each desktop download includes [scrcpy](https://github.com/Genymobile/scrcpy), ADB, FFmpeg for replay and joining clips, Python and Qt. Optional PC microphone, webcam and edited exports need a [full FFmpeg installation](docs/creator.md#optional-pc-studio).

<!-- downloads -->
| Your computer | Direct download | How to open |
| --- | --- | --- |
| **Windows 10/11** · x64 | [Download .exe](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/Orbit-1.2.0-Windows-x64.exe) | Open the installer, choose whether to create a desktop shortcut and click **Install**. |
| **macOS 13+** · Apple silicon (M-series) | [Download .dmg](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/Orbit-1.2.0-macOS-arm64.dmg) | Open the disk image and drag Orbit into Applications. |
| **macOS 13+** · Intel | [Download .dmg](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/Orbit-1.2.0-macOS-x86_64.dmg) | Open the disk image and drag Orbit into Applications. |
| **Ubuntu, Debian, Mint, Pop!_OS, Zorin, elementary, Kali** | [Download .deb](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/orbit-android_1.2.0_amd64.deb) | Open in your software installer and select **Install**. |
| **Fedora, openSUSE Tumbleweed, Nobara, RHEL 10 and compatible distributions** | [Download .rpm](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/orbit-android-1.2.0-1.x86_64.rpm) | Open in your software installer and select **Install**. |
| **Arch, EndeavourOS, Manjaro, Garuda, CachyOS** | [Download .pkg.tar.zst](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/orbit-android-1.2.0-1-x86_64.pkg.tar.zst) | Open with a local package installer such as Pamac. |
| **SteamOS, immutable desktops, other Linux** | [Download .AppImage](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/Orbit-1.2.0-x86_64.AppImage) | In Properties → Permissions, allow execution, then double-click. |
| **Portable Linux** · no FUSE needed | [Download .tar.gz](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/Orbit-1.2.0-linux-x86_64.tar.gz) | Extract the folder and open **Orbit** inside it. |

On a Mac, check **Apple menu → About This Mac**. Choose Apple silicon if you see an Apple chip, or Intel if you see an Intel processor.

Linux downloads target **x86-64 desktops with glibc 2.35+** (Ubuntu 22.04+, Debian 12+). If you don't have a graphical package installer, choose the AppImage. DEB, RPM and Arch packages add Orbit to your application menu.
<!-- downloads -->

Windows and macOS packages lack publisher signing and notarization. Your OS may show a warning or block launch. For a manual installation, see the [Python guide](docs/guide.md#python-installation). [Verify downloads](https://github.com/okiniwasan-ui/orbit/releases/download/v1.2.0/SHA256SUMS).

## Connect your phone

1. In Android **Settings → About phone**, tap **Build number** seven times if Developer options are hidden. Turn on **USB debugging** in Developer options.
2. Connect a USB data cable, unlock your phone and approve only your own computer. Some devices need an OEM driver or USB permission.
3. Open Orbit, select your device and click **Start mirroring**.

![Orbit 1.2.0 showing a simulated device with the Balanced stream preset selected](docs/mirror.png)

If your phone is missing, offline or unauthorized, [check the connection guide](docs/guide.md#connection-problems).

## Pin a stopwatch

1. With your phone connected and selected, open the stopwatch in its Clock app.
2. In Orbit, choose **Widgets → Get preview**. Drag a box around the digits and the start button.
3. Select **Pin live widget**, then click the stopwatch’s start button in the floating window. You should see the timer running on both screens.

The widget shows that part of your phone screen even when you switch apps. Close the widget before opening anything private. If you rotate your phone, get a fresh preview and select the area again.

## Mirroring

The presets set the longest edge, frame limit and bit rate. Try **Low bandwidth** for Wi-Fi, **Balanced** for everyday use or **High quality** over USB. These settings are fixed for the session. The default H.264 codec has broad support. Audio forwarding needs Android 11+. Android, your hardware and the active app determine the actual frame rate.

**View-only mirror** disables input for new main-display mirrors and recordings. **Forward gamepad** passes a physical controller through scrcpy's UHID support on compatible devices. **Sessions** lists the windows launched from Orbit and lets you stop each independently.

## Wireless and profiles

Use **Wireless** on Android 11+ on a trusted private IPv4 network. Enter the pairing port and code shown in Developer options, then the main connection port. The optional retry setting retries a saved address about every 30 seconds while disconnected. Uncheck it to forget the endpoint. ADB stores its own trusted device pairings; remove the computer in Android settings to revoke access. Reconnection restores ADB access; start a new mirror manually.

Click **Save device profile** to remember stream options for the selected ADB serial. USB and wireless identifiers can differ.

## Android apps on the desktop

Open **Apps**, search by name and double-click a row. Orbit requests a resizable virtual display from scrcpy. Some manufacturers and Android apps restrict this. Save favorites per device or export a desktop shortcut. Shortcuts use the same ADB serial with audio and clipboard auto-sync disabled. Keep portable copies in the same location, or recreate the shortcuts after moving the app. Some Linux desktops require “Allow Launching” on new shortcuts.

## Files and capture

Use **Files** to browse shared storage, drop one file into the current folder, or download a selected file. Android may restrict some directories. Uploads copy APKs as files. Check the phone and destination before confirming.

In **Capture**, click the save path to open the folder, take a PNG screenshot or choose **Record screen**. Standard uses the Mirror settings and saves MKV. [Creator](docs/creator.md) also offers MP4, custom quality and optional PC microphone and webcam inputs.

New captures go into `Screenshots/orbit-screenshot-0001.png` and `Recordings/orbit-recording-0001.mkv` under your chosen folder. Each type has its own numbering. Click **Screenshots** or **Recordings** in Capture to open that subfolder.

![Floating recording timer with Open folder, Discard, Pause and Stop & Save](docs/recording-controls.png)

**Record screen** replaces the selected phone’s Orbit mirrors with one fresh window. That window stays live through Pause, Resume and Stop & Save. The preview uses an extra video stream. You can close it at any time to reduce load. **Closing the mirror leaves recording on.** Use **Stop & Save** to finish.

**Pause** saves a segment and stops any PC inputs. **Resume** starts the next segment. **Stop & Save** joins the segments without re-encoding and keeps the originals. Closing the toolbar hides it; reopen it from **Capture** or **Sessions**. Choose **Show in folder** to find a saved file. **Activity** keeps the last 60 updates until you quit.

**Discard** is available on the toolbar and in **Capture** while recording or paused. Confirm to permanently delete this recording, including its segments, PC inputs and edits. **Cancel** keeps the session going. Neither choice closes the mirror.

## Live widgets

In **Widgets**, get a preview, drag over a region, then choose **Pin live widget**. The always-on-top crop accepts clicks and key presses through scrcpy, with audio and automatic clipboard sync off. The preview stays in memory. This follows coordinates on the main display, so changing screens can expose different content. Re-select after rotating. A device must report its display orientation to ADB.

[Try it with the stopwatch on your phone](#pin-a-stopwatch).

## Instant replay

In **Replay**, start a dedicated mirror. Choose a 30, 60 or 120 second target and press **Save recent clip** to copy the latest complete segments to `Recordings/orbit-replay-0001.mkv` or the next available number. Short sessions will yield shorter clips. Screen activity and keyframes affect the exact length and end time. Sound is off. FFmpeg remuxes H.264 without re-encoding it.

Replay uses a private temporary directory and reuses 68 segment names, targeting two seconds each. This rolling window is independent of the clip length selector. Stopping the session removes unsaved segments on normal exit; a crash may leave `orbit-replay-*` files in your OS temp folder. Avoid mirroring sensitive content.

## Privacy

ADB authorization gives a computer extensive access. Use only your own trusted computer and devices, turn off debugging when finished, and keep clipboard auto-sync disabled when handling private content. It defaults to off for new profiles. Some Android apps intentionally prevent capture. Orbit respects those restrictions.

With the **Orbit dashboard focused**, press **Ctrl+Shift+P** (Command+Shift+P on macOS) to end all Orbit sessions and clear the widget preview. This includes recordings. Desktop shortcuts launch scrcpy separately. [Review what gets saved locally](docs/guide.md#local-data).

## Development

See [installation, building and testing](docs/guide.md#development). Python and Qt handle the desktop UI. ADB and scrcpy run as separate processes, using the selected serial explicitly. Orbit is [GPL-3.0-only](LICENSE). [Third-party software and source links](THIRD_PARTY.md).
