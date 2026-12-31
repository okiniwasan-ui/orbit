from html import escape

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QModelIndex,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
)
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QLabel,
    QListView,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

THEME = """
QWidget { background: transparent; color: #f3f5fa; font-size: 14px; }
QMainWindow, QDialog, QMessageBox, QScrollArea, #body { background: #0e1016; }
#rail { background: #13151e; border-right: 1px solid #242731; }
#divider { background: #292d39; }
#card { background: #191c26; border: 1px solid #292d3a; border-radius: 18px; }
#brand { font-size: 25px; font-weight: 700; letter-spacing: -1px; }
#heading { font-size: 28px; font-weight: 700; letter-spacing: -0.8px; }
#model { font-size: 29px; font-weight: 700; letter-spacing: -0.8px; }
#subtitle { font-size: 17px; font-weight: 600; letter-spacing: -0.3px; }
#caption { font-size: 13px; color: #abb2c7; }
#notice { font-size: 13px; color: #bcdedb; }
QPushButton#compact { padding: 4px 10px; font-size: 13px; border-radius: 8px; }
#hint { font-size: 13px; color: #d1d6ee; }
#version { font-size: 12px; color: #979fb6; }
#kicker { color: #c4c7ff; font-size: 13px; font-weight: 500; }
#online { color: #82e8d4; font-size: 13px; font-weight: 500; }
#error { color: #ffb3ab; font-size: 13px; }
QPushButton, QComboBox, QLineEdit, QSpinBox, QListView, QPlainTextEdit {
 background: #242732; border-radius: 10px; border: 1px solid #353946; padding: 9px 14px; min-height: 19px;
}
QPushButton { font-weight: 500; }
QPushButton:hover, QComboBox:hover { background: #303444; border-color: #595f74; }
QPushButton:pressed { background: #191d2b; }
QPushButton#primary { color: #10112a; background: #b3b5ff; border-color: transparent; font-weight: 600; padding: 11px 18px; }
QPushButton#primary:hover { background: #c8caff; }
QPushButton#primary:pressed { background: #979bea; }
QPushButton#nav { text-align: left; padding: 12px 15px; background: transparent; border-color: transparent; color: #b5bbce; font-size: 15px; }
QPushButton#nav:hover { background: #1d202c; color: #f5f5ff; }
QPushButton#nav:checked { background: #282a44; color: #caccff; font-weight: 600; }
#marker { background: #acafff; border-radius: 2px; }
QPushButton#square { padding: 9px; }
QPushButton#sessions, QComboBox#picker, QPushButton#square { background: #191c26; border-color: #2e3240; }
QPushButton#sessions:hover, QComboBox#picker:hover, QPushButton#square:hover { background: #292d3e; }
QPushButton#sessions:pressed, QPushButton#square:pressed { background: #11131d; }
#segments { background: #10121a; border-radius: 11px; border: 1px solid #252836; }
QPushButton#preset { background: transparent; color: #b4bad0; padding: 6px 10px; border-color: transparent; font-size: 13px; border-radius: 8px; }
QPushButton#preset:hover { background: #222535; }
QPushButton#preset:checked { background: #373b61; color: #ededff; border-color: #505684; font-weight: 600; }
QLineEdit, QComboBox, QComboBox QAbstractItemView, QListView, QPlainTextEdit { background: #10131c; selection-background-color: #434978; }
QSpinBox { background: #10131c; padding: 9px 6px; }
QSpinBox::up-button, QSpinBox::down-button { width: 18px; }
QLineEdit { placeholder-text-color: #8891a8; }
QComboBox { padding-left: 11px; padding-right: 23px; }
QComboBox::drop-down { width: 24px; border: none; }
QCheckBox { spacing: 9px; padding: 4px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #656e86; background: #141620; border-radius: 5px; }
QCheckBox::indicator:checked { background: #b3b5ff; border: 3px solid #565897; width: 12px; height: 12px; }
QCheckBox#switch::indicator, QCheckBox#switch::indicator:checked { background: transparent; border: none; width: 38px; height: 20px; }
QCheckBox:disabled, QComboBox:disabled { color: #8c90a5; }
QPushButton:disabled, QPushButton#primary:disabled { color: #9399ad; background: #252833; border-color: #303440; }
QPushButton:focus, QPushButton#nav:focus, QPushButton#primary:focus, QPushButton#preset:focus,
QPushButton#sessions:focus, QPushButton#square:focus, QComboBox#picker:focus,
QPushButton#preset:checked:focus, QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QListView:focus { border-color: #b4b9ff; }
QCheckBox:focus::indicator { border-color: #b4b9ff; }
QListView { background: #181b25; border-radius: 15px; border: 1px solid #292d3a; padding: 7px; }
QListView::item { padding: 10px; border-radius: 8px; }
QListView::item:selected { background: #343961; }
QListView::item:hover:!selected { background: #232738; }
QProgressBar { border: none; background: #303444; border-radius: 3px; }
QProgressBar::chunk { background: #a5acff; border-radius: 3px; }
QScrollBar:vertical { width: 9px; background: transparent; margin: 0; }
QScrollBar::handle:vertical { background: #454b61; min-height: 35px; border-radius: 4px; }
QScrollBar::handle:vertical:hover { background: #727c99; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { color: white; background: #292d3e; padding: 6px; }
"""


def label(text, kind="", wrap=False):
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setText(text)
    widget.setObjectName(kind)
    widget.setWordWrap(wrap)
    return widget


