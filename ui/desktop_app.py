"""Ứng dụng desktop PySide6 vận hành và kiểm thử bot đọc PDF.

Thiết kế 3 vùng:
  1. Thanh trên (Top Bar): tiêu đề + badge Config + trạng thái/diều khiển Bot +
     nút Cài đặt Bot + checkbox dry_run + nút Gửi thử.
  2. Vùng chính (QSplitter 2 cột): trái = hàng đợi PDF (kéo-thả, bảng item),
     phải = 3 tab Preview / Raw HTML / Raw Text + Copy HTML / Xuất CSV/JSON.
  3. Ngăn Log thu gọn ở đáy (Collapsible Console).

Không sửa core parser/ROI/đa trang/regex/format HTML Telegram.
Không in/log/hiển thị/lưu plaintext token/secret.
"""

from __future__ import annotations

import csv
import html
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Optional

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
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

# Thêm thư mục gốc của app vào sys.path để import bot.*. khi chạy từ ui/
APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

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
from ui.config_manager import AppConfig
from ui.tray_manager import TrayManager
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
        self.chk_autostart_bot.setChecked(True)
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


class DesktopApp(QMainWindow):
    """Cửa sổ chính ứng dụng desktop - thiết kế 3 vùng."""

    _parse_result = Signal(object)
    _parse_error = Signal(str, str)

    def __init__(self, parent=None, minimized: bool = False, no_bot: bool = False):
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(QSize(1000, 700))
        self.resize(1200, 800)

        # Cấu hình
        self.config = AppConfig()
        self.dry_run = self.config.get("dry_run", DRY_RUN_DEFAULT)
        self.no_bot = no_bot

        # Trạng thái
        self._results: list[ParseResult] = []
        self._workers: list[QThread] = []
        self._selected_result: Optional[ParseResult] = None
        self._worker: Optional[QThread] = None
        self.bot_runner: Optional[BotRunner] = None
        self._console_expanded = True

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

        # === VÙNG 1: THANH TRÊN ===
        root.addWidget(self._build_top_bar())

        # === VÙNG 2: CHÍNH (QSplitter 2 cột) ===
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_queue_column())
        splitter.addWidget(self._build_preview_column())
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter, stretch=1)

        # === VÙNG 3: NGẮN LOG ĐÁY (Collapsible) ===
        root.addWidget(self._build_console())

    def _build_top_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setStyleSheet(
            "QFrame#topBar { background: #ffffff; border-bottom: 1px solid #e0e0e0; }"
        )
        bar.setFixedHeight(64)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(12)

        # Tiêu đề app
        title = QLabel("🤖 Bot Telegram Auto Read PDF")
        title.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #212121;"
        )
        layout.addWidget(title)

        # Badge config
        self.lbl_config_badge = QLabel("Config: Thiếu")
        self.lbl_config_badge.setStyleSheet(
            "color: #c62828; font-size: 12px; font-weight: bold;"
        )
        layout.addWidget(self.lbl_config_badge)

        layout.addSpacing(8)
        layout.addWidget(self._make_separator())

        # Trạng thái Bot + điều khiển
        self.btn_bot_toggle = QPushButton("Bật Bot")
        self.btn_bot_toggle.setObjectName("botToggle")
        self.btn_bot_toggle.setCheckable(True)
        self.btn_bot_toggle.clicked.connect(self._toggle_bot)
        self.btn_bot_toggle.setEnabled(False)

        self.btn_bot_restart = QPushButton("Restart")
        self.btn_bot_restart.clicked.connect(self._restart_bot)
        self.btn_bot_restart.setEnabled(False)

        self.lbl_bot_status = QLabel("Bot: --")
        self.lbl_bot_status.setStyleSheet("color: #757575; font-size: 12px;")

        layout.addWidget(self.lbl_bot_status)
        layout.addWidget(self.btn_bot_toggle)
        layout.addWidget(self.btn_bot_restart)

        layout.addSpacing(8)
        layout.addWidget(self._make_separator())

        # Cài đặt Bot
        self.btn_settings = QPushButton("Cài đặt Bot (Ctrl+,)")
        self.btn_settings.setObjectName("settingsBtn")
        self.btn_settings.clicked.connect(self._open_settings_dialog)
        layout.addWidget(self.btn_settings)

        layout.addSpacing(8)
        layout.addWidget(self._make_separator())

        # Checkbox dry_run
        self.chk_dry_run = QCheckBox("Chế độ thử (dry_run) – không gửi thật")
        self.chk_dry_run.setChecked(self.dry_run)
        self.chk_dry_run.stateChanged.connect(self._on_dry_run_changed)
        layout.addWidget(self.chk_dry_run)

        layout.addSpacing(8)
        layout.addWidget(self._make_separator())

        # Nút gửi thử
        self.btn_send = QPushButton("Gửi thử lên Telegram")
        self.btn_send.setObjectName("sendBtn")
        self.btn_send.clicked.connect(self._send_to_telegram)
        self.btn_send.setEnabled(False)
        layout.addWidget(self.btn_send)

        layout.addStretch(1)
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

        # Thanh công cụ cột trái
        ctrl = QHBoxLayout()
        self.btn_select = QPushButton("+ Chọn file PDF…")
        self.btn_select.clicked.connect(self._select_files)
        self.btn_clear = QPushButton("Xóa danh sách")
        self.btn_clear.clicked.connect(self._clear_list)
        ctrl.addWidget(self.btn_select)
        ctrl.addWidget(self.btn_clear)
        ctrl.addStretch(1)
        layout.addLayout(ctrl)

        # Bảng hàng đợi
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

        # Dòng tổng kết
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

        self.txt_preview = QTextEdit()
        self.txt_preview.setReadOnly(True)
        self.txt_preview.setPlaceholderText(
            "Chọn 1 file để xem preview tin nhắn Telegram"
        )
        self.tabs.addTab(self.txt_preview, "Preview")

        self.txt_raw_html = QTextEdit()
        self.txt_raw_html.setReadOnly(True)
        self.txt_raw_html.setPlaceholderText(
            "Mã HTML gốc chuẩn bị gửi lên Telegram"
        )
        self.tabs.addTab(self.txt_raw_html, "Raw HTML")

        self.txt_raw_text = QTextEdit()
        self.txt_raw_text.setReadOnly(True)
        self.txt_raw_text.setPlaceholderText(
            "Văn bản thô trích xuất từ PDF (debug)"
        )
        self.tabs.addTab(self.txt_raw_text, "Raw Text")

        self.tabs.setEnabled(False)
        layout.addWidget(self.tabs, stretch=1)

        # Nút hành động
        btn_row = QHBoxLayout()
        self.btn_copy_html = QPushButton("Copy HTML")
        self.btn_copy_html.clicked.connect(self._copy_html)
        self.btn_export = QPushButton("Xuất CSV/JSON…")
        self.btn_export.clicked.connect(self._export_summary)
        btn_row.addWidget(self.btn_copy_html)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_export)
        layout.addLayout(btn_row)

        return container

    def _build_console(self) -> QWidget:
        """Ngăn log thu gọn ở đáy."""
        container = QFrame()
        container.setObjectName("consoleFrame")
        container.setStyleSheet(
            "QFrame#consoleFrame { border-top: 1px solid #e0e0e0; background: #f5f5f5; }"
        )
        layout = QVBoxLayout(container)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)

        # Header collapsible
        header = QHBoxLayout()
        self.btn_console_toggle = QToolButton()
        self.btn_console_toggle.setCheckable(True)
        self.btn_console_toggle.setChecked(True)
        self.btn_console_toggle.setText("▼ Nhật ký hệ thống (Console Logs)")
        self.btn_console_toggle.setToolTip("Thu gọn/mở rộng nhật ký")
        self.btn_console_toggle.clicked.connect(self._toggle_console)
        header.addWidget(self.btn_console_toggle)
        header.addStretch(1)
        layout.addLayout(header)

        self.txt_console = QTextEdit()
        self.txt_console.setReadOnly(True)
        self.txt_console.setMaximumHeight(140)
        self.txt_console.setPlaceholderText("Nhật ký sẽ hiển thị ở đây…")
        self.txt_console.setStyleSheet(
            "background: #1e1e1e; color: #d4d4d4; font-family: 'Consolas', 'Monospace'; font-size: 11px;"
        )
        layout.addWidget(self.txt_console)

        return container

    # ------------------------------------------------------------------
    # Kéo thả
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
    # Chọn file / xử lý
    # ------------------------------------------------------------------
    def _select_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Chọn file PDF", str(APP_ROOT), "PDF Files (*.pdf)"
        )
        if files:
            self._process_files(files)

    def _process_files(self, file_paths: list[str]) -> None:
        existing = {r.file_path for r in self._results}
        new_paths = [p for p in file_paths if p not in existing]
        if not new_paths:
            return

        self.lbl_status.setText(f"Đang xử lý {len(new_paths)} file…")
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
    # Kết quả parse
    # ------------------------------------------------------------------
    @Slot(object)
    def _on_parse_result(self, result: ParseResult) -> None:
        self._results.append(result)
        self._add_list_item(result)
        self._refresh_summary()
        self.lbl_status.setText(f"Đã xử lý {len(self._results)} file")
        self.btn_select.setEnabled(True)
        self.btn_clear.setEnabled(True)
        self.btn_send.setEnabled(len(self._results) > 0)
        self.tabs.setEnabled(True)

        if self._selected_result is None:
            self.list_files.setCurrentRow(0)

    @Slot(str, str)
    def _on_parse_error(self, file_path: str, error_message: str) -> None:
        file_name = os.path.basename(file_path)
        self.lbl_status.setText(f"Lỗi xử lý {file_name}")
        QMessageBox.warning(self, "Lỗi parse PDF", f"File: {file_name}\n\n{error_message}")
        self.btn_select.setEnabled(True)
        self.btn_clear.setEnabled(True)

    def _on_worker_finished(self, worker: QThread) -> None:
        if worker in self._workers:
            self._workers.remove(worker)

    def _add_list_item(self, result: ParseResult) -> None:
        row = self.list_files.rowCount()
        self.list_files.insertRow(row)

        # Tên file
        item_name = QTableWidgetItem(result.file_name)
        item_name.setData(Qt.ItemDataRole.UserRole, result.file_path)
        self.list_files.setItem(row, 0, item_name)

        # Phân loại (badge màu)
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

        # Ngày
        item_date = QTableWidgetItem(result.order_date or "—")
        item_date.setTextAlignment(Qt.AlignCenter)
        self.list_files.setItem(row, 2, item_date)

        # Số sản phẩm
        item_qty = QTableWidgetItem(str(result.num_products))
        item_qty.setTextAlignment(Qt.AlignCenter)
        self.list_files.setItem(row, 3, item_qty)

        # Trạng thái
        item_status = QTableWidgetItem("Chờ gửi")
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
            f"Tổng cộng: {total} | Đã xử lý: {processed} | Đã gửi: {sent}"
        )

    # ------------------------------------------------------------------
    # Chọn file trong danh sách
    # ------------------------------------------------------------------
    def _on_item_changed(self) -> None:
        rows = self.list_files.selectedRows()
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

        # Cập nhật trạng thái item
        for r in range(self.list_files.rowCount()):
            it = self.list_files.item(r, 4)
            if it:
                it.setText("Đã gửi" if r == row else "Chờ gửi")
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
    # Xóa / xuất / gửi
    # ------------------------------------------------------------------
    def _clear_list(self) -> None:
        self._results.clear()
        self.list_files.setRowCount(0)
        self.txt_preview.clear()
        self.txt_raw_html.clear()
        self.txt_raw_text.clear()
        self._selected_result = None
        self.tabs.setEnabled(False)
        self.btn_send.setEnabled(False)
        self.lbl_status.setText("Sẵn sàng")
        self._refresh_summary()

    def _copy_html(self) -> None:
        if self._selected_result is None:
            return
        clipboard = QApplication.clipboard()
        clipboard.setText(self._selected_result.html_message)
        self.lbl_status.setText("Đã copy HTML vào clipboard")
        QTimer.singleShot(1500, lambda: self.lbl_status.setText("Sẵn sàng"))

    def _export_summary(self) -> None:
        if not self._results:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Xuất bảng tóm tắt", str(APP_ROOT / "summary.csv"),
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
                        ["File", "Phân loại", "Ngày", "Số sản phẩm", "SKU/Q'ty"]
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
            self.lbl_status.setText(f"Đã xuất: {os.path.basename(path)}")
            QTimer.singleShot(2000, lambda: self.lbl_status.setText("Sẵn sàng"))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Lỗi xuất file", str(exc))

    def _send_to_telegram(self) -> None:
        if not self.config.is_configured:
            QMessageBox.warning(
                self, "Chưa cấu hình",
                "Vui lòng nhập Telegram Bot Token và Chat ID trong bảng cấu hình "
                "(nút Cài đặt Bot hoặc chỉnh sửa file config.json)."
            )
            return
        if not self._selected_result:
            return

        token = self.config.get("telegram_bot_token", "")
        chat_id = self.config.get("telegram_chat_id", "")
        if self.dry_run:
            QMessageBox.information(
                self, "Chế độ thử (dry_run)",
                f"Đây là chế độ thử, không gửi thật lên Telegram.\n\n"
                f"Nội dung sẽ gửi (nếu bật thật):\n\n"
                f"{self._selected_result.html_message}"
            )
            return

        confirm = QMessageBox.question(
            self, "Xác nhận gửi thật",
            f"Bạn có chắc muốn gửi tin nhắn này lên Telegram?\n\n"
            f"File: {self._selected_result.file_name}\n"
            f"Chat ID: {chat_id}\n\n"
            f"Nội dung:\n{self._selected_result.html_message[:300]}…",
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
                    f"📄 Tóm tắt tệp: <b>{html.escape(self._selected_result.file_name)}</b>\n"
                    f"🏷 Phân loại đơn:  <b>{html.escape(self._selected_result.source_label)}</b>\n\n"
                    f"{self._selected_result.html_message}"
                ),
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            resp = requests.post(url, json=payload, timeout=15)
            if resp.status_code == 200:
                QMessageBox.information(self, "Gửi thành công", "Đã gửi tin nhắn lên Telegram.")
                self.lbl_status.setText("Đã gửi thử lên Telegram")
                self._refresh_summary()
            else:
                QMessageBox.warning(
                    self, "Gửi thất bại",
                    f"Telegram trả về lỗi {resp.status_code}: {resp.text[:200]}"
                )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Lỗi gửi", str(exc))

    # ------------------------------------------------------------------
    # Bot runner
    # ------------------------------------------------------------------
    def _init_bot_runner(self) -> None:
        """Khởi tạo BotRunner và kết nối signals."""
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
            self.bot_runner.stop()
        else:
            self.bot_runner.start()

    def _on_bot_status_changed(self, status: str) -> None:
        if status == "running":
            self.lbl_bot_status.setText("Bot: Đang chạy")
            self.lbl_bot_status.setStyleSheet(
                "color: #2e7d32; font-size: 12px; font-weight: bold;"
            )
            self.btn_bot_toggle.setText("Tắt Bot")
            self.btn_bot_toggle.setChecked(True)
            self.btn_bot_start.setEnabled(False)
            self.btn_bot_stop.setEnabled(True)
            self.btn_bot_restart.setEnabled(True)
        elif status == "stopped":
            self.lbl_bot_status.setText("Bot: Đã dừng")
            self.lbl_bot_status.setStyleSheet(
                "color: #9e9e9e; font-size: 12px; font-weight: bold;"
            )
            self.btn_bot_toggle.setText("Bật Bot")
            self.btn_bot_toggle.setChecked(False)
            self.btn_bot_start.setEnabled(True)
            self.btn_bot_stop.setEnabled(False)
            self.btn_bot_restart.setEnabled(False)
        elif status == "error":
            self.lbl_bot_status.setText("Bot: Lỗi")
            self.lbl_bot_status.setStyleSheet(
                "color: #c62828; font-size: 12px; font-weight: bold;"
            )
            self.btn_bot_toggle.setText("Bật Bot")
            self.btn_bot_toggle.setChecked(False)
            self.btn_bot_start.setEnabled(True)
            self.btn_bot_stop.setEnabled(False)
            self.btn_bot_restart.setEnabled(False)

        if self.tray:
            self.tray.set_bot_status(status)

    def _on_bot_log_line(self, line: str) -> None:
        # Thêm vào console log (không in token)
        if self.txt_console:
            self.txt_console.append(line)
            self.txt_console.moveCursor(QTextCursor.End)
        if "khoi dong" in line.lower():
            self.lbl_status.setText("Bot: đang khởi động…")
        elif "da dong" in line.lower():
            self.lbl_status.setText("Bot: đã dừng")
        elif "loi" in line.lower():
            self.lbl_status.setText("Bot: lỗi")

    def _on_bot_started(self) -> None:
        pass

    def _on_bot_stopped(self) -> None:
        pass

    # ------------------------------------------------------------------
    # Cấu hình / Autostart / Tray
    # ------------------------------------------------------------------
    def _on_dry_run_changed(self, state: int) -> None:
        self.dry_run = state == Qt.CheckState.Checked
        self.config.set("dry_run", self.dry_run)
        self.config.save()
        self.lbl_status.setText(
            "Chế độ thử (dry_run) đã bật" if self.dry_run else "Chế độ thử đã tắt"
        )
        QTimer.singleShot(1500, lambda: self.lbl_status.setText("Sẵn sàng"))

    def _open_settings_dialog(self) -> None:
        """Mở dialog cài đặt Bot Telegram, reload trạng thái sau khi lưu."""
        dlg = BotSettingsDialog(self.config, self)
        if dlg.exec() == QDialog.Accepted:
            self.dry_run = bool(self.config.get("dry_run", DRY_RUN_DEFAULT))
            self.chk_dry_run.setChecked(self.dry_run)
            configured = self.config.is_configured
            self._update_config_badge(configured)
            self.lbl_status.setText(
                "Đã lưu cấu hình Bot" if configured else "Đã lưu (chưa đủ token/chat_id)"
            )
            QTimer.singleShot(2000, lambda: self.lbl_status.setText("Sẵn sàng"))

    def _update_config_badge(self, configured: bool) -> None:
        if configured:
            self.lbl_config_badge.setText("Config: OK")
            self.lbl_config_badge.setStyleSheet(
                "color: #2e7d32; font-size: 12px; font-weight: bold;"
            )
        else:
            self.lbl_config_badge.setText("Config: Thiếu")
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
            "Tự khởi động cùng Windows: BẬT" if checked else "Tự khởi động: TẮT"
        )
        QTimer.singleShot(2000, lambda: self.lbl_status.setText("Sẵn sàng"))

    def _show_config_status(self) -> None:
        configured = self.config.is_configured
        token = self.config.get("telegram_bot_token", "")
        chat_id = self.config.get("telegram_chat_id", "")
        masked = (token[:4] + "…" + token[-4:]) if token else "chưa có"
        QMessageBox.information(
            self, "Trạng thái cấu hình",
            f"Cấu hình Telegram: {'Đã có' if configured else 'Chưa có'}\n"
            f"Token: {masked}\n"
            f"Chat ID: {chat_id or 'chưa có'}\n"
            f"Chế độ thử: {'Bật' if self.dry_run else 'Tắt'}\n"
            f"Tự khởi động: {'Bật' if self.config.get('autostart') else 'Tắt'}"
        )

    def _apply_window_size(self) -> None:
        w = self.config.get("window_width", 1000)
        h = self.config.get("window_height", 700)
        self.resize(w, h)

    def hide_to_tray(self) -> None:
        self.hide()
        self.tray.show_message(
            APP_TITLE, "Ứng dụng đang chạy ở khu vực thông báo (System Tray)"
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
        QApplication.instance().quit()

    def closeEvent(self, event) -> None:
        self.config.set("window_width", self.width())
        self.config.set("window_height", self.height())
        self.config.save()
        event.ignore()
        self.hide_to_tray()

    def _toggle_console(self) -> None:
        self._console_expanded = self.btn_console_toggle.isChecked()
        self.txt_console.setVisible(self._console_expanded)
        self.btn_console_toggle.setText(
            "▼ Nhật ký hệ thống (Console Logs)"
            if self._console_expanded
            else "▶ Nhật ký hệ thống (Console Logs)"
        )


def main() -> int:
    """Điểm vào chính cho ứng dụng desktop."""
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setQuitOnLastWindowClosed(False)

    minimized = "--minimized" in sys.argv
    no_bot = "--no-bot" in sys.argv

    window = DesktopApp(minimized=minimized, no_bot=no_bot)
    if not minimized:
        window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
