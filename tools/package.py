"""Freeze Orbit for this machine, render every page, and archive the app."""

import os
import platform
import shutil
import subprocess
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from orbit import __version__


def use_system_glib(bundle):
    """Keep GIO and the desktop's dynamically loaded GVfs modules ABI-compatible."""
    for library in ("glib", "gobject", "gmodule", "gthread", "gio"):
        for path in (bundle / "_internal").glob(f"lib{library}-2.0.so*"):
            path.unlink()


def build():
    os.chdir(ROOT)
    system = platform.system()
    arch = platform.machine().lower().replace("amd64", "x86_64")
    stem = f"Orbit-{__version__}-{system.lower()}-{arch}"
    dist = ROOT / "dist"
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--windowed",
        "--onedir",
        "--name",
        "Orbit",
        "--paths",
        str(ROOT),
        "--log-level",
        "WARN",
        "--osx-bundle-identifier",
        "io.github.okiniwasan-ui.orbit",
        "tools/desktop.py",
    ]
    subprocess.run(args, check=True)
    bundle = dist / ("Orbit.app" if system == "Darwin" else "Orbit")
    if system == "Linux":
        use_system_glib(bundle)
    exe = bundle / {"Windows": "Orbit.exe", "Darwin": "Contents/MacOS/Orbit"}.get(system, "Orbit")
    subprocess.run([str(exe), "--smoke-test"], check=True, cwd=dist, timeout=45)
    folder = dist / "staging" / stem
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    shutil.copytree(bundle, folder / bundle.name, symlinks=True)
    for doc in ("README.md", "LICENSE", "THIRD_PARTY.md", "CHANGELOG.md"):
        shutil.copyfile(ROOT / doc, folder / doc)
    shutil.copytree(ROOT / "docs", folder / "docs")
    notices = folder / "licenses"
    notices.mkdir()
    for name in ("PyQt6", "PyQt6-Qt6", "PyQt6-sip", "PyInstaller"):
        dist_info = metadata.distribution(name)
        for file in dist_info.files:
            if file.name.upper() in ("LICENSE", "LICENSE.TXT", "COPYING.TXT"):
                shutil.copyfile(
                    dist_info.locate_file(file), notices / f"{name}-{dist_info.version}.txt"
                )
                break
    for path in (
        Path(sys.base_prefix) / "LICENSE.txt",
        Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
    ):
        if path.is_file():
            shutil.copyfile(path, notices / "Python.txt")
            break
    (notices / "versions.txt").write_text(
        f"Python {platform.python_version()}\n"
        + "".join(
            f"{name} {metadata.version(name)}\n"
            for name in ("PyQt6", "PyQt6-Qt6", "PyQt6-sip", "PyInstaller")
        )
    )
    dest = dist / "packages"
    dest.mkdir(exist_ok=True)
    filename = shutil.make_archive(
        str(dest / stem),
        "zip" if system == "Windows" else "gztar",
        root_dir=folder.parent,
        base_dir=stem,
    )
    print(filename)


if __name__ == "__main__":
    build()
