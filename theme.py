"""Visual design for Orbit. All glyphs are drawn locally in logical pixels."""

from functools import lru_cache

from PySide6.QtCore import Qt, QSize, QRectF, QRect
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter, QFont, QFontMetrics, QLinearGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

style = """
QWidget {
    font-family: "Segoe UI"; font-size: 14px; color: #e9ecf8;
    background-color: transparent; selection-background-color: #6453af;
    selection-color: white;
}
QDialog, QMessageBox, QMainWindow { background: #161927; }
QFrame#shell { background: #11131e; border: 1px solid #393c50; border-radius: 16px; }
QFrame#bar { background: #171a28; border-top-left-radius: 15px; border-top-right-radius: 15px;
    border-bottom: 1px solid #292d41; }
QFrame#side { background: #161927; border-right: 1px solid #292d41; border-bottom-left-radius: 15px; }
QFrame#card { background: #1a1e2d; border: 1px solid #2c3146; border-radius: 14px; }
QFrame#searchBox { background: #1d2133; border: 1px solid #393f58; border-radius: 13px; }
QFrame#searchBox:hover { border-color: #575879; }
QFrame#searchBox[focused="true"] { border-color: #a292ff; }
QLabel#brand { font-size: 19px; font-weight: 700; color: #f3f1ff; letter-spacing: 0.5px; }
QLabel#heading { font-size: 17px; font-weight: 600; color: #f4f5ff; }
QLabel#title { font-size: 23px; font-weight: 700; color: #f4f5ff; }
QLabel#small { font-size: 12px; font-weight: 600; color: #a6afc9; }
QLabel#hint { font-size: 13px; color: #a4adc5; }
QLabel#green { font-size: 13px; color: #71e2cc; }
QLabel#tag, QLabel#count { font-size: 12px; font-weight: 600; color: #cfbfff; background: #332d50;
    border-radius: 7px; padding: 3px 8px; }
QLabel#count { background: #252a40; color: #b7c0da; }
QLabel#tag[category="rules"] { color: #81ead7; background: #203c3e; }
QLabel#tag[category="note"] { color: #95cfff; background: #23374e; }
QPushButton, QToolButton {
    border: 1px solid #383d55; border-radius: 9px; background: #252a40;
    color: #e5e8f6; padding: 7px 12px; font-weight: 600;
}
QPushButton#ghost { background: transparent; color: #b9c1d9; }
QPushButton#nav { text-align: left; padding: 9px 10px; font-size: 13px; }
QPushButton#icon, QPushButton#star, QPushButton#voice { padding: 0px; border-radius: 9px; }
QPushButton#icon, QPushButton#star, QPushButton#nav {
    color: #bdc6dd; border: 1px solid transparent; background: transparent;
}
QPushButton:hover, QToolButton:hover, QPushButton#ghost:hover, QPushButton#nav:hover,
QPushButton#star:hover, QPushButton#icon:hover { background: #2b3048; color: white; }
QPushButton#nav:checked, QPushButton#icon:checked {
    background: #342e54; color: #e1d8ff; border-color: #493e73;
}
QPushButton#star:checked { background: #403528; color: #ffcf7e; }
QPushButton#primary {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #c9bcff,stop:1 #a695ff);
    border-color: #c6bbff; color: #1b1732;
}
QPushButton#primary:hover { background: #d4cbff; }
QPushButton#voice { background: #413866; border-color: #5a4d91; }
QPushButton#voice:hover { background: #584b8a; }
QPushButton#voice:checked { background: #98394e; border-color: #ff8599; }
QPushButton:focus, QPushButton#nav:focus, QPushButton#icon:focus, QPushButton#star:focus,
QPushButton#ghost:focus, QPushButton#voice:focus { border-color: #ab99ff; }
QPushButton:pressed, QPushButton#nav:pressed, QPushButton#icon:pressed, QPushButton#primary:pressed {
    background: #514476; color: white;
}
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#icon:disabled {
    color: #797f98; background: #1c2030; border-color: #262a3d;
}
QLineEdit, QComboBox, QSpinBox, QKeySequenceEdit, QTextEdit, QPlainTextEdit {
    background: #101320; border: 1px solid #383e56; border-radius: 8px;
    padding: 7px 9px; placeholder-text-color: #909bb7;
}
QComboBox::drop-down {width:26px; border:none;}
QComboBox::down-arrow {image:url(arrow.svg);width:12px;height:12px;}
QComboBox {padding-right:25px;}
QProgressBar {border:none; background:#333951; border-radius:3px;}
QProgressBar::chunk {background:#71e2cc; border-radius:3px;}
QComboBox:hover, QLineEdit:hover { border-color: #555e7d; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QKeySequenceEdit:focus,
QTextEdit:focus, QPlainTextEdit:focus { border-color: #ad9bff; }
QLineEdit#query { background: transparent; border: none; font-size: 16px; padding: 3px 0; }
QTextEdit#reader { background: transparent; border: none; padding: 0;
    color: #d5dbed; font-size: 16px; }
QListView { border: none; outline: none; }
QComboBox QAbstractItemView, QMenu, QToolTip {
    background: #23273b; color: #e1e5fa; border: 1px solid #404562; padding: 5px;
    selection-background-color: #493e73; outline: none;
}
QMenu::item { padding: 7px 21px 7px 10px; border-radius: 5px; }
QMenu::item:selected { background: #413967; }
QMenu::separator { height: 1px; margin: 4px 6px; background: #41475e; }
QToolTip { font-size: 12px; }
QSlider::groove:horizontal { height: 4px; background: #3c415b; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #a392ff; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; margin: -5px 0; background: #d1c7ff; border-radius: 7px; }
QSlider::handle:horizontal:hover { background: white; }
QScrollBar:vertical { background: transparent; width: 6px; }
QScrollBar:horizontal { background: transparent; height: 6px; }
QScrollBar::handle { background: #3a4059; min-height: 27px; min-width: 27px; border-radius: 3px; }
QScrollBar::handle:hover { background: #646c92; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""

_PATHS = {
    "org": "M3 9h18L12 3z M5 11v8 M12 11v8 M19 11v8 M3 21h18",
    "personal": "M12 3a4 4 0 1 1 0 8 4 4 0 1 1 0-8 M4 21q0-7 8-7t8 7",
    "sync": "M3 11a9 9 0 0 1 16-5l2 3m0-6v6h-6 M21 13A9 9 0 0 1 5 18l-2-3m0 6v-6h6",
    "brief": "M4 6h16M4 12h16M4 18h10",
    "all": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "law": "M12 3v17 M7 21h10 M3 7l9-2 9 2 M5 7l-3 8a4 4 0 0 0 6 0L5 7 M2 15h6 M19 7l-3 8a4 4 0 0 0 6 0l-3-8 M16 15h6",
    "rules": "M12 2L3 6v6q1 6 9 10 8-4 9-10V6z M8 12l3 3 5-6",
    "note": "M5 3h14q2 0 2 2v9l-7 7H5q-2 0-2-2V5q0-2 2-2z M14 21v-7h7 M7 8h9 M7 12h4",
    "star": "M12 2l3.05 6.45L22 9.5l-5 4.95 1.2 7L12 18l-6.2 3.45 1.2-7L2 9.5l6.95-1.05z",
    "archive": "M3 4h18v5H3z M5 9v11h14V9 M10 13h4",
    "plus": "M4 12h16 M12 4v16",
    "import": "M12 2v13 M7 10l5 5 5-5 M4 15v6h16v-6",
    "export": "M12 15V2 M7 7l5-5 5 5 M4 15v6h16v-6",
    "settings": "M4 6h8m5 0h3M4 12h3m5 0h8M4 18h8m5 0h3 M12 6a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M7 12a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M12 18a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0",
    "mic": "M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0z M5 10v1a7 7 0 0 0 14 0v-1 M12 18v4",
    "stop": "M6 6h12v12H6z",
    "pin": "M9 6l9 9 M10 7L6 12l-3 1 8 8 1-3 5-4 M7 17l-5 5 M10 7l5-5 7 7-5 5",
    "compact": "M3 9h6V3 M21 15h-6v6 M3 3l6 6 M21 21l-6-6",
    "close": "M5 5l14 14 M5 19L19 5",
    "minimize": "M4 12h16",
    "search": "M17.5 10.5a7 7 0 1 0-14 0 7 7 0 1 0 14 0 M15.5 15.5l5 5",
    "edit": "M3 21l1-5L17 3l4 4L8 20z M14 6l4 4 M14 21h7",
    "copy": "M9 9h12v12H9z M5 15H3V3h12v2",
    "timer": "M20 14a8 8 0 1 0-16 0 8 8 0 1 0 16 0 M9 2h6 M12 2v4 M12 14l3-4 M18 8l2-2",
    "back": "M20 12H4 M11 5l-7 7 7 7",
    "chevron": "M6 9l6 6 6-6",
}

_ORBIT = """
<defs>
  <linearGradient id="planet" x1="0" y1="0" x2="0.8" y2="1">
    <stop stop-color="#eee5ff"/><stop offset=".47" stop-color="#b49bff"/>
    <stop offset="1" stop-color="#7451e6"/>
  </linearGradient>
  <linearGradient id="ring">
    <stop stop-color="#92f6df"/><stop offset="1" stop-color="#8ab4ff"/>
  </linearGradient>
