from PySide6.QtCore import *
from PySide6.QtWidgets import *
from chords import BUTTON, MOD, canonical, probe, describe, vk, stored
import json

# Local commands are dispatched only from widgets in the foreground main window.
ACTIONS = {
    "show": ("Показать / скрыть", (18, 88)),
    "dictate": ("Диктовка для ИИ", (116,)),
    "brief": ("Копировать кратко", ()),
    "sync": ("Проверить актуальность", ()),
    "chat": ("Искусственный интеллект", ()),
    "updates": ("Проверить обновления", ()),
    "devices": ("Выбрать микрофон", ()),
    "dictionary": ("Словарь поправок", ()),
    "models": ("Настроить TinyASR", ()),
    "tutorial": ("Обучение", ()),
    "voice": ("Голосовой поиск · удержание", (115,)),
    "cancel": ("Отмена записи / назад", (27,)),
    "find": ("Текстовый поиск", (17, 70)),
    "compact": ("Компактный режим", (17, 77)),
    "new": ("Новая запись", (17, 78)),
    "import": ("Импорт файлов", (17, 79)),
    "timer": ("Инструменты", (17, 16, 84)),
    "copy": ("Копировать материал", (17, 18, 67)),
    "edit": ("Изменить / создать копию", (17, 69)),
    "export": ("Экспорт материала", ()),
    "star": ("Добавить / убрать из избранного", (17, 68)),
    "archive": ("В архив / восстановить", ()),
    "related": ("Связанная статья", ()),
    "settings": ("Настройки", (17, 188)),
    "pin": ("Поверх других окон", ()),
    "project": ("Создать проект", ()),
    "minimize": ("Свернуть на панель задач", ()),
    "back": ("Назад к результатам", ()),
    "undo_voice": ("Вернуть исходную фразу", ()),
    "open": ("Открыть результат", ()),
    **{
        "section_" + k: (v, ())
        for k, v in [
            ("all", "Все материалы"),
            ("law", "Законодательная база"),
            ("rules", "Правила проекта"),
            ("org", "Уставы"),
            ("personal", "Личное"),
            ("note", "Заметки"),
            ("star", "Избранное"),
            ("archive", "Архив"),
        ]
    },
}


