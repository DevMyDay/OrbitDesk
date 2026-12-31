"""Run with python test_windows.py. Optional --mic opens the chosen input and cancels both sessions."""

import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QPushButton, QLineEdit, QSpinBox, QListWidget
from PySide6.QtTest import QTest
from PySide6.QtCore import QTimer, Qt
from desk import Desk, open_db
from commands import ACTIONS
from chords import canonical
from preferences import Preferences
from catalog import REGION
import motion


def run(w, app):
    errors = []

    def record(*args):
        import traceback

        traceback.print_exception(*args)
        errors.append(args)

    sys.excepthook = record
    w.commands.assign("show", (18, 88))
    prev = w.commands.mapping.copy()
    for cmd in ACTIONS:
        if cmd == "show":
            continue
        w.commands.assign(cmd, (17, 5))
        assert w.commands.mapping[cmd] == (17, 5)
        w.commands.assign(cmd, prev[cmd])
    assert w.commands.mapping == prev
    try:
        w.commands.assign("find", (115,))
    except ValueError:
        pass
    else:
        raise AssertionError("conflict")
    d = Preferences(w)
    d.command.setCurrentIndex(d.command.findData("voice"))
    d.show()
    QTest.qWait(400)
    d.trigger.click()
    QTest.keyPress(d.trigger, Qt.Key_Control)
    QTest.mousePress(d.trigger, Qt.BackButton)
    QTest.mouseRelease(d.trigger, Qt.BackButton)
    assert w.commands.mapping["voice"] == (115,)
    QTest.keyRelease(d.trigger, Qt.Key_Control)
    assert w.commands.mapping["voice"] == (17, 5)
    w.commands.assign("voice", (115,))
    d.reject()
    QTest.qWait(350)
    print("All command assignments, release, keyboard + mouse, conflicts PASS")
    w.switch("rules")
    keys = set()
    w.togglekey.read = keys.__contains__

    def poll(*seq):
        keys.clear()
        keys.update(seq)
        w.poll_voice()
        w.togglekey.poll()
        QTest.qWait(30)

    poll(18, 88)
    poll()
    QTest.qWait(370)
    assert not w.isVisible()
    if "--mic" in sys.argv:
        for key in [115, 116]:
            poll(key)
            assert w.worker and w.worker.long == (key == 116)
            QTest.qWait(650)
            assert w.hud.isVisible() and not w.isVisible()
            poll(27)
            poll()
            for _ in range(80):
                if not w.worker:
                    break
                time.sleep(0.025)
                QTest.qWait(35)
            assert not w.worker and not w.hud.isVisible(), (w.status.text(), w.worker, w.hud.isVisible())
        print("Microphone capture and cancellation PASS")
    import voice, numpy as np, sounddevice

    class Audio:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, n):
            time.sleep(0.025)
            return np.ones((n, 1), dtype=np.float32) * 0.15, False

    with patch.object(sounddevice, "InputStream", Audio), patch.object(voice, "verify"), patch.object(
        voice, "decode", return_value="пункт 1.20"
    ), patch.object(w, "inputs", return_value={"default": None}), patch.object(
        sounddevice, "query_devices", return_value={"default_samplerate": 16000}
    ):
        poll(115)
        time.sleep(0.5)
        QTest.qWait(100)
        assert w.worker and not w.isVisible()
        poll()
        time.sleep(0.35)
        QTest.qWait(600)
        assert w.current and w.current["kind"] == "rules" and w.hud.isVisible() and not w.isVisible()
        poll(115)
        assert not w.hud.isVisible() and not w.worker
        poll()
        with patch.object(w, "chat") as chat:
            poll(116)
            poll()
            time.sleep(0.5)
            QTest.qWait(100)
            assert w.worker and w.worker.long and w.hud.isVisible()
            poll(116)
            poll()
            time.sleep(0.35)
            QTest.qWait(600)
            chat.assert_called_once_with("пункт 1.20")
    poll(18, 88)
    poll()
    QTest.qWait(480)
    assert w.isVisible() and w.query.text() == "пункт 1.20"
    print("Global shortcut transitions, F4 hold/release, F5 toggle and editable transcript handoff PASS")

    def timers():
        d = app.activeModalWidget()
        try:

            def click(name):
                next(b for b in d.findChildren(QPushButton) if b.text() == name and b.isVisible()).click()

            for n in range(2):
                click("Создать")
                next(
                    x
                    for x in d.findChildren(QLineEdit)
                    if x.placeholderText() == "Название" and x.isVisible()
                ).setText(str(n))
                click("Сохранить")
                click("Начать")
            assert w.db.execute("select count(*) from tools where deadline>0").fetchone()[0] == 2
        finally:
            d.reject()

    QTimer.singleShot(500, timers)
    w.focus_timer()
    assert not errors, errors
    print("Parallel timers PASS")


if __name__ == "__main__":
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    with TemporaryDirectory() as tmp:
        w = Desk(open_db(":memory:"), True)
        w.data = Path(tmp)
        w.start()
        QTest.qWait(450)
        try:
            run(w, app)
        finally:
            if w.worker:
                w.cancel()
                w.worker.wait()
                app.processEvents()
            w.close()