</defs>
<g transform="rotate(-32 12 12)">
  <ellipse cx="12" cy="12" rx="12" ry="3.7" fill="none" stroke="url(#ring)" stroke-width="1.2"/>
  <circle cx="12" cy="12" r="8" fill="url(#planet)"/>
</g>
<circle cx="5" cy="3.5" r="1.45" fill="#83f0ce"/>
"""


from pathlib import Path

style = style.replace("url(arrow.svg)", 'url("' + (Path(__file__).parent / "arrow.svg").as_posix() + '")')
TINT = {}
LOGO = _ORBIT


def tone(hexcode):
    return TINT.get(hexcode, hexcode)


def logo_icon(svg, size):
    pix = QPixmap(size * 3, size * 3)
    pix.fill(Qt.transparent)
    with QPainter(pix) as painter:
        QSvgRenderer(
            ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">' + svg + "</svg>").encode()
        ).render(painter)
    pix.setDevicePixelRatio(3)
    return QIcon(pix)


@lru_cache(maxsize=160)
def icon(name, color="#a8b3cd", size=20):
    def render(tint):
        tint = tone(tint)
        fill = tint if name in ("stop", "starred") else "none"
        path = _PATHS.get("star" if name == "starred" else name, "")
        glyph = (
            LOGO
            if name == "orbit"
            else (
                f'<path d="{path}" stroke="{tint}" fill="{fill}" stroke-width="1.75" '
                'stroke-linejoin="round" stroke-linecap="round"/>'
            )
        )
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{glyph}</svg>'
        pix = QPixmap(size * 3, size * 3)
        pix.fill(Qt.transparent)
        with QPainter(pix) as painter:
            QSvgRenderer(svg.encode()).render(painter)
        pix.setDevicePixelRatio(3)
        return pix

    result = QIcon(render(color))
    if name != "orbit":
        result.addPixmap(render("#ffd37f" if name == "star" else "#d7caff"), QIcon.Normal, QIcon.On)
    return result


_PALETTE = {
    "law": ("#c0abff", "#302948"),
    "rules": ("#75e0ce", "#1d393c"),
    "org": ("#ffd27d", "#403528"),
    "personal": ("#94caff", "#23344b"),
    "note": ("#94caff", "#23344b"),
}


def shade_color(v):
    return QColor(tone(v))


class ResultDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(180, 70)

    def paint(self, painter, option, index):
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        category = index.data(Qt.UserRole + 1) or "note"
        favorite = bool(index.data(Qt.UserRole + 2))
        accent, bg = _PALETTE.get(category, _PALETTE["note"])
        rect = option.rect.adjusted(1, 3, -4, -3)
        painter.save()
        painter.setClipRect(rect)
        painter.setRenderHint(QPainter.Antialiasing)
        if selected:
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0, shade_color("#363056"))
            grad.setColorAt(1, shade_color("#27253f"))
            painter.setBrush(grad)
            painter.setPen(shade_color("#665794"))
        else:
            painter.setBrush(shade_color("#23283b" if hover else "#191d2b"))
            painter.setPen(shade_color("#393e56" if hover else "#23283a"))
        painter.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), 11, 11)
        x, y = rect.x() + 11, rect.y() + rect.height() // 2
        painter.setPen(Qt.NoPen)
        painter.setBrush(shade_color(bg) if not selected else shade_color("#18182a"))
        painter.drawRoundedRect(QRect(x, y - 16, 32, 32), 9, 9)
        icon(category, accent, 18).paint(painter, QRect(x + 7, y - 9, 18, 18))
        if favorite:
            icon("starred", "#ffd27d", 14).paint(painter, QRect(rect.right() - 25, y - 16, 14, 14))
        x += 42
        width = max(0, rect.right() - x - 10)
        for heading, role, offset, shade in (
            (True, Qt.DisplayRole, -20, "#fbfaff" if selected else "#e5e9f8"),
            (False, Qt.UserRole, 2, "#c7bee6" if selected else "#a4aec7"),
        ):
            font = QFont("Segoe UI")
            font.setPixelSize(14 if heading else 12)
            font.setWeight(QFont.DemiBold if heading else QFont.Normal)
            painter.setFont(font)
            painter.setPen(shade_color(shade))
            available = max(0, width - (20 if heading and favorite else 0))
            text = str(index.data(role) or "").replace("\n", " ")
            text = QFontMetrics(font).elidedText(text, Qt.ElideRight, available)
            painter.drawText(QRect(x, y + offset, available, 20), Qt.AlignVCenter | Qt.AlignLeft, text)
        painter.restore()


def system_icon():
    result = QIcon()
    for px in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256):
        pic = icon("orbit", size=px).pixmap(px, px)
        pic.setDevicePixelRatio(1)
        result.addPixmap(pic)
    return result
