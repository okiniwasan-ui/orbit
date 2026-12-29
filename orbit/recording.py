"""Creator recording plans. Keep the gameplay stream independent of PC effects."""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from .core import mirror_args

ENCODERS = {
    "Original video": "copy",
    "NVIDIA NVENC": "h264_nvenc",
    "AMD AMF": "h264_amf",
    "Intel Quick Sync": "h264_qsv",
    "Apple VideoToolbox": "h264_videotoolbox",
    "CPU · H.264": "libx264",
}


def capture_args(device, settings):
    """Only the independent preview owns the window, input and display power."""
    args = mirror_args(device, dict(settings, readonly=True, top=False))
    return [*args, "--no-window"]


@dataclass(frozen=True)
class Recording:
    path: Path
    rate: int
    size: int
    fps: int
    preview: bool = True
    mic: str = ""
    camera: str = ""
    mix: bool = False
    encoder: str = "copy"
    phone_sound: bool = False

    def __post_init__(self):
        if not 1 <= self.rate <= 120:
            raise ValueError("Choose a bit rate from 1 to 120 Mbps.")
        if self.size and not 320 <= self.size <= 8192:
            raise ValueError("Choose Native or a longest side from 320 to 8192 px.")
        if self.fps not in (0, 30, 60, 90, 120) or self.path.suffix not in (".mkv", ".mp4"):
            raise ValueError("Check the frame limit and file format.")
        if self.encoder not in ENCODERS.values() or (self.camera and self.encoder == "copy"):
            raise ValueError("Choose a PC encoder for the webcam overlay.")
        if self.mix and not self.mic:
            raise ValueError("Choose a microphone to mix audio.")

    @property
    def inputs(self):
        return self.path.with_suffix(".inputs.mkv")

    @property
    def edited(self):
        return self.path.with_suffix(".edited" + self.path.suffix)

    @property
    def studio(self):
        return bool(self.mic or self.camera or self.encoder != "copy")

    def screen_args(self, device, mirror):
        settings = dict(mirror, rate=f"{self.rate}M", size=self.size, fps=self.fps)
        args = capture_args(device, settings)
        if self.phone_sound and not settings.get("mute"):
            args.extend(["--audio-dup", "--no-audio-playback"])
        if self.path.suffix == ".mp4" and not settings.get("mute"):
            args.append("--audio-codec=aac")
        return [*args, "--no-downsize-on-error", f"--record={self.path}"]

    def input_args(self, platform=sys.platform):
        """A single, explicitly armed FFmpeg process for local devices only."""
        mic, cam = self.mic, self.camera
        if not (mic or cam) or any(c in mic + cam for c in "\r\n\0"):
            raise ValueError("Check your PC input names.")
        args = ["-hide_banner", "-loglevel", "error", "-n", "-progress", "pipe:1"]
        if platform == "win32":
            if ":" in mic + cam:
                raise ValueError("Enter DirectShow device names without colons.")
            sources = ([f"video={cam}"] if cam else []) + ([f"audio={mic}"] if mic else [])
            args += ["-f", "dshow", "-i", ":".join(sources)]
        elif platform == "darwin":
            # AVFoundation also enumerates screens. Never select one by index.
            if ":" in cam + mic or (cam and (cam[0].isdigit() or "screen" in cam.lower())):
                raise ValueError("Use the camera name, not a screen or camera index.")
            args += [
                "-f",
                "avfoundation",
                "-framerate",
                "30",
                "-i",
                f"{cam or 'none'}:{mic or 'none'}",
            ]
        elif platform.startswith("linux"):
            if cam:
                if not re.fullmatch(r"/dev/video[0-9]+", cam):
                    raise ValueError("Choose a webcam path such as /dev/video0.")
                args += ["-thread_queue_size", "8", "-f", "v4l2", "-i", cam]
            if mic:
                if not re.fullmatch(r"[a-zA-Z0-9_.-]+", mic):
                    raise ValueError("Enter a local PulseAudio source or default.")
                args += ["-thread_queue_size", "64", "-f", "pulse", "-i", mic]
        else:
            raise ValueError("Live PC inputs are unavailable on this platform.")
        if cam:
            args += [
                "-map",
                "0:v:0",
                "-vf",
                "scale=640:-2,format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-tune",
                "zerolatency",
                "-crf",
                "18",
                "-threads:v",
                "2",
            ]
        if mic:
            index = int(bool(cam) and platform.startswith("linux"))
            args += ["-map", f"{index}:a:0", "-c:a", "aac", "-b:a", "192k"]
        return [*args, str(self.inputs)]

    def export_args(self, offset=0.0, destination=None):
        """Write an additional file. Never re-encode gameplay for audio-only edits."""
        args = [
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-n",
            "-protocol_whitelist",
            "file",
            "-i",
            str(self.path),
        ]
        if self.mic or self.camera:
            args += [
                "-itsoffset",
                f"{offset:.3f}",
                "-protocol_whitelist",
                "file",
                "-i",
                str(self.inputs),
            ]
        filters = []
        if self.camera:
            filters.append(
                "[1:v]scale=320:180:force_original_aspect_ratio=decrease:force_divisible_by=2[cam];"
                "[0:v][cam]overlay=W-w-16:H-h-16:eof_action=pass[composite]"
            )
        if self.mix:
            # Insert silence for the camera/microphone startup delay before mixing.
            filters.append(
                "[1:a]aresample=async=1:first_pts=0[voice];"
                "[0:a][voice]amix=inputs=2:duration=first:weights='0.6 1'[mix]"
            )
        if filters:
            args += ["-filter_complex_threads", "2", "-filter_complex", ";".join(filters)]
        args += ["-map", "[composite]" if self.camera else "0:v:0", "-c:v", self.encoder]
        if self.encoder != "copy":
            args += ["-pix_fmt", "yuv420p", "-b:v", f"{self.rate}M", "-fps_mode", "passthrough"]
            if self.encoder == "libx264":
                args += ["-preset", "fast", "-threads:v", "4"]
        if self.mix:
            args += ["-map", "[mix]"]
        args += ["-map", "0:a:0?"]
        if self.mic:
            args += ["-map", "1:a:0"]
        args += ["-c:a", "copy"]
        if self.mix:
            args += ["-c:a:0", "aac", "-b:a:0", "192k"]
        if self.mic:
            # Both inputs can carry default flags. Prefer the explicit mix,
            # otherwise phone audio, falling back to the mic if Android is silent.
            args += ["-disposition:a:0", "default", "-disposition:a:1", "0"]
            if self.mix:
                args += ["-disposition:a:2", "0"]
        return [*args, str(destination or self.edited)]
