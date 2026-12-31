from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from pathlib import Path
import re, sqlite3
from panels import Panel
from preferences import row, label, button
from catalog import KINDS, source
import jobs, sources


def picker(l, items):
    box = QComboBox()
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.addItems(list(items))
    l.addWidget(box)
    return box


def manager(w, start=False):
    d = Panel(w, "Источники   /   " + w.project, 735, 600)
    l = d.box
    add = row(l)
    kind = picker(add, KINDS.values())
    kind.setCurrentText(KINDS.get(w.mode, KINDS["law"]))
    kind.setMinimumWidth(185)
    name = QLineEdit(placeholderText="Название документа")
    add.addWidget(name)
    files = button(add, "Файлы…", lambda: import_files())
    web = row(l)
    address = QLineEdit(placeholderText="https://…   ·   тема, документ или каталог")
    web.addWidget(address, 1)
    directory = QCheckBox("Каталог тем")
    web.addWidget(directory)
    urlbutton = button(web, "Добавить", lambda: import_url())
    label(l, "ИСТОЧНИКИ   /   ВЫБЕРИТЕ ДОКУМЕНТ ДЛЯ ПРОСМОТРА ИСТОРИИ")
    listing = picker(l, [])
    link = QLineEdit(readOnly=True)
    l.addWidget(link)
    versions = picker(l, [])
    preview = QPlainTextEdit(readOnly=True)
    l.addWidget(preview, 1)
    status = label(l, "", "hint")
    status.setWordWrap(True)

    def read_version():
        record = w.db.execute("select * from history where id=?", (versions.currentData(),)).fetchone()
        preview.setPlainText(record["summary"] + "\n\n" + record["snapshot"] if record else "")

    def selected():
        src = w.db.execute("select * from sources where id=?", (listing.currentData(),)).fetchone()
        versions.clear()
        if not src:
            return
        link.setText(src["url"])
        link.setCursorPosition(0)
        status.setText(src["error"] or "Проверено   " + (src["checked"] or "ещё нет"))
        for h in w.db.execute(
            "select id,stamp,summary from history where src=? order by id desc", (src["id"],)
        ):
            versions.addItem(h["stamp"] + "   ·   " + h["summary"].splitlines()[0][:64], h["id"])
        read_version()

    def fill(target=None):
        listing.clear()
        for src in w.db.execute("select * from sources where project=? order by id", (w.project,)):
            listing.addItem(("⚠  " if src["error"] else "") + src["name"], src["id"])
        if target:
            listing.setCurrentIndex(listing.findData(target))
        selected()

    versions.currentIndexChanged.connect(read_version)
    listing.currentIndexChanged.connect(selected)
    fill()

    def import_files():
        paths, _ = QFileDialog.getOpenFileNames(
            d, "Открыть документы", "", "Документы (*.md *.txt *.docx *.pdf *.html *.htm)"
        )
        if paths:
            with w.db:
                ids = {
                    source(
                        w.db,
                        w.project,
                        list(KINDS)[kind.currentIndex()],
                        name.text().strip() or Path(f).stem,
                        f,
                        "file",
                    )
                    for f in paths
                }
            launch(ids)

    def import_url():
        url = address.text().strip()
        if not url.startswith(("https://", "http://")) or sources.EXCLUDE.search(url):
            status.setText("Проверьте адрес публичного источника. Жалобы исключены.")
            return
        if (
            directory.isChecked()
            and QMessageBox.question(
                d,
                "Каталог тем",
                "Добавить доступные ссылки с этой страницы и проверять их при обновлении? Выбирайте только официальные разделы без обращений игроков.",
            )
            != QMessageBox.Yes
        ):
            return
        with w.db:
            i = source(
                w.db,
                w.project,
                list(KINDS)[kind.currentIndex()],
                name.text().strip() or url[:90],
                url,
                "catalog" if directory.isChecked() else "web",
            )
        launch({i})

    buttons = row(l)
    one = button(
        buttons,
        "Проверить выбранный",
        lambda: launch({listing.currentData()}) if listing.currentData() else None,
    )
    allbtn = button(buttons, "Проверить актуальность", lambda: launch(None), "primary")
    cancel = button(buttons, "Отменить", lambda: d.task.set())
    cancel.setEnabled(False)

    def busy(flag):
        for widget in (one, allbtn, urlbutton, files, listing, versions, d.x):
            widget.setEnabled(not flag)
        cancel.setEnabled(flag)

    def launch(ids):
        busy(True)
        preview.clear()
        status.setText("Проверка… При сбое последняя удачная версия останется доступна.")
        project = w.project
        path = w.db.execute("pragma database_list").fetchone()[2]
        target = next(iter(ids)) if ids else listing.currentData()

        def work(stop, emit):
            db = sqlite3.connect(path, timeout=10)
            db.row_factory = sqlite3.Row
            try:
                sources.sync(db, project, ids, emit, stop.is_set)
            finally:
                db.close()

        def done(_, err):
            report = preview.toPlainText()
            busy(False)
            w.reload()
            fill(target)
            preview.setPlainText(report or err or "Нет новых данных")
            status.setText(
                err
                or (
                    "Проверка отменена"
                    if d.task.is_set()
                    else "Проверка завершена. Выберите источник и снимок для просмотра."
                )
            )

        d.task = jobs.run(d, work, done, preview.appendPlainText)

    d.rejected.connect(lambda: getattr(d, "task", None) and d.task.set())
    if start:
        launch(None)
    d.exec()
    if hasattr(d, "task"):
        d.task.set()


def citation(r):
    return " · ".join(filter(None, [r["ref"] or r["title"], r["tag"], r["stamp"][:10], r["link"]]))


def copy_dialog(w, short=False):
    if not w.current:
        return
    d = Panel(w, "Подготовить для чата" if short else "Копировать", 625, 425)
    l = d.box
    records = (
        [w.current] + [w.index.rows[i] for i in w.model.ids if i != w.current["id"]]
        if w.query.text()
        else [w.current]
    )
    box = picker(l, [r["ref"] + "   " + r["title"] + "  ·  " + r["tag"] for r in records])
    text = QPlainTextEdit()
    l.addWidget(text)
    line = row(l)
    count = label(line, "", "hint")
    line.addStretch()
    label(line, "Лимит профиля", "hint")
    limit = QSpinBox()
    limit.setRange(20, 10000)
    limit.setValue(int(w.get("limit:" + w.project, "256")))
    line.addWidget(limit)

    def change():
        r = records[box.currentIndex()]
        if short:
            summary = r["summary"] or r["title"]
            if "⚠" in r["hint"]:
                summary = "Расхождение санкций. Сверьте обе редакции."
            value = " ".join(filter(None, [r["ref"], summary, r["link"]]))
        else:
            value = r["body"] if not r["link"] else (r["summary"] or r["title"]) + "\n" + citation(r)
        text.setPlainText(value)

    def commit():
        w.save(**{"limit:" + w.project: limit.value()})
        QApplication.clipboard().setText(text.toPlainText())
        w.status.setText("Скопировано в буфер")
        d.accept()

    info = label(l, "Для сетевых источников копируется аннотация со ссылкой. Отправка вручную.", "hint")
    ok = button(l, "Подготовить для чата" if short else "Копировать", commit, "primary")

    def length():
        n = len(text.toPlainText())
        count.setText(f"{n} / {limit.value()} знаков")
        ok.setEnabled(bool(n) and (not short or n <= limit.value()))

    text.textChanged.connect(length)
    limit.valueChanged.connect(length)
    box.currentIndexChanged.connect(change)
    change()
    d.exec()
