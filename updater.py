"""Stable GitHub Releases only. The verification key is independent of GitHub."""

import base64, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from dataclasses import dataclass
from urllib import request
from urllib.parse import urlsplit
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from catalog import VERSION

PUBLIC = "0601e2de74a5855acb3f2747f86334fe928a8d8c0173374f6092a09f90b34097"
REPO = "DevMyDay/OrbitDesk"
RELEASES = f"https://github.com/{REPO}/releases"
ENDPOINTS = (
    f"https://api.github.com/repos/{REPO}/releases/latest",
    f"https://raw.githubusercontent.com/{REPO}/main/latest.json",
)
STAGED = r"OrbitDesk-update-[a-z0-9_]{8,48}\.exe"
INSTALLED = r"OrbitDesk(?:-\d+\.\d+\.\d+)?(?: \(\d+\))?\.exe"
MAX_SIZE = 350 * 1024 * 1024


def version(value):
    if not re.fullmatch(r"(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}", value):
        raise ValueError("Ожидалась стабильная версия")
    return tuple(map(int, value.split(".")))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@dataclass(frozen=True)
class Release:
    tag: str
    size: int
    sha: str
    signature: str
    notes: str = ""

    @property
    def url(self):
        return f"{RELEASES}/download/v{self.tag}/OrbitDesk-{self.tag}.exe"

    def payload(self):
        return f"OrbitDesk\n{self.tag}\n{self.size}\n{self.sha}\n".encode()

    def verify(self):
        version(self.tag)
        if (
            type(self.size) != int
            or not 1 <= self.size <= MAX_SIZE
            or not re.fullmatch("[0-9a-f]{64}", self.sha)
        ):
            raise ValueError("Неверные размер или SHA-256")
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(PUBLIC)).verify(
                base64.b64decode(self.signature, validate=True), self.payload()
            )
        except (ValueError, InvalidSignature) as exc:
            raise ValueError("Подпись выпуска не подтверждена") from exc
        return self

    def check_file(self, path):
        self.verify()
        if path.is_symlink() or path.stat().st_size != self.size or digest(path) != self.sha:
            raise ValueError("Файл обновления не прошёл проверку SHA-256")
        with path.open("rb") as f:
            if f.read(2) != b"MZ":
                raise ValueError("Неверный формат EXE")


def parse(data):
    if data["draft"] is not False or data["prerelease"] is not False or not data["tag_name"].startswith("v"):
        raise ValueError("Ожидался опубликованный стабильный выпуск")
    tag = data["tag_name"][1:]
    version(tag)
    (asset,) = data["assets"]
    body = data["body"].replace("\r", "")
    found = re.search(r"^OrbitDesk-Ed25519: ([A-Za-z0-9+/=]+)$", body, re.M)
    if not found:
        raise ValueError("Нет подписи выпуска")
    result = Release(
        tag, asset["size"], asset["digest"].removeprefix("sha256:"), found[1], body[: found.start()].strip()
    )
    if asset["name"] != f"OrbitDesk-{tag}.exe" or asset["browser_download_url"] != result.url:
        raise ValueError("Неизвестный источник обновления")
    return result.verify()


def get(url):
    response = request.urlopen(
        request.Request(url, headers={"User-Agent": "OrbitDesk/" + VERSION}), timeout=16
    )
    u = urlsplit(response.url)
    if (
        response.status != 200
        or u.scheme != "https"
        or not (
            u.hostname in ("api.github.com", "github.com")
            or (u.hostname or "").endswith(".githubusercontent.com")
        )
    ):
        response.close()
        raise ValueError("Неожиданный ответ GitHub")
    return response


def latest():
    try:
        with get(ENDPOINTS[0]) as response:
            data = json.loads(response.read(500000))
    except (OSError, ValueError):
        with get(ENDPOINTS[1]) as response:
            data = json.loads(response.read(500000))
    return parse(data)


def describe():
    r = latest()
    return f"Установлено {VERSION}   ·   GitHub v{r.tag}   ·   Подпись проверена\n\n{r.notes}\n\nSHA-256   {r.sha}\n{RELEASES}/tag/v{r.tag}"


def temp(folder):
    return tempfile.NamedTemporaryFile(prefix="OrbitDesk-update-", suffix=".exe", dir=folder, delete=False)


