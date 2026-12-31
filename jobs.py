from threading import Thread, Event
from queue import SimpleQueue
from PySide6.QtCore import QTimer


def run(owner, work, done, progress=lambda x: None):
    events = SimpleQueue()
    stop = Event()
    timer = QTimer(owner, interval=60)

    def worker():
        try:
            events.put(("ok", work(stop, lambda x: events.put(("progress", x)))))
        except Exception as e:
            events.put(("error", str(e)[:320] or type(e).__name__))

    def check():
        while not events.empty():
            kind, value = events.get()
            if kind == "progress":
                progress(value)
            else:
                timer.stop()
                timer.deleteLater()
                done(value if kind == "ok" else None, value if kind == "error" else "")

    timer.timeout.connect(check)
    timer.start()
    Thread(target=worker, daemon=True).start()
    return stop
