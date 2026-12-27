"""Ứng dụng desktop PySide6 vận hành và kiểm thử bot đọc PDF.

Thiết kế 3 vùng:
  1. Thanh trên (Top Bar): 2 hàng responsive + elide an toàn:
     - Hàng trái: icon + tiêu đề + badge Config + trạng thái Bot (chấm xanh) +
       nút Tắt Bot / Restart.
     - Hàng phải: nút Cài đặt Bot (Ctrl+,), checkbox ngắn gọn Dry-run,
       nút Gửi thử lên Telegram.
     - Hàng 2: dòng trạng thái ngắn gọn (lbl_status).
  2. Vùng chính (QSplitter 2 cột): trái = card kéo-thả + bảng hàng đợi +
      dòng tổng kết; phải = 3 tab + nút hành động thẳng hàng.
  3. Ngăn Log thu gọn ở đáy (Collapsible Console): mặc định thu gọn, chỉ
      hiện dòng tóm tắt (timestamp + sự kiện); traceback dài gom thành 1
      dòng tóm tắt kèm nút Xem chi tiết; tự động mask token/secret.

Không sửa core parser/ROI/đa trang/regex/format HTML Telegram.
Không in/log/hiển thị/lưu plaintext token/secret.
"""

from __future__ import annotations

import csv
import html
import json
import os
import re
import sys
import traceback
from datetime import datetime, time
from pathlib import Path
from typing import Optional

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateMutexW.argtypes = [
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    ]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
    _kernel32.ReleaseMutex.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _ERROR_ALREADY_EXISTS = 183

from PySide6.QtCore import (
    Qt,
    QSize,
    QThread,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QTimeEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QSizePolicy,
)

# Thêm thư mục gốc của app vào sys.path để import bot.*. khi chạy từ ui/
APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

# Khi chay tu Registry Run (khong co CMD cha), dat cwd ve goc repo de
# cac duong dan tuyen doi (config, lockfile, logs, temp) hoat dung dung.
os.chdir(str(APP_ROOT))

# Duong dan den file icon ung dung (dung cho window, tray, shortcut)
APP_ICON_PATH = APP_ROOT / "assets" / "bot_icon.png"

# Guard chạy duy nhất 1 instance GUI (tranh mo nhieu cua so pythonw.exe)
GUI_MUTEX_NAME = "Local\\BotTelegramAutoReadPDF_GUI_SingleInstance"
GUI_LOCKFILE = APP_ROOT / ".gui_run.lock"

_gui_mutex_handle = None


def _try_acquire_single_instance() -> bool:
    """Tra ve True neu duoc khoi tao instance GUI dau tien.

    Tren Windows dung Named Mutex de phat hien instance GUI khac dang chay.
    Neu co instance khac, tra ve False (instance moi can thoat ngay).
    """
    global _gui_mutex_handle
    if sys.platform != "win32":
        return True
    try:
        handle = _kernel32.CreateMutexW(None, False, GUI_MUTEX_NAME)
        if not handle:
            return True
        last_err = ctypes.get_last_error()
        if last_err == _ERROR_ALREADY_EXISTS:
            _kernel32.CloseHandle(handle)
            return False
        _gui_mutex_handle = handle
        return True
    except Exception:
        return True


def _release_single_instance() -> None:
    """Giai phong mutex va xoa lockfile GUI khi thoat."""
    global _gui_mutex_handle
    try:
        if _gui_mutex_handle is not None:
            _kernel32.ReleaseMutex(_gui_mutex_handle)
            _kernel32.CloseHandle(_gui_mutex_handle)
            _gui_mutex_handle = None
    except Exception:
        pass
    try:
        if GUI_LOCKFILE.exists():
            GUI_LOCKFILE.unlink()
    except Exception:
        pass

from bot import pdf_utils
from bot.shopee_parser import (
    normalize_pdf_text,
    extract_order_date,
    extract_shopee_order_date,
    format_tiktok_shop_message,
    format_shopee_message,
)
from bot.table_detector import detect_product_table, get_source_label

from ui.worker import PdfParseWorker, ParseResult
from ui.config_manager import AppConfig, BotStateConfig
from ui.tray_manager import TrayManager
from bot.order_logger import OrderLogger
from ui.autostart import is_autostart_enabled, enable_autostart, disable_autostart
from ui.bot_runner import BotRunner

APP_TITLE = "Bot Telegram Auto Read PDF"
DRY_RUN_DEFAULT = True

# Màu sắc
COLOR_OK = "#2e7d32"
COLOR_WARN = "#f57c00"
COLOR_ERROR = "#c62828"
COLOR_BG = "#ffffff"
COLOR_SURFACE = "#fafafa"
COLOR_BORDER = "#e0e0e0"
COLOR_TEXT_PRIMARY = "#212121"
COLOR_TEXT_SECONDARY = "#757575"
COLOR_SELECTION = "#bbdefb"

# Regex mask token Telegram: <so dien thoai>:<chuoi ky tu>
TOKEN_RE = re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{6,}\b")


def _mask_token_value(token: str) -> str:
    """Mask một token: giu nguyen 4 ky tu dau va 4 ky tu cuoi."""
    token = (token or "").strip()
    if not token:
        return ""
    if len(token) <= 8:
        return "••••"
    return token[:4] + "…" + token[-4:]


def mask_secrets(text: str, config_token: str = "") -> str:
    """Mask token/bot secret trong chuoi log (khong luu plaintext)."""
    if not text:
        return text
    if config_token:
        text = text.replace(config_token, _mask_token_value(config_token))

    def _repl(match: re.Match[str]) -> str:
        return _mask_token_value(match.group(0))

    return TOKEN_RE.sub(_repl, text)


def _now_str() -> str:
    return datetime.now().strftime("%H:%M:%S")


