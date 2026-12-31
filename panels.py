import ctypes as c
from PySide6.QtCore import *
from PySide6.QtGui import QColor
from PySide6.QtWidgets import *
from theme import icon


class Heading(QLabel):
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemMove()


class Panel(QDialog):
    def __init__(self, parent, name, width, height):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(name)
        self.resize(width + 32, height + 32)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 18)
        self.surface = QFrame(objectName="panel")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(26)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 105))
        self.surface.setGraphicsEffect(shadow)
        outer.addWidget(self.surface)
        self.box = QVBoxLayout(self.surface)
        self.box.setContentsMargins(20, 14, 20, 18)
        self.box.setSpacing(11)
        row = QHBoxLayout()
        self.box.addLayout(row)
        title = Heading(name, objectName="heading")
        title.setTextFormat(Qt.PlainText)
        row.addWidget(title, 1)
        self.x = QPushButton(objectName="icon")
        self.x.setIcon(icon("close"))
        self.x.setProperty("glyph", "close")
        self.x.setAccessibleName("Закрыть")
        self.x.setFixedSize(30, 30)
        self.x.setAutoDefault(False)
        self.x.clicked.connect(self.reject)
        row.addWidget(self.x)

    def showEvent(self, e):
        import motion

        super().showEvent(e)
        self.closing = False
        if motion.enabled:
            self.setWindowOpacity(0.03)
            motion.animate(self, 0.03, 1, self.setWindowOpacity, ms=330)

    def done(self, code):
        import motion

        if getattr(self, "closing", False):
            return
        if not motion.enabled or not self.isVisible():
            super().done(code)
            return
        self.closing = True
        self.surface.setAttribute(Qt.WA_TransparentForMouseEvents)
        motion.animate(
            self, self.windowOpacity(), 0.04, self.setWindowOpacity, lambda: QDialog.done(self, code), 245
        )


class NativeEdges(QObject):
    def eventFilter(self, obj, e):
        if e.type() == QEvent.Show and isinstance(obj, (QInputDialog, QMessageBox, QColorDialog)):
            import theme

            try:
                hwnd = c.c_void_p(int(obj.winId()))
                for attr, value in ((33, 2), (20, int(QColor(theme.tone("#11131e")).lightness() < 130))):
                    c.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, c.byref(c.c_int(value)), 4)
            except (OSError, AttributeError):
                pass
        return False


EXTRA = """
QFrame#panel {background:#161927;border:1px solid #393f58;border-radius:17px;}
QDialog QPushButton {min-height:18px;}
QDialog QPushButton#icon {padding:0px;}
QDialog QPlainTextEdit, QDialog QTableWidget, QDialog QListWidget {background:#101320; border:1px solid #383e56; border-radius:10px;padding:6px;gridline-color:#383e56;}
QHeaderView::section {background:#252a40; color:#e5e8f6; border:0px; padding:6px;}
QDialog QTableWidget::item:selected {background:#413967; color:#e9ecf8;}
QDialog QTableWidget {selection-color:#e9ecf8;selection-background-color:#413967;}
QDialog QTableWidget QLineEdit {padding:1px 4px;}
QDialog QTableWidget::item {padding:3px;}
QDialog QScrollArea {border:0px;}
QDialog QLabel#section {color:#a6afc9;font-size:12px;font-weight:600;letter-spacing:1px;}
QDialog QPushButton#choice {border-color:#393f58;padding:6px 9px;}
QDialog QPushButton#choice:checked {background:#342e54;border:1px solid #ad9bff;color:#f4f5ff;}
QDialog QPushButton#choice:hover {border-color:#a292ff;}
QDialog QFrame#demo {background:#11131e;border:1px solid #393f58;border-radius:11px;}
QDialog QPushButton:focus {border-color:#ad9bff;}
QMessageBox,QInputDialog {padding:8px;}
QInputDialog QLabel,QMessageBox QLabel {padding:5px;}
QDialog QCheckBox::indicator {width:16px;height:16px;}
"""


def ask(parent, title, prompt, initial, choices=None):
    d = Panel(parent, title, 500 if choices else 394, 195)
    d.box.addWidget(QLabel(prompt, objectName="hint"))
    if choices:
        entry = QComboBox()
        entry.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        entry.addItems(choices)
        entry.setCurrentText(initial)
        value = entry.currentText
    else:
        entry = QLineEdit(str(initial))
        if isinstance(initial, int):
            from PySide6.QtGui import QIntValidator

            entry.setValidator(QIntValidator(1, 1440, entry))
            value = lambda: int(entry.text()) if entry.text().isdecimal() else 0
        else:
            entry.setMaxLength(32)
            value = entry.text
        entry.selectAll()
    d.box.addWidget(entry)
    buttons = QHBoxLayout()
    d.box.addLayout(buttons)
    buttons.addStretch()
    cancel = QPushButton("Отмена", objectName="ghost")
    cancel.clicked.connect(d.reject)
    buttons.addWidget(cancel)
    save = QPushButton("Запустить" if isinstance(initial, int) else "Сохранить", objectName="primary")
    save.setDefault(True)
    save.clicked.connect(d.accept)
    if not choices:

        def validate():
            save.setEnabled(1 <= value() <= 1440 if isinstance(initial, int) else bool(value().strip()))

        entry.textChanged.connect(validate)
        validate()
    buttons.addWidget(save)
    entry.setFocus()
    ok = bool(d.exec())
    result = value()
    d.deleteLater()
    return result, ok
