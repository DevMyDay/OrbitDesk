"""Short, event-driven transitions. Never modify the overlay's opacity."""

from PySide6.QtCore import *
from PySide6.QtWidgets import *
from PySide6.QtGui import *

enabled = True


def animate(owner, start, end, step, finished=None, ms=130):
    old = getattr(owner, "_motion", None)
    if old:
        old.stop()
        old.deleteLater()
    a = QVariantAnimation(owner)
    owner._motion = a
    a.setDuration(ms)
    a.setStartValue(float(start))
    a.setEndValue(float(end))
    a.setEasingCurve(QEasingCurve.InOutSine)
    a.valueChanged.connect(step)
    if finished:
        a.finished.connect(finished)
    a.start()


class Tint(QWidget):
    def __init__(self, button):
        super().__init__(button)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.level = 0

    def frame(self, value):
        self.level = value
        self.update()

    def transition(self, level):
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        animate(self, self.level, level, self.frame, None if level else self.hide, 175)

    def paintEvent(self, e):
        from theme import tone

        color = QColor(tone("#ad9bff"))
        if self.parentWidget().objectName() == "primary":
            color = QColor("white")
        color.setAlphaF(self.level)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(self.rect()), 9, 9)


class Hover(QObject):
    def eventFilter(self, w, e):
        t = e.type()
        if t not in (
            QEvent.Enter,
            QEvent.Leave,
            QEvent.MouseButtonPress,
            QEvent.MouseButtonRelease,
            QEvent.Hide,
        ):
            return False
        if not isinstance(w, QPushButton):
            return False
        tint = getattr(w, "_tint", None)
        if not enabled or t == QEvent.Hide or not w.isEnabled():
            if tint and tint.isVisible():
                tint.hide()
            return False
        if not tint:
            if t == QEvent.Leave:
                return False
            tint = w._tint = Tint(w)
        tint.transition(
            0.34 if t == QEvent.MouseButtonPress else 0 if t == QEvent.Leave or not w.underMouse() else 0.17
        )
        return False


def snapshot(widget):
    if not enabled or not widget.isVisible() or not widget.width():
        return None
    return widget.grab()


def blend(widget, pix):
    if pix is None or not enabled:
        return
    old = getattr(widget, "_blend", None)
    if old:
        old.hide()
        old.deleteLater()
    layer = QLabel(widget)
    layer.setAttribute(Qt.WA_TransparentForMouseEvents)
    layer.setGeometry(widget.rect())
    layer.setPixmap(pix)
    layer.show()
    widget._blend = layer
    effect = QGraphicsOpacityEffect(layer)
    layer.setGraphicsEffect(effect)

    def finish():
        if widget._blend is layer:
            widget._blend = None
        layer.deleteLater()

    animate(layer, 1, 0, effect.setOpacity, finish, 285)


def logo_frame(logo, color, angle):
    import math, appearance, theme

    a = math.radians(angle)
    svg = appearance.mark(theme._ORBIT, logo, color)
    if logo == "Спутник":
        x, y = 10.6 * math.cos(a), 7.6 * math.sin(a)
        px = 12 + 0.809 * x + 0.588 * y
        py = 12 - 0.588 * x + 0.809 * y
        svg = svg.replace('cx="19.5" cy="5" r="2.9"', f'cx="{px}" cy="{py}" r="{2.05+.5*math.sin(a)}"')
    elif logo == "Двойная звезда":
        svg = svg.replace('r="4.3"', f'r="{4.3+.68*math.sin(3*a)}"').replace(
            'r="1.6"', f'r="{1.5-.55*math.sin(3*a)}"'
        )
    elif logo == "Полюс":
        svg = svg.replace("rotate(32", f"rotate({32+17*math.sin(a)}")
        t = 1.2 * math.sin(a * 2)
        svg = svg.replace('cx="15.9" cy="8.4"', f'cx="{12+4.2*math.cos(t)}" cy="{12+11.5*math.sin(t)}"')
    else:
        svg = svg.replace("rotate(-32", f"rotate({-32+7*math.sin(a)}").replace(
            'ry="3.7"', f'ry="{3.7+1.25*math.sin(2*a)}"'
        )
        svg = svg.replace('cx="5" cy="3.5"', f'cx="{5+1.5*math.sin(a)}" cy="{3.5+.7*math.cos(a)}"')
    return theme.logo_icon(svg, 36).pixmap(36, 36)


def favorite(button, active):
    import math, theme

    def step(v):
        size = 20 + round(8 * math.sin(v * math.pi))
        pic = QPixmap(60, 60)
        pic.fill(Qt.transparent)
        with QPainter(pic) as p:
            theme.icon("star", size=60).paint(p, pic.rect())
            p.setClipRect(0, round(60 * (1 - v if active else v)), 60, 60)
            theme.icon("starred", "#ffd27d", 60).paint(p, pic.rect())
        button.setIcon(QIcon(pic))
        button.setIconSize(QSize(size, size))

    animate(button, 0, 1, step, ms=320)
