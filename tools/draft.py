"""Stage a release only after every selected platform has passed packaging checks."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from orbit import __version__ as version


def main():
    name = "Orbit-" + version
    tag = "v" + version
    dest = ROOT / "dist/packages"
    files = [
        f"{name}-Windows-x64.exe",
        f"orbit-android_{version}_amd64.deb",
        f"orbit-android-{version}-1.x86_64.rpm",
        f"orbit-android-{version}-1-x86_64.pkg.tar.zst",
        f"{name}-x86_64.AppImage",
        f"{name}-linux-x86_64.tar.gz",
        f"{name}-macOS-x86_64.dmg",
        f"orbit_android-{version}-py3-none-any.whl",
    ]
    rows = []
    for filename in sorted(files):
        asset = dest / filename
        if not asset.is_file() or not asset.stat().st_size:
            raise RuntimeError(f"Missing {filename}")
        rows.append(hashlib.sha256(asset.read_bytes()).hexdigest() + "  " + filename + "\n")
    (dest / "SHA256SUMS").write_text("".join(rows))
    table = (ROOT / "README.md").read_text().split("<!-- downloads -->")[1].strip()
    table = table.replace("/releases/latest/download/", f"/releases/download/{tag}/")
    if not all(f in table for f in files[:-1]):
        raise RuntimeError("Update download links in README.md before releasing.")
    notes = (
        "## Choose your download\n\n"
        + table
        + "\n\nDesktop downloads include scrcpy, ADB, FFmpeg, Python and Qt. "
        "Enable USB debugging and approve your computer on Android. "
        "Some devices require USB drivers or permissions. Windows and macOS downloads lack publisher signing and notarization.\n\n"
        f"[User guide](https://github.com/okiniwasan-ui/orbit/blob/{tag}/docs/guide.md) · "
        f"[Source and notices](https://github.com/okiniwasan-ui/orbit/blob/{tag}/THIRD_PARTY.md) · "
        f"[SHA256 checksums](https://github.com/okiniwasan-ui/orbit/releases/download/{tag}/SHA256SUMS)\n\n"
        "The Python wheel is for manual installations and requires external tools."
    )
    print("".join(rows))
    subprocess.run(
        [
            "gh",
            "release",
            "create",
            tag,
            "--draft",
            "--target",
            os.environ["GITHUB_SHA"],
            "--title",
            f"Orbit {version} · Download and mirror",
            "--notes",
            notes,
            *[str(dest / f) for f in files + ["SHA256SUMS"]],
        ],
        cwd=ROOT,
        check=True,
    )
    info = json.loads(
        subprocess.check_output(
            ["gh", "release", "view", tag, "--json", "assets,isDraft"], cwd=ROOT
        )
    )
    if not info["isDraft"] or len(info["assets"]) != len(files) + 1:
        raise RuntimeError("Unexpected draft status or incomplete asset list")


if __name__ == "__main__":
    main()
