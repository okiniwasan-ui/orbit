from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QVariantAnimation,
)
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QLabel,
    QPushButton,
    QStyle,
    QStyleOptionButton,
    QWidget,
)

THEME = """
QWidget { background: transparent; color: #f0f1f7; font-size: 14px; }
QMainWindow, QDialog, QMessageBox, QScrollArea, #body { background: #101117; }
#rail { background: #15161e; border-right: 1px solid #2c2d37; }
#card { background: #1a1c26; border: 1px solid #30323e; border-radius: 14px; }
#brand { font-size: 23px; font-weight: 700; }
#heading { font-size: 26px; font-weight: 700; }
#subtitle { font-size: 17px; font-weight: 600; }
#caption { font-size: 12px; color: #b1b6cb; }
#kicker { color: #a39bf8; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
#notice { color: #a5acbf; font-size: 13px; }
#error { color: #ffb3a8; font-size: 13px; }
QPushButton, QComboBox, QLineEdit, QSpinBox, QListView, QPlainTextEdit {
 background: #262935; border-radius: 8px; border: 1px solid #373a49; padding: 8px 12px; min-height: 19px;
}
QPushButton { font-weight: 500; }
QPushButton:hover, QComboBox:hover { background: #333746; border-color: #54586b; }
QPushButton:pressed { background: #464b59; }
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QListView:focus { border: 1px solid #a49aff; }
QPushButton#primary { color: white; background: #6a51dd; border-color: #806cee; font-weight: 600; padding: 10px 18px; }
QPushButton#primary:hover { background: #755bea; }
QPushButton#nav { text-align: left; padding: 11px 13px; background: transparent; border-color: transparent; color: #babed0; }
QPushButton#nav:hover { background: #21232c; }
QPushButton#nav:checked { background: #2e294b; color: #e2dcff; font-weight: 600; }
QPushButton:disabled, QPushButton#primary:disabled { color: #9397a9; background: #292b37; border-color: #303240; }
QLineEdit, QComboBox, QComboBox QAbstractItemView, QListView, QPlainTextEdit { background: #15161e; selection-background-color: #4a427b; }
QComboBox { padding-right: 24px; }
QComboBox::drop-down { width: 24px; border: none; }
QCheckBox { spacing: 9px; padding: 3px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #63687d; background: #15161e; border-radius: 5px; }
QCheckBox::indicator:checked { background: #aa9bff; border: 3px solid #6350c8; width: 12px; height: 12px; }
QListView::item { padding: 7px; border-radius: 5px; }
QListView::item:selected { background: #403866; }
QListView::item:hover:!selected { background: #252631; }
#hero { background: qlineargradient(x1:0, y1:0, x2:1, y2:0.6, stop:0 #202134, stop:0.58 #24223d, stop:1 #332956); border-radius: 16px; border: 1px solid #413960; }
#model { font-size: 22px; font-weight: 600; }
#online { color: #75e6c2; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
#marker { background: #b6a4ff; border-radius: 2px; }
QPushButton#nav:focus, QPushButton#primary:focus, QPushButton#preset:focus { border-color: #d8cfff; }
QPushButton#primary:pressed { background: #5943be; }
#segments { background: #11131b; border-radius: 10px; }
QPushButton#preset { background: transparent; color: #bec1d4; padding: 6px 10px; border-color: transparent; font-size: 13px; }
QPushButton#preset:hover { background: #242536; }
QPushButton#preset:checked { background: #3e356a; color: #f2efff; border-color: #61529a; }
QPushButton#preset:checked:focus { border-color: #d8cfff; }
QCheckBox#switch::indicator, QCheckBox#switch::indicator:checked {
  background: transparent; border: none; width: 34px; height: 20px;
}
QCheckBox:disabled { color: #8c90a5; }
QScrollBar:vertical { width: 10px; background: transparent; margin: 0; }
QScrollBar::handle:vertical { background: #494c60; min-height: 35px; border-radius: 4px; }
QScrollBar::handle:vertical:hover { background: #757694; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { color: white; background: #292b37; padding: 6px; }
"""


