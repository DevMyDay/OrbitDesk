from pathlib import Path
import json
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt
from panels import Panel
from preferences import label, button, row
from materials import picker
from catalog import dump, now
import intelligence as ai, jobs


def review(parent, title, text, action):
    d = Panel(parent, title, 680, 510)
    preview = QPlainTextEdit(readOnly=True)
    preview.setPlainText(text)
    d.box.addWidget(preview)
    r = row(d.box)
    button(r, "Отмена", d.reject)
    button(r, action, d.accept, "primary")
    return d.exec()


def exchange(w, parent):
    d = Panel(parent, "Обмен с внешним агентом", 650, 465)
    l = d.box
    label(l, "В экспорт входят только метаданные активных позиций указателя.", "hint")
    prompt = QPlainTextEdit()
    prompt.setPlainText(ai.PROMPT)
    l.addWidget(prompt)

    def export():
        data = json.dumps(
            dict(prompt=prompt.toPlainText(), items=ai.packet(w.index)), ensure_ascii=False, indent=2
        )
        if not review(d, "Предпросмотр экспорта", data, "Выбрать файл"):
            return
        file, _ = QFileDialog.getSaveFileName(d, "Экспорт", "orbit.json", "JSON (*.json)")
        if file:
            try:
                Path(file).write_text(data, "utf8")
            except OSError as e:
                QMessageBox.warning(d, "Запись", str(e))

    def incoming():
        file, _ = QFileDialog.getOpenFileName(d, "Предложения", "", "JSON (*.json)")
        if not file:
            return
        try:
            if Path(file).stat().st_size > 1000000:
                raise ValueError("Файл больше 1 МБ")
            data = ai.validate(json.loads(Path(file).read_text("utf-8-sig")), w.index)
            lines = []
            for x in data:
                r = w.index.rows[x["id"]]
                before = r[x["type"]] if x["type"] in ("summary", "synonyms") else ""
                lines.append(r["ref"] + "  /  " + r["tag"] + "\n" + before + "  →  " + dump(x))
            if review(d, "Предложения  ·  " + str(len(lines)), "\n\n".join(lines), "Применить"):
                ai.accept(w, data)
                d.accept()
        except (ValueError, TypeError, OSError, RecursionError) as e:
            QMessageBox.warning(d, "Импорт", str(e))

    r = row(l)
    button(r, "Копировать промпт", lambda: QApplication.clipboard().setText(prompt.toPlainText()))
    button(r, "Экспорт JSON", export)
    button(r, "Импорт предложений", incoming, "primary")
    d.exec()


