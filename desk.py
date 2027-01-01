import sys, traceback, re, html
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from library import BASE, open_db, Index, parse, read_file, sections, KINDS, REGION
from theme import icon, style, ResultDelegate
from tools_ui import Utilities
from overlay import Toggle, topmost
from chords import stored, describe
import appearance, motion, theme
from panels import NativeEdges
from dialogs import Dialogs

NAV = {"all": "Все материалы", **KINDS, "star": "Избранное", "archive": "Архив"}


def box(parent=None, gap=8, margin=0, row=False):
    layout = (QHBoxLayout if row else QVBoxLayout)(parent)
    layout.setContentsMargins(*((margin,) * 4 if isinstance(margin, int) else margin))
    layout.setSpacing(gap)
    return layout


def line(target, gap=8):
    l = box(gap=gap, row=True)
    target.addLayout(l)
    return l


def label(target, text, css="hint"):
    w = QLabel(objectName=css)
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    target.addWidget(w)
    return w


def btn(target, key, tip, fn, name="", css="icon", check=False):
    b = QPushButton(name, objectName=css)
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.setCheckable(check)
    b.setFocusPolicy(Qt.TabFocus)
    b.setProperty("glyph", key or "")
    command = {
        "mic": "voice",
        "chevron": "related",
        "plus": "project" if tip == "Новый проект" else "new",
        "close": "cancel" if tip == "Отменить запись" else "",
    }.get(key, key)
    if css == "nav" and key in NAV:
        command = "section_" + key
    b.setProperty("command", command)
    if key:
        b.setIcon(icon(key, "#272039" if css == "primary" else "#c3cce4", 18))
    b.setIconSize(QSize(18, 18))
    if not name:
        b.setFixedSize(32, 32)
    b.clicked.connect(lambda: fn())
    target.addWidget(b)
    return b


def prop(w, key, value):
    w.setProperty(key, value)
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class Bar(QFrame):
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemMove()


class Results(QAbstractListModel):
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.ids)

    def data(self, index, role):
        if not index.isValid() or index.row() >= len(self.ids):
            return
        r = self.docs[self.ids[index.row()]]
        if role == Qt.DisplayRole:
            return r["title"]
        if role == Qt.UserRole:
            return "   ·   ".join(
                filter(None, (KINDS[r["kind"]] if not r["ref"] else r["ref"], r["tag"].split(" · ", 1)[-1]))
            )
        if role == Qt.UserRole + 1:
            return r["kind"]
        if role == Qt.UserRole + 2:
            return bool(r["star"])
        if role == Qt.ToolTipRole:
            return r["title"]

    def fill(self, docs, ids):
        self.beginResetModel()
        self.docs, self.ids = docs, ids
        self.endResetModel()


from presence import Presence
from commands import Commands, ACTIONS