def stage(r, folder, stop, progress):
    r.verify()
    file = temp(folder)
    path = Path(file.name)
    try:
        with file, get(r.url) as response:
            size = 0
            while True:
                if stop():
                    raise InterruptedError("Загрузка отменена")
                data = response.read(512 * 1024)
                if not data:
                    break
                size += len(data)
                if size > r.size:
                    raise ValueError("Размер обновления превышен")
                file.write(data)
                progress(f"Обновление {r.tag}   ·   {size*100//r.size}%")
        r.check_file(path)
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise


def spawn(path, *args):
    return subprocess.Popen(
        [str(path), *args],
        cwd=path.parent,
        env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def launch(staged, target, r, check=False):
    if (
        staged.parent != target.parent
        or target.is_symlink()
        or not re.fullmatch(INSTALLED, target.name, re.I)
        or not re.fullmatch(STAGED, staged.name)
    ):
        raise ValueError("Сохраните программу под именем OrbitDesk.exe в папке с правом записи")
    r.check_file(staged)
    return spawn(
        staged, "--finish-update", target.name, digest(target), r.signature, *(["--check"] if check else [])
    )


def replace(staged, target, old, r, check=False):
    r.check_file(staged)
    if target.is_symlink() or not target.is_file() or digest(target) != old:
        raise ValueError("Установленный файл изменился")
    backup = target.with_suffix(".previous")
    with temp(target.parent) as tmp:
        copy = Path(tmp.name)
    try:
        shutil.copyfile(target, copy)
        if digest(copy) != old:
            raise ValueError("Не удалось сохранить прежнюю версию")
        os.replace(copy, backup)
        with temp(target.parent) as tmp:
            copy = Path(tmp.name)
        shutil.copyfile(staged, copy)
        r.check_file(copy)
        for attempt in range(120):
            try:
                os.replace(copy, target)
                break
            except PermissionError:
                if attempt == 119:
                    raise
                time.sleep(0.25)
        try:
            r.check_file(target)
            spawn(target, "--cleanup-update", staged.name, *(["--check"] if check else []))
        except Exception:
            os.replace(backup, target)
            raise
    finally:
        copy.unlink(missing_ok=True)


def finish(args):
    staged = Path(sys.executable)
    if (
        len(args) not in (4, 5)
        or args[0] != "--finish-update"
        or not re.fullmatch(STAGED, staged.name)
        or not re.fullmatch(INSTALLED, args[1], re.I)
    ):
        return 2
    try:
        r = Release(VERSION, staged.stat().st_size, digest(staged), args[3])
        replace(staged, staged.parent / args[1], args[2], r, args[4:] == ["--check"])
    except Exception as exc:
        if "--check" not in args:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None, "Не удалось обновить Орбиту. Запустите программу снова.\n" + str(exc), "Орбита", 16
            )
        return 1
    return 0


def cleanup(args):
    if len(args) < 2 or args[0] != "--cleanup-update" or not re.fullmatch(STAGED, args[1]):
        return
    current = Path(sys.executable)
    path = current.parent / args[1]
    if (
        not re.fullmatch(INSTALLED, current.name, re.I)
        or not path.is_file()
        or path.is_symlink()
        or digest(path) != digest(current)
    ):
        return
    for _ in range(20):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            time.sleep(0.15)


def start(w):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    import jobs

    target = Path(sys.executable)

    def work(stop, emit):
        release = latest()
        if version(release.tag) <= version(VERSION):
            return
        if not getattr(sys, "frozen", False):
            return
        return release, stage(release, target.parent, stop.is_set, emit)

    def done(result, error):
        if error:
            w.status.setText("Автообновление недоступно · " + error[:90])
            return
        if not result:
            return
        release, path = result
        w.status.setText(f"Орбита {release.tag} готова · перезапуск после закрытия диалогов")
        w.tray.showMessage("Орбита", f"Обновление {release.tag} проверено. Программа перезапустится.")

        def install():
            if w.disposed or w.quitting:
                return
            if (
                QApplication.activeModalWidget()
                or QApplication.activePopupWidget()
                or w.worker
                or w.hud.isVisible()
            ):
                QTimer.singleShot(1000, install)
                return
            try:
                launch(path, target, release)
            except Exception as exc:
                w.status.setText("Обновление отложено · " + str(exc)[:90])
                path.unlink(missing_ok=True)
                return
            w.exit_app()

        QTimer.singleShot(4000, install)

    task = jobs.run(w, work, done, w.status.setText)
    QApplication.instance().aboutToQuit.connect(task.set)
