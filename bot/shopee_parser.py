import logging
import re

logger = logging.getLogger(__name__)


def normalize_pdf_text(text: str) -> str:
    """Chuan hoa text tu pypdf truoc khi gui Telegram.

    Buoc xu ly (toi thieu, khong xoa noi dung):
      1. Thay het ky dieu khien/BOM (luon \n, \t, \r, \ufeff, ...) thanh khoang trang.
      2. Gom nhieu khoang trang lien lap thanh mot khoang trang don.
      3. Xoa khoang trang o dau/cuoi chuoi.
      - Khong tu ý xoa cum tu, khong cat mat dau || hay SL:.
    """
    if not text:
        return ""

    # Thay BOM va ky dieu khien boi khoang trang
    text = text.replace("\ufeff", " ")
    text = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", text)

    # Gom nhieu khoang trang (bao gom \n, \t, \r) thanh mot khoang trang don
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def split_text_for_telegram(text: str, max_chars: int = 4000) -> list[str]:
    """Chia text dai thanh cac tin nhan <= max_chars ky tu, cat ngang dong neu can."""
    if not text:
        return [""]

    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + max_chars, n)
        # Neu khong o cuoi chuoi, tim ky tu xuong dong gan cuoi nhat de cat dep
        if end < n:
            newline = text.rfind("\n", start, end)
            if newline != -1 and newline > start:
                end = newline + 1
        chunks.append(text[start:end].strip())
        start = end

    return [c for c in chunks if c]
