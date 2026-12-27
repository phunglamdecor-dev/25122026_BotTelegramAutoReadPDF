"""Quản lý System TrayIcon cho ứng dụng desktop."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ui.autostart import is_autostart_enabled, enable_autostart, disable_autostart

APP_ROOT = Path(__file__).resolve().parent.parent
TRAY_ICON_PATH = APP_ROOT / "assets" / "bot_icon.png"


class TrayManager(QObject):
    """Quản lý QSystemTrayIcon và menu chuột phải."""

    # Signals
    show_window_requested = Signal()
    exit_requested = Signal()
    autostart_toggled = Signal(bool)
    status_requested = Signal()
    bot_start_requested = Signal()
    bot_stop_requested = Signal()
    bot_restart_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tray: QSystemTrayIcon | None = None
        self._menu: QMenu | None = None
        self._autostart_action: QAction | None = None
        self._bot_status_action: QAction | None = None
        self._bot_start_action: QAction | None = None
        self._bot_stop_action: QAction | None = None
        self._bot_restart_action: QAction | None = None
        self._init_tray()

    def _init_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.tray = QSystemTrayIcon(self.parent())
        self.tray.setIcon(self._make_app_icon())

        self._menu = QMenu(self.parent())

        show_action = QAction("Mở cửa sổ", self.parent())
        show_action.triggered.connect(self.show_window_requested.emit)
        self._menu.addAction(show_action)

        status_action = QAction("Trạng thái cấu hình", self.parent())
        status_action.triggered.connect(self.status_requested.emit)
        self._menu.addAction(status_action)

        self._menu.addSeparator()

        self._autostart_action = QAction("Tự khởi động cùng Windows", self.parent())
        self._autostart_action.setCheckable(True)
        self._autostart_action.setChecked(is_autostart_enabled())
        self._autostart_action.triggered.connect(self._on_autostart_toggled)
        self._menu.addAction(self._autostart_action)

        self._menu.addSeparator()

        # Bot status (read-only display)
        self._bot_status_action = QAction("Bot: --", self.parent())
        self._bot_status_action.setEnabled(False)
        self._menu.addAction(self._bot_status_action)

        # Bot control actions
        self._bot_start_action = QAction("Bật Bot", self.parent())
        self._bot_start_action.triggered.connect(self.bot_start_requested.emit)
        self._menu.addAction(self._bot_start_action)

        self._bot_stop_action = QAction("Tắt Bot", self.parent())
        self._bot_stop_action.triggered.connect(self.bot_stop_requested.emit)
        self._bot_stop_action.setEnabled(False)
        self._menu.addAction(self._bot_stop_action)

        self._bot_restart_action = QAction("Khởi động lại Bot", self.parent())
        self._bot_restart_action.triggered.connect(self.bot_restart_requested.emit)
        self._bot_restart_action.setEnabled(False)
        self._menu.addAction(self._bot_restart_action)

        self._menu.addSeparator()

        exit_action = QAction("Thoát hẳn", self.parent())
        exit_action.triggered.connect(self.exit_requested.emit)
        self._menu.addAction(exit_action)

        self.tray.setContextMenu(self._menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _make_app_icon(self) -> QIcon:
        """Tra ve QIcon luon hop le: windowIcon cua parent neu co, nguoc lai
        load tu file anh, cuoi cung ve dong bang QPainter neu thieu file icon.
        Dam bao khong bao gio goi setVisible(True) voi icon trong, tranh canh bao
        'QSystemTrayIcon::setVisible: No Icon set'."""
        parent = self.parent()
        if parent is not None:
            icon = parent.windowIcon()
            if not icon.isNull():
                return icon

        # Thu load tu file anh icon
        try:
            if TRAY_ICON_PATH.exists():
                icon = QIcon(str(TRAY_ICON_PATH))
                if not icon.isNull():
                    return icon
        except Exception:
            pass

        # Fallback: ve icon dong bang QPainter neu thieu file icon
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#2e7d32"))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(2, 2, 28, 28, 6, 6)
        painter.setPen(QColor("#ffffff"))
        font = painter.font()
        font.setPointSize(18)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignCenter, "B")
        painter.end()
        return QIcon(pixmap)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_window_requested.emit()

    def _on_autostart_toggled(self, checked: bool) -> None:
        if checked:
            ok = enable_autostart()
        else:
            ok = disable_autostart()
        if ok:
            self.autostart_toggled.emit(checked)
        else:
            # Revert nếu thao tác thất bại
            self._autostart_action.setChecked(not checked)

    def set_autostart_checked(self, checked: bool) -> None:
        if self._autostart_action:
            self._autostart_action.blockSignals(True)
            self._autostart_action.setChecked(checked)
            self._autostart_action.blockSignals(False)

    def set_bot_status(self, status: str) -> None:
        """Cập nhật hiển thị trạng thái bot trên menu tray.

        status: 'running' / 'stopped' / 'error' / '--'
        """
        if not self._bot_status_action:
            return
        if status == "running":
            self._bot_status_action.setText("Bot: Đang chạy")
            self._bot_start_action.setEnabled(False)
            self._bot_stop_action.setEnabled(True)
            self._bot_restart_action.setEnabled(True)
        elif status == "stopped":
            self._bot_status_action.setText("Bot: Đã dừng")
            self._bot_start_action.setEnabled(True)
            self._bot_stop_action.setEnabled(False)
            self._bot_restart_action.setEnabled(False)
        elif status == "error":
            self._bot_status_action.setText("Bot: Lỗi")
            self._bot_start_action.setEnabled(True)
            self._bot_stop_action.setEnabled(False)
            self._bot_restart_action.setEnabled(False)
        else:
            self._bot_status_action.setText("Bot: --")
            self._bot_start_action.setEnabled(False)
            self._bot_stop_action.setEnabled(False)
            self._bot_restart_action.setEnabled(False)

    def show_message(self, title: str, message: str, msecs: int = 3000) -> None:
        if self.tray:
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, msecs)

    def hide(self) -> None:
        if self.tray:
            self.tray.hide()