class BotSettingsDialog(QDialog):
    """Hộp thoại cài đặt Bot Telegram: đọc/ghi config.json (token, chat_id, dry_run).
    Không hiển thị/log token đầy đủ — chỉ masked khi cần.
    """

    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Cài đặt Bot Telegram")
        self.setMinimumWidth(520)
        self._build_ui()
        self._load_from_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        title = QLabel("Cấu hình Telegram Bot")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #212121;")
        layout.addWidget(title)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.edit_token = QLineEdit()
        self.edit_token.setEchoMode(QLineEdit.Password)
        self.edit_token.setPlaceholderText("Nhập Telegram Bot Token (từ @BotFather)")
        self.btn_toggle_token = QToolButton()
        self.btn_toggle_token.setCheckable(True)
        self.btn_toggle_token.setText("👁")
        self.btn_toggle_token.setToolTip("Hiện/ẩn tạm thời token")
        self.btn_toggle_token.toggled.connect(self._toggle_token_visibility)
        token_row = QHBoxLayout()
        token_row.addWidget(self.edit_token)
        token_row.addWidget(self.btn_toggle_token)
        form.addRow("Bot Token:", token_row)

        self.edit_chat_id = QLineEdit()
        self.edit_chat_id.setPlaceholderText("Nhập Chat ID (số)")
        form.addRow("Chat ID:", self.edit_chat_id)

        self.chk_dry_run = QCheckBox("Chế độ thử (dry_run) – không gửi thật")
        self.chk_dry_run.setChecked(bool(self.config.get("dry_run", DRY_RUN_DEFAULT)))
        self.chk_autostart_bot = QCheckBox("Tự động khởi động Bot cùng GUI")
        # Dong bo trang thai tu Registry Run (khong hardcode True)
        self.chk_autostart_bot.setChecked(is_autostart_enabled())
        self.chk_autostart_bot.stateChanged.connect(self._on_autostart_checkbox_changed)
        form.addRow("", self.chk_dry_run)
        form.addRow("", self.chk_autostart_bot)

        layout.addLayout(form)

        self.lbl_config_status = QLabel("")
        self.lbl_config_status.setStyleSheet("color: #757575; font-size: 12px;")
        layout.addWidget(self.lbl_config_status)

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._on_save)
        btns.rejected.connect(self.reject)
        btns.button(QDialogButtonBox.Save).setText("Lưu & reload ngay")
        btns.button(QDialogButtonBox.Cancel).setText("Hủy")
        layout.addWidget(btns)

    def _toggle_token_visibility(self, checked: bool) -> None:
        self.edit_token.setEchoMode(
            QLineEdit.Normal if checked else QLineEdit.Password
        )
        self.btn_toggle_token.setText("🙈" if checked else "👁")

    def _load_from_config(self) -> None:
        token = self.config.get("telegram_bot_token", "") or ""
        chat_id = self.config.get("telegram_chat_id", "") or ""
        masked_token = ""
        if token:
            masked_token = token[:4] + "…" + token[-4:] if len(token) > 8 else "••••"
        self.edit_token.setPlaceholderText(
            "Đã lưu: " + masked_token if masked_token else "Nhập Telegram Bot Token"
        )
        self.edit_token.setText("")  # Không hiển thị đầy đủ token cũ
        self.edit_chat_id.setText(str(chat_id) if chat_id else "")

        configured = self.config.is_configured
        self.lbl_config_status.setText(
            "Cấu hình hợp lệ ✓" if configured else "Chưa đủ cấu hình (thiếu token/chat_id)"
        )
        self.lbl_config_status.setStyleSheet(
            f"color: {COLOR_OK if configured else COLOR_ERROR}; font-size: 12px;"
        )

    def _on_save(self) -> None:
        token = self.edit_token.text().strip()
        chat_id = self.edit_chat_id.text().strip()
        dry_run = self.chk_dry_run.isChecked()

        if token:
            self.config.set("telegram_bot_token", token)
        if chat_id:
            self.config.set("telegram_chat_id", chat_id)
        self.config.set("dry_run", dry_run)
        self.config.save()
        self.accept()

    def _on_autostart_checkbox_changed(self, state: int) -> None:
        """Dong bo checkbox tu dong khoi dong voi Registry Run."""
        checked = state == Qt.CheckState.Checked
        if checked:
            ok = enable_autostart()
        else:
            ok = disable_autostart()
        if not ok:
            # Revert neu that bai
            self.chk_autostart_bot.stateChanged.disconnect(
                self._on_autostart_checkbox_changed
            )
            self.chk_autostart_bot.setChecked(not checked)
            self.chk_autostart_bot.stateChanged.connect(
                self._on_autostart_checkbox_changed
            )