class Commands(QObject):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.down = set()
        self.used = set()
        self.mapping = {k: canonical(v) for k, (_, v) in ACTIONS.items()}
        self.mapping["show"] = stored(w)
        overrides = json.loads(w.get("shortcuts", "{}"))
        for k, v in overrides.items():
            if k in self.mapping and k != "show":
                self.mapping[k] = canonical(v)
        if self.mapping["dictate"] and any(
            seq == self.mapping["dictate"] for k, seq in self.mapping.items() if k != "dictate"
        ):
            self.mapping["dictate"] = ()
        for k in self.mapping:
            if k != "show" and self.mapping["show"] and set(self.mapping["show"]) <= set(self.mapping[k]):
                self.mapping[k] = ()
        self.update()
        QApplication.instance().installEventFilter(self)

    def release(self):
        QApplication.instance().removeEventFilter(self)
        self.down.clear()

    def update(self):
        w = self.w
        self.relevant = {v for a, keys in self.mapping.items() if a != "show" for v in keys}
        for b in w.findChildren(QPushButton):
            k = b.property("command")
            if k not in ACTIONS:
                continue
            name = ACTIONS[k][0]
            if k == "archive":
                name = "В архив / восстановить"
            text = describe(self.mapping[k])
            b.setToolTip(name + ("   ·   " + text if text else ""))
        text = describe(self.mapping["find"])
        w.keyhint.setText(text if len(text) <= 12 else "⌨")
        w.keyhint.setToolTip(text)
        w.keyhint.setVisible(bool(text) and not w.compact)
        self.voice_label()
        if hasattr(w, "showAction"):
            w.showAction.setText(
                "Показать / скрыть"
                + ("    " + describe(self.mapping["show"]) if self.mapping["show"] else "")
            )

    def voice_label(self):
        w = self.w
        key = describe(self.mapping["voice"])
        w.mic.setText(("Стоп" if w.worker else "Голос") + ("   " + key if key and len(key) <= 6 else ""))

    def assign(self, name, keys):
        w = self.w
        keys = canonical(keys)
        if keys:
            for k, prev in self.mapping.items():
                if k == name or not prev:
                    continue
                if (
                    keys == prev
                    or (
                        {k, name} & {"dictate", "voice", "show"}
                        and (set(keys) <= set(prev) or set(prev) <= set(keys))
                    )
                    or (k == "show" and set(prev) <= set(keys))
                    or (name == "show" and set(keys) <= set(prev))
                    or (
                        set(keys) - MOD.keys()
                        and set(prev) - MOD.keys()
                        and (set(keys) < set(prev) or set(prev) < set(keys))
                        and set(keys) & MOD.keys() == set(prev) & MOD.keys()
                    )
                ):
                    raise ValueError("Конфликт с командой «" + ACTIONS[k][0] + "».")
            if name != "show":
                probe(keys)
        if name == "show":
            if keys:
                w.togglekey.assign(keys)
            else:
                if not w.can_tray():
                    raise ValueError("Без трея нужен способ вернуть окно.")
                w.save(chord="none")
                w.togglekey.timer.stop()
                w.togglekey.active = ()
            w.key_label()
        else:
            values = dict(self.mapping)
            values.pop("show")
            values[name] = keys
            w.save(shortcuts=json.dumps(values))
        self.mapping[name] = keys
        self.update()

    def run(self, k):
        w = self.w
        if w.disposed or w.quitting or QApplication.activeModalWidget():
            return
        if k.startswith("section_"):
            w.switch(k[8:])
        elif k == "cancel":
            w.cancel()
        elif k == "find":
            w.search()
        elif k == "open" and w.current:
            w.reading(True)
        elif k == "chat":
            w.chat()
        elif k == "tutorial":
            w.guide()
        elif k == "devices":
            w.devices()
        elif k == "dictionary":
            import corrections

            corrections.editor(w, w)
        elif k in ("models", "updates"):
            import welcome

            if k == "models":
                welcome.model_setup(w, w)
            else:
                welcome.updates(w)
        elif k == "brief" and w.current:
            w.brief()
        elif k == "undo_voice":
            w.original_phrase()
        elif k in ("copy", "edit", "export", "star", "archive", "related") and not w.current:
            return
        elif k == "related" and not w.current["link"]:
            return
        else:
            b = next((b for b in w.findChildren(QPushButton) if b.property("command") == k), None)
            if b:
                b.click()

    def eventFilter(self, obj, e):
        t = e.type()
        if t in (QEvent.WindowDeactivate, QEvent.ApplicationDeactivate):
            self.down.clear()
            self.used.clear()
            return False
        if t not in (QEvent.KeyPress, QEvent.KeyRelease, QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            return False
        w = self.w
        if (
            not isinstance(obj, QWidget)
            or obj.window() != w
            or not w.isActiveWindow()
            or QApplication.activeModalWidget()
            or QApplication.activePopupWidget()
        ):
            return False
        mouse = t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease)
        k = BUTTON.get(e.button(), 0) if mouse else vk(e)
        if k not in self.relevant:
            return False
        if w.worker or w.hud.isVisible():
            if k in self.mapping["cancel"]:
                return False
        if t in (QEvent.KeyRelease, QEvent.MouseButtonRelease):
            consumed = k in self.used
            if mouse or not e.isAutoRepeat():
                self.down.discard(k)
                self.used.discard(k)
            return consumed
        if not mouse and e.isAutoRepeat():
            return k in self.used
        self.down.add(k)
        mods = {
            v
            for f, v in ((Qt.ControlModifier, 17), (Qt.ShiftModifier, 16), (Qt.AltModifier, 18))
            if e.modifiers() & f
        }
        key = canonical(self.down | mods)
        if k in MOD:
            return False
        for cmd, seq in self.mapping.items():
            if cmd not in ("show", "voice", "dictate") and key == seq:
                if k not in self.used:
                    self.used.add(k)
                    QTimer.singleShot(0, lambda cmd=cmd: self.run(cmd))
                return True
        return False
