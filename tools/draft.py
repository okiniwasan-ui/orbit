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

REPO = "https://github.com/okiniwasan-ui/orbit"


def package_names():
    name = "Orbit-" + version
    return [
        f"{name}-Windows-x64.exe",
        f"orbit-android_{version}_amd64.deb",
        f"orbit-android-{version}-1.x86_64.rpm",
        f"orbit-android-{version}-1-x86_64.pkg.tar.zst",
        f"{name}-x86_64.AppImage",
        f"{name}-linux-x86_64.tar.gz",
        f"{name}-macOS-arm64.dmg",
        f"{name}-macOS-x86_64.dmg",
        f"orbit_android-{version}-py3-none-any.whl",
    ]


def release_notes(tag, files):
    table = (ROOT / "README.md").read_text(encoding="utf-8").split("<!-- downloads -->")[1].strip()
    download = f"{REPO}/releases/download/{tag}"
    if not all(f"]({download}/{f})" in table for f in files if not f.endswith(".whl")):
        raise RuntimeError("Update the versioned download links in README.md before releasing.")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    heading, _, entry = changelog.split("\n## ", 2)[1].partition("\n")
    if heading.split(" · ")[0] != version:
        raise RuntimeError("The first changelog entry must match the version being released.")
    highlights = entry.partition("\n### ")[0].strip()
    if not highlights:
        raise RuntimeError("Add release highlights to CHANGELOG.md.")
    notes = (
        f"{highlights}\n\n## Choose your download\n\n{table}\n\n"
        "Desktop downloads include scrcpy, ADB, FFmpeg for replay and joining recordings, Python and Qt. "
        "To upgrade, finish any recordings and quit Orbit first. "
        "Windows and macOS packages lack publisher signing and notarization.\n\n"
        f"[User guide]({REPO}/blob/{tag}/docs/guide.md) · "
        f"[Creator recording]({REPO}/blob/{tag}/docs/creator.md) · "
        f"[Full changes]({REPO}/blob/{tag}/CHANGELOG.md) · "
        f"[Source and notices]({REPO}/blob/{tag}/THIRD_PARTY.md) · "
        f"[SHA256 checksums]({download}/SHA256SUMS)\n\n"
        "The Python wheel is for manual installations and requires external tools."
    )
    return f"Orbit {heading}", notes


def main():
    tag = "v" + version
    dest = ROOT / "dist/packages"
    files = package_names()
    title, notes = release_notes(tag, files)
    hashes = {}
    for filename in sorted(files):
        asset = dest / filename
        if not asset.is_file() or not asset.stat().st_size:
            raise RuntimeError(f"Missing {filename}")
        hashes[filename] = hashlib.sha256(asset.read_bytes()).hexdigest()
    sums = "".join(f"{digest}  {name}\n" for name, digest in hashes.items())
    (dest / "SHA256SUMS").write_bytes(sums.encode())
    hashes["SHA256SUMS"] = hashlib.sha256(sums.encode()).hexdigest()
    print(sums)
    target = os.environ["GITHUB_SHA"]
    subprocess.run(
        [
            "gh",
            "release",
            "create",
            tag,
            "--draft",
            "--target",
            target,
            "--title",
            title,
            "--notes",
            notes,
            *[str(dest / f) for f in files + ["SHA256SUMS"]],
        ],
        cwd=ROOT,
        check=True,
    )
    info = json.loads(
        subprocess.check_output(
            ["gh", "release", "view", tag, "--json", "assets,isDraft,targetCommitish"], cwd=ROOT
        )
    )
    uploaded = {a["name"]: a["digest"] for a in info["assets"] if a["state"] == "uploaded"}
    if not info["isDraft"] or info["targetCommitish"] != target:
        raise RuntimeError("Unexpected draft status or target commit")
    if uploaded != {name: "sha256:" + digest for name, digest in hashes.items()}:
        raise RuntimeError("GitHub's uploaded assets differ from the checked packages")


if __name__ == "__main__":
    main()
