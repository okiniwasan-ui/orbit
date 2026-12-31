"""Freeze Orbit for this machine, render every page, and archive the app."""

import errno
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import sysconfig
import time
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


def create_icon():
    from PyQt6.QtWidgets import QApplication

    from orbit.style import logo

    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([])
    icon = ROOT / "build/orbit.png"
    icon.parent.mkdir(parents=True, exist_ok=True)
    size = {"darwin": 1024, "win32": 256}.get(sys.platform, 128)
    if not logo(size).save(str(icon)):
        raise RuntimeError("Failed to render the Orbit logo")
    if sys.platform in ("win32", "darwin"):
        from PIL import Image

        with Image.open(icon) as image:
            image.save(icon.with_suffix(".ico" if os.name == "nt" else ".icns"))
    app.quit()
    return icon


def windows_version():
    """Set the version shown in Explorer on the installed Orbit.exe."""
    from packaging.version import Version

    numbers = (*Version(__version__).release, 0)
    path = ROOT / "build" / "windows-version.txt"
    path.write_text(
        f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, OS=0x40004, fileType=1),
    kids=[StringFileInfo([StringTable('040904b0', [
        StringStruct('FileDescription', 'Orbit Android desktop companion'),
        StringStruct('FileVersion', '{__version__}'),
        StringStruct('OriginalFilename', 'Orbit.exe'),
        StringStruct('ProductName', 'Orbit'),
        StringStruct('ProductVersion', '{__version__}')
    ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])""",
        encoding="utf-8",
    )
    return path


def windows_installer():
    compiler = Path(os.environ["ProgramFiles(x86)"]) / "Inno Setup 6/ISCC.exe"
    iscc = shutil.which("iscc") or str(compiler)
    subprocess.run(
        [iscc, "/Qp", "tools/orbit.iss"],
        env={**os.environ, "ORBIT_VERSION": __version__},
        check=True,
    )
    exe = next((ROOT / "dist/packages").glob("*.exe"))
    # Run only in the disposable Windows build runner.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        dest = ROOT / "build" / "Test installation"
        desktop = Path.home() / "Desktop/Orbit.lnk"
        start = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Orbit.lnk"
        silent = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
        install = [str(exe), *silent, f"/DIR={dest}"]
        subprocess.run(install, check=True, timeout=150)
        if not desktop.is_file() or not start.is_file():
            raise RuntimeError("Default installation must create desktop and Start menu shortcuts")
        subprocess.run([str(dest / "Orbit.exe"), "--smoke-test"], check=True, timeout=90)
        subprocess.run([str(dest / "unins000.exe"), *silent], check=True, timeout=90)
        if desktop.exists() or start.exists():
            raise RuntimeError("Uninstall left an Orbit shortcut behind")
        subprocess.run([*install, "/MERGETASKS=!desktopicon"], check=True, timeout=150)
        if desktop.exists() or not start.is_file():
            raise RuntimeError("Desktop opt-out must keep only the Start menu shortcut")


def detach_image(mount):
    # The smoke test can exit before macOS releases the mounted app.
    # Retry EBUSY briefly without forcing an unmount or hiding other errors.
    for attempt in range(4):
        try:
            subprocess.run(["hdiutil", "detach", mount], check=True, timeout=60)
            return
        except subprocess.CalledProcessError as exc:
            if exc.returncode != errno.EBUSY or attempt == 3:
                raise
            time.sleep(2**attempt)


def macos_image(bundle):
    # macOS attributes an external capture helper's permission request to the app.
    plist = bundle / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info["CFBundleShortVersionString"] = info["CFBundleVersion"] = __version__
    info["LSMinimumSystemVersion"] = "13.0"
    info["NSCameraUsageDescription"] = "Record your selected webcam for a Creator overlay."
    info["NSMicrophoneUsageDescription"] = "Record your selected microphone for Creator commentary."
    plist.write_bytes(plistlib.dumps(info))
    tools = bundle / "Contents/Resources/tools"
    for binary in [
        bundle / "Contents/MacOS/Orbit",
        tools / "adb",
        tools / "scrcpy",
        tools / "ffmpeg",
    ]:
        subprocess.run(["lipo", binary, "-verify_arch", platform.machine()], check=True)
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(bundle)], check=True)
    stage = ROOT / "build" / "disk-image"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    shutil.copytree(bundle, stage / "Orbit.app", symlinks=True)
    (stage / "Applications").symlink_to("/Applications", target_is_directory=True)
    dest = ROOT / f"dist/packages/Orbit-{__version__}-macOS-{platform.machine()}.dmg"
    subprocess.run(
        ["hdiutil", "create", "-format", "UDZO", "-volname", "Orbit", "-srcfolder", stage, dest],
        check=True,
    )
    subprocess.run(["hdiutil", "verify", dest], check=True)
    mount = ROOT / "build" / "mounted-image"
    mount.mkdir(exist_ok=True)
    subprocess.run(
        ["hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, dest],
        check=True,
        timeout=90,
    )
    try:
        app = mount / "Orbit.app"
        subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
        subprocess.run([app / "Contents/MacOS/Orbit", "--smoke-test"], check=True, timeout=60)
    finally:
        detach_image(mount)


def build():
    from vendor import bundle_tools

    os.chdir(ROOT)
    system = platform.system()
    dist = ROOT / "dist"
    icon = create_icon()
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
    if system == "Windows":
        args[3:3] = [
            "--icon",
            str(icon.with_suffix(".ico")),
            "--version-file",
            str(windows_version()),
        ]
    elif system == "Darwin":
        args[3:3] = ["--icon", str(icon.with_suffix(".icns"))]
    subprocess.run(args, check=True)
    bundle = dist / ("Orbit.app" if system == "Darwin" else "Orbit")
    if system == "Linux":
        use_system_glib(bundle)
    exe = bundle / {"Windows": "Orbit.exe", "Darwin": "Contents/MacOS/Orbit"}.get(system, "Orbit")
    folder = bundle / "Contents/Resources" if system == "Darwin" else bundle
    bundle_tools(folder / "tools")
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
    for file in dest.iterdir():
        if file.is_file() and file.name.startswith(("Orbit-", "orbit-android")):
            file.unlink()
    if system == "Darwin":
        macos_image(bundle)
    subprocess.run([str(exe), "--smoke-test"], check=True, cwd=dist, timeout=60)
    if system == "Linux":
        from linux import package_linux

        package_linux(bundle, icon)
    if system == "Windows":
        windows_installer()
    for file in sorted(dest.iterdir()):
        print(file.name, file.stat().st_size)


if __name__ == "__main__":
    build()
