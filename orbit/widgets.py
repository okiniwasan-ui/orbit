"""Pick a region in screenshot space, then let scrcpy handle live input."""

import re

from PyQt6.QtCore import QObject, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QRubberBand, QStyle, QVBoxLayout

from .core import mirror_args
from .storage import decode_screenshot
from .style import divider, label


def source_span(start, length, source, view):
    # Map both edges independently. Keep only whole pixels inside the drag.
    first = (start * source + view - 1) // view
    end = (start + length) * source // view
    return first, end - first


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
    instructions = "Space selects the center. Arrows move. Shift+arrows resize. Esc clears."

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

    def load(self, view, source_size=None):
        self.origin = None
        self.band.hide()
        self.source_size = source_size
        self.setAccessibleDescription(self.instructions)
        if view is None:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.clear()
            self.setText("Preview appears here")
            return
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setPixmap(QPixmap.fromImage(view))
        # Match QLabel's centering even when the thumbnail has an odd dimension.
        self.area = QStyle.alignedRect(
            self.layoutDirection(), self.alignment(), view.size(), self.contentsRect()
        )

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.hasFocus():
            # Draw inside the frame without shifting the thumbnail's coordinates.
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#b4b9ff"), 2))
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 13, 13)
            painter.end()

    def keyPressEvent(self, event):
        if not self.source_size or self.origin is not None:
            return super().keyPressEvent(event)
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.clear_region()
            return
        area = self.area
        if key == Qt.Key.Key_Space:
            rect = QRect(0, 0, max(1, area.width() // 2), max(1, area.height() // 2))
            rect.moveCenter(area.center())
        else:
            step = 8 if event.modifiers() & Qt.KeyboardModifier.ControlModifier else 1
            delta = {
                Qt.Key.Key_Left: (-step, 0),
                Qt.Key.Key_Right: (step, 0),
                Qt.Key.Key_Up: (0, -step),
                Qt.Key.Key_Down: (0, step),
            }.get(key)
            if delta is None or self.band.isHidden():
                return super().keyPressEvent(event)
            dx, dy = delta
            rect = self.band.geometry()
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                rect.setRight(max(rect.left(), min(area.right(), rect.right() + dx)))
                rect.setBottom(max(rect.top(), min(area.bottom(), rect.bottom() + dy)))
            else:
                dx = max(area.left() - rect.left(), min(dx, area.right() - rect.right()))
                dy = max(area.top() - rect.top(), min(dy, area.bottom() - rect.bottom()))
                rect.translate(dx, dy)
            if rect == self.band.geometry():
                return
        self.band.setGeometry(rect)
        self.band.show()
        self.commit_region()

    def clear_region(self):
        self.band.hide()
        self.setAccessibleDescription(self.instructions)
        self.changed(None)

    def mousePressEvent(self, event):
        if self.source_size and self.area.contains(event.pos()):
            self.origin = event.pos()
            self.clear_region()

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
        self.commit_region()

    def commit_region(self):
        rect = self.band.geometry().translated(-self.area.topLeft())
        x, width = source_span(
            rect.x(), rect.width(), self.source_size.width(), self.area.width()
        )
        y, height = source_span(
            rect.y(), rect.height(), self.source_size.height(), self.area.height()
        )
        self.changed((x, y, width, height))


class Widgets(QObject):
    preview_ready = pyqtSignal(int, QSize, QImage)

    def __init__(self, w):
        super().__init__(w)
        self.preview_ready.connect(self.finish_preview)
        self.w = w
        self.generation = 0
        w.add_page("Widgets", self.build)
        self.reset()

    def build(self, layout):
        from .ui import card

        line = QHBoxLayout()
        card(layout).addLayout(line)
        line.addSpacing(16)
        controls = QVBoxLayout()
        controls.setSpacing(15)
        line.addLayout(controls, 1)
        controls.addStretch()
        controls.addWidget(
            label(
                "Open a timer or controls on your phone, then get a preview.",
                "caption",
                True,
            )
        )
        self.preview_btn = self.w.needs_device("Get preview", self.capture)
        controls.addWidget(self.preview_btn)
        # Keep the preview on the left, between Get preview and Pin in tab order.
        self.preview = Selection(self.selection)
        line.insertWidget(0, self.preview)
        controls.addWidget(divider())
        self.help = label("Drag to select an area. " + Selection.instructions, "caption", True)
        controls.addWidget(self.help)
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
        self.help.hide()
        self.preview.load(None)
        self.selection(None)

    def selection(self, rect):
        self.spec = None
        message = "No region selected"
        if rect:
            try:
                self.spec = crop_spec(*rect, self.rotated)
                w, h, x, y = self.spec.split(":")
                if self.rotated:
                    w, h, x, y = h, w, y, x
                message = f"{w} × {h} pixels selected"
                description = f"Selection at {x}, {y}, width {w}, height {h} pixels."
            except ValueError as exc:
                description = message = str(exc)
            self.preview.setAccessibleDescription(f"{description} {Selection.instructions}")

        # Moving the same-sized region shouldn't relayout the controls.
        if self.details.text() != message:
            self.details.setText(message)
        self.update_pin()

    def update_pin(self):
        self.preview_btn.setEnabled(
            bool(self.w.device and self.w.device.ready and not self.loading)
        )
        self.preview_btn.setText("Capturing…" if self.loading else "Get preview")
        self.pin_btn.setEnabled(bool(self.spec and self.w.device and self.w.device.ready))

    def prepare_preview(self, token, data, bounds):
        # Only the thumbnail and original dimensions go back to the dashboard.
        try:
            image = decode_screenshot(data)
            size = image.size()
            view = QImage()
            if not image.isNull():
                view = image.scaled(
                    bounds,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
        except (ValueError, RuntimeError, OSError):
            size, view = QSize(), QImage()
        self.preview_ready.emit(token, size, view)

    def finish_preview(self, token, size, view, error=""):
        if token != self.generation or self.w.closing:
            return
        self.loading = False
        self.update_pin()
        if view.isNull():
            if self.preview.hasFocus():
                self.preview_btn.setFocus()
            self.preview.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.details.setText("Preview unavailable. Try again.")
            self.w.say(error or "Could not load preview.", True)
            return
        self.preview.load(view, size)
        self.help.show()
        self.details.setText("No region selected")
        self.w.say(f"Preview ready · {size.width()} × {size.height()} pixels.")

    def capture(self, d):
        if self.loading:
            return
        self.reset()
        token = self.generation
        self.loading = True
        # Move focus before disabling the button, never on a late success.
        if self.preview_btn.hasFocus():
            self.preview.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.preview.setFocus()
        self.update_pin()
        self.details.setText("Reading display orientation…")

        def got_image(ok, out, err):
            if token != self.generation:
                return
            if not ok:
                self.finish_preview(token, QSize(), QImage(), err)
                return
            bounds = self.preview.size()
            self.w.storage.local_jobs.start(lambda: self.prepare_preview(token, out, bounds))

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
