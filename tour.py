"""A modal tour aligned to the actual desktop widgets. No actions are triggered."""

from PySide6.QtCore import Qt, QPoint, QRect, QRectF
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen
from PySide6.QtWidgets import QDialog, QFrame, QVBoxLayout, QPushButton, QApplication
from preferences import label, button, row
import theme


class Tour(QDialog):
    def __init__(self, w):
        super().__init__(w, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("QDialog#tour { background:transparent; }")
        self.setObjectName("tour")
        self.setWindowTitle("Знакомство с Орбитой")
        self.setGeometry(QRect(w.mapToGlobal(QPoint()), w.size()))
        self.steps = []

        def add(widget, title, desc):
            if isinstance(widget, str):
                widget = next(
                    (
                        b
                        for b in w.findChildren(QPushButton)
                        if b.property("command") == widget and b.isVisibleTo(w) and b.window() == w
                    ),
                    None,
                )
            if widget and widget.isVisibleTo(w):
                self.steps.append((widget, title, desc))

        add(
            w.projects,
            "Выберите профиль",
            "Здесь переключаются серверы. Для каждого отдельно хранятся документы, избранное, заметки и инструменты. Нажмите подсвеченную область или «Далее».",
        )
        add(
            "project",
            "Добавьте проект",
            "Нажмите плюс рядом с проектом, введите имя и укажите адреса разделов форума. Можно оставить профиль пустым.",
        )
        add(
            "import",
            "Подключите форум",
            "В «Разделах форума» укажите ссылку на законодательство. Орбита пройдёт по подразделам, найдёт кодексы и покажет сводку. Здесь же можно добавить отдельный файл.",
        )
        add(
            "sync",
            "Проверьте изменения",
            "Обновите подключённые разделы и документы. Посмотреть снимки и ошибки можно в «Источниках и импорте».",
        )
        add(
            w.nav["law"],
            "Выберите область",
            "Откройте законодательство, чтобы искать только в нём. Для серверных правил есть отдельная кнопка ниже. Архив исключён из обычной выдачи.",
        )
        add(
            w.groups,
            "Уточните документ",
            "Отфильтруйте выдачу по конкретному кодексу. Если номера статей совпадают, сверяйте название документа.",
        )
        add(
            w.query,
            "Найдите статью",
            "Введите номер или фразу, например «УК статья 1». Очистите строку, чтобы вернуться ко всему списку.",
        )
        add(
            w.mic,
            "Ищите голосом",
            "Удерживайте клавишу голосового поиска и произнесите запрос. Из трея откроется краткая карточка. Голос использует выбранную область и локальную модель TinyASR.",
        )
        add(
            w.star,
            "Сохраните в избранное",
            "Звезда добавляет текущий пункт в избранное. Повторное нажатие убирает его из списка.",
        )
        add(
            w.shortcopy,
            "Подготовьте сообщение",
            "Выберите пункт, проверьте ссылку и длину в предпросмотре. Текст попадёт в буфер обмена. Вставьте его в игровой чат самостоятельно.",
        )
        add(
            "new",
            "Запишите своё",
            "Здесь можно создать заметку или личный документ. При обновлении форума ручные записи сохраняются.",
        )
        add(
            w.timer,
            "Откройте инструменты",
            "Здесь живут таймеры, чек-листы, шаблоны и чат с ИИ. Диктовку можно отредактировать перед отправкой.",
        )
        add(
            w.alpha,
            "Настройте прозрачность",
            "Передвиньте ползунок или введите точный процент в поле рядом с ним.",
        )
        add(
            w.pin,
            "Закрепите окно",
            "Булавка оставляет справочник поверх других окон. Соседняя кнопка включает компактный вид для игры.",
        )
        add(
            "settings",
            "Настройте Орбиту",
            "Здесь можно сменить тему и клавиши, подключить микрофон, открыть сведения о программе и повторить обучение.",
        )
        add(
            w.cross,
            "Оставьте в трее",
            "Крестик скрывает справочник. Вернуть окно можно горячей клавишей или значком в трее. Для завершения выберите «Выход» в меню значка.",
        )
        self.panel = QFrame(self, objectName="panel")
        self.panel.setFixedWidth(420)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(21, 18, 21, 18)
        layout.setSpacing(12)
        top = row(layout)
        label(top, "ЗНАКОМСТВО С ОРБИТОЙ", "green")
        top.addStretch()
        self.step = label(top, "", "count")
        self.title = label(layout, "", "title")
        self.body = label(layout, "", "body")
        self.body.setWordWrap(True)
        self.body.setFixedWidth(374)
        bottom = row(layout)
        button(bottom, "Пропустить", self.reject, "ghost")
        bottom.addStretch()
        self.prev = button(bottom, "Назад", lambda: self.go(-1))
        self.next = button(bottom, "Далее", lambda: self.go(1), "primary")
        self.next.setDefault(True)
        self.index = 0
        self.go(0)

    def go(self, delta):
        self.index = max(0, self.index + delta)
        if self.index >= len(self.steps):
            self.accept()
            return
        target, title, body = self.steps[self.index]
        self.step.setText(f"{self.index+1} / {len(self.steps)}")
        self.title.setText(title)
        self.body.setText(body)
        self.prev.setEnabled(self.index > 0)
        self.next.setText("Готово" if self.index == len(self.steps) - 1 else "Далее")
        self.next.setFocus()
        self.focusBox = QRect(target.mapTo(self.parentWidget(), QPoint()), target.size()).adjusted(
            -5, -5, 5, 5
        )
        self.panel.adjustSize()
        pw, ph = self.panel.width(), self.panel.height()
        box = self.focusBox
        x, y = box.center().x() - pw // 2, box.center().y() - ph // 2
        if box.right() + pw + 40 < self.width():
            x = box.right() + 22
        elif box.left() > pw + 40:
            x = box.left() - 22 - pw
        elif box.bottom() + ph + 40 < self.height():
            y = box.bottom() + 22
        else:
            y = box.top() - 22 - ph
        self.panel.move(max(14, min(self.width() - pw - 14, x)), max(14, min(self.height() - ph - 14, y)))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.focusBox)
        shade = QPainterPath()
        shade.addRoundedRect(QRectF(self.rect()), 16, 16)
        shade.addRoundedRect(r, 12, 12)
        p.fillPath(shade, QColor(6, 8, 19, 179))
        p.setPen(QPen(QColor(theme.tone("#ad9bff")), 2.5))
        p.drawRoundedRect(r, 12, 12)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.focusBox.contains(e.position().toPoint()):
            self.go(1)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Right, Qt.Key_Left):
            self.go(1 if e.key() == Qt.Key_Right else -1)
        else:
            super().keyPressEvent(e)


def show_tour(w):
    if not w.isVisible() or w.isMinimized():
        w.reveal()
    small = w.compact
    if small:
        w.remember()
        w.arrange(False)
    QApplication.processEvents()
    d = Tour(w)
    d.exec()
    d.deleteLater()
    if small:
        w.arrange(True)
