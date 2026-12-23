"""Pure parsers and command builders. Keep shell interpretation out of the desktop."""

import ipaddress
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


def saved_mapping(settings, key, value_type):
    """Treat obsolete or corrupt preferences as an empty profile."""
    try:
        raw = json.loads(settings.value(key, "{}"))
    except (ValueError, TypeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(v, value_type)}


def bundled_tool(name):
    """Desktop packages keep scrcpy, its matching server, ADB and FFmpeg together."""
    if not getattr(sys, "frozen", False):
        return None
    base = Path(sys.executable).resolve().parent
    if sys.platform == "darwin" and base.name == "MacOS":
        base = base.parent / "Resources"
    folder = base / "tools"
    path = folder / (name + ".exe" if os.name == "nt" else name)
    return str(path) if path.is_file() and os.access(path, os.X_OK) else None


def binary(name, preferred=""):
    configured = preferred or os.environ.get("ORBIT_" + name.upper())
    if configured and (resolved := shutil.which(configured)):
        return resolved
    if included := bundled_tool(name):
        return included
    # Desktop launchers don't always inherit the interactive shell's PATH.
    paths = [p for p in os.get_exec_path() if p and os.path.isabs(p)]
    paths.append(str(Path.home() / ".local/bin"))
    if os.name != "nt":
        paths.extend(("/opt/homebrew/bin", "/usr/local/bin"))
    if name == "adb":
        paths.extend(
            str(Path.home() / folder / "platform-tools")
            for folder in ("Android/Sdk", "Library/Android/sdk", "AppData/Local/Android/Sdk")
        )
    return shutil.which(name, path=os.pathsep.join(paths))


def external_environment(tools):
    """Pass the same platform tools to scrcpy that Orbit uses for device selection."""
    env = os.environ.copy()
    if tools.get("adb"):
        env["ADB"] = tools["adb"]
    if tools.get("scrcpy") and tools["scrcpy"] == bundled_tool("scrcpy"):
        env["SCRCPY_SERVER_PATH"] = str(Path(tools["scrcpy"]).with_name("scrcpy-server"))
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        env["LD_LIBRARY_PATH"] = env.get("LD_LIBRARY_PATH_ORIG", "")
    return env


@dataclass(frozen=True)
class Device:
    serial: str
    state: str
    model: str

    @property
    def ready(self):
        return self.state == "device"

    @property
    def transport(self):
        if self.serial.startswith("emulator-"):
            return "Emulator"
        if ":" in self.serial or "._adb-tls-connect" in self.serial:
            return "Wi-Fi"
        return "USB"


def parse_devices(output):
    devices = []
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 2 or fields[1] not in (
            "device",
            "offline",
            "unauthorized",
            "no",
            "recovery",
        ):
            continue
        model = next((v[6:] for v in fields[2:] if v.startswith("model:")), fields[0])
        devices.append(Device(fields[0], fields[1], model.replace("_", " ")))
    return devices


def mirror_args(device, settings):
    args = [f"--serial={device.serial}", f"--window-title=Orbit · {device.model}"]
    for key, flag in (
        ("size", "max-size"),
        ("fps", "max-fps"),
        ("rate", "video-bit-rate"),
        ("codec", "video-codec"),
    ):
        if value := settings.get(key):
            args.append(f"--{flag}={value}")
    for key, flag in (
        ("mute", "no-audio"),
        ("top", "always-on-top"),
        ("screen", "turn-screen-off"),
        ("private", "no-clipboard-autosync"),
        ("pad", "gamepad=uhid"),
        ("readonly", "no-control"),
    ):
        if settings.get("readonly") and key in ("pad", "screen", "private"):
            continue
        if settings.get(key):
            args.append("--" + flag)
    return args


def endpoint(host, port):
    addr = ipaddress.IPv4Address(host.strip())
    if not any(
        addr in ipaddress.ip_network(net)
        for net in ("192.168.0.0/16", "172.16.0.0/12", "10.0.0.0/8")
    ):
        raise ValueError("Enter a private Wi-Fi IPv4 address.")
    if not port.isascii() or not port.isdigit() or not 1 <= int(port) <= 65535:
        raise ValueError("Enter a port from 1 to 65535.")
    return f"{addr}:{int(port)}"
