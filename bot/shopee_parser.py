import html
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


def format_tiktok_shop_message(rows: list[dict], order_date: str = "") -> str:
    """Format danh sach rows bang TikTok Shop thanh tin nhan phan hoi (HTML).

    Mau:
        <b>Ng\u00e0y : <ngay dat hang (DD/MM/YYYY)></b>

        <b>S\u1ea3n Ph\u1ea9m 1 :</b>
                SKU : <sku (da escape HTML)>
                Q'ty : <qty (da escape HTML)>
        <b>S\u1ea3n Ph\u1ea9m 2 :</b>
                ...

    Chuan hoa khoang trang trong SKU va Q'ty, giu nguyen ky tu dac biet (||).
    Escape HTML cho SKU va Q'ty de tranh loi Telegram 400 Bad Request.
    Neu rows trong tra ve chuoi rong.
    Neu khong tim thay ngay dat hang thi trong sau dau ":" trong the <b>.
    """
    if not rows:
        return ""

    display_date = _convert_date_to_ddmmyyyy(order_date)

    lines: list[str] = []
    lines.append("<b>Ng\u00e0y : %s</b>" % display_date)
    lines.append("")  # dong trang giua ngay va khoi san pham dau tien
    for idx, row in enumerate(rows, start=1):
        sku = html.escape(
            normalize_pdf_text(row.get("sku", "") or ""), quote=False
        )
        qty = html.escape((row.get("qty") or "").strip(), quote=False)
        if not qty:
            qty = "0"
        lines.append("<b>S\u1ea3n Ph\u1ea9m %d :</b>" % idx)
        lines.append("        SKU : %s" % sku)
        lines.append("        Q'ty : %s" % qty)
    return "\n".join(lines)


def _convert_date_to_ddmmyyyy(date_str: str) -> str:
    """Chuyen dinh dang ngay tu YYYY-MM-DD sang DD/MM/YYYY.

    Neu da la DD/MM/YYYY hoac khong khop thi tra lai nguyen van.
    """
    import re

    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", date_str or "")
    if m:
        return "%s/%s/%s" % (m.group(3), m.group(2), m.group(1))
    return date_str or ""


def extract_order_date(text: str) -> str:
    """Trich xuat ngay dat hang tu text PDF.

    Tim nhan "Thoi gian dat hang:" va lay phan ngay sau no.
    Ho tro dinh dang YYYY-MM-DD (lay den khoang trang) va DD/MM/YYYY.
    Neu khong tim thay tra ve chuoi rong.
    """
    if not text:
        return ""
    import re

    norm = normalize_pdf_text(text)
    # Tim nhan "Thoi gian dat hang:" (khong dau de ro buoc voi text bi sac)
    marker_variants = [
        "Th\u1eddi gian \u0111\u1eb7t h\xe0ng:",
        "Thoi gian dat hang:",
        "Th\u1eddi gian \u0111\u1eb7t h\xe0ng",
        "Thoi gian dat hang",
    ]
    norm_lower = norm.lower()
    after = ""
    for marker in marker_variants:
        m = marker.lower()
        idx = norm_lower.find(m)
        if idx != -1:
            after = norm[idx + len(m):]
            break
    if not after:
        return ""
    # Lay chuoi ngay dau tien xuat hien (YYYY-MM-DD hoac DD/MM/YYYY)
    date_match = re.search(r"(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})", after)
    if date_match:
        return date_match.group(1)
    # Fallback: lay tu dau tien sau nhan
    parts = after.split()
    if parts:
        candidate = parts[0].rstrip(":,;")
        if re.search(r"\d", candidate):
            return candidate
    return ""

