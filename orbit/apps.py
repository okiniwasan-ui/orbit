"""Launch Android apps in independent scrcpy virtual displays."""

import json
import os
import re
import shlex
import sys
from pathlib import Path

from PyQt6.QtCore import QModelIndex, QPoint, QSize, QSortFilterProxyModel, QStandardPaths, Qt
from PyQt6.QtGui import QColor, QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import QLineEdit, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from .core import mirror_args, saved_mapping
from .style import ActionList, WheelScroll, label, list_hint

FAVORITE_ORDER = Qt.ItemDataRole.UserRole + 3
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


def _shortcut_token(value, platform):
    if any(c in value for c in "\r\n\0"):
        raise ValueError("Invalid path for an Orbit shortcut.")
    if platform == "win32":
        if '"' in value:
            raise ValueError("Invalid Windows shortcut path.")
        return '"' + value.replace("%", "%%") + '"'
    elif platform == "darwin":
        return shlex.quote(value)
    else:
        # Escape shell-reserved characters, then Desktop Entry string escapes.
        return (
            '"'
            + re.sub(r'([\\`"$])', r"\\\1", value).replace("\\", "\\\\").replace("%", "%%")
            + '"'
        )


def shortcut(serial, package, platform, launcher=None, *, software=False, scrcpy=None, adb=None):
    # Write only literal, allowlisted tokens. Never include arbitrary app labels.
    if not re.fullmatch(r"[A-Za-z0-9.:_-]+", serial):
        raise ValueError("This device identifier cannot be used in a desktop shortcut.")
    flags = ["--serial=" + serial, *app_args(package), "--no-audio", "--no-clipboard-autosync"]
    if launcher:
        flags = ["--launch-app", serial, package]
    elif software:
        flags.append("--hwdec=disabled")
    executable = launcher or scrcpy
    if executable:
        program = _shortcut_token(executable, platform)
    else:
        program = "scrcpy"
    # The packaged launcher reads current settings itself. Python shortcuts
    # start scrcpy directly, so pass the same ADB path as the dashboard.
    use_adb = adb and not launcher
    command = program + " " + " ".join(flags)
    if platform == "win32":
        if use_adb:
            command = "set " + _shortcut_token("ADB=" + adb, platform) + "\r\n" + command
        return ".cmd", "@echo off\r\nsetlocal DisableDelayedExpansion\r\n" + command + "\r\n"
    if platform == "darwin":
        setup = "export ADB=" + _shortcut_token(adb, platform) + "\n" if use_adb else ""
        return (
            ".command",
            '#!/bin/sh\nexport PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"\n'
            + setup + "exec " + command + "\n",
        )
    if use_adb:
        command = "/usr/bin/env " + _shortcut_token("ADB=" + adb, platform) + " " + command
    return ".desktop", (
        "[Desktop Entry]\nType=Application\nName=Orbit · "
        + package
        + "\nExec="
        + command
        + "\nIcon=phone\nTerminal=false\n"
    )


