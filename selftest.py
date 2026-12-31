"""Manual --check uses in-memory data. No microphone, network or clipboard access."""

from pathlib import Path
import traceback, sys
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtTest import QTest
import motion, appearance


def verify(w, app, root):
    lines = []

    def record(*errors):
        lines.append("ERROR " + "".join(traceback.format_exception(*errors)))

    sys.excepthook = record

    def log(s):
        lines.append(s)
        (root / "check-result.txt").write_text("\n".join(lines), "utf8")

    code = 1
    try:
        log("Windows / Qt startup")
        assert len(w.index.rows) == 3322 and w.can_tray()
        assert w.spin.isActive()
        w.opacityLabel.setText("82")
        w.opacityLabel.editingFinished.emit()
        assert w.alpha.value() == 82 and abs(w.windowOpacity() - 0.82) < 0.01
        w.alpha.setValue(97)
        w.togglekey.assign((18, 88), False)
        w.key_label()
        log("Tray, opacity, Alt+X availability")
        for logo in appearance.LOGOS:
            assert (
                motion.logo_frame(logo, "#96abff", 13).toImage()
                != motion.logo_frame(logo, "#96abff", 70).toImage()
            )
        w.switch("rules")
        w.query.setText("пункт 1.20")
        QTest.qWait(385)
        assert "Warm" in w.current["body"] and "Warn" in w.current["body"]
        w.toggle("star")
        QTest.qWait(360)
        assert w.current["star"]
        w.toggle("star")
        QTest.qWait(360)
        assert not w.current["star"]
        log("Search scope, 1.20, four motion variants, favorite")
        w.dismiss()
        QTest.qWait(370)
        assert not w.isVisible() and not w.spin.isActive()
        w.found("законы УК статья один")
        assert w.hud.isVisible() and not w.isVisible() and w.current["article"] == "1"
        w.togglekey.flip()
        QTest.qWait(475)
        assert w.isVisible() and not w.hud.isVisible()
        log("Hide, voice result from tray, restore")
        w.query.clear()
        w.switch("all")
        for f in [w.options, w.guide, w.focus_timer, w.chat, w.load, w.brief]:

            def end():
                modal = app.activeModalWidget()
                if modal:
                    log(modal.windowTitle())
                    modal.reject()

            QTimer.singleShot(440, end)
            f()
        w.shrink()
        QTest.qWait(280)
        assert w.compact
        w.shrink()
        from sources import parse_text
        from intelligence import credential

        assert parse_text("1.2 Тест")
        import sounddevice, numpy
        import ctypes

        ctypes.CDLL(str(Path(__file__).with_name("tinyasr.dll"))).tinyasr_load_file
        assert credential(w, "test", "test") == "test"
        assert not any(line.startswith("ERROR") for line in lines)
        if "--mic" in sys.argv:
            import time, voice

            for key in (115, 116):
                w.togglekey.read = lambda k: k == key
                w.poll_voice()
                assert w.worker and w.worker.long == (key == 116)
                for _ in range(60):
                    QTest.qWait(20)
                    time.sleep(0.025)
                    if w.status.text().startswith("●"):
                        break
                assert w.status.text().startswith("●") and w.hud.isVisible()
                w.cancel()
                w.togglekey.read = lambda k: False
                w.poll_voice()
                assert w.worker.wait(8000)
                app.processEvents()
                assert not w.worker and not w.hud.isVisible()
            log("Local microphone / short and long mode cancelled")
        if "--sample" in sys.argv:
            import wave, voice

            with wave.open(sys.argv[sys.argv.index("--sample") + 1], "rb") as f:
                assert f.getframerate() == 16000 and f.getsampwidth() == 2 and f.getnchannels() == 1
                audio = numpy.frombuffer(f.readframes(16000 * 15), dtype="<i2").astype("float32") / 32768
            assert voice.decode(audio, voice.models(w))
            log("Local WAV recognition")
        log("PASS")
        code = 0
    except Exception:
        log("FAIL " + traceback.format_exc())
    finally:
        w.exit_app()
        app.exit(code)
