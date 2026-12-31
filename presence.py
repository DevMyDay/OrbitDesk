"""Visibility, tray lifetime and the time-based planet animation."""

import math, time
from PySide6.QtCore import Qt, QTimer, QPointF, QEvent, QEasingCurve
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QMessageBox
from PySide6.QtGui import QPixmap, QPainter, QColor
import theme, motion
from overlay import topmost, u


class Presence:
    def init_presence(self):
        self.quitting = False
        self.fading = False
        self.disposed = False
        self.angle = 0.0
        self.last_frame = time.monotonic()
        self.spin = QTimer(self, interval=33)
        self.spin.timeout.connect(self.frame)
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("Орбита  ·  Нажмите, чтобы открыть")
        self.menu = QMenu(self)
        self.showAction = self.menu.addAction("Показать / скрыть", self.togglekey.flip)
        self.settingsAction = self.menu.addAction("Настройки", self.tray_settings)
        self.menu.addSeparator()
        self.exitAction = self.menu.addAction("Выход", self.exit_app)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.clicked_tray)
        self.tray.show()
        self.trayWatch = QTimer(self, interval=3000)
        self.trayWatch.timeout.connect(self.ensure_access)

    def clicked_tray(self, why):
        if why in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.reveal()

    def tray_settings(self):
        self.reveal()
        QTimer.singleShot(10, self.options)

    def can_tray(self):
        return self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable()

    def ensure_access(self):
        if self.quitting or self.isVisible():
            self.trayWatch.stop()
        elif not self.can_tray():
            self.showMinimized()
            self.trayWatch.stop()

    def sync_spin(self):
        if not hasattr(self, "spin"):
            return
        run = motion.enabled and self.isVisible() and not self.isMinimized() and not self.quitting
        if run:
            if not self.spin.isActive():
                self.last_frame = time.monotonic()
                self.spin.start()
            self.frame()
        else:
            self.spin.stop()
            self.brand.setPixmap(theme.icon("orbit", size=36).pixmap(36, 36))

    def frame(self):
        if not motion.enabled or self.isMinimized() or not self.isVisible():
            self.sync_spin()
            return
        now = time.monotonic()
        self.angle = (
            self.angle
            + (now - self.last_frame) * (128 if self.worker or now < getattr(self, "burst", 0) else 42)
        ) % 360
        self.last_frame = now
        self.brand.setPixmap(motion.logo_frame(self.logo, self.logo_color, self.angle))

    def pulse(self):
        self.burst = time.monotonic() + 0.65

    def showEvent(self, e):
        super().showEvent(e)
        self.sync_spin()

    def hideEvent(self, e):
        if hasattr(self, "spin"):
            self.spin.stop()
        if getattr(self, "worker", None):
            self.cancel()
        super().hideEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.WindowStateChange:
            if self.isMinimized() and getattr(self, "worker", None):
                self.cancel()
            QTimer.singleShot(0, self.sync_spin)
        super().changeEvent(e)

    def stop_fade(self):
        old = getattr(self, "_motion", None)
        if old:
            old.stop()
            old.deleteLater()
            self._motion = None

    def reveal(self):
        if self.quitting:
            return
        if not self.worker:
            self.hud.hide()
        dialog = QApplication.activeModalWidget()
        if dialog:
            dialog.raise_()
            dialog.activateWindow()
            return
        foreground = u.GetForegroundWindow()
        if foreground and foreground != int(self.winId()):
            self.togglekey.previous = foreground
        opening = not self.isVisible() or self.isMinimized() or self.fading
        self.stop_fade()
        self.fading = False
        self.trayWatch.stop()
        goal = self.alpha.value() / 100
        begin = self.windowOpacity() if self.isVisible() and not self.isMinimized() else 0.025
        self.setWindowOpacity(begin if opening and motion.enabled else goal)
        self.showNormal()
        topmost(self, self.pinned)
        self.raise_()
        self.activateWindow()
        u.SetForegroundWindow(int(self.winId()))
        self.sync_spin()
        if opening and motion.enabled:
            motion.animate(
                self,
                begin,
                goal,
                self.setWindowOpacity,
                lambda: self.setWindowOpacity(self.alpha.value() / 100),
                340,
            )
        self.search()

    def dismiss(self):
        if self.fading or self.quitting:
            return
        if self.worker:
            self.cancel()
        self.remember()
        if not self.can_tray():
            self.showMinimized()
            return
        self.fading = True
        foreground = u.GetForegroundWindow()

        def finish():
            self.fading = False
            self.hide()
            self.setWindowOpacity(self.alpha.value() / 100)
            self.trayWatch.start()
            if self.togglekey.previous and foreground == int(self.winId()):
                u.SetForegroundWindow(self.togglekey.previous)

        if motion.enabled and not self.isMinimized():
            motion.animate(self, self.windowOpacity(), 0.01, self.setWindowOpacity, finish, 245)
        else:
            finish()

    def exit_app(self):
        if self.disposed:
            return
        self.quitting = True
        self.hud.hide()
        self.global_timer.stop()
        self.stop_fade()
        self.spin.stop()
        self.trayWatch.stop()
        self.togglekey.release()
        if self.worker:
            self.cancel()
            self.worker.finished.connect(self.exit_app)
            return
        self.close()

    def closeEvent(self, e):
        if not self.quitting and not self.check:
            e.ignore()
            if self.can_tray():
                self.dismiss()
            else:
                answer = QMessageBox.question(
                    self,
                    "Орбита",
                    "Системный трей недоступен. Завершить работу? Выберите «Нет», чтобы свернуть на панель задач.",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if answer == QMessageBox.Yes:
                    QTimer.singleShot(0, self.exit_app)
                else:
                    self.showMinimized()
            return
        if self.worker:
            e.ignore()
            self.exit_app()
            return
        if not self.disposed:
            self.remember()
            self.disposed = True
            self.togglekey.release()
            self.commands.release()
            self.spin.stop()
            self.trayWatch.stop()
            self.tray.hide()
            self.db.close()
        e.accept()
        if not self.check:
            QApplication.quit()
