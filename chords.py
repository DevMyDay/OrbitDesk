"""Visible chord editor and non-exclusive shortcut detection on Windows."""

import ctypes as c
from PySide6.QtCore import Qt, QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

u = c.WinDLL("user32", use_last_error=True)

MOD = {17: "Ctrl", 18: "Alt", 16: "Shift"}
MASK = {17: 2, 18: 1, 16: 4}
MOUSE = {1: "ЛКМ", 2: "ПКМ", 4: "СКМ", 5: "Мышь 4", 6: "Мышь 5"}
BUTTON = {Qt.LeftButton: 1, Qt.RightButton: 2, Qt.MiddleButton: 4, Qt.BackButton: 5, Qt.ForwardButton: 6}
NUM = {**{i: chr(i) for i in range(48, 58)}, **{i: chr(i) for i in range(65, 91)}}
NAMES = {
    27: "Esc",
    **MOD,
    **MOUSE,
    **NUM,
    8: "Backspace",
    9: "Tab",
    13: "Enter",
    19: "Pause",
    20: "Caps Lock",
    32: "Пробел",
    33: "Page Up",
    34: "Page Down",
    35: "End",
    36: "Home",
    37: "←",
    38: "↑",
    39: "→",
    40: "↓",
    45: "Insert",
    46: "Delete",
    **{96 + i: f"Num {i}" for i in range(10)},
    106: "Num *",
    107: "Num +",
    109: "Num −",
    110: "Num .",
    111: "Num /",
    **{112 + i: f"F{i+1}" for i in range(24)},
    144: "Num Lock",
    145: "Scroll Lock",
    186: ";",
    187: "=",
    188: ",",
    189: "−",
    190: ".",
    191: "/",
    192: "~",
    219: "[",
    220: "\\",
    221: "]",
    222: "'",
}


def canonical(keys):
    return tuple(
        sorted(set(keys), key=lambda k: (list(MOD).index(k) if k in MOD else 4 if k in MOUSE else 3, k))
    )


def describe(keys):
    return " + ".join(NAMES.get(k, "?") for k in canonical(keys))


def legacy(mod, key):
    return canonical(
        [k for k, v in MOD.items() if v in mod.split(" + ")]
        + [next((k for k, v in NAMES.items() if v == key), 0)]
    )


def stored(window):
    raw = window.get("chord")
    if raw == "none":
        return ()
    if not raw:
        return legacy(window.get("mod", "Alt"), window.get("key", "X"))
    try:
        return canonical(map(int, raw.split(",")))
    except ValueError:
        return ()


def single(keys):
    rest = set(keys) - MOD.keys()
    return len(rest) == 1 and not MOUSE.keys() & rest


def validate(keys):
    keys = set(keys)
    if not keys or not keys <= NAMES.keys():
        raise ValueError("Клавиша недоступна. Выберите другое сочетание.")
    if keys <= MOD.keys():
        raise ValueError("Добавьте клавишу или кнопку мыши к модификатору.")
    if len(keys) > 8:
        raise ValueError("Доступно до восьми кнопок одновременно.")
    if any(set(x) <= keys for x in ((18, 9), (18, 115), (17, 18, 46), (17, 16, 27), (18, 32), (123,))):
        raise ValueError("Системное сочетание Windows. Выберите другое.")
    if 17 in keys and any(ord(x) in keys for x in "CXVASZ") and len(keys) == 2:
        raise ValueError("Сочетание уже используется в Орбите или в редакторе.")


def probe(keys):
    validate(keys)
    if not single(keys):
        return
    mask = sum(MASK[k] for k in keys if k in MOD)
    vk = next(k for k in keys if k not in MOD)
    # A permanent registration consumes keyboard messages. Only reserve for
    # the duration of this availability check, never during normal playback.
    if not u.RegisterHotKey(None, 0x4792, mask | 0x4000, vk):
        raise ValueError("Windows отклонила сочетание. Оно занято или недоступно.")
    u.UnregisterHotKey(None, 0x4792)


u.GetAsyncKeyState.argtypes = [c.c_int]
u.GetAsyncKeyState.restype = c.c_short


def pressed(vk):
    if vk in (1, 2) and u.GetSystemMetrics(23):
        vk = 3 - vk
    return bool(u.GetAsyncKeyState(vk) & 0x8000)


class Binding:
    def init_binding(self):
        self.active = ()
        self.previous = None
        self.read = pressed
        self.timer = QTimer(self.window)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(15)
        self.timer.timeout.connect(self.poll)
        self.latched = False

    def assign(self, keys, persist=True):
        keys = canonical(keys)
        probe(keys)
        if persist:
            arg = {"chord": ",".join(map(str, keys))}
            if single(keys):
                arg["mod"] = " + ".join(MOD[k] for k in keys if k in MOD) or "Без модификатора"
                arg["key"] = next(NAMES[k] for k in keys if k not in MOD)
            self.window.save(**arg)
        self.active = keys
        self.latched = all(self.read(k) for k in keys)
        self.timer.start()

    def poll(self):
        if not self.active:
            return
        down = all(self.read(k) for k in self.active)
        if (
            down
            and not self.latched
            and not QApplication.activeModalWidget()
            and not QApplication.activePopupWidget()
        ):
            self.latched = True
            self.flip()
        self.latched = down

    def release(self):
        self.timer.stop()
        self.active = ()


