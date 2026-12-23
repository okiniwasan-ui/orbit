"""Launch Android apps in independent scrcpy virtual displays."""

import json
import re
import sys
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtWidgets import QLineEdit, QListWidget, QListWidgetItem

from .core import mirror_args, saved_mapping
from .style import label

PACKAGE = r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+"


def parse_apps(output):
    apps = {}
    for line in re.sub(r"\r?\n {30,}", "  ", output).splitlines():
        match = re.fullmatch(r"\s*[*-]\s+(.+?)\s+(" + PACKAGE + r")\s*", line)
        if match:
            apps[match[2]] = match[1]
    return apps


def app_args(package):
    if not re.fullmatch(PACKAGE, package):
        raise ValueError("Invalid Android package name")
    return ["--new-display=1024x768", "--flex-display", "--keep-active", "--start-app=" + package]


def shortcut(serial, package, platform):
    # Write only literal, allowlisted tokens. Never include arbitrary app labels.
    if not re.fullmatch(r"[A-Za-z0-9.:_-]+", serial):
        raise ValueError("This device identifier cannot be used in a desktop shortcut.")
    flags = ["--serial=" + serial, *app_args(package), "--no-audio", "--no-clipboard-autosync"]
    command = "scrcpy " + " ".join(flags)
    if platform == "win32":
        return ".cmd", "@echo off\r\n" + command + "\r\n"
    if platform == "darwin":
        return (
            ".command",
            '#!/bin/sh\nexport PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"\nexec '
            + command
            + "\n",
        )
    return ".desktop", (
        "[Desktop Entry]\nType=Application\nName=Orbit · "
        + package
        + "\nExec="
        + command
        + "\nIcon=phone\nTerminal=false\n"
    )


class Apps:
    def __init__(self, window):
        self.w = window
        self.favorites = saved_mapping(window.settings, "favorites", list)
        self.generation = 0
        window.add_page("Apps", self.build)
        self.reset()

    def build(self, layout):
        from .ui import row

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search app names or packages…")
        self.search.textChanged.connect(self.render)
        row(layout, self.search, self.w.needs_device("Reload", self.refresh))
        self.items = QListWidget()
        self.items.itemDoubleClicked.connect(lambda _: self.launch(self.w.device))
        layout.addWidget(self.items, 1)
        row(
            layout,
            self.w.needs_device("★  Toggle favorite", self.favorite),
            self.w.needs_device("Desktop shortcut", self.save),
            None,
            self.w.needs_device("Open in window", self.launch, True),
        )
        layout.addWidget(
            label(
                "Runs on your phone in a separate display. Some apps limit secondary displays. Shortcuts use the selected device and need scrcpy on PATH.",
                "caption",
                True,
            )
        )

    def reset(self):
        self.generation += 1
        self.listed = {}
        self.items.clear()
        self.search.clear()

    def refresh(self, d):
        self.reset()
        token = self.generation
        self.w.say("Loading launchable apps…")

        def show(ok, out, err):
            if token != self.generation:
                return
            self.listed = parse_apps(out.decode(errors="replace")) if ok else {}
            self.render()
            self.w.say(
                f"{len(self.listed)} apps available"
                if self.listed
                else err or "No apps found. Check scrcpy 5.2.",
                not self.listed,
            )

        self.w.job("scrcpy", ["--serial=" + d.serial, "--list-apps"], show, 30000)

    def render(self):
        self.items.clear()
        if not self.w.device:
            return
        favorites = self.favorites.get(self.w.device.serial, [])
        query = self.search.text().casefold()
        for package, name in sorted(
            self.listed.items(), key=lambda pair: (pair[0] not in favorites, pair[1].casefold())
        ):
            if query not in (name + " " + package).casefold():
                continue
            item = QListWidgetItem(
                ("★   " if package in favorites else "") + name + "     ·     " + package
            )
            item.setData(Qt.ItemDataRole.UserRole, package)
            self.items.addItem(item)

    def selected(self):
        if item := self.items.currentItem():
            return item.data(Qt.ItemDataRole.UserRole)
        self.w.say("Select an app first.", True)

    def launch(self, d):
        if package := self.selected():
            options = self.w.options()
            options.pop("size", None)
            # scrcpy needs its control channel to launch a virtual display app.
            if options.get("readonly"):
                self.w.say("Turn off view-only mode on Mirror to start apps.", True)
                return
            args = mirror_args(d, options)
            args[1] = "--window-title=Orbit · " + self.listed[package]
            self.w.launch(d, self.listed[package], args + app_args(package))

    def favorite(self, d):
        if package := self.selected():
            favorites = self.favorites.setdefault(d.serial, [])
            if package in favorites:
                favorites.remove(package)
            else:
                favorites.append(package)
            self.w.settings.setValue("favorites", json.dumps(self.favorites))
            self.render()

    def save(self, d):
        if package := self.selected():
            try:
                ext, body = shortcut(d.serial, package, sys.platform)
                desktop = QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.DesktopLocation
                )
                if not desktop or not Path(desktop).is_dir():
                    raise ValueError("Desktop folder unavailable.")
                target = Path(desktop) / ("Orbit-" + package + ext)
                with target.open("x", encoding="utf-8", newline="") as file:
                    file.write(body)
                target.chmod(0o700)
                self.w.say(f"Created {target.name} on the desktop")
            except (OSError, ValueError) as exc:
                self.w.say(exc, True)
