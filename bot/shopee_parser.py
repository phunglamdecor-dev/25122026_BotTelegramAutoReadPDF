import logging

logger = logging.getLogger(__name__)


def normalize_pdf_text(text: str) -> str:
    """Chuan hoa text tu pypdf/pdfplumber truoc khi gui Telegram.

    Chi d toi thieu, khong xoa noi dung, khong tu ý xoa cum tu,
    khong cat mat dau || hay SL:.

    Buoc xu ly:
      1. Thay ky tu BOM (U+FEFF) va ky dieu khien boi khoang trang.
      2. Gom nhieu khoang trang (bao gom \n, \t, \r) thanh mot khoang trang don.
      3. Xoa khoang trang o dau/cuoi chuoi.
    """
    if not text:
        return ""

    # Thay BOM va ky dieu khien boi khoang trang
    text = text.replace("\ufeff", " ")
    text = "".join(
        ch
        if (ch in "\n\t\r" or (ord(ch) >= 32 and not (127 <= ord(ch) <= 159)))
        else " "
        for ch in text
    )

    # Gom nhieu khoang trang (bao gom \n, \t, \r) thanh mot khoang trang don
    import re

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


def format_tiktok_shop_message(rows: list[dict]) -> str:
    """Format danh sach rows bang TikTok Shop thanh tin nhan phan hoi.

    Mau moi san pham:
        {chi so}.
        SKU : <sku>
        Q'ty : <qty>

    Chuan hoa khoang trang trong SKU va Q'ty, giu nguyen ky tu dac biet (||).
    Neu rows trong tra ve chuoi rong.
    """
    if not rows:
        return ""

    lines: list[str] = []
    for idx, row in enumerate(rows, start=1):
        sku = normalize_pdf_text(row.get("sku", "") or "")
        qty = (row.get("qty") or "").strip()
        if not qty:
            qty = "0"
        lines.append(f"{idx}.")
        lines.append(f"SKU : {sku}")
        lines.append(f"Q'ty : {qty}")
    return "\n".join(lines)

