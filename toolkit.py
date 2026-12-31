from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer
from panels import Panel
from preferences import label, button, row
from materials import citation, picker
import re, time, math


def durations(text):
    units = {"сек": 1, "мин": 60, "час": 3600, "дн": 86400, "ден": 86400, "сут": 86400}
    for line in text.splitlines():
        if re.search(r"\d+\s*[-–—]\s*\d+|от\s+\d+.*до\s+\d+", line, re.I):
            continue
        for match in re.finditer(
            r"(?<![\d.,])(\d{1,5})\s*(сек\w*|мин(?:ут\w*)?|час\w*|дн(?:я|ей)|день|сутки|суток)\b",
            line.lower(),
        ):
            value = int(match[1]) * next(v for k, v in units.items() if match[2].startswith(k))
            if 0 < value <= 31536000:
                yield value, line.strip()


def tick(w):
    if w.disposed:
        return
    t = time.time()
    expired = list(w.db.execute("select * from tools where deadline>0 and deadline<=?", (t,)))
    if expired:
        with w.db:
            w.db.execute("update tools set deadline=0 where deadline>0 and deadline<=?", (t,))
        QApplication.beep()
        w.tray.showMessage("Таймер завершён", "\n".join(r["project"] + " · " + r["name"] for r in expired))
    n = w.db.execute("select count(*) from tools where project=? and deadline>0", (w.project,)).fetchone()[0]
    w.timer.setText(" Инструменты" + ("   ·   " + str(n) if n else ""))


def tools(w):
    d = Panel(w, "Инструменты   /   " + w.project, 715, 545)
    l = d.box
    tabs = QTabWidget()
    l.addWidget(tabs)

    def page(kind, title):
        widget = QWidget()
        tabs.addTab(widget, title)
        layout = QVBoxLayout(widget)
        name = QLineEdit(placeholderText="Название")
        listing = QListWidget()
        layout.addWidget(listing, 1)
        layout.addWidget(name)
        body = QPlainTextEdit(
            placeholderText="Каждый шаг с новой строки" if kind == "check" else "Текст и источник"
        )
        layout.addWidget(body, 1)
        seconds = QSpinBox()
        seconds.setRange(1, 31536000)
        seconds.setValue(300)
        seconds.setSuffix(" с")
        if kind == "timer":
            layout.addWidget(seconds)
        selection = [None]

        def fill(target=None):
            listing.clear()
            for item in w.db.execute(
                "select * from tools where project=? and type=? order by id desc", (w.project, kind)
            ):
                entry = QListWidgetItem(item["name"])
                entry.setData(Qt.UserRole, dict(item))
                listing.addItem(entry)
                if item["id"] == target:
                    listing.setCurrentItem(entry)
            refresh()

        def choose(item, *args):
            if item is None:
                return
            r = item.data(Qt.UserRole)
            selection[0] = r["id"]
            name.setText(r["name"])
            body.setPlainText(r["body"])
            seconds.setValue(r["seconds"] or 300)

        def new():
            selection[0] = None
            listing.clearSelection()
            name.clear()
            body.clear()
            name.setFocus()

        def save():
            if not name.text().strip():
                name.setFocus()
                return
            with w.db:
                values = (name.text().strip(), body.toPlainText(), seconds.value())
                if selection[0]:
                    w.db.execute(
                        "update tools set name=?,body=?,seconds=? where id=? and project=?",
                        (*values, selection[0], w.project),
                    )
                else:
                    selection[0] = w.db.execute(
                        "insert into tools(name,body,seconds,type,project) values(?,?,?,?,?)",
                        (*values, kind, w.project),
                    ).lastrowid
            fill(selection[0])

        def remove():
            if (
                selection[0]
                and QMessageBox.question(d, "Удалить", "Удалить выбранный инструмент?") == QMessageBox.Yes
            ):
                with w.db:
                    w.db.execute("delete from tools where id=? and project=?", (selection[0], w.project))
                new()
                fill()

        def start(on):
            if not selection[0]:
                return
            with w.db:
                w.db.execute(
                    "update tools set deadline=case when ? then ?+seconds else 0 end where id=? and project=?",
                    (on, time.time(), selection[0], w.project),
                )
            fill(selection[0])
            tick(w)

        def refresh():
            for n in range(listing.count()):
                item = listing.item(n)
                r = item.data(Qt.UserRole)
                left = math.ceil(r["deadline"] - time.time())
                tail = f"  ·  {left//60:02}:{left%60:02}" if left > 0 else ""
                item.setText(r["name"] + tail)

        def checklist():
            q = Panel(d, name.text(), 500, 410)
            steps = []
            for line in body.toPlainText().splitlines():
                box = QCheckBox(line.removeprefix("✓ "))
                box.setChecked(line.startswith("✓ "))
                steps.append(box)
                q.box.addWidget(box)
            button(q.box, "Готово", q.accept, "primary")
            if q.exec():
                body.setPlainText("\n".join(("✓ " if x.isChecked() else "") + x.text() for x in steps))
                save()

        listing.currentItemChanged.connect(choose)
        buttons = row(layout)
        button(buttons, "Создать", new)
        button(buttons, "Сохранить", save, "primary")
        button(buttons, "Удалить", remove, "ghost")
        buttons.addStretch()
        if kind == "timer":
            button(buttons, "Начать", lambda: start(True))
            button(buttons, "Стоп", lambda: start(False))
            clock = QTimer(widget, interval=500)
            clock.timeout.connect(refresh)
            clock.start()
            d.finished.connect(clock.stop)
        elif kind == "check":
            button(buttons, "Отметить шаги", checklist)
        else:
            button(buttons, "Копировать", lambda: QApplication.clipboard().setText(body.toPlainText()))
        fill()
        return fill

    timers = page("timer", "Таймеры")
    page("check", "Чек-листы")
    templates = page("template", "Шаблоны")

    def proposals():
        q = Panel(d, "Сроки из источников  ·  черновики", 695, 445)
        selected = []
        for r in w.index.rows.values():
            if r["arch"] or not r["src"] or "⚠" in r["hint"]:
                continue
            for n, line in durations(r["body"]):
                selected.append((n, line, r))
        if not selected:
            QMessageBox.information(d, "Сроки", "Явные сроки не найдены. Проверьте актуальность источников.")
            return
        box = picker(q.box, [r["ref"] + "  ·  " + line[:80] for n, line, r in selected])
        text = QPlainTextEdit()
        q.box.addWidget(text)

        def preview():
            n, line, r = selected[box.currentIndex()]
            text.setPlainText(line + "\n" + citation(r))
            status.setText(f"{n} секунд   ·   Проверьте назначение и условия. Таймер не запустится.")

        status = label(q.box, "", "hint")
        box.currentIndexChanged.connect(preview)
        preview()

        def commit(k):
            n, line, r = selected[box.currentIndex()]
            with w.db:
                i = w.db.execute(
                    "insert into tools(project,type,name,body,seconds) values(?,?,?,?,?)",
                    (w.project, k, r["ref"] + "  ·  " + line[:54], text.toPlainText(), n),
                ).lastrowid
            (timers if k == "timer" else templates)(i)
            tabs.setCurrentIndex(0 if k == "timer" else 2)
            q.accept()

        b = row(q.box)
        button(b, "Добавить таймер", lambda: commit("timer"))
        button(b, "Сохранить шаблон", lambda: commit("template"), "primary")
        q.exec()

    b = row(l)
    button(b, "Сроки из источников", proposals)
    button(b, "Искусственный интеллект", w.chat, "primary")
    d.exec()
    d.deleteLater()
