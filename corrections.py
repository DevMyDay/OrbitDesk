"""Local, one-pass corrections on ASR results only. No query history."""

import json, re
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt
from vocabulary import DEFAULT, TABLE, process, correct, normalize_article


def automatic(w):
    names = dict(
        zip(
            "абвгдежзиклмнопрстуфхцчшщэюя",
            "а бэ вэ гэ дэ е жэ зэ и ка эль эм эн о пэ эр эс тэ у эф ха цэ че ша ща э ю я".split(),
        )
    )
    variants = {}
    for r in w.index.rows.values():
        if r["arch"]:
            continue
        title = r["tag"] + " " + r["title"]
        text = title + " " + r["body"][:1500]
        codes = set(re.findall(r"\b[А-Я]{2,7}\b", title))
        for full, code in re.findall(
            r"([А-ЯЁ][а-яё]+(?: [А-ЯЁа-яё]+){1,6})\s*\((?:далее\s*[-—–]?\s*)?([А-Я]{2,7})\)", text
        ):
            if len(full) <= 64:
                variants[full.lower()] = code
                codes.add(code)
        for code in codes | set(re.findall(r"\b(?:МВД|ГИБДД|ФСО|СМИ|ОРД|ЦГБ|ПДД)\b", text)):
            if all(c in names for c in code.lower()):
                variants[" ".join(names[c] for c in code.lower())] = code
                variants[" ".join(code.lower())] = code
                if code == "МВД":
                    variants["министерство внутренних дел"] = code
                if code == "ГИБДД":
                    variants["государственная инспекция безопасности дорожного движения"] = code
    return variants


def read(w):
    rows = json.loads(w.get("voiceFixes:" + w.project, "null"))
    if rows is None:
        rows = [r[:] for r in DEFAULT]
    known = {r[0].casefold() for r in rows} | set(json.loads(w.get("omit:" + w.project, "[]")))
    for alias, code in sorted(automatic(w).items()):
        if alias not in known:
            rows.append([alias, code, True, False])
    return rows


def editor(parent, w):
    from panels import Panel

    d = Panel(parent, "Поправки TinyASR", 668, min(635, w.screen().availableGeometry().height() - 65))
    lay = d.box
    info = QLabel(
        "Дважды нажмите на текст, чтобы изменить его. Флажок «У номера» ограничивает замену фразами вроде «кстати 12.8» и «кстати УК 35».",
        objectName="hint",
    )
    info.setWordWrap(True)
    lay.addWidget(info)
    find = QLineEdit(placeholderText="Фильтр по слову или поправке")
    find.setClearButtonEnabled(True)
    lay.addWidget(find)
    count = QLabel(objectName="small")
    lay.addWidget(count)
    grid = QTableWidget(0, 4)
    grid.setHorizontalHeaderLabels(["Вкл.", "Как слышит", "Как искать", "У номера"])
    grid.verticalHeader().hide()
    grid.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    for i, n in ((0, 58), (3, 98)):
        grid.horizontalHeader().setSectionResizeMode(i, QHeaderView.Fixed)
        grid.setColumnWidth(i, n)
    grid.setSelectionBehavior(QAbstractItemView.SelectRows)
    grid.setMinimumHeight(150)
    lay.addWidget(grid, 1)

    def add(a="", b="", enabled=True, only=False):
        row = grid.rowCount()
        grid.insertRow(row)
        for j, x in enumerate((enabled, a, b, only)):
            it = QTableWidgetItem(x if j in (1, 2) else "")
            if j in (0, 3):
                it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                it.setCheckState(Qt.Checked if x else Qt.Unchecked)
            grid.setItem(row, j, it)
        if not a:
            find.clear()
            grid.setCurrentCell(row, 1)
            grid.editItem(grid.item(row, 1))

    def filter_rows():
        q = find.text().strip().casefold()
        shown = 0
        for i in range(grid.rowCount()):
            yes = not q or any(grid.item(i, j) and q in grid.item(i, j).text().casefold() for j in (1, 2))
            grid.setRowHidden(i, not yes)
            shown += int(yes)
        count.setText(
            f"Показано {shown} из {grid.rowCount()}   ·   Словоформы тем применяются к коротким запросам"
        )
        if grid.currentRow() < 0 or grid.isRowHidden(grid.currentRow()):
            grid.setCurrentCell(next((i for i in range(grid.rowCount()) if not grid.isRowHidden(i)), -1), 1)

    def populate(rows):
        grid.blockSignals(True)
        grid.setRowCount(0)
        for r in rows:
            add(*r)
        grid.blockSignals(False)
        grid.setCurrentCell(0, 1)
        filter_rows()

    populate(read(w))
    find.textChanged.connect(filter_rows)
    line = QHBoxLayout()
    lay.addLayout(line)
    plus = QPushButton("＋  Добавить")
    plus.clicked.connect(lambda: add())
    line.addWidget(plus)
    minus = QPushButton("Удалить строку")
    minus.clicked.connect(lambda: grid.removeRow(grid.currentRow()) if grid.currentRow() >= 0 else None)
    line.addWidget(minus)
    line.addStretch()
    reset = QPushButton("По умолчанию", objectName="ghost")

    def restore():
        if (
            QMessageBox.question(
                d,
                "Сброс словаря",
                "Заменить текущие поправки встроенными? Для отмены закройте окно без сохранения.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            find.clear()
            populate(DEFAULT)
            test()

    reset.clicked.connect(restore)
    line.addWidget(reset)
    lay.addWidget(QLabel("ПРОВЕРКА БЕЗ МИКРОФОНА", objectName="small"))
    sample = QLineEdit("кстати 12.8 УК")
    sample.setMaxLength(180)
    lay.addWidget(sample)
    result = QLabel(objectName="green")
    result.setTextFormat(Qt.PlainText)
    result.setWordWrap(True)
    lay.addWidget(result)
    row = QHBoxLayout()
    lay.addLayout(row)
    row.addStretch()
    cancel = QPushButton("Отмена")
    cancel.clicked.connect(d.reject)
    row.addWidget(cancel)
    save = QPushButton("Сохранить", objectName="primary")
    row.addWidget(save)

    def collect():
        out = []
        seen = set()
        for i in range(grid.rowCount()):
            items = [grid.item(i, j) for j in range(4)]
            if None in items:
                continue
            a, b = [" ".join(it.text().split()) for it in items[1:3]]
            if not a or not b or max(len(a), len(b)) > 64:
                raise ValueError("Заполните оба поля. До 64 символов в каждом.")
            if a.casefold() in seen:
                raise ValueError("Повтор исходного выражения в строке " + str(i + 1))
            seen.add(a.casefold())
            out.append([a, b, items[0].checkState() == Qt.Checked, items[3].checkState() == Qt.Checked])
        return out

    def test():
        try:
            result.setText("→  " + process(sample.text(), collect()))
            if not find.text():
                filter_rows()
            save.setEnabled(True)
        except ValueError as err:
            result.setText(str(err))
            save.setEnabled(False)

    grid.itemChanged.connect(test)
    grid.model().rowsRemoved.connect(test)
    sample.textChanged.connect(test)

    def commit():
        rows = collect()
        w.save(
            **{
                "voiceFixes:" + w.project: json.dumps(rows, ensure_ascii=False),
                "omit:" + w.project: json.dumps(sorted(set(automatic(w)) - {r[0].casefold() for r in rows})),
            }
        )
        d.accept()

    save.clicked.connect(commit)
    test()
    d.exec()
