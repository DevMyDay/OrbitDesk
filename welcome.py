from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt
from panels import Panel
from preferences import label, button, row
from materials import picker
from catalog import VERSION
import appearance, voice, jobs, theme


def model_setup(w, parent):
    d = Panel(parent, "TinyASR   /   локальная речь", 565, 290)
    l = d.box
    status = label(l, "", "green")
    status.setWordWrap(True)

    def use(path):
        try:
            voice.verify(path)
            w.save(models=path)
            status.setText("Проверено по SHA-256   ·   " + str(path))
        except Exception as e:
            status.setText(str(e))

    def select():
        path = QFileDialog.getExistingDirectory(d, "Папка с en-ru-uk.tzf и silero_vad.onnx")
        if path:
            use(Path(path))

    use(voice.models(w))
    button(l, "Выбрать установленные модели", select)
    label(l, "Библиотека входит в EXE. Для голосовых запросов нужны две модели.", "hint").setWordWrap(True)

    def download():
        if (
            QMessageBox.question(
                d,
                "TinyASR",
                "Скачать с GitHub dkaraush/tinyasr две модели (~34 МБ) в data/models и проверить SHA-256? Установленные там одноимённые модели будут заменены.",
            )
            != QMessageBox.Yes
        ):
            return
        b.setEnabled(False)

        def done(path, err):
            b.setEnabled(True)
            if err:
                status.setText(err)
            else:
                use(path)

        jobs.run(d, lambda stop, emit: voice.install(w.data / "models", emit), done, status.setText)

    b = button(l, "Загрузить модели с GitHub", download, "primary")
    d.exec()


def updates(parent):
    from intelligence import releases

    d = Panel(parent, "Орбита   /   " + VERSION, 590, 365)
    output = QTextBrowser()
    output.setOpenExternalLinks(False)
    output.setPlainText("Проверяем GitHub Releases…")
    d.box.addWidget(output)
    button(
        d.box,
        "Открыть GitHub Releases",
        lambda: QDesktopServices.openUrl(QUrl("https://github.com/DevMyDay/OrbitDesk/releases")),
    )
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    jobs.run(d, lambda stop, emit: releases(), lambda result, error: output.setPlainText(error or result))
    d.exec()


def wizard(w):
    from chords import describe

    d = Panel(w, "Орбита    /    " + VERSION, 575, 398)
    l = d.box
    top = row(l)
    logo = label(top, "")
    logo.setPixmap(theme.icon("orbit", size=48).pixmap(48, 48))
    heading = label(top, "", "title")
    top.addStretch()
    counter = label(top, "", "count")
    hint = label(l, "", "hint")
    hint.setWordWrap(True)
    hint.setMinimumHeight(57)
    area = QStackedWidget()
    l.addWidget(area, 1)
    steps = []

    def page(name, desc):
        steps.append((name, desc))
        widget = QWidget()
        area.addWidget(widget)
        return QVBoxLayout(widget)

    a = page(
        "Выберите проект",
        "Проекты разделяют историю, документы, заметки и инструменты. В «Личном» доступны заметки из прежней версии.",
    )
    profiles = picker(a, [w.projects.itemText(i) for i in range(w.projects.count())])
    profiles.setCurrentText(w.project)
    profiles.currentTextChanged.connect(w.projects.setCurrentText)

    def create():
        w.new_project()
        if profiles.findText(w.project) < 0:
            profiles.addItem(w.project)
        profiles.setCurrentText(w.project)

    button(a, "Создать профиль", create)
    b = page(
        "Оформление",
        "Выберите тему. В настройках можно изменить цвета, логотип, шрифт и анимацию. Для точной прозрачности нажмите на процент вверху.",
    )
    palette = picker(b, [*appearance.PRESETS, appearance.CUSTOM])
    palette.setCurrentText(appearance.config(w)[0])

    def change(name):
        w.save(palette=name)
        appearance.apply(w, *appearance.config(w))
        logo.setPixmap(theme.icon("orbit", size=48).pixmap(48, 48))

    palette.currentTextChanged.connect(change)
    button(b, "Настроить оформление", w.options)
    c = page(
        "Быстрый доступ",
        "Открытие окна, голосовой поиск и диктовка работают из трея. Нажмите «Назначить комбинацию» и отпустите все кнопки для сохранения.",
    )
    current = label(c, "", "green")
    current.setWordWrap(True)

    def keys():
        current.setText(
            "    ·    ".join(
                name + "  " + (describe(w.commands.mapping[k]) or "—")
                for k, name in [("show", "Окно"), ("voice", "Поиск"), ("dictate", "Диктовка")]
            )
        )

    keys()
    button(c, "Назначить клавиши", lambda: (w.options(), keys()))
    e = page(
        "Локальный голос",
        "Удерживайте клавишу поиска до 15 секунд. Диктовка для ИИ завершается повторным нажатием. Запись обрабатывается локально. Этот шаг можно пропустить.",
    )
    button(e, "Выбрать микрофон", w.devices)
    button(e, "Проверить TinyASR", lambda: model_setup(w, d))
    f = page(
        "Поиск по разделам",
        "Выберите раздел и документ. Голос наследует эту область. Начните запрос со слова «архив» или «законы», чтобы сменить её один раз.",
    )

    def example():
        w.switch("law")
        w.query.setText("статья 1")
        w.refresh()
        hint.setText(
            "Найдено позиций — "
            + str(len(w.model.ids))
            + ". Сравните названия документов в результатах за этим окном."
        )

    button(f, "Попробовать поиск статьи 1", example)
    button(f, "Посмотреть источники и историю", w.load)
    g = page(
        "Во время игры",
        "Звезда сохраняет материал в избранном. «Кратко» открывает предпросмотр с лимитом чата. Вставлять и отправлять текст нужно самостоятельно.",
    )
    button(g, "Открыть избранное", lambda: w.switch("star"))
    button(g, "Все материалы", lambda: (w.query.clear(), w.switch("all")))
    h = page(
        "Инструменты",
        "Настройте таймеры, чек-листы и шаблоны. Для ИИ выберите локальную модель или явно подтвердите облачный запрос. Ключ необязателен. Крестик скрывает окно, выход доступен в трее.",
    )
    button(h, "Изучить инструменты", w.focus_timer)
    buttons = row(l)
    button(buttons, "Пропустить", d.reject, "ghost")
    buttons.addStretch()
    prev = button(buttons, "Назад", lambda: go(-1))
    nxt = button(buttons, "Далее", lambda: go(1), "primary")

    def go(delta):
        i = area.currentIndex() + delta
        if i == len(steps):
            d.accept()
            return
        area.setCurrentIndex(i)
        heading.setText(steps[i][0])
        hint.setText(steps[i][1])
        counter.setText(f"{i+1} / {len(steps)}")
        prev.setEnabled(i > 0)
        nxt.setText("Готово" if i == len(steps) - 1 else "Далее")

    go(0)
    d.exec()
    w.save(welcome=1)
    d.deleteLater()
