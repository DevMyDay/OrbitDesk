from PySide6.QtWidgets import *
from voice import root, Listen
from theme import icon
import time, math
from panels import ask


class Utilities:
    def focus_timer(self):
        from toolkit import tools

        tools(self)

    def tick(self):
        from toolkit import tick

        tick(self)

    def inputs(self):
        import sounddevice as sd

        return {
            f"{d['name']}  ·  {i}": i for i, d in enumerate(sd.query_devices()) if d["max_input_channels"]
        }

    def devices(self):
        try:
            options = list(self.inputs())
            if not options:
                raise ValueError("Устройства ввода не найдены")
            name, ok = ask(
                QApplication.activeModalWidget() or self,
                "Микрофон",
                "Устройство ввода",
                self.get("mic", "По умолчанию"),
                ["По умолчанию"] + options,
            )
            if ok:
                with self.db:
                    self.db.execute("replace into settings values('mic',?)", (name,))
                self.status.setText(name)
        except Exception as e:
            self.status.setText("Микрофон · " + str(e))

    def listen(self, long=False):
        if self.quitting:
            return
        if self.worker:
            self.worker.stop.set()
            self.mic.setChecked(False)
            self.mic.setEnabled(False)
            return
        self.hud.show_text("Подключение микрофона…")
        try:
            from voice import models, verify

            verify(models(self))
            inputs = self.inputs()
            if not inputs:
                raise ValueError("Нет устройств ввода")
            saved = self.db.execute("select value from settings where key='mic'").fetchone()
            if saved:
                if saved[0] != "По умолчанию" and saved[0] not in inputs:
                    raise ValueError("Выберите микрофон заново")
                device = inputs.get(saved[0])
            else:
                config = root / "mic_config.txt"
                name = config.read_text(encoding="utf-8-sig").strip() if config.exists() else ""
                device = next((v for k, v in inputs.items() if k.startswith(name + "  ·")), None)
        except Exception as e:
            self.mic.setChecked(False)
            self.status.setText("Микрофон · " + str(e))
            self.hud.show_text(str(e))
            return
        self.status.setToolTip("")
        self.status.setText("Подключение микрофона…")
        self.worker = Listen(device, models(self), long)
        self.record_scope = (self.project, self.mode, self.groups.currentData())
        self.worker.state.connect(self.voice_state)
        self.worker.level.connect(self.level.setValue)
        self.worker.result.connect(self.found)
        self.worker.finished.connect(self.done)
        self.mic.setIcon(icon("stop", "#ffffff"))
        self.mic.setChecked(True)
        self.commands.voice_label()
        self.level.show()
        self.abort.show()
        self.worker.start()
        self.pulse()

    def voice_state(self, s):
        from chords import describe

        self.status.setText(
            s.replace(
                "Esc — отменить", (describe(self.commands.mapping["cancel"]) or "Кнопка ×") + " — отменить"
            )
        )
        if self.worker and not self.worker.cancel:
            self.hud.show_text(self.status.text())
        self.dot.setStyleSheet("color:#ff8497" if s.startswith("●") else "")
        if not s.startswith("●"):
            self.mic.setChecked(False)
            self.mic.setEnabled(False)
            self.mic.setText("Анализ…")
            self.level.hide()

    def found(self, s):
        if self.worker and (self.worker.cancel or self.record_scope[0] != self.project):
            return
        if self.worker and self.worker.long and s:
            self.hud.hide()
            self.dictation = s
            return
        if not s:
            self.status.setText("Речь не распознана. Попробуйте ещё раз.")
            self.hud.show_text(self.status.text())
            return
        if (
            hasattr(self, "record_scope")
            and self.worker
            and self.record_scope != (self.project, self.mode, self.groups.currentData())
        ):
            self.hud.show_text("Область поиска изменилась. Повторите запрос.")
            return
        if self.compact:
            self.reading(False)
        from corrections import process, read

        raw, mode = voice_prefix(s)
        query = process(raw, read(self)) if self.get("fix:" + self.project, "1") == "1" else raw
        self.voice_scope = (query, mode) if mode else None
        self.original = s if query != s else ""
        self.revert.setVisible(bool(self.original))
        self.query.setText(query)
        self.refresh()
        if self.isVisible():
            self.query.setFocus()
        self.hud.show_text(self.card_text(mode or self.mode))
        self.status.setToolTip(s if s != query else "")
        self.status.setText(
            ("Услышано  ·  " + s[:58] + ("…" if len(s) > 58 else ""))
            if s != query
            else "Запрос распознан   ·   Микрофон выключен"
        )

    def card_text(self, mode):
        from catalog import KINDS

        if not self.current:
            return self.query.text() + "   ·   Ничего не найдено"
        r = self.current
        line = r["summary"] or r["body"]
        if "⚠" in line:
            line = line.split("https://")[0].strip()
        tail = (
            "Ещё " + str(len(self.model.ids) - 1) + "  ·  " if len(self.model.ids) > 1 else ""
        ) + self.short.toolTip().split("   /")[0]
        return (
            ("Архив  ·  " if mode == "archive" else "")
            + KINDS[r["kind"]]
            + "   /   "
            + r["ref"]
            + "\n"
            + r["tag"][:78]
            + "  ·  "
            + r["stamp"][:10]
            + "\n"
            + line[:325]
            + ("…" if len(line) > 325 else "")
            + "\n"
            + tail
        )

    def cancel(self):
        if self.hud.isVisible():
            self.hud.hide()
            if not self.worker:
                return
        if self.worker:
            self.worker.cancel = True
            self.worker.stop.set()
        elif self.query.text():
            self.query.clear()
        elif self.compact and self.card.isVisible():
            self.reading(False)
        elif self.togglekey.active:
            self.togglekey.flip()

    def done(self):
        if self.worker.cancel:
            self.status.setText("Запись отменена")
        self.dot.setStyleSheet("")
        self.abort.hide()
        self.worker.deleteLater()
        self.worker = None
        self.mic.setIcon(icon("mic", "#ffffff"))
        self.commands.voice_label()
        self.mic.setEnabled(True)
        self.mic.setChecked(False)
        self.level.hide()
        if self.dictation and not self.quitting:
            text, self.dictation = self.dictation, ""
            QTimer.singleShot(0, lambda: self.chat(text))

    def setup_voice(self):
        self.hud = Bubble()
        self.dictation = ""
        self.latched = set()
        self.global_timer = QTimer(self, interval=15)
        self.global_timer.timeout.connect(self.poll_voice)
        if not self.check:
            self.global_timer.start()

    def poll_voice(self):
        if self.quitting:
            return
        read = self.togglekey.read
        for action in ("cancel", "voice", "dictate"):
            keys = self.commands.mapping[action]
            held = (
                bool(keys)
                and all(read(k) for k in keys)
                and not any(read(k) for k in (16, 17, 18) if k not in keys)
            )
            if not held:
                if action == "voice" and action in self.latched and self.worker and not self.worker.long:
                    self.worker.stop.set()
                self.latched.discard(action)
                continue
            if action in self.latched:
                continue
            self.latched.add(action)
            if QApplication.activeModalWidget() or QApplication.activePopupWidget():
                continue
            if action == "cancel":
                if self.worker or self.hud.isVisible():
                    self.cancel()
            elif self.worker:
                if action == "dictate" and self.worker.long:
                    self.worker.stop.set()
            elif action == "voice" and self.hud.isVisible():
                self.hud.hide()
            else:
                self.listen(action == "dictate")