def vk(e):
    key = int(e.key())
    if key in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt):
        return {Qt.Key_Shift: 16, Qt.Key_Control: 17, Qt.Key_Alt: 18}[key]
    raw = e.nativeVirtualKey()
    if raw:
        return {160: 16, 161: 16, 162: 17, 163: 17, 164: 18, 165: 18}.get(raw, raw)
    if key == Qt.Key_Escape:
        return 27
    if key in NUM:
        return key
    if Qt.Key_F1 <= key <= Qt.Key_F24:
        return 112 + key - int(Qt.Key_F1)
    return {Qt.Key_Space: 32, Qt.Key_Return: 13, Qt.Key_Tab: 9}.get(key, 0)


class Capture(QObject):
    def __init__(self, dialog, window, button, badge, message):
        super().__init__(dialog)
        self.dialog, self.window, self.button, self.badge, self.message = (
            dialog,
            window,
            button,
            badge,
            message,
        )
        self.busy = False
        self.timeout = QTimer(self, singleShot=True, interval=20000)
        self.timeout.timeout.connect(lambda: self.end("Время вышло. Назначение не изменено."))
        button.clicked.connect(self.begin)
        dialog.finished.connect(lambda: self.end(""))
        self.show_active()

    def show_active(self):
        self.action = self.dialog.command.currentData()
        text = describe(self.window.commands.mapping[self.action]) or "Не назначено"
        self.badge.setText(text if len(text) < 40 else text[:38] + "…")
        self.badge.setToolTip(text)

    def begin(self):
        if self.busy:
            return
        self.down = {}
        self.keys = set()
        self.busy = True
        self.button.setText("Ввод  ·  Esc отменяет")
        self.button.setFocus()
        self.badge.setText("Жду нажатия…")
        self.message.setText("Удерживайте кнопки и добавляйте другие. Отпустите все для назначения.")
        QApplication.instance().installEventFilter(self)
        self.timeout.start()

    def end(self, msg):
        if not self.busy:
            return
        self.busy = False
        self.timeout.stop()
        QApplication.instance().removeEventFilter(self)
        self.button.setText("Назначить комбинацию")
        self.down.clear()
        self.keys.clear()
        self.message.setText(msg)
        self.show_active()

    def finish(self):
        keys = canonical(self.keys)
        self.end("Назначение не изменено.")
        self.assign(keys)

    def assign(self, keys):
        try:
            if keys:
                validate(keys)
            if len(keys) == 1 and keys[0] != 27 and not 112 <= keys[0] <= 135:
                reply = QMessageBox.warning(
                    self.dialog,
                    "Частое нажатие",
                    f"Команда сработает при каждом нажатии «{describe(keys)}» в выбранной области. Это может мешать работе. Назначить?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if reply != QMessageBox.Yes:
                    return
            if self.action != "show" and tuple(keys) in ((1,), (2,)):
                raise ValueError("Для ЛКМ или ПКМ добавьте клавишу, чтобы сохранить управление интерфейсом.")
            self.window.commands.assign(self.action, keys)
        except Exception as exc:
            self.message.setText(str(exc) + " Прежнее назначение сохранено.")
            return
        self.show_active()
        self.window.key_label()
        if not keys:
            self.message.setText("Назначение очищено.")
            return
        self.message.setText(
            "Сохранено. "
            + (
                "Проверено через Windows."
                if single(keys)
                else "Совместные нажатия без блокировки. Конфликты с другими программами возможны."
            )
        )

    def eventFilter(self, obj, e):
        if not self.busy:
            return False
        if obj is self.dialog.x and e.type() == QEvent.MouseButtonPress:
            self.end("Захват отменён.")
            return True
        t = e.type()
        if (
            obj == self.dialog and t in (QEvent.Hide, QEvent.WindowDeactivate, QEvent.Close)
        ) or t == QEvent.ApplicationDeactivate:
            self.end("Захват отменён.")
            return False
        if t in (QEvent.ShortcutOverride, QEvent.Shortcut, QEvent.ContextMenu):
            e.accept()
            return True
        if t in (QEvent.KeyPress, QEvent.KeyRelease):
            if e.isAutoRepeat():
                return True
            if e.key() == Qt.Key_Escape:
                self.end("Захват отменён.")
                return True
            k = vk(e)
            identity = (k, e.nativeScanCode())
            push = t == QEvent.KeyPress
        elif t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick):
            push = t != QEvent.MouseButtonRelease
            # Keep the assignment button usable for mouse chords too.
            k = BUTTON.get(e.button(), 0)
            identity = (k, -1)
        else:
            return False
        if push:
            if k not in NAMES:
                self.end("Эта клавиша недоступна. Выберите другую комбинацию.")
                return True
            self.down[identity] = k
            self.keys.add(k)
            self.badge.setText(describe(self.keys))
            self.message.setText(describe(self.keys) + "   ·   Esc отменяет ввод")
            if len(self.keys) > 8:
                self.end("Максимум восемь кнопок. Сочетание не изменено.")
        elif identity in self.down:
            del self.down[identity]
            if not self.down:
                self.finish()
        return True
