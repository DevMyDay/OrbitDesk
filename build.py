"""Run in a dedicated Windows CPython 3.12 environment."""

import os, subprocess, sys, shutil
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PIL import Image
import theme, appearance

base = Path(__file__).resolve().parent
os.chdir(base)
work = base / "build"
work.mkdir(exist_ok=True)
rev = "c2e03f26442ab2e4b9e14c3919a85eede2f86d84"
if not Path("tinyasr.dll").is_file():
    # Fetch the pinned tree in one request. The largest source is below 300 KiB.
    # A blobless clone otherwise needs a separate remote fetch for each file.
    native = work / ("tinyasr-" + rev[:12])
    native.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "--quiet"], cwd=native, check=True)
    subprocess.run(
        [
            "git", "fetch", "--depth=1", "--filter=blob:limit=512k",
            "https://github.com/dkaraush/tinyasr.git", rev,
        ],
        cwd=native, check=True,
    )
    subprocess.run(
        ["git", "-c", "core.autocrlf=false", "checkout", rev, "--", "src", "Cargo.toml", "LICENSE"],
        cwd=native, check=True,
    )
    env = dict(
        os.environ,
        RUSTFLAGS=f"--remap-path-prefix={native}=./ --remap-path-prefix={Path.home()}=./ -C strip=symbols",
    )
    subprocess.run(
        [
            "cargo",
            "rustc",
            "--offline",
            "--release",
            "--features",
            "c-api",
            "--lib",
            "--crate-type",
            "cdylib",
        ],
        env=env,
        cwd=native,
        check=True,
    )
    shutil.copyfile(native / "target/release/tinyasr.dll", "tinyasr.dll")
app = QApplication([])
theme.LOGO = appearance.mark(theme._ORBIT, "Орбита", appearance.PRESETS["Затемнение"][3])
theme.icon("orbit", size=256).pixmap(256, 256).save("build/icon.png")
Image.open("build/icon.png").save(
    "build/orbit.ico", sizes=[(x, x) for x in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)]
)
args = [
    sys.executable,
    "-m",
    "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--windowed",
    "--noupx",
    "--name",
    "OrbitDesk-1.1.0",
    "--icon",
    "build/orbit.ico",
    "--version-file",
    "version.txt",
    "--add-binary",
    "tinyasr.dll;.",
    "--exclude-module",
    "PIL",
    "--exclude-module",
    "tkinter",
    "--exclude-module",
    "PySide6.QtQml",
]
for f in ["region.json", "arrow.svg", "LICENSE", "LGPL-3.0.txt", "TinyASR-LICENSE.txt", "NOTICES.txt"]:
    args.extend(["--add-data", f + ";."])
subprocess.run([*args, "desk.py"], check=True)
