"""Decorative, locally drawn artwork for the mirror panel."""

from random import Random

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QFrame


def sky(p):
    """A small night skyline in the phone screen's local coordinates."""
    background = QLinearGradient(0, 0, 0, 203)
    for location, color in [
        (0, "#191d56"),
        (0.36, "#6456ce"),
        (0.57, "#dc97ec"),
        (0.70, "#ffcdab"),
        (1, "#574397"),
    ]:
        background.setColorAt(location, QColor(color))
    p.fillRect(0, 0, 110, 215, background)
    p.setPen(Qt.PenStyle.NoPen)
    stars(p, 110, 95, 47)
    glow = QRadialGradient(64, 100, 53)
    glow.setColorAt(0, QColor("#ffecde"))
    glow.setColorAt(1, QColor("#00ffcede"))
    p.fillRect(0, 40, 110, 120, glow)
    p.setBrush(QColor("#fff6e7"))
    p.drawEllipse(QPointF(64, 100), 17, 17)
    for color, points in [
        ("#ad76c8", [(0, 108), (15, 101), (31, 111), (53, 123), (80, 111), (100, 98), (110, 105)]),
        ("#7957ba", [(0, 99), (12, 111), (22, 115), (45, 132), (77, 119), (93, 117), (110, 104)]),
        ("#44358c", [(0, 117), (13, 121), (39, 138), (76, 130), (90, 122), (110, 115)]),
        ("#231e61", [(0, 128), (35, 145), (60, 151), (93, 136), (110, 123)]),
        ("#17173e", [(0, 139), (33, 148), (77, 166), (110, 136)]),
    ]:
        ridge = QPainterPath(QPointF(0, 215))
        for x, y in points:
            ridge.lineTo(x, y)
        ridge.lineTo(110, 215)
        p.fillPath(ridge, QColor(color))


def stars(p, width, height, count):
    random = Random(12)
    for _ in range(count):
        r = random.uniform(0.22, 1.1)
        p.setBrush(QColor(225, 234, 255, random.randrange(65, 225)))
        p.drawEllipse(QPointF(random.random() * width, random.random() * height), r, r)


def phone(p):
    p.rotate(12)
    p.translate(-61, -66)
    rim = QLinearGradient(0, 0, 120, 50)
    for at, color in [(0, "#f1eaff"), (0.4, "#a7a5dd"), (0.9, "#4b5085"), (1, "#c4c6ff")]:
        rim.setColorAt(at, QColor(color))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(rim)
    p.drawRoundedRect(QRectF(-1, 46, 4, 29), 2, 2)
    p.drawRoundedRect(QRectF(121, 61, 4, 24), 2, 2)
    p.drawRoundedRect(QRectF(0, 0, 124, 235), 22, 22)
    p.setBrush(QColor("#0b0c1c"))
    p.drawRoundedRect(QRectF(2, 2, 120, 230), 20, 20)
    p.translate(7, 7)
    screen = QPainterPath()
    screen.addRoundedRect(QRectF(0, 0, 110, 215), 16, 16)
    p.setClipPath(screen, Qt.ClipOperation.IntersectClip)
    sky(p)
    p.setBrush(QColor("#0a0b16"))
    p.drawEllipse(QPointF(55, 8), 3.2, 3.2)


class Banner(QFrame):
    """Cache the landscape so changes to controls don't re-render it."""

    _art = None

    def paintEvent(self, event):
        ratio = self.devicePixelRatioF()
        if self._art is None or self._key != (self.size(), ratio):
            self._key = (self.size(), ratio)
            self._art = QPixmap(self.size() * ratio)
            self._art.setDevicePixelRatio(ratio)
            self._art.fill(Qt.GlobalColor.transparent)
            self.draw_background()
        QPainter(self).drawPixmap(0, 0, self._art)

    def draw_background(self):
        p = QPainter(self._art)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 18, 18)
        p.setClipPath(clip)
        w, h = self.width(), self.height()
        x = w - min(w * 0.22, 178)
        gradient = QRadialGradient(x, h, 320)
        gradient.setColorAt(0, QColor("#8b79ee"))
        gradient.setColorAt(0.48, QColor("#49419b"))
        gradient.setColorAt(1, QColor("#20233e"))
        p.fillRect(self.rect(), gradient)
        p.setPen(Qt.PenStyle.NoPen)
        p.translate(x - 285, 0)
        stars(p, 460, h, 112)
        p.translate(285, h * 0.55)
        p.save()
        p.rotate(-20)
        for a, b in [(213, 70), (274, 110), (320, 148)]:
            p.setPen(QPen(QColor(202, 208, 255, 66), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(), a, b)
        p.setPen(Qt.PenStyle.NoPen)
        for px, py, r, col in [
            (-187, -33, 4, "#d9d8ff"),
            (154, 48, 5, "#ffe2d4"),
            (-123, 62, 2, "#b7ceff"),
        ]:
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(px, py), r, r)
        p.restore()
        p.save()
        phone(p)
        p.restore()
        p.resetTransform()
        shade = QLinearGradient(w * 0.36, 0, w * 0.72, 0)
        shade.setColorAt(0, QColor("#20233e"))
        shade.setColorAt(1, QColor("#0020233e"))
        p.fillRect(self.rect(), shade)
        p.setPen(QPen(QColor(190, 199, 255, 55), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(clip)
        p.end()
