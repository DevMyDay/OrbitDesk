from PySide6.QtWidgets import QDialog, QTextBrowser
from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from panels import Panel
from preferences import label, button, row
from catalog import VERSION, setting, BASE
import theme, voice

REVISION = "2027-01-01"
GITHUB = "https://github.com/DevMyDay"

TEXT = """<h3>Условия использования · 1 января 2027</h3>
<p>Орбита — независимый справочник для ролевых игр. Проверяйте редакции правил на официальном сайте сервера. Программа не связана с администрацией игровых проектов и не гарантирует полноту, актуальность или точность ответов.</p>
<h3>Ваши материалы и конфиденциальность</h3>
<p>Импортируйте только доступные вам публикации, соблюдайте правила площадок и права авторов. Не добавляйте жалобы и персональные данные. Фильтры могут пропускать такие сведения.</p>
<p>Профили, снимки, настройки, заметки и история чата сохраняются на этом устройстве в SQLite без шифрования базы. Ключи API защищает Windows DPAPI. Удаление папки data приведёт к утрате локальных данных.</p>
<p>Аудио обрабатывается локально. При выборе внешнего ИИ и подтверждении отправки провайдер получит текст запроса и выбранный контекст. Не включайте в них секретные данные.</p>
<h3>Сеть и автоматические обновления</h3>
<p>При каждом запуске Орбита обращается к GitHub за сведениями о последнем стабильном выпуске. При наличии более новой подписанной версии официальный EXE автоматически загрузится, заменит текущий файл и перезапустится после закрытия диалогов. Предыдущий EXE сохраняется рядом. База и записи для проверки обновлений не передаются.</p>
<p>При импорте и проверке источников программа обращается к указанным сайтам, включая страницы подразделов и связанные документы. Загрузка моделей с GitHub выполняется по вашему выбору. Сетевые сервисы видят ваш IP-адрес.</p>
<h3>Свободное ПО</h3>
<p>Код Орбиты распространяется по GPL-3.0-only без гарантий в пределах, допускаемых законом. Эти сведения не ограничивают прав, предоставленных лицензией. Материалы форумов принадлежат их авторам.</p>"""


def terms(db, parent=None):
    if parent is None and setting(db, "terms") == REVISION:
        return True
    d = Panel(parent, "Орбита   /   Пользовательское соглашение", 660, 550)
    view = QTextBrowser()
    view.setHtml(TEXT)
    view.setOpenExternalLinks(False)
    d.box.addWidget(view, 1)
    actions = row(d.box)
    button(actions, "Лицензия GPL", lambda: view.setPlainText((BASE / "LICENSE").read_text("utf8")))
    button(actions, "Условия", lambda: view.setHtml(TEXT))
    actions.addStretch()
    if parent is None:
        button(actions, "Выйти", d.reject, "ghost")
        button(actions, "Принимаю", d.accept, "primary")
    else:
        button(actions, "Закрыть", d.accept, "primary")
    accepted = d.exec() == QDialog.Accepted
    d.deleteLater()
    if accepted and parent is None:
        with db:
            db.execute("replace into settings values('terms',?)", (REVISION,))
    return accepted


def about(w, parent):
    d = Panel(parent, "О программе", 570, 430)
    header = row(d.box)
    logo = label(header, "")
    logo.setPixmap(w.windowIcon().pixmap(58, 58))
    label(header, "Орбита   " + VERSION, "title")
    header.addStretch()
    label(header, "Windows  ·  GPL-3.0", "count")
    label(d.box, "Независимый игровой справочник для RP-проектов.", "hint")
    button(d.box, "Разработчик   ·   DevMyDay   ↗   GitHub", lambda: QDesktopServices.openUrl(QUrl(GITHUB)))
    label(d.box, "МОДЕЛИ")
    state = label(d.box, "TinyASR   ·   en-ru-uk.tzf   +   Silero VAD   ·   проверка…", "hint")
    import jobs

    path = voice.models(w)

    def verified(_, error):
        state.setText(
            "TinyASR   ·   en-ru-uk.tzf   +   Silero VAD   ·   "
            + ("нужна настройка" if error else "проверены")
        )

    jobs.run(d, lambda stop, emit: voice.verify(path), verified)
    provider = w.get("provider", "Ollama")
    ai = label(
        d.box,
        "ИИ   ·   " + provider + "   /   " + (w.get("model:" + provider) or "модель не выбрана"),
        "hint",
    )
    ai.setTextFormat(Qt.PlainText)
    ai.setWordWrap(True)
    label(d.box, "Обновления проверяются при каждом запуске.", "green")
    actions = row(d.box)
    button(actions, "Условия и лицензия", lambda: terms(w.db, d))
    button(actions, "Исходный код  ↗", lambda: QDesktopServices.openUrl(QUrl(GITHUB + "/OrbitDesk")))
    actions.addStretch()
    button(actions, "Закрыть", d.accept, "primary")
    d.exec()
    d.deleteLater()
