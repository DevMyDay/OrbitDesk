from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
import appearance as ap, theme, corrections, motion
from chords import Capture
from panels import Panel


def row(layout):
    r = QHBoxLayout()
    r.setSpacing(8)
    layout.addLayout(r)
    return r


def button(layout, title, handler, css=""):
    b = QPushButton(title, objectName=css)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: handler())
    layout.addWidget(b)
    return b


def label(layout, title, css="section"):
    l = QLabel(title, objectName=css)
    layout.addWidget(l)
    return l


def choose(parent, start):
    color = QColorDialog.getColor(QColor(start), parent, "Цвет")
    return color.name() if color.isValid() else None


class Preferences(Panel):
    def __init__(self, w):
        super().__init__(w, "Настройки Орбиты", 610, min(w.screen().availableGeometry().height() - 65, 653))
        self.w = w
        self.original = ap.config(w)
        self.name, self.custom, self.logo, self.color = ap.config(w)
        self.was_motion = motion.enabled
        self.font_px = int(w.get("readerSize", "16"))
        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        scroll.setWidget(body)
        self.box.addWidget(scroll, 1)
        l = QVBoxLayout(body)
        l.setContentsMargins(1, 0, 9, 0)
        l.setSpacing(9)
        from commands import ACTIONS

        label(l, "ГОРЯЧИЕ КЛАВИШИ")
        action_row = row(l)
        self.command = QComboBox()
        self.command.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for k, (title, keys) in ACTIONS.items():
            self.command.addItem(
                ("Глобально  ·  " if k in ("show", "voice", "dictate") else "В окне  ·  ") + title, k
            )
        action_row.addWidget(self.command, 1)
        button(action_row, "Очистить", lambda: self.capture.assign(()), "ghost")
        button(
            action_row,
            "По умолчанию",
            lambda: self.capture.assign(ACTIONS[self.command.currentData()][1]),
            "ghost",
        )
        top = row(l)
        badge = label(top, "", "tag")
        badge.setAlignment(Qt.AlignCenter)
        badge.setMinimumHeight(29)
        badge.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        top.setStretch(0, 1)
        self.trigger = button(top, "Назначить комбинацию", lambda: None)
        self.message = label(l, "Отпустите все кнопки, чтобы сохранить сочетание. Esc отменяет ввод.", "hint")
        self.message.setWordWrap(True)
        self.capture = Capture(self, w, self.trigger, badge, self.message)
        l.addSpacing(3)
        self.command.currentIndexChanged.connect(self.capture.show_active)
        label(l, "ГОЛОСОВОЙ ПОИСК")
        audio = row(l)
        self.mic = button(audio, "  Выбрать микрофон", w.devices)
        self.mic.setProperty("glyph", "mic")
        self.mic.setIcon(theme.icon("mic"))
        button(audio, "Словарь поправок", lambda: corrections.editor(self, w))
        l.addSpacing(3)
        from welcome import model_setup, updates

        button(audio, "TinyASR", lambda: model_setup(w, self))
        fixes = QCheckBox("Применять поправки в этом профиле")
        fixes.setChecked(w.get("fix:" + w.project, "1") == "1")
        fixes.toggled.connect(lambda yes: w.save(**{"fix:" + w.project: int(yes)}))
        l.addWidget(fixes)
        label(l, "ПЕРСОНАЛИЗАЦИЯ")
        grid = QGridLayout()
        grid.setSpacing(6)
        l.addLayout(grid)
        self.tiles = {}
        for i, (name, p) in enumerate(ap.PRESETS.items()):
            b = QPushButton("  " + name, objectName="choice", checkable=True)
            b.setAutoDefault(False)
            b.setCursor(Qt.PointingHandCursor)
            pix = QPixmap(20, 20)
            pix.fill(Qt.transparent)
            with QPainter(pix) as q:
                q.setRenderHint(QPainter.Antialiasing)
                q.setPen(QPen(QColor(p[1]), 1))
                q.setBrush(QColor(p[0]))
                q.drawEllipse(QRectF(1, 1, 18, 18))
                q.setBrush(QColor(p[1]))
                q.drawEllipse(QRectF(6, 6, 8, 8))
            b.setIcon(QIcon(pix))
            b.clicked.connect(lambda _, key=name: self.select(key))
            self.tiles[name] = b
            grid.addWidget(b, i // 3, i % 3)
        colors = row(l)
        self.tiles[ap.CUSTOM] = button(colors, ap.CUSTOM, lambda: self.select(ap.CUSTOM), "choice")
        self.tiles[ap.CUSTOM].setCheckable(True)
        self.pickers = []
        for i, t in enumerate(("Фон", "Кнопки", "Текст", "Акцент")):
            b = button(colors, t, lambda j=i: self.pick(j), "choice")
            self.pickers.append(b)
        self.warning = label(l, "", "notice")
        self.warning.setWordWrap(True)
        self.warning.hide()
        brand = row(l)
        self.symbols = []
        for item in ap.LOGOS:
            b = button(brand, "", lambda item=item: self.select_logo(item), "choice")
            b.setIconSize(QSize(28, 28))
            b.setToolTip(item)
            b.setAccessibleName(item)
            b.setCheckable(True)
            self.symbols.append(b)
        brand.addStretch()
        button(brand, "Цвет логотипа", self.logo_color)
        button(brand, "Авто", lambda: self.select_logo(self.logo, ""), "ghost")
        demo = QFrame(objectName="demo")
        l.addWidget(demo)
        view = QHBoxLayout(demo)
        view.setContentsMargins(11, 6, 11, 6)
        self.mark = label(view, "", "hint")
        self.demo = label(view, "Пример текста статьи", "heading")
        view.addStretch()
        self.fontSlider = QSlider(Qt.Horizontal, self)
        self.fontSlider.setRange(14, 21)
        self.fontSlider.setValue(self.font_px)
        self.fontSlider.hide()
        button(view, "−", lambda: self.fontSlider.setValue(self.fontSlider.value() - 1), "icon").setFixedSize(
            28, 28
        )
        self.sizeText = label(view, "", "count")
        self.sizeText.setAlignment(Qt.AlignCenter)
        self.sizeText.setFixedWidth(72)
        self.sizeText.setToolTip("Размер текста статей и заметок")
        self.fontSlider.valueChanged.connect(self.paint_preview)
        button(view, "+", lambda: self.fontSlider.setValue(self.fontSlider.value() + 1), "icon").setFixedSize(
            28, 28
        )
        self.motion = QCheckBox("Плавные переходы и отклик кнопок")
        self.motion.setChecked(motion.enabled)
        self.motion.toggled.connect(self.animate)
        l.addWidget(self.motion)
        about = row(l)
        from catalog import VERSION
        from info import about as show_info
        from tour import show_tour

        button(about, "Об Орбите  " + VERSION, lambda: show_info(w, self))
        button(about, "Проверить обновления", lambda: updates(self))
        about = row(l)
        button(
            about, "Показать кнопки", lambda: (self.reject(), QTimer.singleShot(300, lambda: show_tour(w)))
        )
        button(about, "Обучение", lambda: (self.reject(), QTimer.singleShot(300, w.guide)))

        l.addStretch()
        bottom = row(self.box)
        button(bottom, "Сбросить вид", self.reset, "ghost")
        bottom.addStretch()
        button(bottom, "Закрыть", self.reject)
        self.accept_button = button(bottom, "Сохранить вид", self.commit, "primary")
        self.paint_preview()

    def animate(self, on):
        motion.enabled = on
        self.w.sync_spin()

    def select(self, name):
        self.name = name
        self.paint_preview()

    def pick(self, j):
        colors = list(ap.PRESETS.get(self.name, self.custom))
        c = choose(self, colors[j])
        if c:
            colors[j] = c
            self.custom = colors
            self.select(ap.CUSTOM)

    def select_logo(self, name, tone=None):
        self.logo = name
        if tone is not None:
            self.color = tone
        self.paint_preview()

    def logo_color(self):
        c = choose(self, self.color or ap.PRESETS.get(self.name, self.custom)[3])
        if c:
            self.select_logo(self.logo, c)

    def reset(self):
        self.color = ""
        self.logo = "Орбита"
        self.motion.setChecked(True)
        self.fontSlider.setValue(16)
        self.select("Затемнение")

    def paint_preview(self):
        colors = ap.PRESETS.get(self.name, self.custom)
        error = ap.check(colors)
        self.warning.setText(error)
        self.warning.setVisible(bool(error))
        self.accept_button.setEnabled(not error)
        for name, b in self.tiles.items():
            b.setChecked(name == self.name)
        for b, color in zip(self.pickers, colors):
            sw = QPixmap(14, 14)
            sw.fill(QColor(color))
            b.setIcon(QIcon(sw))
            b.setToolTip(color.upper())
        if error:
            return
        snap = motion.snapshot(self.w)
        surface = motion.snapshot(self.surface)
        self.sizeText.setText(f"{self.fontSlider.value()} px")
        self.w.reader_px = self.fontSlider.value()
        ap.apply(self.w, self.name, self.custom, self.logo, self.color)
        self.demo.setStyleSheet(f"font-size:{self.fontSlider.value()}px;font-weight:400")
        self.mark.setPixmap(theme.icon("orbit", size=36).pixmap(36, 36))
        for k, b in zip(ap.LOGOS, self.symbols):
            b.setChecked(k == self.logo)
            b.setIcon(
                theme.logo_icon(
                    ap.mark(theme._ORBIT, k, self.color or ("" if self.name == "Оригинал" else colors[3])), 28
                )
            )
        motion.blend(self.w, snap)
        motion.blend(self.surface, surface)

    def commit(self):
        if ap.check(ap.PRESETS.get(self.name, self.custom)):
            return
        custom = self.custom if not ap.check(self.custom) else self.original[1]
        self.w.save(
            palette=self.name,
            customColors=",".join(custom),
            symbol=self.logo,
            logoTone=self.color,
            readerSize=self.fontSlider.value(),
            animation=int(self.motion.isChecked()),
        )
        self.accept()

    def reject(self):
        self.capture.end("")
        self.w.reader_px = self.font_px
        motion.enabled = self.was_motion
        ap.apply(self.w, *self.original)
        super().reject()
