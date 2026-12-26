"""Worker QThread để parse PDF ở luồng nền, không đơ giao diện."""

from __future__ import annotations

import os
import traceback
from typing import Optional

from PySide6.QtCore import QThread, Signal

from bot import pdf_utils
from bot.shopee_parser import normalize_pdf_text, extract_order_date, extract_shopee_order_date
from bot.table_detector import detect_product_table, get_source_label


class ParseResult:
    """Kết quả parse 1 file PDF."""

    def __init__(
        self,
        file_path: str,
        file_name: str,
        source: str,
        source_label: str,
        order_date: str,
        rows: list[dict],
        num_products: int,
        raw_text: str,
        html_message: str,
        success: bool = True,
        error_message: str = "",
    ):
        self.file_path = file_path
        self.file_name = file_name
        self.source = source
        self.source_label = source_label
        self.order_date = order_date
        self.rows = rows
        self.num_products = num_products
        self.raw_text = raw_text
        self.html_message = html_message
        self.success = success
        self.error_message = error_message


class PdfParseWorker(QThread):
    """Luồng nền parse 1 file PDF."""

    result_ready = Signal(object)  # ParseResult
    error_occurred = Signal(str, str)  # file_path, error_message

    def __init__(self, file_path: str, parent=None):
        super().__init__(parent)
        self.file_path = file_path

    def run(self):
        file_name = os.path.basename(self.file_path)
        try:
            # Trích xuất văn bản từ PDF
            text = pdf_utils.extract_text(self.file_path)
            if not text:
                result = ParseResult(
                    file_path=self.file_path,
                    file_name=file_name,
                    source="unknown",
                    source_label="Chưa xác định",
                    order_date="",
                    rows=[],
                    num_products=0,
                    raw_text="(Không trích xuất được văn bản từ PDF)",
                    html_message="(Không có nội dung)",
                    success=False,
                    error_message="Không trích xuất được văn bản từ PDF (có thể là PDF scan)",
                )
                self.result_ready.emit(result)
                return

            norm_text = normalize_pdf_text(text)

            # Phát hiện nguồn đơn
            detection = detect_product_table(self.file_path)
            source = detection.source
            source_label = get_source_label(source)

            # Trích xuất ngày đặt hàng
            order_date = ""
            if source == "tiktok_shop":
                order_date = extract_order_date(norm_text)
            elif source == "shopee_spx":
                order_date = (
                    getattr(detection, "_order_date", "")
                    or extract_shopee_order_date(norm_text)
                )

            rows = list(detection.rows or [])
            num_products = len(rows)

            # Format tin nhắn HTML
            if source == "tiktok_shop" and rows:
                from bot.shopee_parser import format_tiktok_shop_message

                html_message = format_tiktok_shop_message(
                    rows, order_date=order_date
                )
            elif source == "shopee_spx" and rows:
                from bot.shopee_parser import format_shopee_message

                html_message = format_shopee_message(
                    rows, order_date=order_date
                )
            else:
                html_message = normalize_pdf_text(text)

            result = ParseResult(
                file_path=self.file_path,
                file_name=file_name,
                source=source,
                source_label=source_label,
                order_date=order_date,
                rows=rows,
                num_products=num_products,
                raw_text=norm_text,
                html_message=html_message,
                success=True,
            )
            self.result_ready.emit(result)

        except Exception as exc:  # noqa: BLE001
            error_message = traceback.format_exc()
            self.error_occurred.emit(self.file_path, error_message)