class DesktopApp(QMainWindow):
    """Cửa sổ chính ứng dụng desktop - thiết kế 3 vùng."""

    _parse_result = Signal(object)
    _parse_error = Signal(str, str)

    def __init__(self, parent=None, minimized: bool = False, no_bot: bool = False):
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(QIcon(str(APP_ICON_PATH)))
        self.setMinimumSize(QSize(1000, 700))
        self.resize(1200, 800)

        # Cấu hình
        self.config = AppConfig()
        self.dry_run = self.config.get("dry_run", DRY_RUN_DEFAULT)
        self.no_bot = no_bot

        # Trạng thái hen gio gui tin chao
        self.sched_state = BotStateConfig()

        # Logger don hang da gui Telegram
        self.order_logger = OrderLogger(self.config)

        # Trạng thái
        self._results: list[ParseResult] = []
        self._workers: list[QThread] = []
        self._selected_result: Optional[ParseResult] = None
        self._worker: Optional[QThread] = None
        self.bot_runner: Optional[BotRunner] = None
        self._console_expanded = False  # Mac dinh: thu gop console
        self._tracebacks: list[str] = []  # Luu traceback chi tiet da mask
        self._stopping = False  # Co dang chung ta stop bot (khoa tam nut Tat Bot)

        # Tray manager
        self.tray = TrayManager(self)
        self.tray.show_window_requested.connect(self.show_normal)
        self.tray.exit_requested.connect(self._hard_exit)
        self.tray.autostart_toggled.connect(self._on_autostart_toggled)
        self.tray.status_requested.connect(self._show_config_status)
        self.tray.bot_start_requested.connect(self._start_bot)
        self.tray.bot_stop_requested.connect(self._stop_bot)
        self.tray.bot_restart_requested.connect(self._restart_bot)

        # Signals worker
        self._parse_result.connect(self._on_parse_result)
        self._parse_error.connect(self._on_parse_error)

        self._build_ui()
        self._load_sched_state_to_ui()
        self._apply_window_size()
        self._refresh_ui_state()

        # Khởi động bot nếu không tắt qua --no-bot và có cấu hình
        if not self.no_bot:
            self._init_bot_runner()

        # Nếu chạy với --minimized, ẩn thẳng xuống tray
        if minimized:
            QTimer.singleShot(0, self.hide_to_tray)

    # ------------------------------------------------------------------
    # Xây dựng giao diện (3 vùng)
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # === VÙNG 1: THANH TRÊN (2 hàng responsive) ===
        root.addWidget(self._build_top_bar())

        # === VÙNG 2: CHÍNH (QSplitter 2 cột) ===
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_queue_column())
        splitter.addWidget(self._build_preview_column())
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter, stretch=1)

        # === VÙNG 3: NGẮN LOG ĐÁY (Collapsible, mac dinh an) ===
        root.addWidget(self._build_console())

    def _build_top_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setStyleSheet(
            "QFrame#topBar { background: #ffffff; border-bottom: 1px solid #e0e0e0; }"
        )
        bar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        lay = QVBoxLayout(bar)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(8)

        # ---------- Hàng 1: nhóm trái | stretch | nhóm phải ----------
        row1 = QHBoxLayout()
        row1.setSpacing(10)

        # Nhóm trái: icon + tieu danh + badge config + trang thai bot + dieu khien
        grp_left = QHBoxLayout()
        grp_left.setSpacing(8)

        lbl_icon = QLabel("🤖")
        lbl_icon.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)

        title = QLabel(APP_TITLE)
        title.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #212121;"
        )
        title.setWordWrap(False)
        title.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        self.lbl_config_badge = QLabel("Config: Thiếu")
        self.lbl_config_badge.setStyleSheet(
            "color: #c62828; font-size: 12px; font-weight: bold;"
        )
        self.lbl_config_badge.setWordWrap(False)

        self.lbl_bot_status = QLabel("⚫ Bot: --")
        self.lbl_bot_status.setStyleSheet(
            "color: #757575; font-size: 12px; font-weight: bold;"
        )
        self.lbl_bot_status.setWordWrap(False)
        self.lbl_bot_status.setMinimumWidth(150)

        self.btn_bot_toggle = QPushButton("Bật Bot")
        self.btn_bot_toggle.setObjectName("botToggle")
        self.btn_bot_toggle.setCheckable(True)
        self.btn_bot_toggle.clicked.connect(self._toggle_bot)
        self.btn_bot_toggle.setEnabled(False)
        self.btn_bot_toggle.setMinimumWidth(90)

        self.btn_bot_restart = QPushButton("Restart")
        self.btn_bot_restart.clicked.connect(self._restart_bot)
        self.btn_bot_restart.setEnabled(False)
        self.btn_bot_restart.setMinimumWidth(75)

        grp_left.addWidget(lbl_icon)
        grp_left.addWidget(title)
        grp_left.addWidget(self.lbl_config_badge)
        grp_left.addSpacing(8)
        grp_left.addWidget(self._make_separator())
        grp_left.addWidget(self.lbl_bot_status)
        grp_left.addWidget(self.btn_bot_toggle)
        grp_left.addWidget(self.btn_bot_restart)
        row1.addLayout(grp_left)

        row1.addStretch(1)

        # Nhóm phải: cài đặt + dry-run + gui thu
        grp_right = QHBoxLayout()
        grp_right.setSpacing(10)

        self.btn_settings = QPushButton("Cài đặt Bot (Ctrl+,)")
        self.btn_settings.setObjectName("settingsBtn")
        self.btn_settings.clicked.connect(self._open_settings_dialog)
        self.btn_settings.setMinimumWidth(170)

        self.chk_dry_run = QCheckBox("Dry-run")
        self.chk_dry_run.setToolTip("Chế độ thử – không gửi thật lên Telegram")
        self.chk_dry_run.setChecked(self.dry_run)
        self.chk_dry_run.stateChanged.connect(self._on_dry_run_changed)

        self.btn_send = QPushButton("Gửi thử lên Telegram")
        self.btn_send.setObjectName("sendBtn")
        self.btn_send.clicked.connect(self._send_to_telegram)
        self.btn_send.setEnabled(False)
        self.btn_send.setMinimumWidth(130)

        grp_right.addWidget(self.btn_settings)
        grp_right.addWidget(self.chk_dry_run)
        grp_right.addWidget(self.btn_send)
        row1.addLayout(grp_right)

        lay.addLayout(row1)

        # ---------- Hàng 2: dòng trạng thái ngan gon ----------
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.lbl_status = QLabel("Sẵn sàng")
        self.lbl_status.setStyleSheet(
            "color: #757575; font-size: 12px;"
        )
        self.lbl_status.setWordWrap(False)
        self.lbl_status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        row2.addWidget(self.lbl_status)
        row2.addStretch(1)
        lay.addLayout(row2)

        return bar

    def _make_separator(self) -> QFrame:
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setStyleSheet("color: #e0e0e0;")
        sep.setFixedWidth(1)
        return sep

    def _build_queue_column(self) -> QWidget:
        """Cột trái: Hàng đợi PDF."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # === Card kéo-thả gọn (tren cung) ===
        card = QFrame()
        card.setObjectName("dropCard")
        card.setStyleSheet(
            "QFrame#dropCard { "
            "background: #fafafa; border: 1px solid #e0e0e0; border-radius: 8px; "
            "}"
        )
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        card_lay = QHBoxLayout(card)
        card_lay.setContentsMargins(14, 12, 14, 12)
        card_lay.setSpacing(10)

        self.lbl_drop_hint = QLabel("📎 Kéo thả file PDF vào đây hoặc chọn file bên dưới")
        self.lbl_drop_hint.setStyleSheet("color: #757575; font-size: 12px;")
        self.lbl_drop_hint.setWordWrap(False)
        self.lbl_drop_hint.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        self.btn_select = QPushButton("+ Chọn file PDF…")
        self.btn_select.clicked.connect(self._select_files)
        self.btn_select.setMinimumWidth(150)

        self.btn_clear = QPushButton("Xóa danh sách")
        self.btn_clear.clicked.connect(self._clear_list)
        self.btn_clear.setMinimumWidth(110)

        card_lay.addWidget(self.lbl_drop_hint)
        card_lay.addStretch(1)
        card_lay.addWidget(self.btn_select)
        card_lay.addWidget(self.btn_clear)
        layout.addWidget(card)

        # === Bang hang doi ===
        self.list_files = QTableWidget(0, 5)
        self.list_files.setHorizontalHeaderLabels(
            ["Tệp PDF", "Phân loại", "Ngày", "Sản phẩm", "Trạng thái"]
        )
        self.list_files.setAlternatingRowColors(True)
        self.list_files.setSelectionBehavior(QTableWidget.SelectRows)
        self.list_files.setEditTriggers(QTableWidget.NoEditTriggers)
        self.list_files.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch
        )
        for col in (1, 2, 3, 4):
            self.list_files.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeToContents
            )
        self.list_files.verticalHeader().setVisible(False)
        self.list_files.itemSelectionChanged.connect(self._on_item_changed)
        layout.addWidget(self.list_files, stretch=1)

        # Dong tong ket
        self.lbl_queue_summary = QLabel("Tổng cộng: 0 | Đã xử lý: 0 | Đã gửi: 0")
        self.lbl_queue_summary.setStyleSheet(
            "color: #757575; font-size: 12px; font-weight: bold;"
        )
        layout.addWidget(self.lbl_queue_summary)

        return container

    def _build_preview_column(self) -> QWidget:
        """Cột phải: 3 tab + nút hành động."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.North)
        self.tabs.setStyleSheet(
            "QTabWidget::pane { border: 1px solid #e0e0e0; border-top: none; background: #ffffff; }"
            "QTabBar::tab { padding: 6px 14px; border: 1px solid #e0e0e0; border-bottom: none; background: #f5f5f5; }"
            "QTabBar::tab:selected { background: #ffffff; border-bottom: 1px solid #ffffff; }"
        )

        self.txt_preview = QTextEdit()
        self.txt_preview.setReadOnly(True)
        self.txt_preview.setPlaceholderText(
            "Chọn 1 file để xem preview tin nhắn Telegram"
        )
        self.txt_preview.setStyleSheet(
            "QTextEdit { padding: 10px; border: none; background: #ffffff; }"
        )
        self.tabs.addTab(self.txt_preview, "Preview")

        self.txt_raw_html = QTextEdit()
        self.txt_raw_html.setReadOnly(True)
        self.txt_raw_html.setPlaceholderText(
            "Mã HTML gốc chuẩn bị gửi lên Telegram"
        )
        self.txt_raw_html.setStyleSheet(
            "QTextEdit { padding: 10px; border: none; background: #ffffff; }"
        )
        self.tabs.addTab(self.txt_raw_html, "Raw HTML")

        self.txt_raw_text = QTextEdit()
        self.txt_raw_text.setReadOnly(True)
        self.txt_raw_text.setPlaceholderText(
            "Văn bản thô trích xuất từ PDF (debug)"
        )
        self.txt_raw_text.setStyleSheet(
            "QTextEdit { padding: 10px; border: none; background: #ffffff; }"
        )
        self.tabs.addTab(self.txt_raw_text, "Raw Text")

        # === Tab Lich gui (Scheduler) ===
        self.scheduler_tab = QWidget()
        sched_lay = QVBoxLayout(self.scheduler_tab)
        sched_lay.setContentsMargins(12, 12, 12, 12)
        sched_lay.setSpacing(10)

        # Form grid
        form = QGridLayout()
        form.setSpacing(8)

        self.chk_sched_enabled = QCheckBox("Bật gửi tin chào ngày hàng ngày")
        self.chk_sched_enabled.setChecked(False)
        form.addWidget(self.chk_sched_enabled, 0, 0, 1, 2)

        form.addWidget(QLabel("Giờ gửi (HH:MM):"), 1, 0)
        self.time_sched = QTimeEdit()
        self.time_sched.setDisplayFormat("HH:mm")
        self.time_sched.setTime(time(6, 30))
        form.addWidget(self.time_sched, 1, 1)

        form.addWidget(QLabel("Chat ID đích:"), 2, 0)
        self.edit_sched_chat_id = QLineEdit()
        self.edit_sched_chat_id.setPlaceholderText(
            "Nhập Chat ID nhóm (số), ví dụ: -1001234567890"
        )
        form.addWidget(self.edit_sched_chat_id, 2, 1)

        self.btn_sched_test = QPushButton("Gửi thử ngay")
        self.btn_sched_test.clicked.connect(self._send_sched_test_now)
        self.btn_sched_test.setMinimumWidth(110)
        form.addWidget(self.btn_sched_test, 2, 2)

        self.chk_sched_catchup = QCheckBox(
            "Gửi bù trong ngày nếu mở máy sau giờ hẹn"
        )
        self.chk_sched_catchup.setChecked(True)
        form.addWidget(self.chk_sched_catchup, 3, 0, 1, 2)

        sched_lay.addLayout(form)

        self.lbl_sched_status = QLabel("")
        self.lbl_sched_status.setStyleSheet(
            "color: #757575; font-size: 12px;"
        )
        sched_lay.addWidget(self.lbl_sched_status)

        sched_lay.addStretch(1)

        self.btn_sched_save = QPushButton("Lưu cấu hình")
        self.btn_sched_save.clicked.connect(self._save_sched_config)
        self.btn_sched_save.setMinimumWidth(120)
        sched_lay.addWidget(self.btn_sched_save, 0, Qt.AlignmentFlag.AlignLeft)

        self.tabs.addTab(self.scheduler_tab, "Lịch gửi")

        # === Tab Cài đặt Log ===
        self.log_tab = QWidget()
        log_lay = QVBoxLayout(self.log_tab)
        log_lay.setContentsMargins(12, 12, 12, 12)
        log_lay.setSpacing(10)

        log_form = QGridLayout()
        log_form.setSpacing(8)

        self.chk_log_enabled = QCheckBox("Bật ghi log đơn hàng đã gửi Telegram")
        self.chk_log_enabled.setChecked(
            bool(self.config.get("order_log_enabled", True))
        )
        log_form.addWidget(self.chk_log_enabled, 0, 0, 1, 3)

        log_form.addWidget(QLabel("Thư mục lưu log:"), 1, 0)
        self.edit_log_dir = QLineEdit()
        self.edit_log_dir.setText(
            str(self.config.get("order_log_dir", "")) or str(DEFAULT_LOG_DIR)
        )
        self.edit_log_dir.setPlaceholderText(
            "Để trống để dùng thư mục mặc định: logs/orders"
        )
        log_form.addWidget(self.edit_log_dir, 1, 1)

        self.btn_select_log_dir = QPushButton("Chọn thư mục…")
        self.btn_select_log_dir.clicked.connect(self._select_log_dir)
        self.btn_select_log_dir.setMinimumWidth(120)
        log_form.addWidget(self.btn_select_log_dir, 1, 2)

        self.btn_open_log_dir = QPushButton("Mở thư mục log")
        self.btn_open_log_dir.clicked.connect(self._open_log_dir)
        self.btn_open_log_dir.setMinimumWidth(120)
        log_form.addWidget(self.btn_open_log_dir, 2, 2)

        log_lay.addLayout(log_form)

        self.lbl_log_status = QLabel("")
        self.lbl_log_status.setStyleSheet(
            "color: #757575; font-size: 12px;"
        )
        log_lay.addWidget(self.lbl_log_status)

        log_lay.addStretch(1)

        self.btn_log_save = QPushButton("Lưu cấu hình log")
        self.btn_log_save.clicked.connect(self._save_log_config)
        self.btn_log_save.setMinimumWidth(140)
        log_lay.addWidget(self.btn_log_save, 0, Qt.AlignmentFlag.AlignLeft)

        self.tabs.addTab(self.log_tab, "Cài đặt Log")

        layout.addWidget(self.tabs, stretch=1)

        # Nut hanh dong (thang hang, can chinh thang hang)
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 4, 0, 0)
        btn_row.setSpacing(10)

        self.btn_copy_html = QPushButton("Copy HTML")
        self.btn_copy_html.clicked.connect(self._copy_html)
        self.btn_copy_html.setMinimumWidth(100)

        self.btn_export = QPushButton("Xuất CSV/JSON…")
        self.btn_export.clicked.connect(self._export_summary)
        self.btn_export.setMinimumWidth(130)

        btn_row.addWidget(self.btn_copy_html)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_export)
        layout.addLayout(btn_row)

        return container

    def _build_console(self) -> QWidget:
        """Ngan log thu golin o day: mac dinh an, chi hien dong tom tat."""
        container = QFrame()
        container.setObjectName("consoleFrame")
        container.setStyleSheet(
            "QFrame#consoleFrame { border-top: 1px solid #e0e0e0; background: #f5f5f5; }"
        )
        layout = QVBoxLayout(container)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)

        # Header collapsible + nut dieu khien
        header = QHBoxLayout()
        header.setSpacing(8)

        self.btn_console_toggle = QToolButton()
        self.btn_console_toggle.setCheckable(True)
        self.btn_console_toggle.setChecked(False)  # Mac dinh: thu golin
        self.btn_console_toggle.setText("▶ Nhật ký hệ thống (Console Logs)")
        self.btn_console_toggle.setToolTip("Thu golin/mo rong nhat ky")
        self.btn_console_toggle.clicked.connect(self._toggle_console)
        header.addWidget(self.btn_console_toggle)

        self.btn_console_detail = QPushButton("Xem chi tiết")
        self.btn_console_detail.setEnabled(False)
        self.btn_console_detail.setVisible(False)
        self.btn_console_detail.setMinimumWidth(90)
        self.btn_console_detail.clicked.connect(self._show_console_detail)
        header.addWidget(self.btn_console_detail)

        self.btn_console_clear = QPushButton("Xóa")
        self.btn_console_clear.setMinimumWidth(60)
        self.btn_console_clear.clicked.connect(self._clear_console)
        header.addWidget(self.btn_console_clear)

        header.addStretch(1)
        layout.addLayout(header)

        self.txt_console = QTextEdit()
        self.txt_console.setReadOnly(True)
        self.txt_console.setMaximumHeight(160)
        self.txt_console.setPlaceholderText("Nhat ky se hien thi o day…")
        self.txt_console.setStyleSheet(
            "background: #1e1e1e; color: #d4d4d4; font-family: 'Consolas', 'Monospace'; font-size: 11px;"
        )
        self.txt_console.setVisible(False)  # Mac dinh an (thu golin)
        layout.addWidget(self.txt_console)

        return container

    # ------------------------------------------------------------------
    # Console log: tom tat ngan gon, mask token, xem chi tiet traceback
    # ------------------------------------------------------------------
    def _append_log(self, line: str) -> None:
        """Them dong log vao console (tom tat, mask token)."""
        config_token = self.config.get("telegram_bot_token", "") or ""
        line = mask_secrets(line, config_token)

        is_traceback = ("Traceback" in line) or line.count("\n") > 1
        if is_traceback:
            full = line.strip()
            self._tracebacks.append(full)
            first = full.splitlines()[0] if full else "Loi"
            short = first[:140]
            display = f"[{_now_str()}] Loi: {short}  (bam 'Xem chi tiet' de xem duoi day)"
            self.btn_console_detail.setEnabled(True)
            self.btn_console_detail.setVisible(True)
        else:
            # Chi hien thi tom tat ngan gon, cat neu qua dai
            single = " ".join(line.split())
            if len(single) > 160:
                single = single[:157] + "..."
            display = f"[{_now_str()}] {single}"

        self.txt_console.append(display)
        self.txt_console.moveCursor(QTextCursor.End)

    def _clear_console(self) -> None:
        self.txt_console.clear()
        self._tracebacks.clear()
        self.btn_console_detail.setEnabled(False)
        self.btn_console_detail.setVisible(False)

    def _show_console_detail(self) -> None:
        if not self._tracebacks:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Chi tiet loi (da mat token)")
        dlg.setMinimumSize(700, 400)
        lay = QVBoxLayout(dlg)
        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText("\n".join(self._tracebacks))
        txt.setStyleSheet(
            "background: #1e1e1e; color: #d4d4d4; font-family: 'Consolas', 'Monospace'; font-size: 11px;"
        )
        lay.addWidget(txt, stretch=1)
        btns = QHBoxLayout()
        btn_copy = QPushButton("Copy")
        btn_copy.clicked.connect(
            lambda: QApplication.clipboard().setText("\n".join(self._tracebacks))
        )
        btn_close = QPushButton("Dong")
        btn_close.clicked.connect(dlg.accept)
        btns.addStretch(1)
        btns.addWidget(btn_copy)
        btns.addWidget(btn_close)
        lay.addLayout(btns)
        dlg.exec()

    def _toggle_console(self) -> None:
        self._console_expanded = self.btn_console_toggle.isChecked()
        self.txt_console.setVisible(self._console_expanded)
        self.btn_console_toggle.setText(
            "▼ Nhật ký hệ thống (Console Logs)"
            if self._console_expanded
            else "▶ Nhật ký hệ thống (Console Logs)"
        )

    # ------------------------------------------------------------------
    # Keo tha
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self._drop_event(event)

    def _drop_event(self, event) -> None:
        urls = event.mimeData().urls()
        paths = [u.toLocalFile() for u in urls if u.toLocalFile().lower().endswith(".pdf")]
        if paths:
            self._process_files(paths)
        event.acceptProposedAction()

    # ------------------------------------------------------------------
    # Chon file / xu ly
    # ------------------------------------------------------------------
    def _select_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Chon file PDF", str(APP_ROOT), "PDF Files (*.pdf)"
        )
        if files:
            self._process_files(files)

    def _process_files(self, file_paths: list[str]) -> None:
        existing = {r.file_path for r in self._results}
        new_paths = [p for p in file_paths if p not in existing]
        if not new_paths:
            return

        self.lbl_status.setText(f"Dang xu ly {len(new_paths)} file…")
        self.btn_select.setEnabled(False)
        self.btn_clear.setEnabled(False)

        for p in new_paths:
            worker = PdfParseWorker(p, self)
            self._workers.append(worker)
            worker.result_ready.connect(self._on_parse_result)
            worker.error_occurred.connect(self._on_parse_error)
            worker.finished.connect(lambda w=worker: self._on_worker_finished(w))
            worker.start()

    # ------------------------------------------------------------------
    # Ket qua parse
    # ------------------------------------------------------------------
    @Slot(object)
    def _on_parse_result(self, result: ParseResult) -> None:
        self._results.append(result)
        self._add_list_item(result)
        self._refresh_summary()
        self.lbl_status.setText(f"Da xu ly {len(self._results)} file")
        self.btn_select.setEnabled(True)
        self.btn_clear.setEnabled(True)
        self.btn_send.setEnabled(len(self._results) > 0)

        if self._selected_result is None:
            self.list_files.setCurrentCell(0, 0)

    @Slot(str, str)
    def _on_parse_error(self, file_path: str, error_message: str) -> None:
        file_name = os.path.basename(file_path)
        self.lbl_status.setText(f"Loi xu ly {file_name}")
        # Log tom sat (mask token) thay thanh hop thoat canh bao nhieu van de
        self._append_log(
            f"Loi parse PDF: {file_name} — {error_message.strip().splitlines()[0] if error_message else ''}"
        )
        QMessageBox.warning(self, "Loi parse PDF", f"File: {file_name}\n\n{error_message}")
        self.btn_select.setEnabled(True)
        self.btn_clear.setEnabled(True)

    def _on_worker_finished(self, worker: QThread) -> None:
        if worker in self._workers:
            self._workers.remove(worker)

    def _add_list_item(self, result: ParseResult) -> None:
        row = self.list_files.rowCount()
        self.list_files.insertRow(row)

        # Ten file
        item_name = QTableWidgetItem(result.file_name)
        item_name.setData(Qt.ItemDataRole.UserRole, result.file_path)
        self.list_files.setItem(row, 0, item_name)

        # Phan loai (badge mau)
        source_label = result.source_label
        item_source = QTableWidgetItem(source_label)
        if result.source == "tiktok_shop":
            item_source.setBackground(QColor("#e8f5e9"))
            item_source.setForeground(QColor("#1b5e20"))
        elif result.source == "shopee_spx":
            item_source.setBackground(QColor("#fff3e0"))
            item_source.setForeground(QColor("#e65100"))
        else:
            item_source.setBackground(QColor("#ffebee"))
            item_source.setForeground(QColor("#c62828"))
        self.list_files.setItem(row, 1, item_source)

        # Ngay
        item_date = QTableWidgetItem(result.order_date or "—")
        item_date.setTextAlignment(Qt.AlignCenter)
        self.list_files.setItem(row, 2, item_date)

        # So san pham
        item_qty = QTableWidgetItem(str(result.num_products))
        item_qty.setTextAlignment(Qt.AlignCenter)
        self.list_files.setItem(row, 3, item_qty)

        # Trang thai
        item_status = QTableWidgetItem("Cho gui")
        item_status.setTextAlignment(Qt.AlignCenter)
        item_status.setBackground(QColor("#fffde7"))
        item_status.setForeground(QColor("#f57f17"))
        self.list_files.setItem(row, 4, item_status)

        self.list_files.resizeRowToContents(row)

    def _refresh_summary(self) -> None:
        total = len(self._results)
        processed = len(self._results)
        sent = sum(1 for r in self._results if r.html_message)
        self.lbl_queue_summary.setText(
            f"Tong cong: {total} | Da xu ly: {processed} | Da gui: {sent}"
        )

    # ------------------------------------------------------------------
    # Chon file trong danh sach
    # ------------------------------------------------------------------
    def _on_item_changed(self) -> None:
        rows = self.list_files.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        item_name = self.list_files.item(row, 0)
        if item_name is None:
            return
        file_path = item_name.data(Qt.ItemDataRole.UserRole)
        result = self._find_result(file_path)
        if result is None:
            return
        self._selected_result = result
        self._fill_tabs(result)

        # Cap nhat trang thai item
        for r in range(self.list_files.rowCount()):
            it = self.list_files.item(r, 4)
            if it:
                it.setText("Da gui" if r == row else "Cho gui")
                it.setBackground(
                    QColor("#c8e6c9") if r == row else QColor("#fffde7")
                )
                it.setForeground(
                    QColor("#2e7d32") if r == row else QColor("#f57f17")
                )

    def _find_result(self, file_path: str) -> Optional[ParseResult]:
        for r in self._results:
            if r.file_path == file_path:
                return r
        return None

    def _fill_tabs(self, result: ParseResult) -> None:
        self.txt_preview.setPlainText(result.html_message)
        self.txt_raw_html.setPlainText(result.html_message)
        self.txt_raw_text.setPlainText(result.raw_text)

    # ------------------------------------------------------------------
    # Xoa / xuat / gui
    # ------------------------------------------------------------------
    def _clear_list(self) -> None:
        self._results.clear()
        self.list_files.setRowCount(0)
        self.txt_preview.clear()
        self.txt_raw_html.clear()
        self.txt_raw_text.clear()
        self._selected_result = None
        self.btn_send.setEnabled(False)
        self.lbl_status.setText("San sang")
        self._refresh_summary()

    def _copy_html(self) -> None:
        if self._selected_result is None:
            return
        clipboard = QApplication.clipboard()
        clipboard.setText(self._selected_result.html_message)
        self.lbl_status.setText("Da copy HTML vao clipboard")
        QTimer.singleShot(1500, lambda: self.lbl_status.setText("San sang"))

    def _export_summary(self) -> None:
        if not self._results:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Xuat bang tom tat", str(APP_ROOT / "summary.csv"),
            "CSV Files (*.csv);;JSON Files (*.json)"
        )
        if not path:
            return
        try:
            if path.lower().endswith(".json"):
                data = [
                    {
                        "file_name": r.file_name,
                        "file_path": r.file_path,
                        "source": r.source,
                        "source_label": r.source_label,
                        "order_date": r.order_date,
                        "num_products": r.num_products,
                        "rows": r.rows,
                        "html_message": r.html_message,
                    }
                    for r in self._results
                ]
                with open(path, "w", encoding="utf-8-sig") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            else:
                with open(path, "w", encoding="utf-8-sig", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(
                        ["File", "Phan loai", "Ngay", "So san pham", "SKU/Q'ty"]
                    )
                    for r in self._results:
                        sku = ""
                        qty = ""
                        if r.rows:
                            sku = r.rows[0].get("sku", "")
                            qty = r.rows[0].get("qty", "")
                        writer.writerow(
                            [r.file_name, r.source_label, r.order_date,
                             r.num_products, f"{sku} / {qty}"]
                        )
            self.lbl_status.setText(f"Da xuat: {os.path.basename(path)}")
            QTimer.singleShot(2000, lambda: self.lbl_status.setText("San sang"))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Loi xuat file", str(exc))

    def _send_to_telegram(self) -> None:
        if not self.config.is_configured:
            QMessageBox.warning(
                self, "Chua cau hinh",
                "Vui long nhap Telegram Bot Token va Chat ID trong bang cau hinh "
                "(nut Cai dat Bot hoac chinh sua file config.json)."
            )
            return
        if not self._selected_result:
            return

        token = self.config.get("telegram_bot_token", "")
        chat_id = self.config.get("telegram_chat_id", "")
        if self.dry_run:
            logger.info(
                "OrderLogger: bo qua ghi log (ly do: dry_run bat), file=%s",
                self._selected_result.file_name,
            )
            QMessageBox.information(
                self, "Che do thu (dry_run)",
                f"Day la che do thu, khong gui thuc len Telegram.\n\n"
                f"Noi dung se gui (neu bat thuc):\n\n"
                f"{self._selected_result.html_message}"
            )
            return

        confirm = QMessageBox.question(
            self, "Xac nhan gui thuc",
            f"Ban co chac muon gui tin nhan nay len Telegram?\n\n"
            f"File: {self._selected_result.file_name}\n"
            f"Chat ID: {chat_id}\n\n"
            f"Noi dung:\n{self._selected_result.html_message[:300]}…",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return

        try:
            import requests

            url = f"https://api.telegram.org/bot{token}/sendMessage"
            payload = {
                "chat_id": chat_id,
                "text": (
                    f"📄 Tom tat tep: <b>{html.escape(self._selected_result.file_name)}</b>\n"
                    f"🏷 Phan loai don:  <b>{html.escape(self._selected_result.source_label)}</b>\n\n"
                    f"{self._selected_result.html_message}"
                ),
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            resp = requests.post(url, json=payload, timeout=15)
            if resp.status_code == 200:
                QMessageBox.information(self, "Gui thanh cong", "Da gui tin nhan len Telegram.")
                self.lbl_status.setText("Da gui thu len Telegram")
                self._refresh_summary()
                # Luu log don hang neu co cai dat bat
                log_ok = self.order_logger.log_order(self._selected_result)
                if not log_ok:
                    self.lbl_status.setText("Gui thanh cong, khong ghi duoc log don hang")
                    QTimer.singleShot(3000, lambda: self.lbl_status.setText("San sang"))
            else:
                logger.warning(
                    "OrderLogger: bo qua ghi log (ly do: gui Telegram that bai, status=%s), file=%s",
                    resp.status_code,
                    self._selected_result.file_name,
                )
                QMessageBox.warning(
                    self, "Gui that bai",
                    f"Telegram tra ve loi {resp.status_code}: {resp.text[:200]}"
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "OrderLogger: bo qua ghi log (ly do: exception gui Telegram: %s), file=%s",
                exc,
                self._selected_result.file_name,
            )
            QMessageBox.critical(self, "Loi gui", str(exc))

    # ------------------------------------------------------------------
    # Lich hen gui tin chao ngay hang ngay
    # ------------------------------------------------------------------
    def _load_sched_state_to_ui(self) -> None:
        """Nap trang thai hen gio tu bot_state.json len UI."""
        self.chk_sched_enabled.setChecked(
            bool(self.sched_state.get("daily_greeting_enabled", False))
        )
        t_str = str(self.sched_state.get("daily_greeting_time", "06:30"))
        try:
            parts = t_str.split(":")
            self.time_sched.setTime(time(int(parts[0]), int(parts[1])))
        except Exception:
            self.time_sched.setTime(time(6, 30))
        self.edit_sched_chat_id.setText(
            str(self.sched_state.get("daily_greeting_target_chat_id", ""))
        )
        self.chk_sched_catchup.setChecked(
            bool(self.sched_state.get("daily_greeting_catchup", True))
        )
        last = str(self.sched_state.get("last_daily_greeting_date", ""))
        if last:
            self.lbl_sched_status.setText(
                f"Lan gui cuoi: {last}"
            )
        else:
            self.lbl_sched_status.setText("Chua gui lan nao")

    def _save_sched_config(self) -> None:
        """Luu cau hinh hen gio vao config/bot_state.json."""
        self.sched_state.set(
            "daily_greeting_enabled", self.chk_sched_enabled.isChecked()
        )
        t = self.time_sched.time()
        self.sched_state.set(
            "daily_greeting_time", f"{t.hour():02d}:{t.minute():02d}"
        )
        self.sched_state.set(
            "daily_greeting_target_chat_id",
            self.edit_sched_chat_id.text().strip(),
        )
        self.sched_state.set(
            "daily_greeting_catchup", self.chk_sched_catchup.isChecked()
        )
        self.sched_state.save()
        self.lbl_sched_status.setText("Da luu cau hinh hen gio")
        self.lbl_status.setText("Da luu cau hinh hen gio")
        from PySide6.QtCore import QTimer

        QTimer.singleShot(2000, lambda: self.lbl_status.setText("San sang"))
        QTimer.singleShot(2000, lambda: self.lbl_sched_status.setText(""))

    def _send_sched_test_now(self) -> None:
        """Gui tin chao ngay lap tuc den Chat ID dich (de test)."""
        target = self.edit_sched_chat_id.text().strip()
        if not target:
            QMessageBox.warning(
                self, "Chua co Chat ID",
                "Vui long nhap Chat ID nhom/supergroup dich."
            )
            return
        token = self.config.get("telegram_bot_token", "")
        if not token:
            QMessageBox.warning(
                self, "Chua cau hinh token",
                "Vui long nhap Telegram Bot Token trong bang cau hinh."
            )
            return
        try:
            import requests

            today = datetime.now().strftime("%d/%m/%Y")
            message = f"---------------------\n{today}\n---------------------"
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            payload = {
                "chat_id": target,
                "text": message,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            resp = requests.post(url, json=payload, timeout=15)
            if resp.status_code == 200:
                QMessageBox.information(
                    self, "Gui thanh cong", "Da gui tin chao thuc te len Telegram."
                )
                self.lbl_sched_status.setText("Da gui tin chao thuc te")
            else:
                QMessageBox.warning(
                    self, "Gui that bai",
                    f"Telegram tra ve loi {resp.status_code}: {resp.text[:200]}"
                )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Loi gui", str(exc))

    # ------------------------------------------------------------------
    # Cài đặt Log đơn hàng
    # ------------------------------------------------------------------
    def _select_log_dir(self) -> None:
        """Chọn thư mục lưu log đơn hàng."""
        from PySide6.QtWidgets import QFileDialog

        current = self.edit_log_dir.text().strip()
        start_dir = current if current else str(DEFAULT_LOG_DIR)
        folder = QFileDialog.getExistingDirectory(
            self, "Chọn thư mục lưu log", start_dir
        )
        if folder:
            self.edit_log_dir.setText(folder)

    def _open_log_dir(self) -> None:
        """Mở thư mục log trong Explorer."""
        import subprocess

        folder = self.edit_log_dir.text().strip() or str(DEFAULT_LOG_DIR)
        p = Path(folder)
        if not p.is_absolute():
            p = APP_ROOT / p
        if p.exists():
            subprocess.Popen(f'explorer "{p}"', shell=True)
            self.lbl_log_status.setText(f"Đã mở: {p}")
        else:
            self.lbl_log_status.setText(f"Thư mục chưa tồn tại: {p}")

    def _save_log_config(self) -> None:
        """Lưu cấu hình log đơn hàng vào config.json."""
        self.config.set(
            "order_log_enabled", self.chk_log_enabled.isChecked()
        )
        log_dir = self.edit_log_dir.text().strip()
        self.config.set("order_log_dir", log_dir)
        self.config.save()

        # Cập nhật lại order_logger
        self.order_logger._load_settings()

        self.lbl_log_status.setText("Đã lưu cấu hình log")
        self.lbl_status.setText("Đã lưu cấu hình log")
        from PySide6.QtCore import QTimer

        QTimer.singleShot(2000, lambda: self.lbl_status.setText("San sang"))
        QTimer.singleShot(2000, lambda: self.lbl_log_status.setText(""))

    # ------------------------------------------------------------------
    # Bot runner
    # ------------------------------------------------------------------
    def _init_bot_runner(self) -> None:
        """Khoi tao BotRunner va ket noi signals."""
        self.bot_runner = BotRunner(self.config, self)
        self.bot_runner.status_changed.connect(self._on_bot_status_changed)
        self.bot_runner.log_line.connect(self._on_bot_log_line)
        self.bot_runner.started.connect(self._on_bot_started)
        self.bot_runner.stopped.connect(self._on_bot_stopped)

        if self.config.is_configured:
            self.bot_runner.start()

    def _start_bot(self) -> None:
        if self.bot_runner:
            self.bot_runner.start()

    def _stop_bot(self) -> None:
        if self.bot_runner:
            self.bot_runner.stop()

    def _restart_bot(self) -> None:
        if self.bot_runner:
            self.bot_runner.restart()

    def _toggle_bot(self) -> None:
        if not self.bot_runner:
            return
        if self.bot_runner.is_running():
            self._stopping = True
            self.btn_bot_toggle.setEnabled(False)
            self.lbl_status.setText("Bot: dang ngung…")
            self.bot_runner.stop()
            # Mo khoa nut sau khi stop xong (status_changed "stopped"/"error" se bao day)
            QTimer.singleShot(1000, self._ensure_toggle_enabled)
        else:
            self.bot_runner.start()

    def _ensure_toggle_enabled(self) -> None:
        """Dam bao nut Tat/Bat Bot luon duoc mo khoa sau khoang thoi gian ngung."""
        if not self._stopping and self.bot_runner:
            self.btn_bot_toggle.setEnabled(True)
        self._stopping = False

    def _set_running_ui(self, pid: Optional[int]) -> None:
        """Cap nhat dong bo CẢ badge Bot va dong trang thai phu khi bot dang chay."""
        pid_text = f" (PID {pid})" if pid else ""
        self.lbl_bot_status.setText(f"🟢 Bot: Đang chạy{pid_text}")
        self.lbl_bot_status.setStyleSheet(
            "color: #2e7d32; font-size: 12px; font-weight: bold;"
        )
        self.lbl_status.setText(f"Bot: Đang chạy{pid_text}")
        self.btn_bot_toggle.setText("Tắt Bot")
        self.btn_bot_toggle.setChecked(True)
        self.btn_bot_toggle.setEnabled(True)
        self.btn_bot_restart.setEnabled(True)
        if self.tray:
            self.tray.set_bot_status("running")

    def _set_stopped_ui(self) -> None:
        """Cap nhat dong bo CẢ badge Bot va dong trang thai phu khi bot da dung/loi."""
        self.lbl_bot_status.setText("⚫ Bot: Đã dừng")
        self.lbl_bot_status.setStyleSheet(
            "color: #9e9e9e; font-size: 12px; font-weight: bold;"
        )
        self.lbl_status.setText("Bot: Đã dừng")
        self.btn_bot_toggle.setText("Bật Bot")
        self.btn_bot_toggle.setChecked(False)
        self.btn_bot_toggle.setEnabled(True)
        self.btn_bot_restart.setEnabled(False)
        if self.tray:
            self.tray.set_bot_status("stopped")

    def _set_error_ui(self) -> None:
        """Cap nhat dong bo CẢ badge Bot va dong trang thai phu khi bot loi."""
        self.lbl_bot_status.setText("🔴 Bot: Lỗi")
        self.lbl_bot_status.setStyleSheet(
            "color: #c62828; font-size: 12px; font-weight: bold;"
        )
        self.lbl_status.setText("Bot: Lỗi")
        self.btn_bot_toggle.setText("Bật Bot")
        self.btn_bot_toggle.setChecked(False)
        self.btn_bot_toggle.setEnabled(True)
        self.btn_bot_restart.setEnabled(False)
        if self.tray:
            self.tray.set_bot_status("error")

    def _on_bot_status_changed(self, status: str) -> None:
        if status == "running":
            self._set_running_ui(self.bot_runner.current_pid() if self.bot_runner else None)
        elif status == "stopped":
            self._set_stopped_ui()
        elif status == "error":
            # Chi hien thi "Bot: Loi" neu tien trinh bot thuc su khong con song.
            # Neu bot van song (PID con hoac lockfile con hoat dong), giu lai
            # badge "Bot: Dang chay" de tranh bao loi sai sau khi nhan/phan hoi PDF.
            if self.bot_runner and self.bot_runner.is_running():
                self._set_running_ui(self.bot_runner.current_pid())
            else:
                self._set_error_ui()

    def _on_bot_log_line(self, line: str) -> None:
        # Them vao console log (khong in token). Log loi/bao cao khong
        # thay doi trang thai song cua tien trinh bot chi _on_bot_status_changed
        # duoc phep dieu khien badge, tranh bao "Bot: Loi" sai khi bot van song.
        self._append_log(line)
        low = line.lower()
        if "khoi dong" in low and self.bot_runner:
            # Xac nhan qua log: cap nhat dong bo PID neu chua co
            self._set_running_ui(self.bot_runner.current_pid())
        elif "da dung" in low:
            self._set_stopped_ui()

    def _on_bot_started(self) -> None:
        if self.bot_runner:
            self._set_running_ui(self.bot_runner.current_pid())

    def _on_bot_stopped(self) -> None:
        self._ensure_toggle_enabled()

    # ------------------------------------------------------------------
    # Cau hinh / Autostart / Tray
    # ------------------------------------------------------------------
    def _on_dry_run_changed(self, state: int) -> None:
        self.dry_run = state == Qt.CheckState.Checked
        self.config.set("dry_run", self.dry_run)
        self.config.save()
        self.lbl_status.setText(
            "Che do thu (dry_run) da bat" if self.dry_run else "Che do thu da tat"
        )
        QTimer.singleShot(1500, lambda: self.lbl_status.setText("San sang"))

    def _open_settings_dialog(self) -> None:
        """Mo dialog cai dat Bot Telegram, reload trang thai sau khi luu."""
        dlg = BotSettingsDialog(self.config, self)
        if dlg.exec() == QDialog.Accepted:
            self.dry_run = bool(self.config.get("dry_run", DRY_RUN_DEFAULT))
            self.chk_dry_run.setChecked(self.dry_run)
            configured = self.config.is_configured
            self._update_config_badge(configured)
            self.lbl_status.setText(
                "Da luu cau hinh Bot" if configured else "Da luu (chua du token/chat_id)"
            )
            QTimer.singleShot(2000, lambda: self.lbl_status.setText("San sang"))

    def _update_config_badge(self, configured: bool) -> None:
        if configured:
            self.lbl_config_badge.setText("Config: OK")
            self.lbl_config_badge.setStyleSheet(
                "color: #2e7d32; font-size: 12px; font-weight: bold;"
            )
        else:
            self.lbl_config_badge.setText("Config: Thieu")
            self.lbl_config_badge.setStyleSheet(
                "color: #c62828; font-size: 12px; font-weight: bold;"
            )

    def _refresh_ui_state(self) -> None:
        configured = self.config.is_configured
        self._update_config_badge(configured)
        self.btn_send.setEnabled(bool(self._results) and configured)

    def _refresh_autostart_checkbox(self) -> None:
        pass

    def _on_autostart_toggled(self, checked: bool) -> None:
        self.config.set("autostart", checked)
        self.config.save()
        self.tray.set_autostart_checked(checked)
        self.lbl_status.setText(
            "Tu dong khoi dong cung Windows: BAT" if checked else "Tu dong khoi dong: TAT"
        )
        QTimer.singleShot(2000, lambda: self.lbl_status.setText("San sang"))

    def _show_config_status(self) -> None:
        configured = self.config.is_configured
        token = self.config.get("telegram_bot_token", "")
        chat_id = self.config.get("telegram_chat_id", "")
        masked = (token[:4] + "…" + token[-4:]) if token else "chua co"
        QMessageBox.information(
            self, "Trang thai cau hinh",
            f"Cau hinh Telegram: {'Da co' if configured else 'Chua co'}\n"
            f"Token: {masked}\n"
            f"Chat ID: {chat_id or 'chua co'}\n"
            f"Che do thu: {'Bat' if self.dry_run else 'Tat'}\n"
            f"Tu dong khoi dong: {'Bat' if self.config.get('autostart') else 'Tat'}"
        )

    def _apply_window_size(self) -> None:
        w = self.config.get("window_width", 1000)
        h = self.config.get("window_height", 700)
        self.resize(w, h)

    def hide_to_tray(self) -> None:
        self.hide()
        self.tray.show_message(
            APP_TITLE, "Ung dung dang chay o khu vung thong bao (System Tray)"
        )

    def show_normal(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _hard_exit(self) -> None:
        if self.bot_runner and self.bot_runner.is_running():
            self.bot_runner.stop()
        if self._worker and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(1000)
        _release_single_instance()
        QApplication.instance().quit()

    def closeEvent(self, event) -> None:
        self.config.set("window_width", self.width())
        self.config.set("window_height", self.height())
        self.config.save()
        event.ignore()
        self.hide_to_tray()


def main() -> int:
    """Diem vào chinh cho ung dung desktop."""
    # Guard chay duy nhat 1 instance GUI (tranh mo nhieu pythonw.exe)
    if not _try_acquire_single_instance():
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setWindowIcon(QIcon(str(APP_ICON_PATH)))
    app.setQuitOnLastWindowClosed(False)

    minimized = "--minimized" in sys.argv
    no_bot = "--no-bot" in sys.argv

    window = DesktopApp(minimized=minimized, no_bot=no_bot)
    if not minimized:
        window.show()

    try:
        return app.exec()
    finally:
        _release_single_instance()


if __name__ == "__main__":
    sys.exit(main())