def chat(w, transcript=""):
    d = Panel(
        w,
        "Искусственный интеллект   /   " + w.project,
        760,
        min(695, w.screen().availableGeometry().height() - 60),
    )
    d.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    l = d.box
    first = row(l)
    providers = picker(first, ai.PROVIDERS)
    providers.setMinimumWidth(168)
    providers.setCurrentText(w.get("provider", "Ollama"))
    model = QComboBox(editable=True)
    model.lineEdit().setPlaceholderText("Модель")
    first.addWidget(model, 1)
    timeout = QSpinBox()
    timeout.setRange(3, 240)
    timeout.setSuffix(" с")
    timeout.setValue(int(w.get("timeout", "45")))
    first.addWidget(timeout)
    button(first, "Проверить связь", lambda: start(True))
    cfg = row(l)
    url = QLineEdit(placeholderText="Базовый HTTPS URL, включая /v1")
    key = QLineEdit(placeholderText="API-ключ  ·  DPAPI")
    key.setEchoMode(QLineEdit.Password)
    cfg.addWidget(url, 2)
    cfg.addWidget(key, 1)
    erase = button(cfg, "Забыть ключ", lambda: forget())

    def change():
        p = providers.currentText()
        key.clear()
        key.setVisible(p != "Ollama")
        erase.setVisible(p != "Ollama")
        url.setText(ai.PROVIDERS[p] or w.get("customURL"))
        url.setReadOnly(bool(ai.PROVIDERS[p]))
        model.clear()
        model.setEditText(w.get("model:" + p))

    providers.currentIndexChanged.connect(change)
    change()
    note = label(
        l,
        "Аудио остаётся на устройстве. Внешнему сервису доступны только ваш вопрос и указатель после подтверждения. Заметки и история не передаются.",
        "hint",
    )
    note.setWordWrap(True)
    hist = row(l)
    history = picker(hist, [])
    hist.setStretch(0, 1)
    button(hist, "Удалить", lambda: delete(False))
    button(hist, "Очистить историю", lambda: delete(True))
    answer = QPlainTextEdit(
        readOnly=True,
        placeholderText="Здесь появятся ответ и ссылки на материалы. Выберите сохранённый диалог в списке выше.",
    )
    l.addWidget(answer, 2)

    def display():
        r = w.db.execute(
            "select * from chats where id=? and project=?", (history.currentData(), w.project)
        ).fetchone()
        answer.setPlainText(r["question"] + "\n\n" + r["answer"] if r else "")

    def reload():
        history.clear()
        for h in w.db.execute(
            "select id,stamp,question from chats where project=? order by id desc", (w.project,)
        ):
            history.addItem(h["stamp"][:16] + "  ·  " + h["question"][:56], h["id"])
        display()

    def delete(all_rows):
        if (
            not history.count()
            or QMessageBox.question(
                d, "История", "Удалить всю историю профиля?" if all_rows else "Удалить эту запись?"
            )
            != QMessageBox.Yes
        ):
            return
        with w.db:
            w.db.execute(
                "delete from chats where project=? and (? or id=?)",
                (w.project, all_rows, history.currentData()),
            )
        reload()

    history.currentIndexChanged.connect(display)
    reload()
    query = QPlainTextEdit(placeholderText="Задайте вопрос или отредактируйте диктовку")
    query.setPlainText(transcript)
    query.setMaximumHeight(120)
    l.addWidget(query, 1)
    status = label(l, "Поиск в текущей области. Архив и личные данные исключены.", "green")
    status.setWordWrap(True)
    r = row(l)
    button(r, "Промпт и JSON", lambda: exchange(w, d))
    button(r, "Краткая карточка", lambda: bubble(answer.toPlainText()))
    cancel = button(r, "Отменить", lambda: abort())
    send = button(r, "Отправить", lambda: start(False), "primary")

    def bubble(text):
        if text:
            w.hud.show_text("Орбита   /   ИИ\n" + text[:410])
            d.accept()

    def forget():
        try:
            ai.credential(w, ai.endpoint(providers.currentText(), url.text()), "")
            key.clear()
            status.setText("Ключ удалён")
        except Exception as e:
            status.setText(str(e))

    d.task = None
    cancel.setEnabled(False)

    def abort():
        if d.task:
            d.task.set()
            d.task = None
            status.setText("Отменено. Результат запроса будет отброшен.")
            cancel.setEnabled(False)
            send.setEnabled(True)

    d.finished.connect(abort)

    def start(test):
        if d.task:
            return
        p = providers.currentText()
        external = p != "Ollama"
        question = "" if test else query.toPlainText().strip()
        name = model.currentText().strip()
        seconds = timeout.value()
        try:
            address = ai.endpoint(p, url.text())
            if not external and ("cloud" in name.lower() or name.startswith(("http:", "https:"))):
                raise ValueError("Выберите локальную модель Ollama")
            if not test and not (question and name):
                raise ValueError("Укажите модель и вопрос")
            refs = ai.context(w, question, external) if question else []
            if not test and not refs:
                answer.setPlainText("В выбранной области нет доступных источников по запросу.")
                return
            if external:
                view = (
                    address
                    + "\n\n"
                    + (
                        "Проверка списка моделей без материалов."
                        if test
                        else ai.SYSTEM
                        + "\n\n"
                        + question
                        + "\n\n"
                        + json.dumps(refs, ensure_ascii=False, indent=2)
                    )
                )
                if not review(
                    d, "Сеть  ·  " + p + "  /  ключ сохранится через DPAPI", view, "Разрешить запрос"
                ):
                    return
            secret = ai.credential(w, address, key.text() or None) if external else ""
            key.clear()
            w.save(provider=p, timeout=seconds, **{"model:" + p: name})
            if p == "Совместимый":
                w.save(customURL=address)
        except Exception as exc:
            status.setText(str(exc))
            return
        send.setEnabled(False)
        cancel.setEnabled(True)
        status.setText("Соединение…" if test else "Готовим ответ…")

        def done(result, error):
            if task.is_set():
                return
            d.task = None
            send.setEnabled(True)
            cancel.setEnabled(False)
            if error:
                status.setText("Ошибка  ·  " + error)
            elif test:
                model.clear()
                model.addItems(result)
                if name:
                    model.setEditText(name)
                status.setText("Подключено  ·  моделей " + str(len(result)))
            else:
                with w.db:
                    w.db.execute(
                        "insert into chats(project,stamp,question,answer) values(?,?,?,?)",
                        (w.project, now(), question, result),
                    )
                reload()
                status.setText("Проверьте вывод по первоисточникам")
                if not w.isVisible():
                    bubble(result)

        task = d.task = jobs.run(
            d, lambda stop, emit: ai.request(p, address, name, secret, seconds, question, refs), done
        )

    d.exec()
    d.deleteLater()