def label(text, kind="", wrap=False):
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setText(text)
    widget.setObjectName(kind)
    widget.setWordWrap(wrap)
    return widget


def button(text, action, primary=False):
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("primary")
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(lambda: action())
    return widget


def logo():
    pix = QPixmap(128, 128)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(64, 64)
    p.rotate(-35)
    p.setPen(QPen(QColor("#a597ff"), 8))
    p.drawEllipse(QRectF(-57, -24, 114, 48))
    p.setBrush(QColor("#8e79ff"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QRectF(-36, -36, 72, 72))
    p.setBrush(QColor("#efeaff"))
    p.drawEllipse(QRectF(32, -27, 19, 19))
    p.end()
    return pix


def nav_icon(name):
    """Draw small line icons at double resolution, independent of system fonts."""
    pix = QPixmap(54, 40)
    pix.fill(Qt.GlobalColor.transparent)
    pix.setDevicePixelRatio(2)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(
        QPen(
            QColor("#c4bbed"),
            1.55,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    if name == "Mirror":
        p.drawRoundedRect(QRectF(4.5, 1.5, 11, 17), 2, 2)
        p.drawLine(9, 16, 11, 16)
    elif name == "Wireless":
        for r in (5, 9, 13):
            p.drawArc(QRectF(10 - r, 17 - r, 2 * r, 2 * r), 45 * 16, 90 * 16)
        p.drawEllipse(QPointF(10, 16), 0.7, 0.7)
    elif name == "Apps":
        for x in (2, 11.5):
            for y in (2, 11.5):
                p.drawRoundedRect(QRectF(x, y, 6.5, 6.5), 1.5, 1.5)
    elif name == "Files":
        path = QPainterPath(QPointF(2, 4))
        for x, y in [(8, 4), (10, 6), (18, 6), (18, 16), (2, 16)]:
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(2, 8, 18, 8)
    elif name == "Capture":
        p.drawRoundedRect(QRectF(1.5, 5, 17, 12), 2, 2)
        p.drawEllipse(QPointF(10, 11), 3.2, 3.2)
        p.drawLine(7, 2, 13, 2)
    elif name == "Widgets":
        p.drawRoundedRect(QRectF(2, 3, 16, 14), 2, 2)
        p.drawLine(8, 3, 8, 17)
        p.drawLine(8, 10, 18, 10)
    elif name == "Replay":
        p.drawArc(QRectF(3, 3, 14, 14), 180 * 16, -315 * 16)
        p.drawLine(3, 10, 1, 7)
        p.drawLine(3, 10, 6, 8)
        p.drawLine(10, 6, 10, 10)
        p.drawLine(10, 10, 13, 12)
    elif name == "Setup":
        for y, x in [(6, 7), (14, 13)]:
            p.drawLine(2, y, x - 2, y)
            p.drawLine(x + 2, y, 18, y)
            p.drawEllipse(QPointF(x, y), 2, 2)
    p.end()
    return QIcon(pix)


class WheelScroll(QObject):
    """Ease discrete mouse notches only. Leave touchpads and gestures to Qt."""

    def __init__(self, view):
        super().__init__(view)
        self.bar = view.verticalScrollBar()
        self.motion = QPropertyAnimation(self.bar, b"value", self)
        self.motion.setDuration(140)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.bar.sliderPressed.connect(self.motion.stop)
        self.bar.rangeChanged.connect(self.motion.stop)
        view.setVerticalScrollMode(view.ScrollMode.ScrollPerPixel)
        view.installEventFilter(self)
        view.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.Hide):
            self.motion.stop()
        if event.type() != QEvent.Type.Wheel:
            return False

        delta = event.angleDelta().y()
        bar = self.bar
        if (
            not delta
            or delta % 120
            or event.angleDelta().x()
            or not event.pixelDelta().isNull()
            or event.phase() != Qt.ScrollPhase.NoScrollPhase
            or event.modifiers()
            or not bar.isVisible()
            or not obj.window().animate_controls()
        ):
            self.motion.stop()
            return False

        step = min(bar.pageStep(), QApplication.wheelScrollLines() * bar.singleStep())
        distance = -delta // 120 * step
        start = bar.value()
        base = start
        if self.motion.state() == self.motion.State.Running:
            # Accumulate repeated notches, but reverse immediately.
            if (self.motion.endValue() - start) * distance > 0:
                base = self.motion.endValue()
            self.motion.stop()
        target = max(bar.minimum(), min(bar.maximum(), base + distance))
        if target == start:
            return False
        self.motion.setStartValue(start)
        self.motion.setEndValue(target)
        self.motion.start()
        event.accept()
        return True


class Switch(QCheckBox):
    """Keep native checkbox semantics, keyboard handling and text layout."""

    def __init__(self, title):
        super().__init__(title)
        self.setObjectName("switch")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.position = 0.0
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(145)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self.draw_position)
        self.toggled.connect(self.move_thumb)

    def draw_position(self, position):
        self.position = position
        self.update()

    def move_thumb(self, checked):
        self.motion.stop()
        target = float(checked)
        if self.isVisible() and self.window().animate_controls():
            self.motion.setStartValue(self.position)
            self.motion.setEndValue(target)
            self.motion.start()
        else:
            self.draw_position(target)

    def paintEvent(self, event):
        super().paintEvent(event)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        rect = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, opt, self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(rect.center().x() - 16, rect.center().y() - 9)
        if not self.isEnabled():
            painter.setOpacity(0.5)
        painter.setPen(QPen(QColor("#e2ddff"), 1.5) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#8065ee" if self.isChecked() else "#515568"))
        painter.drawRoundedRect(QRectF(0, 0, 32, 18), 9, 9)
        offset = (
            self.position
            if self.layoutDirection() == Qt.LayoutDirection.LeftToRight
            else 1 - self.position
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff" if self.isChecked() or self.underMouse() else "#d5d9e8"))
        painter.drawEllipse(QPointF(9 + 14 * offset, 9), 6.5, 6.5)
        painter.end()


class Phone(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(196, 144)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(98, 72)
        glow = QRadialGradient(0, 0, 85)
        glow.setColorAt(0, QColor("#8267ef"))
        glow.setColorAt(1, QColor("#008267ef"))
        p.fillRect(-98, -72, 196, 144, glow)
        p.rotate(-24)
        p.setPen(QPen(QColor("#8072bc"), 1))
        p.drawEllipse(QRectF(-96, -34, 192, 68))
        p.drawEllipse(QRectF(-78, -48, 156, 96))
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, r, color in [
            (79, -19, 4, "#91eedc"),
            (-76, 26, 3, "#cbbaff"),
            (48, 46, 2, "#ddd5ff"),
        ]:
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(x, y), r, r)
        p.rotate(36)
        p.setPen(QPen(QColor("#d3caff"), 2))
        p.setBrush(QColor("#14132a"))
        p.drawRoundedRect(QRectF(-32, -60, 64, 120), 12, 12)
        wallpaper = QLinearGradient(-22, -55, 29, 56)
        for pos, color in [(0, "#403499"), (0.45, "#8b70ff"), (0.6, "#c2adff"), (1, "#5648b9")]:
            wallpaper.setColorAt(pos, QColor(color))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(wallpaper)
        screen = QPainterPath()
        screen.addRoundedRect(QRectF(-28, -56, 56, 112), 9, 9)
        p.setClipPath(screen)
        p.drawPath(screen)
        p.setBrush(QColor("#5036ad"))
        p.drawEllipse(QRectF(-54, -15, 80, 122))
        p.setBrush(QColor("#372581"))
        p.drawEllipse(QRectF(-17, 2, 76, 90))
        p.setBrush(QColor("#16152c"))
        p.drawEllipse(QPointF(0, -50), 2, 2)
        p.setPen(QPen(QColor("#ede9ff"), 2))
        p.drawLine(-9, 50, 9, 50)
        p.end()