class Desk(Presence, QWidget, Utilities, Dialogs):
    def get(self, k, fallback=""):
        row = self.db.execute("select value from settings where key=?", (k,)).fetchone()
        return row[0] if row else fallback

    def save(self, **kwargs):
        with self.db:
            self.db.executemany("replace into settings values(?,?)", [(k, str(v)) for k, v in kwargs.items()])

    def __init__(self, db, check=False):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Орбита  •  Справочник")
        self.setWindowIcon(icon("orbit", size=64))
        self.db = db
        self.project = self.get("project", REGION)
        self.mode = self.get("mode", "all")
        self.pinned = self.get("pin", "1") == "1"
        self.worker = self.current = None
        self.voice_scope = None
        self.togglekey = Toggle(self)
        self.compact = False
        self.check = check
        outer = box(self, 0)
        outer.setSizeConstraint(QLayout.SetNoConstraint)
        shell = QFrame(objectName="shell")
        outer.addWidget(shell)
        stack = box(shell, 0, 1)
        bar = Bar(objectName="bar")
        stack.addWidget(bar)
        top = box(bar, 5, (15, 7, 10, 7), True)
        self.brand = label(top, "")
        self.brand.setFixedSize(36, 36)
        self.brand.setAlignment(Qt.AlignCenter)
        self.brand.setAttribute(Qt.WA_Hover)
        self.brand.installEventFilter(self)
        self.brand.setPixmap(icon("orbit", size=36).pixmap(36, 36))
        label(top, "Орбита", "brand")
        top.addSpacing(14)
        self.short = label(top, "", "small")
        top.addStretch()
        self.opacityLabel = QLineEdit()
        self.opacityLabel.setAlignment(Qt.AlignCenter)
        self.opacityLabel.setFixedSize(66, 33)
        self.opacityLabel.setToolTip("Непрозрачность от 40 до 100 %")
        self.opacityLabel.setMaxLength(4)
        top.addWidget(self.opacityLabel)
        self.alpha = QSlider(Qt.Horizontal)
        self.alpha.setRange(40, 100)
        self.alpha.setFixedWidth(92)
        self.alpha.setToolTip("Непрозрачность окна")
        self.alpha.valueChanged.connect(self.opacity)

        def commit_alpha():
            raw = self.opacityLabel.text().strip().rstrip("%")
            if raw.isdecimal():
                self.alpha.setValue(int(raw))
            self.opacityLabel.setText(f"{self.alpha.value()}%")
            self.save(alpha=self.alpha.value())

        self.opacityLabel.editingFinished.connect(commit_alpha)
        self.alpha.setValue(int(self.get("alpha", "97")))
        self.alpha.sliderReleased.connect(lambda: self.save(alpha=self.alpha.value()))
        top.addWidget(self.alpha)
        self.pin = btn(top, "pin", "Поверх других окон", self.set_pin, check=True)
        self.pin.setChecked(self.pinned)
        self.mini = btn(top, "compact", "Компактный вид   Ctrl+M", self.shrink, check=True)
        btn(top, "settings", "Настройки оверлея", self.options)
        btn(top, "minimize", "Свернуть", self.showMinimized)
        self.cross = btn(top, "close", "Скрыть в трей", self.close)
        middle = line(stack, 0)
        self.side = QFrame(objectName="side")
        self.side.setFixedWidth(262)
        middle.addWidget(self.side)
        sidebar = box(self.side, 2, (12, 10, 12, 10))
        l = line(sidebar)
        label(l, "ПРОЕКТ", "small")
        l.addStretch()
        btn(l, "plus", "Новый проект", self.new_project)
        self.projects = QComboBox()
        self.projects.setStyleSheet("QComboBox {font-size:13px;padding:6px 6px;}")
        self.projects.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        sidebar.addWidget(self.projects)
        self.projects.currentTextChanged.connect(self.change_project)
        self.project_list()
        sidebar.addSpacing(13)
        self.nav = {}
        for k, n in NAV.items():
            if k == "star":
                sidebar.addSpacing(10)
            self.nav[k] = btn(sidebar, k, n, lambda k=k: self.switch(k), " " + n, "nav", True)
        sidebar.addStretch()
        self.timer = btn(sidebar, "timer", "Инструменты", self.focus_timer, " Инструменты", "nav")
        btn(sidebar, "sync", "Проверить актуальность", self.sync_all, " Проверить актуальность", "nav")
        btn(sidebar, "import", "Документы, URL и файлы", self.load, " Источники и импорт", "nav")
        btn(sidebar, "plus", "Новая запись   Ctrl+N", lambda: self.edit(None), " Создать запись", "primary")
        self.right = box(gap=11, margin=(20, 18, 20, 12))
        middle.addLayout(self.right, 1)
        self.sb = QFrame(objectName="searchBox")
        self.right.addWidget(self.sb)
        search = box(self.sb, 10, (15, 7, 7, 7), True)
        self.loupe = label(search, "")
        self.loupe.setPixmap(icon("search", size=21).pixmap(21, 21))
        self.query = QLineEdit(objectName="query", placeholderText="Слово, фраза или номер статьи")
        self.query.setClearButtonEnabled(True)
        self.query.textEdited.connect(lambda: self.revert.hide())
        self.query.setMaxLength(600)
        self.query.installEventFilter(self)
        search.addWidget(self.query, 1)
        self.keyhint = label(search, "Ctrl F", "count")
        self.keyhint.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.mic = btn(
            search, "mic", "Записать запрос или остановить запись", self.listen, " Голос   F4", "voice", True
        )
        self.mic.setFixedSize(119, 37)
        self.abort = btn(search, "close", "Отменить запись", self.cancel)
        self.abort.hide()
        self.filters = QWidget()
        self.right.addWidget(self.filters)
        filters = box(self.filters, row=True)
        self.heading = label(filters, "", "heading")
        self.count = label(filters, "", "count")
        self.count.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.scope = QComboBox()
        self.scope.addItems(NAV.values())
        self.scope.currentIndexChanged.connect(lambda i: self.switch(list(NAV)[i]))
        filters.addWidget(self.scope)
        filters.addStretch()
        self.groups = QComboBox()
        self.groups.setFixedWidth(256)
        self.groups.view().setMinimumWidth(330)
        self.groups.currentIndexChanged.connect(self.document_changed)
        filters.addWidget(self.groups)
        self.views = line(self.right, 15)
        self.list = QListView()
        self.list.setMouseTracking(True)
        self.list.setMinimumWidth(205)
        self.list.setUniformItemSizes(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setItemDelegate(ResultDelegate(self.list))
        self.model = Results()
        self.model.fill({}, [])
        self.list.setModel(self.model)
        self.list.selectionModel().currentChanged.connect(self.display)
        self.list.clicked.connect(lambda: self.reading(True))
        self.list.activated.connect(lambda: self.reading(True))
        self.views.addWidget(self.list, 4)
        self.card = QFrame(objectName="card")
        self.views.addWidget(self.card, 7)
        pane = box(self.card, 11, (19, 16, 19, 14))
        r = line(pane, 6)
        self.back = btn(r, "back", "Назад к результатам", lambda: self.reading(False))
        self.tag = label(r, "", "tag")
        self.tag.setMaximumWidth(218)
        r.addStretch()
        self.linkbtn = btn(r, "chevron", "К связанной статье", self.follow)
        self.doc = label(pane, "", "hint")
        self.doc.setWordWrap(True)
        self.star = btn(r, "star", "Избранное", lambda: self.toggle("star"), css="star", check=True)
        self.title = label(pane, "", "title")
        self.title.setWordWrap(True)
        self.title.setMinimumWidth(0)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.body = QTextBrowser(objectName="reader")
        self.body.setOpenLinks(False)
        self.body.anchorClicked.connect(
            lambda url: QDesktopServices.openUrl(url) if url.scheme() in ("http", "https") else None
        )
        self.body.setMinimumWidth(1)
        pane.addWidget(self.body, 1)
        self.related = self.linkbtn
        self.origin = label(pane, "", "small")
        self.origin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.actions = QWidget()
        pane.addWidget(self.actions)
        row = box(self.actions, 6, 0, True)
        btn(row, "copy", "Копировать текст", self.copy_text, " Копировать", "ghost")
        self.shortcopy = btn(row, "brief", "Копировать кратко", self.brief, " Кратко", "ghost")
        row.addStretch()
        btn(row, "edit", "Редактировать или создать копию", lambda: self.edit(self.current))
        btn(row, "export", "Сохранить как TXT", self.export)
        self.arch = btn(row, "archive", "В архив", lambda: self.toggle("arch"))
        self.empty = QWidget()
        empty = box(self.empty, 12, 20)
        empty.addStretch()
        self.planet = logo = label(empty, "")
        logo.setPixmap(icon("orbit", size=70).pixmap(70, 70))
        logo.setAlignment(Qt.AlignCenter)
        self.reason = label(empty, "", "heading")
        self.reason.setAlignment(Qt.AlignCenter)
        self.advice = label(empty, "")
        self.advice.setAlignment(Qt.AlignCenter)
        self.advice.setWordWrap(True)
        buttons = line(empty)
        buttons.addStretch()
        btn(buttons, "import", "Импорт файлов", self.load, " Импорт", "primary")
        btn(buttons, "plus", "Создать запись", lambda: self.edit(None), " Создать", "ghost")
        buttons.addStretch()
        empty.addStretch()
        self.views.addWidget(self.empty, 1)
        bottom = line(self.right)
        self.dot = label(bottom, "●", "green")
        self.status = label(bottom, "TinyASR   ·   Микрофон выключен")
        self.status.setWordWrap(True)
        self.original = ""
        self.revert = btn(bottom, "back", "Вернуть исходную фразу", self.original_phrase)
        self.revert.setProperty("command", "undo_voice")
        self.revert.hide()
        self.status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bottom.setStretch(1, 1)
        self.level = QProgressBar()
        self.level.setFixedSize(80, 7)
        self.level.setTextVisible(False)
        self.level.hide()
        bottom.addWidget(self.level)

        self.profile_label = label(bottom, self.project, "small")
        self.profile_label.setMaximumWidth(235)
        bottom.addWidget(QSizeGrip(self))
        self.delay = QTimer(self, singleShot=True, interval=95)
        self.delay.timeout.connect(self.refresh)
        self.query.textChanged.connect(lambda: self.delay.start())
        self.clock = QTimer(self, interval=500)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        self.arrange(self.get("compact") == "1")
        self.reload()
        self.search()
        self.init_presence()
        self.setup_voice()
        self.commands = Commands(self)
        self.tick()
        self.reader_px = int(self.get("readerSize", "16"))
        motion.enabled = self.get("animation", "1") != "0"
        appearance.apply(self, *appearance.config(self))
        self.sync_spin()

    def start(self):
        self.reveal()
        try:
            combo = (17, 16, 119) if self.check else stored(self)
            if combo:
                self.togglekey.assign(combo, False)
            self.commands.mapping["show"] = combo
            self.commands.update()
        except ValueError as e:
            self.status.setText(str(e))
        self.key_label()

    def key_label(self):
        text = describe(self.togglekey.active)
        self.short.setText(
            (text[:38] + "…" if len(text) > 38 else text) + "   /   показать или скрыть"
            if text
            else "Настройте горячую клавишу"
        )
        self.short.setToolTip(text)

    def original_phrase(self):
        if not self.original:
            return
        self.query.setText(self.original)
        self.query.setFocus()
        self.refresh()
        self.original = ""
        self.revert.hide()
        self.status.setText("Возвращён исходный запрос")
        self.status.setToolTip("")

    def set_pin(self):
        self.pinned = self.pin.isChecked()
        topmost(self, self.pinned)
        self.save(pin=int(self.pinned))

    def opacity(self, n):
        if hasattr(self, "spin") and not self.fading:
            self.stop_fade()
        self.setWindowOpacity(n / 100)
        self.opacityLabel.setText(f"{n}%")

    def shrink(self):
        self.remember()
        self.arrange(not self.compact)
        self.save(compact=int(self.compact))

    def remember(self):
        key = "miniGeo" if self.compact else "fullGeo"
        self.save(**{key: ",".join(map(str, self.geometry().getRect()))}, alpha=self.alpha.value())

    def arrange(self, small):
        self.compact = small
        self.mini.setChecked(small)
        for x in [self.side, self.heading, self.short, self.keyhint, self.count]:
            x.setVisible(not small)
        if hasattr(self, "commands"):
            self.commands.update()
        self.scope.setVisible(small)
        self.back.setVisible(small)
        self.doc.setVisible(not small)
        self.origin.setVisible(not small)
        self.shortcopy.setText(" Кратко")
        self.shortcopy.setMinimumWidth(80)
        self.card.layout().setSpacing(6 if small else 11)
        (
            self.card.layout().setContentsMargins(13, 9, 13, 9)
            if small
            else self.card.layout().setContentsMargins(19, 16, 19, 14)
        )
        self.title.setStyleSheet("font-size:18px;" if small else "")
        (
            self.right.setContentsMargins(12, 10, 12, 9)
            if small
            else self.right.setContentsMargins(20, 18, 20, 12)
        )
        self.right.setSpacing(8 if small else 11)
        self.groups.setFixedWidth(191 if small else 256)
        self.profile_label.setVisible(not small)
        self.views.setSpacing(0 if small else 15)
        self.setMinimumSize(490, 444) if small else self.setMinimumSize(1000, 630)
        self.layout().activate()
        geo = self.get("miniGeo" if small else "fullGeo")
        area = self.screen().availableGeometry()
        rect = QRect(*map(int, geo.split(","))) if re.fullmatch(r"-?\d+,-?\d+,\d+,\d+", geo) else QRect()
        screen = QGuiApplication.screenAt(rect.center()) if rect.isValid() else None
        if screen:
            available = screen.availableGeometry()
            rect.setSize(rect.size().boundedTo(available.size()))
            rect.moveLeft(max(available.left(), min(rect.left(), available.right() - rect.width() + 1)))
            rect.moveTop(max(available.top(), min(rect.top(), available.bottom() - rect.height() + 1)))
            self.setGeometry(rect)
            QTimer.singleShot(55, lambda: self.setGeometry(rect) if self.compact == small else None)
        else:
            self.resize(QSize(536, 556) if small else QSize(1190, 760).boundedTo(area.size()))
            self.move(area.center() - self.rect().center())
        self.reading(False)

    def reading(self, read):
        self.filters.setVisible(not (read and self.compact and self.current))
        self.card.setVisible(bool(self.current) and (not self.compact or read))
        self.list.setVisible(bool(self.current) and (not self.compact or not read))
        if self.compact and read:
            self.body.setFocus()

    def eventFilter(self, o, e):
        if o is getattr(self, "brand", None) and e.type() == QEvent.Enter:
            self.pulse()
        if o is getattr(self, "query", None):
            if e.type() in (QEvent.FocusIn, QEvent.FocusOut):
                prop(self.sb, "focused", e.type() == QEvent.FocusIn)
            if e.type() == QEvent.KeyPress:
                if e.key() in (Qt.Key_Down, Qt.Key_Up):
                    self.list.setCurrentIndex(
                        self.model.index(
                            max(
                                0,
                                min(
                                    len(self.model.ids) - 1,
                                    self.list.currentIndex().row() + (1 if e.key() == Qt.Key_Down else -1),
                                ),
                            ),
                            0,
                        )
                    )
                    return True
                if e.key() in (Qt.Key_Enter, Qt.Key_Return):
                    if self.delay.isActive():
                        self.refresh()
                    self.reading(True)
                    return True
        return super().eventFilter(o, e)

    def search(self):
        self.reading(False)
        self.query.setFocus()
        self.query.selectAll()

    def project_list(self):
        with QSignalBlocker(self.projects):
            self.projects.clear()
            self.projects.addItems([r[0] for r in self.db.execute("select name from projects")])
            self.projects.setCurrentText(self.project)

    def change_project(self, name):
        if not name:
            return
        if self.worker:
            self.cancel()
        self.hud.hide()
        self.voice_scope = None
        self.project = name
        self.save(project=name)
        self.profile_label.setText(name)
        with QSignalBlocker(self.groups):
            self.groups.setCurrentIndex(0)
        self.query.clear()
        self.original = ""
        self.revert.hide()
        self.status.setText("TinyASR   ·   Микрофон выключен")
        self.status.setToolTip("")
        self.mode = self.get("scope:" + name, "all")
        self.reload()
        self.tick()

    def reload(self, keep=None):
        self.index = Index(self.db, self.project)
        self.switch(self.mode, keep, True)

    def switch(self, mode, keep=None, preserve=False):
        before = motion.snapshot(self) if mode != self.mode and not preserve else None
        old = self.get("tag:" + self.project + ":" + mode, "") if preserve else ""
        self.mode = mode
        if not preserve:
            self.save(**{"tag:" + self.project + ":" + mode: ""})
        self.save(mode=mode, **{"scope:" + self.project: mode})
        if not preserve:
            self.voice_scope = None
        if (
            not preserve
            and self.query.text()
            and mode == "rules"
            and not any(r["kind"] == "rules" for r in self.index.rows.values())
        ):
            self.query.clear()
        for k, b in self.nav.items():
            b.setChecked(k == mode)
        self.heading.setText(NAV[mode])
        with QSignalBlocker(self.scope):
            self.scope.setCurrentText(NAV[mode])
        with QSignalBlocker(self.groups):
            self.groups.clear()
            self.groups.addItem("Все документы" if mode == "law" else "Все разделы", "")
            tags = {
                r["tag"]
                for r in self.index.rows.values()
                if bool(r["arch"]) == (mode == "archive")
                and (mode == "all" or mode == r["kind"] or mode == "archive" or mode == "star" and r["star"])
            }
            for tag in sorted(tags):
                self.groups.addItem(tag, tag)
            if old in tags:
                self.groups.setCurrentText(old)
        self.refresh(keep)
        motion.blend(self, before)

    def document_changed(self):
        self.voice_scope = None
        self.save(**{"tag:" + self.project + ":" + self.mode: self.groups.currentData() or ""})
        self.refresh()

    def refresh(self, keep=None):
        self.delay.stop()
        if self.voice_scope and self.query.text() != self.voice_scope[0]:
            self.voice_scope = None
        mode = self.voice_scope[1] if self.voice_scope else self.mode
        ids = self.index.search(
            self.query.text(), mode, "" if self.voice_scope else self.groups.currentData()
        )
        self.heading.setText(NAV[mode] + ("  ·  разово" if self.voice_scope else ""))
        self.count.setText(str(len(ids)))
        self.model.fill(self.index.rows, ids)
        if hasattr(self, "shortcopy"):
            self.shortcopy.setVisible(bool(ids))
        self.empty.setVisible(not ids)
        self.current = None
        if ids:
            ix = self.model.index(ids.index(keep) if keep in ids else 0, 0)
            self.list.setCurrentIndex(ix)
            self.list.scrollTo(ix, QAbstractItemView.PositionAtTop)
        else:
            self.reason.setText("Ничего не найдено" if self.query.text() else "Здесь пока пусто")
            self.advice.setText(
                "Измените запрос или снимите фильтр раздела."
                if self.query.text()
                else (
                    "В этом профиле нет правил проекта. Импортируйте TXT или Markdown с правилами."
                    if self.mode == "rules"
                    else "Добавьте материалы или выберите другой раздел."
                )
            )
        self.reading(False)

    def display(self, ix):
        if not ix.isValid():
            return
        r = self.current = self.index.rows[self.model.ids[ix.row()]]
        self.tag.setText((r["ref"] or KINDS[r["kind"]])[:28])
        self.tag.setToolTip(r["tag"] + "  ·  " + (r["origin"] or self.project))
        prop(self.tag, "category", r["kind"])
        self.doc.setText(
            KINDS[r["kind"]] + "  /  " + (r["tag"].split(" · ")[0] if r["uid"] == "doc" else r["tag"][:85])
        )
        self.doc.setToolTip(r["tag"])
        self.star.setChecked(bool(r["star"]))
        self.star.setIcon(icon("starred", "#ffd27d") if r["star"] else icon("star"))
        limit = 54 if self.compact else 63 if self.width() < 1040 else 83
        title = r["title"] if len(r["title"]) <= limit else r["title"][: limit - 1].rstrip() + "…"
        self.title.setTextFormat(Qt.RichText)
        tokens = sorted(set(self.index.highlight), key=len, reverse=True)
        if tokens:
            exp = "(" + "|".join(re.escape(x).replace("е", "[её]") for x in tokens) + ")"
            parts = re.split(exp, title, flags=re.I)
            self.title.setText(
                "".join(
                    (
                        '<span style="color:' + theme.tone("#c5adff") + '">' + html.escape(v) + "</span>"
                        if j % 2
                        else html.escape(v)
                    )
                    for j, v in enumerate(parts)
                )
            )
        else:
            self.title.setText(html.escape(title))
        self.title.setToolTip(r["title"])
        self.arch.setToolTip(
            ("Восстановить" if r["arch"] else "В архив")
            + ("   " + describe(self.commands.mapping["archive"]) if hasattr(self, "commands") else "")
        )
        self.arch.setIcon(icon("back" if r["arch"] else "archive"))
        self.origin.setText(r["origin"] or ("Общая заметка" if not r["project"] else self.project))
        self.origin.setToolTip(self.origin.text())
        self.related.setVisible(bool(r["link"]))
        self.related.setToolTip(
            "Открыть источник "
            + r["link"].replace("_", " ")
            + ("  " + describe(self.commands.mapping["related"]) if hasattr(self, "commands") else "")
        )
        self.body.setPlainText(("Аннотация  ·  " + r["summary"] + "\n\n" if r["summary"] else "") + r["body"])
        self.origin.setText(
            (r["stamp"][:10] + "  ·  " if r["stamp"] else "")
            + ("Источник ↗   " + QUrl(r["link"]).host() if r["link"] else r["origin"] or self.project)
        )
        self.origin.setToolTip(r["link"] or r["origin"])
        self.origin.setCursor(Qt.PointingHandCursor)
        self.origin.mousePressEvent = lambda e: (
            self.follow() if self.current and self.current["link"] else None
        )
        bodytext = self.body.toPlainText()
        if "https://" in bodytext:
            lines = []
            for item in bodytext.splitlines():
                line_html = html.escape(item)
                if item.startswith("https://") and " " not in item:
                    caption = "Открыть поправку ↗" if "/post-" in item else "Открыть документ ↗"
                    line_html = (
                        '<a style="color:'
                        + theme.tone("#a292ff")
                        + '" href="'
                        + html.escape(item, quote=True)
                        + '">'
                        + caption
                        + "</a>"
                    )
                lines.append(line_html)
            self.body.setHtml("<br>".join(lines))
        self.body.document().setUndoRedoEnabled(False)
        cur = QTextCursor(self.body.document())
        cur.select(QTextCursor.Document)
        fmt = QTextBlockFormat()
        fmt.setLineHeight(137, QTextBlockFormat.ProportionalHeight.value)
        fmt.setBottomMargin(6)
        cur.mergeBlockFormat(fmt)
        matches = []
        for key in self.index.highlight:
            if len(matches) >= 140:
                break
            expr = re.escape(key).replace("е", "[её]")
            part = re.fullmatch(r"(?i)(ч(?:асть)?|пункт|п)\.?\s*(\d+)", key)
            if part:
                expr = (
                    (r"(?<!\w)ч(?:асть)?" if part[1].lower().startswith("ч") else r"(?<!\w)п(?:ункт)?")
                    + r"\.?\s*"
                    + part[2]
                    + r"\b"
                )
            exp = QRegularExpression(expr, QRegularExpression.CaseInsensitiveOption)
            cursor = QTextCursor(self.body.document())
            while len(matches) < 140:
                cursor = self.body.document().find(exp, cursor)
                if cursor.isNull():
                    break
                mark = QTextEdit.ExtraSelection()
                mark.cursor = cursor
                mark.format.setBackground(QColor(theme.tone("#635498")))
                matches.append(mark)
        self.body.setExtraSelections(matches)
        pos = QTextCursor(self.body.document())
        if matches:
            pos.setPosition(
                matches[0].cursor.selectionStart()
                if re.search(r"(?i)(ч(?:асть)?|пункт)\.?\s*\d+", self.query.text())
                else min(m.cursor.selectionStart() for m in matches)
            )
        self.body.setTextCursor(pos)
        if not matches:
            self.body.verticalScrollBar().setValue(0)

    def follow(self):
        code = self.current["link"]
        if code.startswith(("https://", "http://")):
            QDesktopServices.openUrl(QUrl(code))
            return
        for r in self.index.rows.values():
            if r["code"] == code:
                self.query.clear()
                self.switch("archive" if r["arch"] else "law", r["id"])
                self.reading(True)
                return
        self.status.setText("Связанная статья отсутствует в базе")

    def toggle(self, col):
        i = self.current["id"]
        with self.db:
            self.db.execute(f"update notes set {col}=1-{col} where id=?", (i,))
        self.reload(i)
        if col == "star" and self.current:
            self.reading(True)
            if motion.enabled and self.current["id"] == i:
                motion.favorite(self.star, self.current["star"])

    def copy_text(self):
        from materials import copy_dialog

        copy_dialog(self)

    def brief(self):
        from materials import copy_dialog

        copy_dialog(self, True)

    def sync_all(self):
        from materials import manager

        manager(self, True)

    def guide(self):
        from welcome import wizard

        wizard(self)

    def chat(self, transcript=""):
        from assistant_ui import chat

        chat(self, transcript)


def main():
    import ctypes
    import updater

    if getattr(sys, "frozen", False):
        if "--finish-update" in sys.argv:
            return updater.finish(sys.argv[1:])
        if "--cleanup-update" in sys.argv:
            updater.cleanup(sys.argv[1:])

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OrbitDesk.Desktop.Personal")
    app = QApplication(sys.argv)
    app.setApplicationName("Орбита")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    from panels import EXTRA

    app.setStyleSheet(style + EXTRA)
    app.setWindowIcon(icon("orbit", size=128))
    app.edges = NativeEdges(app)
    app.hover = motion.Hover(app)
    app.installEventFilter(app.edges)
    app.installEventFilter(app.hover)
    from pathlib import Path

    check = "--check" in sys.argv
    root = Path(sys.executable).parent if getattr(sys, "frozen", False) else BASE
    data = root / "data"
    if not check:
        try:
            data.mkdir(exist_ok=True)
        except OSError:
            data = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
            data.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(data / "orbit.lock"))
        if not lock.tryLock(100):
            QMessageBox.information(None, "Орбита", "Приложение уже работает. Используйте значок в трее.")
            return 0
    db = open_db(":memory:" if check else str(data / "orbit.sqlite"))
    if not check:
        from info import terms

        if not terms(db):
            db.close()
            return 0
    window = Desk(db, check)
    window.data = data
    window.start()
    if check:
        from selftest import verify

        QTimer.singleShot(500, lambda: verify(window, app, root))
    else:
        if not window.get("welcome"):
            QTimer.singleShot(420, window.guide)
        updater.start(window)
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        ctypes_import = __import__("ctypes")
        ctypes_import.windll.user32.MessageBoxW(None, traceback.format_exc()[-800:], "Орбита", 16)
        raise
