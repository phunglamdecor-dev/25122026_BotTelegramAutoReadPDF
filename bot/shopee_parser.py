import html
import logging
import re
import unicodedata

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


def _strip_diacritics(text: str) -> str:
    """Loai dau tieng Viet de so sanh khong phan biet dau.

    Bo sung thay the "đ"/"Đ" (ky tu khong phan tach duoc bang NFKD) thanh
    "d"/"D" de khop voi marker khong dau (vd "ngay dat hang:").
    """
    if not text:
        return ""
    text = text.replace("\u0111", "d").replace("\u0110", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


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

        <b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>
                <u><i>SKU :</i></u> <sku (chỉ escape HTML, không bọc thẻ định dạng)>
                <u><i>Q'ty :</i></u> <qty (chỉ escape HTML, không bọc thẻ định dạng)>
        <b>\u25ca S\u1ea3n Ph\u1ea9m 2 :</b>
                ...

    Chuan hoa khoang trang trong SKU va Q'ty, giu nguyen ky tu dac biet (||).
    Escape HTML cho SKU va Q'ty de tranh loi Telegram 400 Bad Request.
    Chi bọc <u><i>...</i></u> quanh nhãn, KHÔNG bọc thẻ định dạng quanh giá trị.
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
        lines.append("<b>\u25ca S\u1ea3n Ph\u1ea9m %d :</b>" % idx)
        lines.append("        <u><i>SKU :</i></u> %s" % sku)
        lines.append("        <u><i>Q'ty :</i></u> %s" % qty)
    return "\n".join(lines)


def _convert_date_to_ddmmyyyy(date_str: str) -> str:
    """Chuyen dinh dang ngay sang DD/MM/YYYY.

    Ho tro:
      - YYYY-MM-DD (TikTok) -> DD/MM/YYYY
      - DD-MM-YYYY (Shopee) -> DD/MM/YYYY
    Neu da la DD/MM/YYYY hoac khong khop thi tra lai nguyen van.
    """
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", date_str or "")
    if m:
        return "%s/%s/%s" % (m.group(3), m.group(2), m.group(1))
    m = re.match(r"^(\d{2})-(\d{2})-(\d{4})$", date_str or "")
    if m:
        return "%s/%s/%s" % (m.group(1), m.group(2), m.group(3))
    return date_str or ""


def extract_order_date(text: str) -> str:
    """Trich xuat ngay dat hang tu text PDF.

    Tim nhan "Thoi gian dat hang:" va lay phan ngay sau no.
    Ho tro dinh dang YYYY-MM-DD (lay den khoang trang) va DD/MM/YYYY.
    Neu khong tim thay tra ve chuoi rong.
    """
    if not text:
        return ""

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


def extract_shopee_order_date(text: str) -> str:
    """Trich xuat ngay dat hang strict sau "Ngay dat hang:".

    Tim kiem khong phan biet dau (vd "Ngay dat hang:" khop voi
    "Ng\u00e0y \u0111\u1ea1t h\u00e0ng:"). Dung regex bat gia tri ngay ngay
    sau cum marker (ho tro DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD), bo qua
    phan gio neu co. Chuan hoa ve DD/MM/YYYY. Khong fallback lay nham cac
    moc so/gio khac ngoai cum "Ngay dat hang:". Neu khong tim thay tra ve
    chuoi rong.
    """
    if not text:
        return ""
    norm = normalize_pdf_text(text)
    # Tim kiem marker khong dau de ro buoc voi text co dau (Ngay dat hang:).
    norm_for_search = _strip_diacritics(norm).lower()
    marker = "ngay dat hang:"
    idx = norm_for_search.find(marker)
    if idx == -1:
        return ""
    # Chi quet trong phan phai sau "Ngay dat hang:", khong fallback ra khac.
    # Dua tren norm_for_search (so dau/dau dau khong anh thay regex ngay).
    after = norm_for_search[idx + len(marker):]
    # Bat ngay ngay sau marker: DD-MM-YYYY / DD/MM/YYYY / YYYY-MM-DD / YYYY/MM/DD.
    # Khong bat phan gio (chi bat khoang ngay, dung khoang trang/ket thuc chuoi).
    m = re.search(
        r"(\d{2})([-/])(\d{2})\2(\d{4})|(\d{4})([-/])(\d{2})\6(\d{2})", after
    )
    if not m:
        return ""
    if m.group(1) is not None:
        # DD-DD-YYYY / DD/MM/YYYY
        d, mo, y = m.group(1), m.group(3), m.group(4)
    else:
        # YYYY-MM-DD / YYYY/MM/DD
        y, mo, d = m.group(5), m.group(7), m.group(8)
    return "%s/%s/%s" % (d, mo, y)


def format_shopee_message(
    products: list[dict], order_date: str = ""
) -> str:
    """Format danh sach san pham Shopee/SPX thanh tin nhan phan hoi (HTML).

    Mau:
        <b>Ng\u00e0y : <ngay dat hang (DD/MM/YYYY)></b>

        <b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>
                <u><i>T\u00ean S\u1ea3n Ph\u1ea9m :</i></u>  <ten (chỉ escape HTML, không bọc thẻ định dạng)>
                 <u><i>S\u1ed1 L\u01b0\u1ee3ng :</i></u> <so luong (chỉ escape HTML, không bọc thẻ định dạng)>
        <b>\u25ca S\u1ea3n Ph\u1ea9m 2 :</b>
                ...

    Moi san pham co ten_san_pham va so_luong. Giu nguyen ky tu dac biet (||).
    Escape HTML cho ten va so luong de tranh loi Telegram 400 Bad Request.
    Chi bọc <u><i>...</i></u> quanh nhãn, KHÔNG bọc thẻ định dạng quanh giá trị.
    Neu products trong tra ve chuoi rong.
    Neu khong tim thay ngay dat hang thi trong sau dau ":" trong the <b>.
    """
    if not products:
        return ""

    display_date = _convert_date_to_ddmmyyyy(order_date)

    lines: list[str] = []
    lines.append("<b>Ng\u00e0y : %s</b>" % display_date)
    lines.append("")  # dong trang giua ngay va khoi san pham dau tien
    for idx, p in enumerate(products, start=1):
        ten = html.escape(
            normalize_pdf_text(p.get("ten_san_pham", "") or ""), quote=False
        )
        sl = html.escape((p.get("so_luong") or "").strip(), quote=False)
        lines.append("<b>\u25ca S\u1ea3n Ph\u1ea9m %d :</b>" % idx)
        lines.append("        <u><i>T\u00ean S\u1ea3n Ph\u1ea9m :</i></u>  %s" % ten)
        lines.append("        <u><i>S\u1ed1 L\u01b0\u1ee3ng :</i></u> %s" % sl)
    return "\n".join(lines)


