import ctypes as c, json, threading, time
from pathlib import Path
from PySide6.QtCore import QThread, Signal
import os

root = Path(os.environ.get("SystemDrive", "C:") + "/") / "AI" / "tinyasr-main"

hashes = {
    "en-ru-uk.tzf": "78ab8bfdf294829dcc804ec9403283bb9ce4e69483ea59812c49ea5934b7ee69",
    "silero_vad.onnx": "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
}


def models(w):
    return Path(
        w.get("models")
        or (w.data / "models" if (w.data / "models" / "en-ru-uk.tzf").exists() else root / "models")
    )


def verify(path):
    import hashlib

    for name, value in hashes.items():
        f = path / name
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != value:
            raise ValueError("Проверьте модель в настройках TinyASR · " + name)


def install(folder, progress):
    import gzip, hashlib, urllib.request

    folder.mkdir(parents=True, exist_ok=True)
    for name, checksum in hashes.items():
        progress("Загрузка  ·  " + name)
        with urllib.request.urlopen(
            "https://raw.githubusercontent.com/dkaraush/tinyasr/c2e03f26442ab2e4b9e14c3919a85eede2f86d84/models/"
            + name
            + ".gz",
            timeout=50,
        ) as res:
            blob = res.read(40000000)
        if hashlib.sha256(blob).hexdigest() not in (
            "5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53",
            "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
        ):
            raise ValueError("SHA-256 архива не совпадает")
        data = gzip.decompress(blob)
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError("SHA-256 модели не совпадает")
        dest = folder / name
        tmp = dest.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(dest)
    return folder


def decode(samples, path=None):
    path = path or root / "models"
    verify(path)
    import numpy as np

    dll = Path(__file__).with_name("tinyasr.dll")
    lib = c.CDLL(str(dll if dll.exists() else root / "target/release/tinyasr.dll"))
    P, S, N, F = c.c_void_p, c.c_char_p, c.c_size_t, c.POINTER(c.c_float)

    def api(name, result, *args):
        f = getattr(lib, "tinyasr_" + name)
        f.argtypes = args
        f.restype = result
        return f

    err = c.create_string_buffer(1024)
    model = api("load_file", P, S, S, S, N)(
        str(path / "en-ru-uk.tzf").encode(), str(path / "silero_vad.onnx").encode(), err, 1024
    )
    if not model:
        raise ValueError(err.value.decode(errors="replace"))
    try:
        api("set_threads", None, P, c.c_uint32)(model, 2)
        session = api("session_new", P, P, S, P, c.c_uint32, c.c_int, S, N)(
            model, b"ru", None, 4, 0, err, 1024
        )
        if not session:
            raise ValueError(err.value.decode(errors="replace"))
        try:
            pcm = np.ascontiguousarray(samples, dtype=np.float32)
            raw = api("session_push", S, P, F, N)(session, pcm.ctypes.data_as(F), pcm.size)
            end = api("session_finish", S, P)(session)
            text = ""
            for event in json.loads(raw or "[]") + json.loads(end or "[]"):
                if event["type"] == "replace":
                    text = ""
                if event["type"] in ("commit", "replace"):
                    for word in event["words"]:
                        text += ("" if word.get("join") else " ") + word["text"]
            return text.strip(" .!?,\n")
        finally:
            api("session_free", None, P)(session)
    finally:
        api("free", None, P)(model)


class Listen(QThread):
    state = Signal(str)
    level = Signal(int)
    result = Signal(str)

    def __init__(self, device, path=None, long=False):
        super().__init__()
        self.device = device
        self.path = path
        self.long = long
        self.stop = threading.Event()
        self.cancel = False

    def run(self):
        phase = "Микрофон"
        try:
            import sounddevice as sd, numpy as np

            rate = int(sd.query_devices(self.device, "input")["default_samplerate"])
            blocks = []
            with sd.InputStream(device=self.device, samplerate=rate, channels=1, dtype="float32") as stream:
                start = time.monotonic()
                while not self.stop.is_set() and (self.long or time.monotonic() - start < 15):
                    block, _ = stream.read(rate // 20)
                    blocks.append(block[:, 0].copy())
                    self.level.emit(min(100, int(np.abs(block).max() * 400)))
                    self.state.emit(
                        f"●  Диктовка   {time.monotonic()-start:.1f} с   ·   Esc — отменить"
                        if self.long
                        else f"●  Запись   {time.monotonic()-start:.1f} / 15 с     ·     Esc — отменить"
                    )
            if self.cancel:
                return
            if len(blocks) < 6:
                raise ValueError("Слишком короткая запись")
            x = np.concatenate(blocks)
            peak = np.abs(x).max()
            if peak < 0.002:
                raise ValueError("Нет сигнала. Проверьте устройство ввода.")
            phase = "TinyASR"
            self.state.emit("Распознавание на компьютере…")
            pcm = np.interp(np.arange(0, len(x), rate / 16000), np.arange(len(x)), x)
            self.result.emit(decode(pcm * min(8, 0.95 / peak), self.path))
        except Exception as e:
            self.state.emit(f"{phase} · {str(e)[:140]}")
