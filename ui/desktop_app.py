"""Ứng dụng desktop PySide6 vận hành và kiểm thử bot đọc PDF.

Tính năng chính:
  - Kéo thả hoặc chọn 1+ file PDF từ Windows Explorer.
  - Parse PDF ở luồng nền (QThread) để không đơ giao diện.
  - Hiển thị danh sách file: tên tệp, phân loại, Ngày, số sản phẩm.
  - 3 tab chi tiết: Preview (tin nhắn HTML), Raw HTML, Raw Text.
  - Nút "Gửi thử lên Telegram" (chỉ khi đã có token/chat_id, có hộp thoại xác nhận).
  - Xuất bảng tóm tắt ra CSV/JSON.
  - System Tray: Mở cửa sổ / Trạng thái cấu hình / Tự khởi động cùng Windows / Thoát hẳn.
  - Đóng cửa sổ = ẩn xuống tray (không thoát).
  - Single-instance, hỗ trợ --minimized khi autostart.
  - Chế độ mặc định preview-only (dry_run=True), không tự gửi thật Telegram.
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
    QIcon,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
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


class BotSettingsDialog(QDialog):
    """Hộp thoại cài đặt Bot Telegram: đọc/ghi config.json (token, chat_id, dry_run).
    Không hiển thị/log token đầy đủ — chỉ masked khi cần.
    """

    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Cài đặt Bot Telegram")
        self.setMinimumWidth(500)
        self._build_ui()
        self._load_from_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        form = QFormLayout()

        self.edit_token = QLineEdit()
        self.edit_token.setEchoMode(QLineEdit.Password)
        self.edit_token.setPlaceholderText("Nhập Telegram Bot Token (từ @BotFather)")
        form.addRow("Bot Token:", self.edit_token)

        self.edit_chat_id = QLineEdit()
        self.edit_chat_id.setPlaceholderText("Nhập Chat ID (số)")
        form.addRow("Chat ID:", self.edit_chat_id)

        self.chk_dry_run = QCheckBox("Chế độ thử (dry_run) – không gửi thật")
        self.chk_dry_run.setChecked(bool(self.config.get("dry_run", DRY_RUN_DEFAULT)))
        form.addRow("", self.chk_dry_run)

        layout.addLayout(form)

        btns = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel
        )
        btns.accepted.connect(self._on_save)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _load_from_config(self) -> None:
        token = self.config.get("telegram_bot_token", "") or ""
        chat_id = self.config.get("telegram_chat_id", "") or ""
        # Hiển thị masked token (không log đầy đủ)
        masked_token = ""
        if token:
            masked_token = token[:4] + "…" + token[-4:] if len(token) > 8 else "••••"
        self.edit_token.setPlaceholderText(
            "Đã lưu: " + masked_token if masked_token else "Nhập Telegram Bot Token"
        )
        self.edit_token.setText("")  # Không hiển thị đầy đủ token cũ
        self.edit_chat_id.setText(str(chat_id) if chat_id else "")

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
    """Cửa sổ chính ứng dụng desktop."""

    # Signal từ worker
    _parse_result = Signal(object)
    _parse_error = Signal(str, str)

    def __init__(self, parent=None, minimized: bool = False, no_bot: bool = False):
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(QSize(900, 600))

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
        self._refresh_autostart_checkbox()

        # Khởi động bot nếu không tắt qua --no-bot và có cấu hình
        if not self.no_bot:
            self._init_bot_runner()

        # Nếu chạy với --minimized, ẩn thẳng xuống tray
        if minimized:
            QTimer.singleShot(0, self.hide_to_tray)

        # Nếu --no-bot, vô hiệu hóa các nút điều khiển bot
        if self.no_bot:
            self.btn_bot_start.setEnabled(False)
            self.btn_bot_stop.setEnabled(False)
            self.btn_bot_restart.setEnabled(False)
            self.lbl_bot_status.setText("Bot: tắt (--no-bot)")
            self.lbl_bot_status.setStyleSheet("color: #9e9e9e; font-size: 12px; font-weight: bold;")

    def _init_bot_runner(self) -> None:
        """Khởi tạo BotRunner và kết nối signals."""
        self.bot_runner = BotRunner(self.config, self)
        self.bot_runner.status_changed.connect(self._on_bot_status_changed)
        self.bot_runner.log_line.connect(self._on_bot_log_line)
        self.bot_runner.started.connect(self._on_bot_started)
        self.bot_runner.stopped.connect(self._on_bot_stopped)

        # Tự động khởi động bot nếu cấu hình hợp lệ
        if self.config.is_configured:
            self.bot_runner.start()

    # ------------------------------------------------------------------
    # Điều khiển bot Telegram
    # ------------------------------------------------------------------
    def _start_bot(self) -> None:
        if self.bot_runner:
            self.bot_runner.start()

    def _stop_bot(self) -> None:
        if self.bot_runner:
            self.bot_runner.stop()

    def _restart_bot(self) -> None:
        if self.bot_runner:
            self.bot_runner.restart()

    def _on_bot_status_changed(self, status: str) -> None:
        if status == "running":
            self.lbl_bot_status.setText("Bot: Đang chạy")
            self.lbl_bot_status.setStyleSheet("color: #2e7d32; font-size: 12px; font-weight: bold;")
            self.btn_bot_start.setEnabled(False)
            self.btn_bot_stop.setEnabled(True)
            self.btn_bot_restart.setEnabled(True)
        elif status == "stopped":
            self.lbl_bot_status.setText("Bot: Đã dừng")
            self.lbl_bot_status.setStyleSheet("color: #9e9e9e; font-size: 12px; font-weight: bold;")
            self.btn_bot_start.setEnabled(True)
            self.btn_bot_stop.setEnabled(False)
            self.btn_bot_restart.setEnabled(False)
        elif status == "error":
            self.lbl_bot_status.setText("Bot: Lỗi")
            self.lbl_bot_status.setStyleSheet("color: #c62828; font-size: 12px; font-weight: bold;")
            self.btn_bot_start.setEnabled(True)
            self.btn_bot_stop.setEnabled(False)
            self.btn_bot_restart.setEnabled(False)

        # Đồng bộ trạng thái lên menu tray
        if self.tray:
            self.tray.set_bot_status(status)

    def _on_bot_log_line(self, line: str) -> None:
        # Cập nhật trạng thái ngắn gọn từ log (không in token)
        if "khoi dong" in line.lower():
            self.lbl_status.setText("Bot: đang khởi động…")
        elif "da dong" in line.lower():
            self.lbl_status.setText("Bot: đã dừng")
        elif "loi" in line.lower():
            self.lbl_status.setText("Bot: lỗi")

    def _on_bot_started(self) -> None:
        pass  # Đã xử lý qua status_changed

    def _on_bot_stopped(self) -> None:
        pass  # Đã xử lý qua status_changed

    # ------------------------------------------------------------------
    # Xây dựng giao diện
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # --- Khu vực kéo thả / chọn file ---
        drop_label = QLabel(
            "Kéo thả 1 hoặc nhiều file PDF vào đây, hoặc nhấn 'Chọn file PDF'"
        )
        drop_label.setAlignment(Qt.AlignCenter)
        drop_label.setStyleSheet(
            "border: 2px dashed #aaa; border-radius: 8px; padding: 24px; "
            "color: #555; font-size: 13px;"
        )
        drop_label.setAcceptDrops(True)
        drop_label.setObjectName("dropZone")
        root.addWidget(drop_label)

        # Nút điều khiển
        ctrl = QHBoxLayout()
        self.btn_select = QPushButton("Chọn file PDF…")
        self.btn_select.clicked.connect(self._select_files)
        self.btn_clear = QPushButton("Xóa danh sách")
        self.btn_clear.clicked.connect(self._clear_list)
        self.btn_export = QPushButton("Xuất CSV/JSON…")
        self.btn_export.clicked.connect(self._export_summary)
        self.btn_send = QPushButton("Gửi thử lên Telegram")
        self.btn_send.clicked.connect(self._send_to_telegram)
        self.btn_send.setEnabled(False)

        self.btn_settings = QPushButton("Cài đặt Bot")
        self.btn_settings.clicked.connect(self._open_settings_dialog)

        # --- Điều khiển bot Telegram ---
        self.btn_bot_start = QPushButton("Bật Bot")
        self.btn_bot_start.clicked.connect(self._start_bot)
        self.btn_bot_stop = QPushButton("Tắt Bot")
        self.btn_bot_stop.clicked.connect(self._stop_bot)
        self.btn_bot_stop.setEnabled(False)
        self.btn_bot_restart = QPushButton("Khởi động lại Bot")
        self.btn_bot_restart.clicked.connect(self._restart_bot)
        self.btn_bot_restart.setEnabled(False)

        self.lbl_bot_status = QLabel("Bot: --")
        self.lbl_bot_status.setStyleSheet("color: #666; font-size: 12px; font-weight: bold;")

        self.chk_dry_run = QCheckBox("Chế độ thử (dry_run) – không gửi thật")
        self.chk_dry_run.setChecked(self.dry_run)
        self.chk_dry_run.stateChanged.connect(self._on_dry_run_changed)

        self.lbl_status = QLabel("Sẵn sàng")
        self.lbl_status.setStyleSheet("color: #666; font-size: 12px;")

        ctrl.addWidget(self.btn_select)
        ctrl.addWidget(self.btn_clear)
        ctrl.addWidget(self.btn_export)
        ctrl.addWidget(self.btn_settings)
        ctrl.addStretch(1)
        ctrl.addWidget(QLabel("Bot:"))
        ctrl.addWidget(self.btn_bot_start)
        ctrl.addWidget(self.btn_bot_stop)
        ctrl.addWidget(self.btn_bot_restart)
        ctrl.addWidget(self.lbl_bot_status)
        ctrl.addWidget(self.chk_dry_run)
        ctrl.addWidget(self.btn_send)
        ctrl.addWidget(self.lbl_status)
        root.addLayout(ctrl)

        # --- Danh sách file đã xử lý ---
        self.list_files = QListWidget()
        self.list_files.setAlternatingRowColors(True)
        self.list_files.currentItemChanged.connect(self._on_item_changed)
        root.addWidget(self.list_files, stretch=1)

        # --- 3 tab chi tiết ---
        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.North)

        self.txt_preview = QTextEdit()
        self.txt_preview.setReadOnly(True)
        self.txt_preview.setPlaceholderText("Chọn 1 file để xem preview tin nhắn Telegram")

        self.btn_copy_html = QPushButton("Copy HTML")
        self.btn_copy_html.clicked.connect(self._copy_html)

        preview_container = QWidget()
        preview_layout = QVBoxLayout(preview_container)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.addWidget(self.txt_preview)
        btn_preview_row = QHBoxLayout()
        btn_preview_row.addStretch(1)
        btn_preview_row.addWidget(self.btn_copy_html)
        preview_layout.addLayout(btn_preview_row)
        self.tabs.addTab(preview_container, "Preview")

        self.txt_raw_html = QTextEdit()
        self.txt_raw_html.setReadOnly(True)
        self.txt_raw_html.setPlaceholderText("Mã HTML gốc chuẩn bị gửi lên Telegram")
        self.tabs.addTab(self.txt_raw_html, "Raw HTML")

        self.txt_raw_text = QTextEdit()
        self.txt_raw_text.setReadOnly(True)
        self.txt_raw_text.setPlaceholderText("Văn bản thô trích xuất từ PDF (debug)")
        self.tabs.addTab(self.txt_raw_text, "Raw Text")

        self.tabs.setEnabled(False)
        root.addWidget(self.tabs, stretch=2)

        # Drop event
        drop_label.dragEnterEvent = self._drag_enter_event
        drop_label.dropEvent = self._drop_event

    # ------------------------------------------------------------------
    # Kéo thả
    # ------------------------------------------------------------------
    def _drag_enter_event(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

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
        # Bỏ qua file trùng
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
        self._add_list_item(result)
        self.lbl_status.setText(
            f"Đã xử lý {len(self._results)} file"
        )
        self.btn_select.setEnabled(True)
        self.btn_clear.setEnabled(True)
        self.btn_send.setEnabled(len(self._results) > 0)
        self.tabs.setEnabled(True)

        # Nếu là file đầu tiên, tự chọn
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
        """Gỡ worker đã hoàn thành khỏi danh sách để tránh rò rỉ bộ nhớ."""
        if worker in self._workers:
            self._workers.remove(worker)

    def _add_list_item(self, result: ParseResult) -> None:
        item = QListWidgetItem()
        date_text = result.order_date or "—"
        item.setText(
            f"{result.file_name}\n"
            f"  Phân loại: {result.source_label}  |  Ngày: {date_text}  |  "
            f"Sản phẩm: {result.num_products}"
        )
        item.setData(Qt.ItemDataRole.UserRole, result.file_path)
        self.list_files.addItem(item)

    # ------------------------------------------------------------------
    # Chọn file trong danh sách
    # ------------------------------------------------------------------
    def _on_item_changed(self, current, previous) -> None:
        if current is None:
            return
        file_path = current.data(Qt.ItemDataRole.UserRole)
        result = self._find_result(file_path)
        if result is None:
            return
        self._selected_result = result
        self._fill_tabs(result)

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
        self.list_files.clear()
        self.txt_preview.clear()
        self.txt_raw_html.clear()
        self.txt_raw_text.clear()
        self._selected_result = None
        self.tabs.setEnabled(False)
        self.btn_send.setEnabled(False)
        self.lbl_status.setText("Sẵn sàng")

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
                "(menu tray → 'Trạng thái cấu hình' hoặc chỉnh sửa file config.json)."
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

        # Gửi thật (synchronous trong UI, đơn giản hóa cho desktop)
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
            else:
                QMessageBox.warning(
                    self, "Gửi thất bại",
                    f"Telegram trả về lỗi {resp.status_code}: {resp.text[:200]}"
                )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Lỗi gửi", str(exc))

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
            # Reload trạng thái cấu hình ngay lập tức
            self.dry_run = bool(self.config.get("dry_run", DRY_RUN_DEFAULT))
            self.chk_dry_run.setChecked(self.dry_run)
            configured = self.config.is_configured
            self.lbl_status.setText(
                "Đã lưu cấu hình Bot" if configured else "Đã lưu (chưa đủ token/chat_id)"
            )
            QTimer.singleShot(2000, lambda: self.lbl_status.setText("Sẵn sàng"))

    def _refresh_autostart_checkbox(self) -> None:
        # Không có checkbox autostart trên UI chính, chỉ qua menu tray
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
        # Dừng bot trước khi thoát ứng dụng
        if self.bot_runner and self.bot_runner.is_running():
            self.bot_runner.stop()
        if self._worker and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(1000)
        QApplication.instance().quit()

    # ------------------------------------------------------------------
    # Đóng cửa sổ -> ẩn xuống tray (không thoát)
    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:
        # Lưu kích thước cửa sổ
        self.config.set("window_width", self.width())
        self.config.set("window_height", self.height())
        self.config.save()
        event.ignore()
        self.hide_to_tray()

    # ------------------------------------------------------------------
    # DragEnter cho cửa sổ chính (phòng trường hợp thả vào vùng khác)
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self._drop_event(event)


def main() -> int:
    """Điểm vào chính cho ứng dụng desktop."""
    # Single-instance qua QApplication (mỗi process 1 window)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setQuitOnLastWindowClosed(False)

    # Xử lý tham số --minimized
    minimized = "--minimized" in sys.argv

    window = DesktopApp(minimized=minimized)
    if not minimized:
        window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
