import ctypes as c
from ctypes import wintypes as wt
from PySide6.QtCore import *
from PySide6.QtWidgets import QApplication

u = c.WinDLL("user32", use_last_error=True)
u.GetForegroundWindow.restype = wt.HWND
u.SetForegroundWindow.argtypes = [wt.HWND]
u.SetWindowPos.argtypes = [wt.HWND, wt.HWND, c.c_int, c.c_int, c.c_int, c.c_int, wt.UINT]
u.GetWindowLongW.argtypes = [wt.HWND, c.c_int]
from chords import Binding


def topmost(w, on):
    if not u.SetWindowPos(int(w.winId()), -1 if on else -2, 0, 0, 0, 0, 0x13):
        raise OSError("Windows не удалось изменить положение окна")


class Toggle(Binding):
    def __init__(self, window):
        self.window = window
        self.init_binding()

    def flip(self):
        w = self.window
        dialog = QApplication.activeModalWidget()
        if dialog:
            dialog.raise_()
            dialog.activateWindow()
            return
        if w.isVisible() and not w.isMinimized() and not w.fading:
            w.dismiss()
        else:
            w.reveal()
