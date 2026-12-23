"""Create independent Linux downloads from the same tested application directory."""

import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from vendor import ROOT, fetch

from orbit import __version__

DIST = ROOT / "dist"
OUT = DIST / "packages"
BUILD = ROOT / "build" / "linux"
TREE = BUILD / "root"
BASE = "Orbit-" + __version__
APP_ID = "io.github.okiniwasan_ui.Orbit"
SUMMARY = "Mirror and control Android devices from your desktop"
HOMEPAGE = "https://github.com/okiniwasan-ui/orbit"
DESKTOP = f"""[Desktop Entry]
Type=Application
Name=Orbit
Comment={SUMMARY}
Exec=orbit-android
Icon={APP_ID}
Terminal=false
Categories=Network;RemoteAccess;
StartupWMClass=Orbit
"""


def write(path, content, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(mode)


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def desktop_tree(bundle, icon):
    if BUILD.exists():
        shutil.rmtree(BUILD)
    shutil.copytree(bundle, TREE / "opt/orbit", symlinks=True)
    write(TREE / "usr/bin/orbit-android", '#!/bin/sh\nexec /opt/orbit/Orbit "$@"\n', 0o755)
    write(TREE / f"usr/share/applications/{APP_ID}.desktop", DESKTOP)
    icons = TREE / "usr/share/icons/hicolor/128x128/apps"
    icons.mkdir(parents=True)
    shutil.copyfile(icon, icons / f"{APP_ID}.png")
    run("desktop-file-validate", TREE / f"usr/share/applications/{APP_ID}.desktop")


def deb():
    # The deb control files must not appear in the other package formats.
    control = TREE / "DEBIAN"
    size = sum(p.stat().st_size for p in TREE.rglob("*") if p.is_file()) // 1024
    write(
        control / "control",
        f"""Package: orbit-android
Version: {__version__}
Architecture: amd64
Section: utils
Priority: optional
Installed-Size: {size}
Maintainer: Orbit contributors <247225029+okiniwasan-ui@users.noreply.github.com>
Homepage: {HOMEPAGE}
Depends: libc6 (>= 2.35), libudev1, libglib2.0-0, libgl1, libegl1, libxkbcommon-x11-0, libxcb-cursor0, libdbus-1-3
Description: {SUMMARY}
 Includes scrcpy, Android Debug Bridge and replay tools.
""",
    )
    target = OUT / f"orbit-android_{__version__}_amd64.deb"
    run("dpkg-deb", "--build", "--root-owner-group", "-Zxz", "-z3", TREE, target)
    shutil.rmtree(control)
    run("dpkg-deb", "--info", target)
    unpack = BUILD / "deb"
    run("dpkg-deb", "-x", target, unpack)
    run(unpack / "opt/orbit/Orbit", "--smoke-test", timeout=55)


def rpm():
    # RPM generates shell scripts using unquoted paths. Work outside checkouts
    # whose names may contain spaces and use an isolated package database.
    with tempfile.TemporaryDirectory(prefix="orbit-rpm-") as folder:
        build_rpm(Path(folder))


def build_rpm(top):
    for sub in ("SPECS", "BUILD", "RPMS", "SRPMS", "SOURCES", "BUILDROOT"):
        (top / sub).mkdir(parents=True, exist_ok=True)
    spec = top / "SPECS" / "orbit.spec"
    write(
        spec,
        f"""%global debug_package %{{nil}}
%global __os_install_post %{{nil}}
%global _build_id_links none
Name: orbit-android
Version: {__version__}
Release: 1
Summary: {SUMMARY}
License: GPL-3.0-only
URL: {HOMEPAGE}
AutoReqProv: no
Requires: libc.so.6(GLIBC_2.35)(64bit), libudev.so.1()(64bit), libglib-2.0.so.0()(64bit)
Requires: libGL.so.1()(64bit), libEGL.so.1()(64bit), libdbus-1.so.3()(64bit)

%description
{SUMMARY}. Includes scrcpy, Android Debug Bridge and replay tools.

%install
mkdir -p "%{{buildroot}}"
cp -a "%{{_sourcedir}}/root/." "%{{buildroot}}/"

%files
%defattr(-,root,root,-)
/opt/orbit
/usr/bin/orbit-android
/usr/share/applications/{APP_ID}.desktop
/usr/share/icons/hicolor/128x128/apps/{APP_ID}.png
""",
    )
    (top / "SOURCES/root").symlink_to(TREE, target_is_directory=True)
    run(
        "rpmbuild",
        "--dbpath",
        top / "db",
        "--define",
        f"_topdir {top}",
        "--define",
        "_binary_payload w5.zstdio",
        "-bb",
        spec,
    )
    file = next((top / "RPMS").rglob("*.rpm"))
    run("rpm", "--dbpath", top / "db", "-K", file)
    run("rpm", "--dbpath", top / "db", "-qp", "--info", file)
    shutil.copyfile(file, OUT / file.name)


def root_owned(info):
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    return info


def arch():
    meta = BUILD / ".PKGINFO"
    size = sum(p.stat().st_size for p in TREE.rglob("*") if p.is_file())
    write(
        meta,
        f"""pkgname = orbit-android
pkgbase = orbit-android
pkgver = {__version__}-1
pkgdesc = {SUMMARY}
url = {HOMEPAGE}
builddate = {int(time.time())}
packager = Orbit contributors
size = {size}
arch = x86_64
license = GPL-3.0-only
depend = glibc>=2.35
depend = glib2
depend = libglvnd
depend = systemd-libs
depend = libxkbcommon-x11
depend = xcb-util-cursor
""",
    )
    raw = BUILD / "orbit.pkg.tar"
    with tarfile.open(raw, "w", format=tarfile.GNU_FORMAT) as tar:
        tar.add(meta, arcname=".PKGINFO", filter=root_owned)
        for root in ("opt", "usr"):
            tar.add(TREE / root, arcname=root, filter=root_owned)
    target = OUT / f"orbit-android-{__version__}-1-x86_64.pkg.tar.zst"
    run("zstd", "-q", "-T2", "-6", "-f", raw, "-o", target)
    run("zstd", "-qt", target)
    run("tar", "-xOf", target, ".PKGINFO")


def appimage(icon):
    runtime = fetch(
        "https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64",
        "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46",
    )
    license_file = fetch(
        "https://raw.githubusercontent.com/AppImage/type2-runtime/fedfad51acc2860b2916a1eef32ba4a500ff31ef/LICENSE",
        "aa154fc9070614bbe7921f89db11efd1dba7a1f3a41685958110e2230f9c0ca1",
        "runtime-license",
    )
    appdir = BUILD / "Orbit.AppDir"
    shutil.copytree(TREE / "opt/orbit", appdir / "orbit", symlinks=True)
    shutil.copyfile(license_file, appdir / "orbit/licenses/AppImage.txt")
    shutil.copyfile(icon, appdir / f"{APP_ID}.png")
    (appdir / ".DirIcon").symlink_to(f"{APP_ID}.png")
    write(appdir / f"{APP_ID}.desktop", DESKTOP.replace("Exec=orbit-android", "Exec=AppRun"))
    write(appdir / "AppRun", '#!/bin/sh\nexec "$(dirname "$0")/orbit/Orbit" "$@"\n', 0o755)
    squash = BUILD / "root.squashfs"
    run(
        "mksquashfs",
        appdir,
        squash,
        "-all-root",
        "-noappend",
        "-no-progress",
        "-comp",
        "zstd",
        "-b",
        "1M",
    )
    target = OUT / f"{BASE}-x86_64.AppImage"
    with target.open("wb") as dest:
        for file in (runtime, squash):
            with file.open("rb") as src:
                shutil.copyfileobj(src, dest)
    target.chmod(0o755)
    run(target, "--appimage-extract-and-run", "--smoke-test", timeout=80)


def package_linux(bundle, icon):
    desktop_tree(bundle, icon)
    deb()
    rpm()
    arch()
    appimage(icon)
    with tarfile.open(OUT / f"{BASE}-linux-x86_64.tar.gz", "w:gz", compresslevel=4) as tar:
        tar.add(bundle, arcname="Orbit", filter=root_owned)
