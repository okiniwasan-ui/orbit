from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QLabel, QPushButton, QWidget

THEME = """
QWidget { background: transparent; color: #f0f1f7; font-size: 14px; }
QMainWindow, QDialog, QMessageBox, QScrollArea, #body { background: #111218; }
#rail { background: #17181f; border-right: 1px solid #2c2d37; }
#card { background: #1c1e27; border: 1px solid #30323e; border-radius: 14px; }
#brand { font-size: 23px; font-weight: 700; }
#heading { font-size: 26px; font-weight: 700; }
#subtitle { font-size: 17px; font-weight: 600; }
#caption { font-size: 12px; color: #a5a9be; }
#kicker { color: #a39bf8; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
#notice { color: #a5acbf; font-size: 13px; }
#error { color: #ffb3a8; font-size: 13px; }
QPushButton, QComboBox, QLineEdit, QSpinBox, QListWidget, QPlainTextEdit {
 background: #262935; border-radius: 8px; border: 1px solid #393c4b; padding: 8px 12px; min-height: 19px;
}
QPushButton { font-weight: 500; }
QPushButton:hover, QComboBox:hover { background: #333746; border-color: #54586b; }
QPushButton:pressed { background: #464b59; }
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QListWidget:focus { border: 1px solid #a49aff; }
QPushButton#primary { color: white; background: #6d58e4; border-color: #806cee; font-weight: 600; padding: 10px 18px; }
QPushButton#primary:hover { background: #806cf5; }
QPushButton#nav { text-align: left; padding: 11px 15px; background: transparent; border-color: transparent; color: #babed0; }
QPushButton#nav:hover { background: #21232c; }
QPushButton#nav:checked { background: #302b50; color: #c9c1ff; }
QPushButton:disabled, QPushButton#primary:disabled { color: #9397a9; background: #292b37; border-color: #303240; }
QLineEdit, QComboBox, QComboBox QAbstractItemView, QListWidget, QPlainTextEdit { background: #15161e; selection-background-color: #4a427b; }
QComboBox { padding-right: 24px; }
QComboBox::drop-down { width: 24px; border: none; }
QCheckBox { spacing: 9px; padding: 3px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #63687d; background: #15161e; border-radius: 5px; }
QCheckBox::indicator:checked { background: #aa9bff; border: 3px solid #6350c8; width: 12px; height: 12px; }
QListWidget::item { padding: 7px; border-radius: 5px; }
QListWidget::item:selected { background: #403866; }
QListWidget::item:hover:!selected { background: #252631; }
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


class Phone(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(166, 138)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(83, 69)
        glow = QRadialGradient(0, 0, 82)
        glow.setColorAt(0, QColor("#514399"))
        glow.setColorAt(1, QColor("#001c1e27"))
        p.fillRect(-83, -69, 166, 138, glow)
        p.rotate(-22)
        p.setPen(QPen(QColor("#64569c"), 1.2))
        p.drawEllipse(QRectF(-81, -31, 162, 62))
        p.drawEllipse(QRectF(-69, -46, 138, 92))
        p.setBrush(QColor("#c5bcff"))
        p.drawEllipse(QRectF(61, -21, 8, 8))
        p.rotate(34)
        p.setPen(QPen(QColor("#b5a8ff"), 2.5))
        p.setBrush(QColor("#292448"))
        p.drawRoundedRect(QRectF(-28, -51, 56, 102), 10, 10)
        p.drawLine(-6, -44, 6, -44)
        p.drawLine(-8, 44, 8, 44)
        p.drawPixmap(-18, -18, 36, 36, logo())
        p.end()