from PySide6.QtCore import Qt, QTimer
import re


def voice_prefix(text):
    scopes = {
        "законы": "law",
        "законодательство": "law",
        "правила": "rules",
        "избранное": "star",
        "архив": "archive",
        "личное": "personal",
        "заметки": "note",
        "уставы": "org",
        "все материалы": "all",
    }
    m = re.match(r"^(?:искать в |раздел )?(" + "|".join(scopes) + r")[, :]+(.+)$", text, re.I)
    return (m[2], scopes[m[1].lower()]) if m else (text, None)


class Bubble(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
            | Qt.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        layout = QVBoxLayout(self)
        self.surface = QFrame(objectName="panel")
        layout.addWidget(self.surface)
        inside = QVBoxLayout(self.surface)
        inside.setContentsMargins(18, 13, 18, 14)
        self.line = QLabel(objectName="green")
        self.line.setTextFormat(Qt.PlainText)
        inside.addWidget(self.line)

    def show_text(self, s):
        self.line.setText(s)
        self.setFixedWidth(505 if len(s) > 70 else 400)
        self.line.setWordWrap(True)
        self.setFixedHeight(max(76, self.line.heightForWidth(self.width() - 60) + 54))
        area = self.screen().availableGeometry()
        self.move(area.right() - self.width() - 24, area.top() + 38)
        self.show()
