# Record gameplay with Creator

The [desktop downloads](../README.md#download-orbit) include everything needed for standard and Creator screen recording. Optional PC studio features require a full FFmpeg installation. Use a trusted computer and an authorized phone. Try a short clip before a long session.

1. Connect over USB. In **Mirror**, choose your codec. Leave **Mute mirror audio** off to request phone audio. If Capture warns that audio is off or the phone screen will turn off, choose **Review settings** to check the switch before recording. Start with H.264 for compatibility.
2. In **Capture**, check the save folder. Switch **Standard** to **Creator**. Start with **Native**, **60 fps**, **40 Mbps** and **MKV**. The estimate shows video size at the requested rate. At 40 Mbps allow about 3 GB per ten minutes, plus audio, inputs and edits.
3. If you play on the phone, clear **Video preview** to skip desktop video decoding and rendering. This also disables control, gamepad forwarding and screen-off for this recording. Leave **PC studio** off for direct recording.
4. Choose **Record screen**. Orbit closes the selected phone’s existing mirrors and opens one fresh mirror if **Video preview** is on. The floating controls show elapsed recording time. **Closing the mirror leaves recording on.** To finish, click **Stop & Save**. Closing just the controls hides them; reopen them from **Capture → Show controls** or **Sessions**.

**Pause** saves the current segment and stops the selected PC inputs. With PC studio, wait for the segment export to finish. **Resume** starts another segment with the original device and settings and restarts any inputs you confirmed. The timer excludes pauses. Choose **Stop & Save** while paused to finish without restarting capture. All three actions leave the mirror as you left it, open or closed.

**Discard** on the toolbar or Capture page asks for confirmation. Confirming stops any active inputs and permanently deletes the current recording, its segments and its PC studio inputs and edits. The mirror stays open. Press Escape or **Cancel** to keep the recording.

For multiple segments, Orbit uses FFmpeg to join them without another encode. Look in **Recordings** for the finished video (for example `orbit-recording-0001.mp4`) and the original segments (`-part001`, `-part002`, etc.). Keep enough free space for both. If FFmpeg is unavailable, the join fails, or you cancel the join, the segments stay in **Recordings**. Use **Show in folder** to find the result. Check motion, sync and sound before deleting any segments. Forced stops, rotation and disconnects can leave incomplete recordings, especially MP4.

Changing Creator settings leaves your Mirror profile alone. Standard uses the Mirror settings and saves an MKV. Creator uses the Mirror codec, audio and applicable control settings, with its own quality controls.

## Choose quality

- **Longest side** preserves the screen shape. Type 0 for Native or enter 320–8192 px. For a 2800 × 1260 screen, 2400 targets about 2400 × 1080 in landscape. A 1920 limit would give about 1920 × 864. Encoder alignment can change the exact size. There is no upscaling or stretching.
- **Frame limit** caps the rate. Unlimited removes that cap. Android, motion, the game, temperature and the device encoder determine actual frame delivery. A 120 Hz screen alone cannot guarantee 120 recorded frames per second.
- **Target rate** controls requested video bitrate. Increase gradually for fast motion. At 120 Mbps allow about 900 MB per minute for video. Prefer USB and leave space for the whole session. If the encoder fails, try 60 fps, a smaller size or H.264. Creator disables scrcpy's automatic downsize retry.
- **Play audio on phone** keeps audio playing on Android 13+ and disables PC audio playback. Apps can exclude playback capture. Normal forwarded audio needs Android 11+ and typically plays on the computer. MP4 requests AAC. Audio can be absent if Android or the app blocks it.

[scrcpy recording](https://github.com/Genymobile/scrcpy/blob/v5.2/doc/recording.md) saves the encoded video from Android directly. The preview uses a separate stream at the **Mirror** quality settings. Both streams use phone encoders and connection bandwidth. If the phone struggles with two streams, close the mirror or turn off **Video preview** before starting. Orbit never disables preview based on bitrate. The recorder handles phone audio, so desktop audio forwarding ends when capture pauses or stops.

## Check audio before sharing

Phone audio can include other apps. Discord on the phone may be in the same track as your game. Orbit cannot separate them afterward. Close private chats before recording.

Discord on the PC is outside the phone stream. A PC microphone can pick up speakers, and a loopback or monitor input can record desktop sound. Use headphones and check the selected input. Test with nonprivate sounds, listen to each track and remove unwanted tracks before sharing. Choosing a default track leaves the others in the file.

## Optional PC studio

Use **Locate FFmpeg** to select a trusted [full FFmpeg executable](https://ffmpeg.org/download.html) with the input drivers and encoders you need. This changes the FFmpeg path for Replay and joining recordings too. **Setup → Use defaults** resets all tool overrides. The bundled version supports replay and joining clips. It cannot capture PC inputs or encode edits.

- For commentary, enable **PC mic**. **Original video** copies the gameplay video without a second encode. The edit defaults to phone audio with the PC mic on a separate track. If the phone supplies no audio track, the mic is the only audio. To hear both by default, select **Mix phone audio and PC mic** for this recording. That adds a combined track before the two originals and requires a phone audio track. Turning off PC mic or PC studio clears the mix choice.
- For a lower-right overlay, enable **Webcam** and select a PC encoder. Camera capture uses libx264 at 640 px wide. The overlay fits a 320 × 180 box. **CPU · H.264** uses libx264. NVIDIA NVENC, AMD AMF, Intel Quick Sync and Apple VideoToolbox require compatible hardware, drivers and FFmpeg support. Hardware selection applies to the edited H.264 export after recording. Overlay and re-encoding can change quality.
- The PC inputs start only after confirmation and creation of the screen file. Confirm only devices you intend to record. Use headphones to prevent echo. Allow startup time, then clap or tap for a sync reference. Alignment is approximate across device clocks. Check a short recording in your editor. No device names or armed input choices are saved to settings.

| Desktop | Input names for FFmpeg |
| --- | --- |
| Windows | Run `ffmpeg -list_devices true -f dshow -i dummy` and enter the DirectShow names without surrounding quotes. |
| macOS | Run `ffmpeg -f avfoundation -list_devices true -i ""`. Use the microphone and camera names. Select a 30 fps camera. Camera indices and screen capture are excluded. Grant only the permissions you intend. |
| Linux | Use a local PulseAudio source such as `default` and a V4L2 camera such as `/dev/video0`. Check your default source before recording. |

The original stays in the capture folder. PC inputs are kept in a separate `.inputs.mkv` and the finished copy is named `.edited.mkv` or `.edited.mp4`. A failed PC input does not stop the gameplay capture. If export fails, check FFmpeg support and disk space, then use the source files in an editor. **Cancel export** keeps the sources. A crash may leave partial files in a hidden `.orbit-*` folder. Check that external capture processes have stopped before showing private content.

## Save a recent moment

With Creator selected in Capture, go to **Replay** and optionally select **Use Creator size, frame limit and bit rate** before starting the replay mirror. Replay is a separate, silent H.264 session. It does not record PC inputs. At 120 Mbps the initial space check requires 2.4 GB free in the temporary folder. Actual usage varies with keyframes. Leave room for the saved clip too. Save the last 30, 60 or 120 seconds before closing the mirror.