class PathLink(QLabel):
    """A selectable local path. Dispatch only to Orbit's file manager action."""

    def __init__(self, action):
        super().__init__()
        self.setObjectName("caption")
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.linkActivated.connect(lambda _: action())

    def display(self, text, path):
        safe = escape(str(text))
        self.setText(f'<a style="color:#c4c7ff" href="show">{safe}</a>' if path else safe)
        self.setToolTip("Show in file manager · " + str(path) if path else "")


def button(text, action, primary=False):
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("primary")
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(lambda: action())
    return widget


def logo(size=128):
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 128, size / 128)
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


def glyph(name, color="#b3bcd4", *, nav=False, scale=1):
    """Draw small line icons at double resolution, independent of system fonts."""
    pix = QPixmap((56 if nav else 40) * scale, 40 * scale)
    pix.fill(Qt.GlobalColor.transparent)
    pix.setDevicePixelRatio(2)
    p = QPainter(pix)
    p.scale(scale, scale)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(
        QPen(
            QColor(color),
            1.55,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    if name == "Play":
        path = QPainterPath(QPointF(5, 3))
        path.lineTo(16, 10)
        path.lineTo(5, 17)
        path.closeSubpath()
        p.setBrush(QColor(color))
        p.drawPath(path)
    elif name == "Refresh":
        p.drawArc(QRectF(3, 3, 14, 14), 30 * 16, 300 * 16)
        p.drawLine(16, 3, 16, 7)
        p.drawLine(16, 7, 12, 7)
    elif name == "Sessions":
        p.drawRoundedRect(QRectF(2, 2, 13, 11), 2, 2)
        p.drawLine(5, 17, 18, 17)
        p.drawLine(18, 17, 18, 6)
    elif name == "Record":
        p.drawEllipse(QPointF(10, 10), 8, 8)
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(10, 10), 3, 3)
    elif name == "Save":
        p.drawRoundedRect(QRectF(3, 3, 14, 14), 2, 2)
        p.drawLine(7, 4, 7, 8)
        p.drawLine(7, 8, 13, 8)
        p.drawLine(13, 8, 13, 4)
        p.drawLine(7, 16, 7, 12)
        p.drawLine(7, 12, 13, 12)
        p.drawLine(13, 12, 13, 16)
    elif name == "Folder":
        p.setBrush(QColor(color))
        path = QPainterPath(QPointF(2, 4))
        for x, y in [(8, 4), (10, 6), (18, 6), (18, 16), (2, 16)]:
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "File":
        p.drawRoundedRect(QRectF(4, 2, 12, 16), 2, 2)
        p.drawLine(7, 8, 13, 8)
        p.drawLine(7, 12, 11, 12)
    elif name == "Mirror":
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


def divider():
    line = QWidget()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


def illustrated(name, size=32):
    icon = label("")
    icon.setPixmap(glyph(name, "#b3b5ff", scale=2).pixmap(QSize(size, size), 2.0))
    icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return icon


class ActionList(QListView):
    """Use the selected row for buttons and the focused row for explicit activation."""

    def __init__(self):
        super().__init__()
        self.setEditTriggers(self.EditTrigger.NoEditTriggers)
        self.activated.connect(self.setCurrentIndex)

    def selected_index(self):
        # Qt keeps a current index after deselection and can set one on Tab.
        selected = self.selectedIndexes()
        return selected[0] if selected else QModelIndex()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.isAutoRepeat():
                event.accept()
                return
            if event.modifiers() in (
                Qt.KeyboardModifier.NoModifier,
                Qt.KeyboardModifier.KeypadModifier,
            ):
                if self.currentIndex().isValid():
                    self.activated.emit(self.currentIndex())
                event.accept()
                return
        super().keyPressEvent(event)


def list_hint(view, name):
    """An empty list still accepts focus and file drops."""
    box = QVBoxLayout(view.viewport())
    box.addStretch()
    icon = illustrated(name, 38)
    message = label("", "caption", True)
    message.setAlignment(Qt.AlignmentFlag.AlignCenter)
    for item in (icon, message):
        item.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        box.addWidget(item)
    box.addStretch()

    def update(text):
        message.setText(text)
        icon.setVisible(bool(text))
        message.setVisible(bool(text))

    return update


class WheelScroll(QObject):
    """Ease discrete mouse notches only. Leave touchpads and gestures to Qt."""

    def __init__(self, view):
        super().__init__(view)
        self.bar = view.verticalScrollBar()
        self.motion = QPropertyAnimation(self.bar, b"value", self)
        self.motion.setDuration(140)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.bar.sliderPressed.connect(self.motion.stop)
        # Page clicks and wheel input on the bar bypass the viewport filter.
        self.bar.actionTriggered.connect(self.motion.stop)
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
    """Keep native checkbox semantics and keyboard handling."""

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

    def hitButton(self, point):
        return self.rect().contains(point)

    def paintEvent(self, event):
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        # Text and switch share a full-width keyboard and pointer target.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(self.palette().windowText().color())
        painter.drawText(
            self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeading, self.text()
        )
        painter.translate(2 if rtl else self.width() - 38, (self.height() - 20) / 2)
        if not self.isEnabled():
            painter.setOpacity(0.5)
        painter.setPen(QPen(QColor("#e2ddff"), 1.5) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#b3b5ff" if self.isChecked() else "#494f63"))
        painter.drawRoundedRect(QRectF(0, 0, 36, 20), 10, 10)
        offset = (
            self.position
            if self.layoutDirection() == Qt.LayoutDirection.LeftToRight
            else 1 - self.position
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#252642" if self.isChecked() else "#e1e4f0"))
        painter.drawEllipse(QPointF(10 + 16 * offset, 10), 7, 7)
        painter.end()
