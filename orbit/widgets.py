"""Pick a region in screenshot space, then let scrcpy handle live input."""

import re

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QRubberBand, QVBoxLayout

from .core import mirror_args
from .style import divider, label


def crop_spec(x, y, width, height, rotated):
    if min(width, height) < 64 or min(x, y) < 0:
        raise ValueError("Select an area at least 64 pixels wide and high.")
    if rotated:
        x, y, width, height = y, x, height, width
    # Round edges inward so encoder alignment doesn't reveal extra content.
    left, top = x + x % 2, y + y % 2
    w, h = (x + width - left) // 2 * 2, (y + height - top) // 2 * 2
    if min(w, h) < 64:
        raise ValueError("Make the selection a little larger.")
    return f"{w}:{h}:{left}:{top}"


class Selection(QLabel):
    def __init__(self, changed):
        super().__init__()
        self.changed = changed
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background:#10131c;color:#abb2c7;border-radius:14px;")
        self.setAccessibleName("Phone preview")
        self.setFixedSize(320, 410)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.band = QRubberBand(QRubberBand.Shape.Rectangle, self)
        self.origin = None

    def load(self, pix):
        self.origin = None
        self.band.hide()
        self.source = pix
        if pix is None:
            self.clear()
            self.setText("Preview appears here")
            return
        view = pix.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(view)
        self.area = QRect(
            (self.width() - view.width()) // 2,
            (self.height() - view.height()) // 2,
            view.width(),
            view.height(),
        )

    def mousePressEvent(self, event):
        if self.source and self.area.contains(event.pos()):
            self.origin = event.pos()
            self.band.hide()
            self.changed(None)

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            self.band.setGeometry(
                QRect(self.origin, event.pos()).normalized().intersected(self.area)
            )
            self.band.show()

    def mouseReleaseEvent(self, event):
        if self.origin is None:
            return
        self.mouseMoveEvent(event)
        self.origin = None
        rect = self.band.geometry().translated(-self.area.topLeft())
        sx = self.source.width() / self.area.width()
        sy = self.source.height() / self.area.height()
        self.changed(
            (
                round(rect.x() * sx),
                round(rect.y() * sy),
                int(rect.width() * sx),
                int(rect.height() * sy),
            )
        )


class Widgets:
    def __init__(self, w):
        self.w = w
        self.generation = 0
        w.add_page("Widgets", self.build)
        self.reset()

    def build(self, layout):
        from .ui import card

        line = QHBoxLayout()
        card(layout).addLayout(line)
        self.preview = Selection(self.selection)
        line.addWidget(self.preview)
        line.addSpacing(16)
        controls = QVBoxLayout()
        controls.setSpacing(15)
        line.addLayout(controls, 1)
        controls.addStretch()
        controls.addWidget(
            label(
                "Open a timer or controls on your phone. Get a preview, then drag over the area to keep on top.",
                "caption",
                True,
            )
        )
        self.preview_btn = self.w.needs_device("Get preview", self.capture)
        controls.addWidget(self.preview_btn)
        controls.addWidget(divider())
        self.details = label("", "kicker", True)
        controls.addWidget(self.details)
        self.pin_btn = self.w.needs_device("Pin live widget", self.pin, True)
        controls.addWidget(self.pin_btn)
        controls.addWidget(
            label(
                "Switching apps or rotating your phone changes what the widget shows. The preview stays in memory.",
                "caption",
                True,
            )
        )
        controls.addStretch()
        layout.addStretch()

    def reset(self):
        self.generation += 1
        self.loading = False
        self.preview.load(None)
        self.selection(None)

    def selection(self, rect):
        self.spec = None
        self.details.setText("No region selected")
        if rect:
            try:
                self.spec = crop_spec(*rect, self.rotated)
                w, h = self.spec.split(":")[:2]
                if self.rotated:
                    w, h = h, w
                self.details.setText(f"{w} × {h} pixels selected")
            except ValueError as exc:
                self.details.setText(str(exc))

        self.update_pin()

    def update_pin(self):
        self.preview_btn.setEnabled(
            bool(self.w.device and self.w.device.ready and not self.loading)
        )
        self.preview_btn.setText("Capturing…" if self.loading else "Get preview")
        self.pin_btn.setEnabled(bool(self.spec and self.w.device and self.w.device.ready))

    def capture(self, d):
        self.reset()
        token = self.generation
        self.loading = True
        self.update_pin()
        self.details.setText("Reading display orientation…")

        def got_image(ok, out, err):
            if token != self.generation:
                return
            self.loading = False
            self.update_pin()
            image = QPixmap()
            if not ok or not image.loadFromData(out, "PNG"):
                self.details.setText("Preview unavailable. Try again.")
                self.w.say(err or "Could not load preview.", True)
                return
            self.preview.load(image)
            self.details.setText("Drag to select an area.")
            self.w.say(f"Preview ready · {image.width()} × {image.height()} pixels.")

        def info(ok, out, err):
            if token != self.generation:
                return
            match = re.search(rb"mCurrentOrientation=([0-3])\b", out)
            if not match:
                got_image(
                    False,
                    b"",
                    err or "Couldn't determine screen orientation on this Android build.",
                )
                return
            self.rotated = int(match[1]) % 2 == 1
            self.details.setText("Getting preview…")
            self.w.job("adb", ["-s", d.serial, "exec-out", "screencap", "-p"], got_image)

        self.w.job("adb", ["-s", d.serial, "shell", "dumpsys", "display"], info)

    def pin(self, d):
        if not self.spec:
            self.w.say("Get a preview and select a region first.", True)
            return
        args = mirror_args(d, {"top": True, "mute": True, "private": True, "fps": "30"})
        self.w.launch(d, "Live widget", args + ["--crop=" + self.spec, "--window-width=360"])
