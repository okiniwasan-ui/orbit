"""Launch Android apps in independent scrcpy virtual displays."""

import json
import os
import re
import shlex
import sys
from pathlib import Path

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel, QStandardPaths, Qt
from PyQt6.QtGui import QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import QLineEdit, QListView

from .core import mirror_args, saved_mapping
from .style import WheelScroll, label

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


def shortcut(serial, package, platform, launcher=None):
    # Write only literal, allowlisted tokens. Never include arbitrary app labels.
    if not re.fullmatch(r"[A-Za-z0-9.:_-]+", serial):
        raise ValueError("This device identifier cannot be used in a desktop shortcut.")
    flags = ["--serial=" + serial, *app_args(package), "--no-audio", "--no-clipboard-autosync"]
    program = "scrcpy"
    if launcher:
        if any(c in launcher for c in "\r\n\0"):
            raise ValueError("Invalid path for an Orbit shortcut.")
        flags = ["--launch-app", serial, package]
        if platform == "win32":
            if '"' in launcher:
                raise ValueError("Invalid Windows shortcut path.")
            program = '"' + launcher.replace("%", "%%") + '"'
        elif platform == "darwin":
            program = shlex.quote(launcher)
        else:
            # Escape shell-reserved characters, then Desktop Entry string escapes.
            program = (
                '"'
                + re.sub(r'([\\`"$])', r"\\\1", launcher).replace("\\", "\\\\").replace("%", "%%")
                + '"'
            )
    command = program + " " + " ".join(flags)
    if platform == "win32":
        return ".cmd", "@echo off\r\nsetlocal DisableDelayedExpansion\r\n" + command + "\r\n"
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
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Search apps")
        self.search.textChanged.connect(self.filter_apps)
        self.matches = label("", "caption")
        self.matches.setFixedSize(100, 26)
        self.matches.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row(layout, self.search, self.matches, self.w.needs_device("Reload", self.refresh))
        self.items = QListView()
        self.items.setUniformItemSizes(True)
        self.items.setEditTriggers(QListView.EditTrigger.NoEditTriggers)
        self.source = QStandardItemModel(self.items)
        self.results = QSortFilterProxyModel(self.items)
        self.results.setSourceModel(self.source)
        self.results.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        self.items.setModel(self.results)
        self.items.doubleClicked.connect(lambda _: self.launch(self.w.device))
        self.scroll = WheelScroll(self.items)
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
                "Runs on your phone in a separate display. Some apps limit secondary displays. Shortcuts use the selected device.",
                "caption",
                True,
            )
        )

    def reset(self):
        self.loading = False
        self.generation += 1
        self.listed = {}
        self.source.clear()
        self.search.clear()
        self.show_count()

    def refresh(self, d):
        if self.loading:
            return
        self.loading = True
        token = self.generation
        self.w.say("Loading launchable apps…")

        def show(ok, out, err):
            if token != self.generation:
                return
            self.loading = False
            self.listed = parse_apps(out.decode(errors="replace")) if ok else {}
            self.render()
            self.w.say(
                f"{len(self.listed)} apps available"
                if self.listed
                else err or "No apps found. Check scrcpy 5.2.",
                not self.listed,
            )

        self.w.job("scrcpy", ["--serial=" + d.serial, "--list-apps"], show, 30000)

    def filter_apps(self, text):
        # Never silently retarget a launch or shortcut when a row disappears.
        self.scroll.motion.stop()
        previous = self.items.currentIndex().data(Qt.ItemDataRole.UserRole)
        self.results.setFilterFixedString(text.casefold())
        if self.items.currentIndex().data(Qt.ItemDataRole.UserRole) != previous:
            self.items.setCurrentIndex(QModelIndex())

        self.show_count()

    def show_count(self):
        total = len(self.listed)
        self.matches.setText(
            f"{self.results.rowCount()} of {total}"
            if self.search.text()
            else ("1 app" if total == 1 else f"{total} apps")
        )

    def render(self):
        previous = self.items.currentIndex().data(Qt.ItemDataRole.UserRole)
        self.source.clear()
        if not self.w.device:
            return
        favorites = set(self.favorites.get(self.w.device.serial, []))
        for package, name in sorted(
            self.listed.items(), key=lambda pair: (pair[0] not in favorites, pair[1].casefold())
        ):
            item = QStandardItem(
                ("★   " if package in favorites else "") + name + "     ·     " + package
            )
            item.setData(package, Qt.ItemDataRole.UserRole)
            item.setData((name + " " + package).casefold(), Qt.ItemDataRole.UserRole + 1)
            self.source.appendRow(item)
            if package == previous:
                self.items.setCurrentIndex(self.results.mapFromSource(item.index()))

        self.show_count()

    def selected(self):
        if package := self.items.currentIndex().data(Qt.ItemDataRole.UserRole):
            return package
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
                launcher = None
                if getattr(sys, "frozen", False):
                    launcher = (
                        os.environ.get("APPIMAGE", sys.executable)
                        if sys.platform == "linux"
                        else sys.executable
                    )
                ext, body = shortcut(d.serial, package, sys.platform, launcher)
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
