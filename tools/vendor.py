"""Fetch pinned upstream tools. Build the local replay and recording CLI from source."""

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "vendor"
CACHE = Path(os.environ.get("ORBIT_DOWNLOADS", BUILD / "cache"))
MEDIA = ROOT / "dist" / "media"
FFMPEG = "ffmpeg-8.1.4"
FFMPEG_HASH = "8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac"
SCRCPY = {
    ("Linux", "x86_64"): (
        "scrcpy-linux-x86_64-v5.2.tar.gz",
        "b5a13b73dd82d39dd2816b68e28c2f1ef8944d116b29b21b7f0ffd4cda174a9d",
    ),
    ("Windows", "x86_64"): (
        "scrcpy-win64-v5.2.zip",
        "f5f70ed1f7fa09577f1b6d79743623bfd52f325c5e4d3c37eec6771d8234e0fa",
    ),
    ("Darwin", "x86_64"): (
        "scrcpy-macos-x86_64-v5.2.tar.gz",
        "52abe47b42f851d0514c123fee6973e7973603a4f9fa61edadc77aac710daecc",
    ),
    ("Darwin", "arm64"): (
        "scrcpy-macos-aarch64-v5.2.tar.gz",
        "d17e8898825532316eb8b15fb1cd2a2c23059d621b1d5ff5918469c7b2ecf454",
    ),
}


def fetch(url, digest, filename=None):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / (filename or url.rsplit("/", 1)[-1])
    if not path.is_file():
        print("Downloading", url, flush=True)
        tmp = path.with_suffix(path.suffix + ".partial")
        with urlopen(url, timeout=120) as response, tmp.open("wb") as fh:
            shutil.copyfileobj(response, fh)
        tmp.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Digest mismatch for {path}")
    return path


def compile_media(windows):
    folder = BUILD / FFMPEG
    if not (folder / ".git").exists():
        archive = fetch(f"https://ffmpeg.org/releases/{FFMPEG}.tar.xz", FFMPEG_HASH)
        BUILD.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive) as src:
            src.extractall(BUILD, filter="data")
    elif (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=folder, text=True).strip()
        != "b591b1fc0f69af869a2462963b96ef8aeeb456b6"
    ):
        raise ValueError("Unexpected FFmpeg source revision")
    flags = [
        "--disable-autodetect",
        "--disable-debug",
        "--disable-doc",
        "--disable-network",
        "--disable-x86asm",
        "--disable-ffprobe",
        "--disable-ffplay",
        "--disable-everything",
        "--enable-ffmpeg",
        "--enable-protocol=file,pipe",
        "--enable-demuxer=matroska,concat,mov",
        "--enable-muxer=matroska,segment,mp4",
        "--enable-parser=h264,hevc,av1,opus,aac",
        "--enable-decoder=h264",
        "--enable-bsf=extract_extradata,h264_mp4toannexb",
    ]
    if windows:
        flags += [
            "--enable-cross-compile",
            "--cross-prefix=x86_64-w64-mingw32-",
            "--target-os=mingw32",
            "--arch=x86_64",
            "--extra-ldflags=-static",
        ]
    elif sys.platform == "darwin":
        # Match the Qt 6.11 deployment target even on newer build hosts.
        os.environ["MACOSX_DEPLOYMENT_TARGET"] = "13.0"
    subprocess.run(["./configure", *flags], cwd=folder, check=True)
    name = "ffmpeg.exe" if windows else "ffmpeg"
    subprocess.run(["make", "-j", str(min(os.cpu_count() or 2, 6)), name], cwd=folder, check=True)
    MEDIA.mkdir(parents=True, exist_ok=True)
    shutil.copy2(folder / name, MEDIA / name)
    shutil.copyfile(folder / "COPYING.LGPLv2.1", MEDIA / "FFmpeg-LGPL-2.1.txt")


def bundle_tools(dest):
    key = platform.system(), platform.machine().lower().replace("amd64", "x86_64")
    name, digest = SCRCPY[key]
    path = fetch("https://github.com/Genymobile/scrcpy/releases/download/v5.2/" + name, digest)
    BUILD.mkdir(parents=True, exist_ok=True)
    if name.endswith(".zip"):
        with zipfile.ZipFile(path) as src:
            src.extractall(BUILD)
    else:
        with tarfile.open(path) as src:
            src.extractall(BUILD, filter="data")
    folder = BUILD / name.split(".tar.gz")[0].removesuffix(".zip")
    shutil.copytree(folder, dest, ignore=shutil.ignore_patterns("*.vbs", "*.bat"))
    shutil.copytree(MEDIA, dest, dirs_exist_ok=True)
    if not (dest / "scrcpy-server").is_file():
        raise RuntimeError("scrcpy release is missing the matching Android server")


if __name__ == "__main__":
    compile_media("--windows" in sys.argv)
