from PySide6.QtWidgets import *
from PySide6.QtCore import *
from library import KINDS, sections, read_file, Path
from panels import Panel, ask
from preferences import Preferences
from theme import icon


def form(parent, name, w=455):
    d = Panel(parent, name, w, 220)
    layout = d.box
    return d, layout


def controls(d, layout, text):
    l = QHBoxLayout()
    layout.addLayout(l)
    l.addStretch()
    b = QPushButton("Отмена", objectName="ghost")
    b.clicked.connect(d.reject)
    l.addWidget(b)
    ok = QPushButton(text, objectName="primary")
    ok.clicked.connect(d.accept)
    l.addWidget(ok)
    return ok


def combo(layout, items, value):
    c = QComboBox()
    c.addItems(items)
    c.setCurrentText(value)
    layout.addWidget(c)
    return c


class Dialogs:
    def options(self):
        if self.worker:
            self.status.setText("Сначала завершите запись или нажмите Esc.")
            return
        d = Preferences(self)
        d.exec()
        d.deleteLater()

    def new_project(self, offer=True):
        name, ok = ask(self, "Новый проект", "Название профиля, до 32 символов", "")
        name = name.strip()
        if not ok:
            return
        if (
            not name
            or len(name) > 32
            or name.casefold() in {r[0].casefold() for r in self.db.execute("select name from projects")}
        ):
            QMessageBox.warning(self, "Новый проект", "Укажите другое название длиной от 1 до 32 символов.")
            return
        with self.db:
            self.db.execute("insert into projects values(?)", (name,))
        self.project_list()
        self.projects.setCurrentText(name)
        if offer:
            from materials import connect_sections

            connect_sections(self)

    def choose_kind(self, l, r=None):
        kind = r["kind"] if r else self.mode if self.mode in KINDS else "note"
        c = combo(l, KINDS.values(), KINDS[kind])
        return c, None

    def edit(self, r):
        copy = bool(r and r["code"])
        d, l = form(self, "Копия материала" if copy else "Изменить запись" if r else "Новая запись", 585)
        d.resize(585, 586)
        if copy:
            l.addWidget(QLabel("Исходный материал останется без изменений.", objectName="green"))
        c, common = self.choose_kind(l, r)
        title = QLineEdit(placeholderText="Заголовок")
        tag = QLineEdit(placeholderText="Раздел или документ")
        ref = QLineEdit(placeholderText="Номер статьи или пункта, например 12.8")
        body = QPlainTextEdit(placeholderText="Текст")
        for w in (title, tag, ref, body):
            l.addWidget(w)
        if r:
            title.setText(r["title"])
            tag.setText(r["tag"])
            ref.setText(r["ref"])
            body.setPlainText(r["body"])
        else:
            tag.setText(self.groups.currentData() or "")
        save = controls(d, l, "Сохранить   Ctrl+S")
        save.setShortcut("Ctrl+S")
        save.setEnabled(bool(title.text().strip()))
        title.textChanged.connect(lambda s: save.setEnabled(bool(s.strip())))
        if not d.exec():
            return
        kind = list(KINDS)[c.currentIndex()]
        project = self.project
        data = (
            title.text().strip(),
            tag.text().strip() or "Без раздела",
            ref.text().strip(),
            body.toPlainText(),
            kind,
            project,
        )
        with self.db:
            if copy or r is None:
                i = self.db.execute(
                    "insert into notes(title,tag,ref,body,kind,project,origin) values(?,?,?,?,?,?,?)",
                    (*data, "Копия · " + r["origin"] if copy else ""),
                ).lastrowid
            else:
                i = r["id"]
                self.db.execute(
                    "update notes set title=?,tag=?,ref=?,body=?,kind=?,project=? where id=?", (*data, i)
                )
        self.query.clear()
        self.groups.setCurrentIndex(0)
        self.mode = "archive" if r and r["arch"] and not copy else kind
        self.reload(i)
        self.reading(True)

    def load(self):
        from materials import manager

        manager(self)

    def export(self):
        file, _ = QFileDialog.getSaveFileName(self, "Сохранить текст", "Материал.txt", "Текст (*.txt)")
        if file:
            from materials import citation

            try:
                Path(file).write_text(
                    (
                        (self.current["title"] + "\n" + citation(self.current))
                        if self.current["link"]
                        else self.current["body"]
                    ),
                    encoding="utf8",
                )
            except OSError as e:
                QMessageBox.warning(self, "Ошибка записи", str(e))