class AppRow(QStyledItemDelegate):
    """Keep the full accessible label, with a separate column for the package."""

    def sizeHint(self, option, index):
        return QSize(100, max(46, option.fontMetrics.height() + 20))

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.widget.style().drawControl(
            QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget
        )
        painter.save()
        rect = opt.rect.adjusted(14, 0, -14, 0)
        package = index.data(Qt.ItemDataRole.UserRole)
        name = index.data(Qt.ItemDataRole.UserRole + 2)
        align = Qt.AlignmentFlag.AlignVCenter
        metrics = painter.fontMetrics()
        width = min(rect.width() // 2, metrics.horizontalAdvance(package) + 4)
        painter.setPen(QColor("#b9bfd4"))
        painter.drawText(
            rect,
            align | Qt.AlignmentFlag.AlignRight,
            metrics.elidedText(package, Qt.TextElideMode.ElideMiddle, width),
        )
        painter.setPen(QColor("#f3f5fa"))
        painter.drawText(
            rect,
            align | Qt.AlignmentFlag.AlignLeft,
            metrics.elidedText(name, Qt.TextElideMode.ElideRight, rect.width() - width - 18),
        )
        painter.restore()


class Apps:
    def __init__(self, window):
        self.w = window
        self.favorites = {
            serial: [pkg for pkg in packages if isinstance(pkg, str)]
            for serial, packages in saved_mapping(window.settings, "favorites", list).items()
        }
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
        self.reload = self.w.needs_device("Reload", self.refresh)
        row(layout, self.search, self.matches, self.reload)
        self.items = ActionList()
        self.items.setUniformItemSizes(True)
        self.items.setItemDelegate(AppRow(self.items))
        self.items.setAccessibleName("Installed apps")
        self.hint = list_hint(self.items, "Apps")
        self.source = QStandardItemModel(self.items)
        self.results = QSortFilterProxyModel(self.items)
        self.results.setSourceModel(self.source)
        self.results.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        self.results.setSortRole(FAVORITE_ORDER)
        self.results.sort(0)
        self.items.setModel(self.results)
        self.items.activated.connect(lambda _: self.launch(self.w.device))
        self.scroll = WheelScroll(self.items)
        layout.addWidget(self.items, 1)
        self.star = self.w.needs_device("Favorite", self.favorite)
        self.shortcut = self.w.needs_device("Create shortcut", self.save)
        self.open = self.w.needs_device("Open in window", self.launch, True)
        self.shortcut.setToolTip("Create a desktop shortcut for the selected phone")
        self.open.setToolTip("Some apps do not support secondary displays")
        row(layout, self.star, self.shortcut, None, self.open)
        self.items.selectionModel().selectionChanged.connect(self.update_actions)

    def update_actions(self):
        d = self.w.device
        self.reload.setEnabled(bool(d and d.ready and not self.loading))
        self.reload.setText("Loading…" if self.loading else "Reload")
        pkg = self.items.selected_index().data(Qt.ItemDataRole.UserRole)
        active = bool(d and d.ready and pkg)
        for btn in (self.star, self.shortcut, self.open):
            btn.setEnabled(active)
        favorite = active and pkg in self.favorites.get(d.serial, [])
        self.star.setText("Unfavorite" if favorite else "Favorite")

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
        self.show_count()

        def show(ok, out, err):
            if token != self.generation:
                return
            self.loading = False
            listed = parse_apps(out.decode(errors="replace")) if ok else {}
            if listed == self.listed:
                self.show_count()
            else:
                self.listed = listed
                self.render()
            if not ok:
                self.w.say(err or "Could not load apps. Check scrcpy in Setup.", True)
            elif self.w.heading.text() == "Apps":
                self.w.say(f"Loaded {len(self.listed)} apps from {d.model}.")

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
        message = ""
        if not self.w.device or not self.w.device.ready:
            message = "Connect a phone to see its apps."
        elif not total:
            message = "Loading apps…" if self.loading else "No apps found. Try Reload."
        elif not self.results.rowCount():
            message = "No matches. Try another name or package."
        self.hint(message)
        self.update_actions()
        if not total:
            self.matches.clear()
            return
        self.matches.setText(
            f"{self.results.rowCount()} of {total}"
            if self.search.text()
            else ("1 app" if total == 1 else f"{total} apps")
        )

    def mark_favorite(self, item, package, favorite, rank):
        name = self.listed[package]
        item.setText(("★   " if favorite else "") + name + "     ·     " + package)
        item.setData(("★  " if favorite else "") + name, Qt.ItemDataRole.UserRole + 2)
        # Source rows stay alphabetical. Negative ranks put favorites first
        # without changing the order of apps with identical labels.
        item.setData(rank - len(self.listed) if favorite else rank, FAVORITE_ORDER)

    def render(self):
        previous = self.items.selected_index().data(Qt.ItemDataRole.UserRole)
        # The user may have scrolled away from the selection while Reload ran.
        bar = self.items.verticalScrollBar()
        position = bar.value()
        first = self.items.indexAt(QPoint(0, 0))
        anchor = first.data(Qt.ItemDataRole.UserRole)
        offset = self.items.visualRect(first).top()
        self.scroll.motion.stop()
        self.source.clear()
        if not self.w.device:
            return
        favorites = set(self.favorites.get(self.w.device.serial, []))
        rows = []
        selected = None
        visible = None
        for package, name in sorted(self.listed.items(), key=lambda pair: pair[1].casefold()):
            item = QStandardItem()
            self.mark_favorite(item, package, package in favorites, len(rows))
            item.setData(package, Qt.ItemDataRole.UserRole)
            item.setData((name + " " + package).casefold(), Qt.ItemDataRole.UserRole + 1)
            item.setToolTip(package)
            rows.append(item)
            if package == previous:
                selected = item
            if package == anchor:
                visible = item

        self.source.invisibleRootItem().appendRows(rows)
        if selected is not None:
            self.items.setCurrentIndex(self.results.mapFromSource(selected.index()))
        if position and visible is not None:
            index = self.results.mapFromSource(visible.index())
            if index.isValid():
                position = bar.value() + self.items.visualRect(index).top() - offset
        bar.setValue(position)
        self.show_count()

    def selected(self):
        if package := self.items.selected_index().data(Qt.ItemDataRole.UserRole):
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
            self.scroll.motion.stop()
            index = self.results.mapToSource(self.items.selected_index())
            self.mark_favorite(
                self.source.itemFromIndex(index), package, package in favorites, index.row()
            )
            self.items.scrollTo(self.items.selected_index())
            self.update_actions()
            action = "Added to favorites" if package in favorites else "Removed from favorites"
            self.w.say(f"{action} · {self.listed[package]}")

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
                ext, body = shortcut(
                    d.serial,
                    package,
                    sys.platform,
                    launcher,
                    software=self.w.software.isChecked(),
                    scrcpy=self.w.tools["scrcpy"],
                    adb=self.w.tools["adb"],
                )
                desktop = QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.DesktopLocation
                )
                if not desktop or not Path(desktop).is_dir():
                    raise ValueError("Desktop folder unavailable.")
                target = Path(desktop) / ("Orbit-" + package + ext)
                try:
                    with target.open("x", encoding="utf-8", newline="") as file:
                        file.write(body)
                except FileExistsError:
                    regular = not target.is_symlink() and target.is_file()
                    self.w.say(
                        "Shortcut already exists. Move or rename it, then try again.",
                        True,
                        path=target if regular else target.parent,
                    )
                    return
                target.chmod(0o700)
                self.w.say(f"Created {target.name} on the desktop", path=target)
            except (OSError, ValueError) as exc:
                self.w.say(exc, True)
