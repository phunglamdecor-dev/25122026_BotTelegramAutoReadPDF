import logging
import re
import unicodedata

from bot import pdf_utils
from bot.shopee_parser import extract_shopee_order_date

logger = logging.getLogger(__name__)

# ============================================================================
# Cấu trúc chuẩn cho tầng phát hiện
# ============================================================================


class DetectedProductTable:
    """Kết quả phát hiện bảng/sản phẩm từ 1 trang PDF."""

    def __init__(
        self,
        source: str,
        page: int,
        headers: list[str],
        rows: list[dict],
        raw_section: str = "",
    ):
        self.source = source  # "tiktok_shop" | "shopee_spx" | "unknown"
        self.page = page  # 0-based
        self.headers = headers  # danh sách tên cột
        self.rows = rows  # mỗi row là dict {column_name: cell_value}
        self.raw_section = raw_section  # text thô của vùng đã nhận diện (debug)

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "page": self.page,
            "headers": self.headers,
            "rows": self.rows,
            "raw_section": self.raw_section,
        }

    def __repr__(self) -> str:
        return (
            f"DetectedProductTable(source={self.source!r}, page={self.page}, "
            f"headers={self.headers}, rows={len(self.rows)})"
        )


SOURCE_LABELS = {
    "tiktok_shop": "TikTok Shop",
    "shopee_spx": "Shopee / SPX",
    "unknown": "Chưa xác định",
}


def get_source_label(source: str) -> str:
    """Tra ve nhãn tieng Viet de doc cua source."""
    return SOURCE_LABELS.get(source, "Chưa xác định")


def _strip_diacritics(text: str) -> str:
    """Loại dấu tiếng Việt để so sánh không phân biệt dấu."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _norm_cell(text: str) -> str:
    """Chuẩn hóa nội dung 1 ô: gộp xuống dòng thành 1 khoảng trắng, xóa khoảng trắng thừa.

    KHÔNG trộn chữ giữa các cột/ô.
    """
    if not text:
        return ""
    text = text.replace("\ufeff", " ")
    # Gộp xuống dòng / tab / khoảng trắng liên tiếp thành 1 khoảng trắng
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _contains_marker(line: str, marker: str) -> bool:
    """Kiểm tra dòng chứa marker (không phân biệt dấu/hoa thường)."""
    return _strip_diacritics(marker.lower()) in _strip_diacritics(line.lower())


# ============================================================================
# End markers cho Shopee/SPX
# ============================================================================

SHOPEE_END_MARKERS = [
    "nguoi gui phai cam ket",
    "tien thu nguoi nhan",
    "chi dan giao hang",
    "chu ky nguoi nhan",
    "chuyen hoan sau",
    "giao hang toan quoc",
    "tuyen nv giao hang",
    "theo dieu kien dieu khoan",
]


def parse_shopee_products(text: str) -> dict:
    """Tach danh sach san pham tu text Shopee/SPX.

    Khoang vung tu sau "Noi dung hang" den truoc "Ngay dat hang:" (hoac
    moke dung cuoi phieu / het text). Tach tung muc theo so thu tu
    "1.", "2.", ... . Trong moi muc:
      - ten_san_pham: lay tu "||" den truoc ", SL:" (hoac "SL:"), strip
        khoang trang thua, giu nguyen "||". Neu khong co "||", fallback
        ve doan truoc "SL:" thay vì tra rong.
      - so_luong: lay so nguyen sau "SL:".

    Tra ve: {"ngay_dat_hang": "...", "products": [{"ten_san_pham", "so_luong"}, ...]}
    """
    if not text:
        return {"ngay_dat_hang": "", "products": []}

    # Chuuan hoa khong dau (giu nguyen xuong dong) de tim vi tri bat dau / ket thuc.
    text_norm = _strip_diacritics(text.lower())

    # Tim bat dau "Noi dung hang"
    start_marker = "noi dung hang"
    start_idx = text_norm.find(start_marker)
    if start_idx == -1:
        return {"ngay_dat_hang": "", "products": []}

    # Tim ket thuc: "Ngay dat hang:" hoac cac moke dung cuoi phieu hoac het text.
    section = text[start_idx:]
    section_norm = _strip_diacritics(section.lower())
    end_idx = len(section)
    end_markers = ["ngay dat hang:"] + [m.lower() for m in SHOPEE_END_MARKERS]
    for marker in end_markers:
        pos = section_norm.find(marker)
        if pos != -1 and pos < end_idx:
            end_idx = pos
    section = section[:end_idx]

    # Trich xuat ngay dat hang (tu toan bo text, khong chi trong section)
    ngay_dat_hang = extract_shopee_order_date(text)

    # Tach tung muc theo so thu tu "1.", "2.", ... (xu ly tren text gom xuong dong)
    items = re.split(r"\n\s*\d+\.\s+", section)
    products: list[dict] = []
    for item in items[1:]:
        item = item.strip()
        if not item:
            continue
        # Vi tri "SL:" (tim ca 2 hoa thuong)
        sl_idx = item.find("SL:")
        if sl_idx == -1:
            sl_idx = item.find("sl:")

        # ten_san_pham: tu "||" den truoc ", SL:" (hoac "SL:")
        pipe_idx = item.find("||")
        ten_san_pham = ""
        if pipe_idx != -1:
            start = pipe_idx
            end = sl_idx if (sl_idx != -1 and sl_idx > start) else len(item)
            ten_san_pham = item[start:end].strip().rstrip(",").strip()
        elif sl_idx != -1:
            # Fallback: lay doan truoc "SL:" neu khong co "||"
            ten_san_pham = item[:sl_idx].strip().rstrip(",").strip()

        # so_luong: so nguyen sau "SL:"
        so_luong = ""
        if sl_idx != -1:
            after_sl = item[sl_idx + 3:]
            m = re.match(r"\s*(\d+)", after_sl)
            if m:
                so_luong = m.group(1)

        if ten_san_pham or so_luong:
            products.append(
                {
                    "ten_san_pham": ten_san_pham,
                    "so_luong": so_luong,
                    "raw_line": item,
                }
            )

    return {"ngay_dat_hang": ngay_dat_hang, "products": products}


# ============================================================================
# TikTok Shop table detection (pdfplumber extract_tables + words by y + text)
# ============================================================================


def _looks_like_tiktok_header(headers: list[str]) -> bool:
    """Kiểm tra header có phải bảng TikTok Shop (Product Name, SKU, Qty...)."""
    if not headers:
        return False
    norm_headers = [_strip_diacritics(h.lower()) for h in headers]
    joined = " ".join(norm_headers)
    has_product = "product name" in joined or "san pham" in joined
    has_sku = "sku" in joined
    has_qty = "qty" in joined or "so luong" in joined
    return has_product and has_sku and has_qty


def _clean_table_rows(
    raw_rows: list[list], headers: list[str]
) -> list[dict]:
    """Làm sạch rows từ extract_tables: mỗi ô chuẩn hóa, không trộn cột."""
    cleaned: list[dict] = []
    n_cols = len(headers)
    for row in raw_rows:
        if not row or all((cell is None or str(cell).strip() == "") for cell in row):
            continue
        row_dict: dict = {}
        for i in range(n_cols):
            cell = row[i] if i < len(row) else None
            row_dict[headers[i]] = _norm_cell(str(cell)) if cell is not None else ""
        cleaned.append(row_dict)
    return cleaned


def _looks_like_tiktok_text(text: str) -> bool:
    """Kiểm tra text có phải TikTok Shop theo cụm từ (cách 3).

    Nhận diện khi text chứa đồng thời:
      - "product name" và "qty", hoặc
      - "qty total:" và "order id:"
    """
    if not text:
        return False
    norm = _strip_diacritics(text.lower())
    cond_a = ("product name" in norm and "qty" in norm)
    cond_b = ("qty total:" in norm and "order id:" in norm)
    return cond_a or cond_b


def _words_by_y(page) -> list[dict]:
    """Trả về danh sách words từ pdfplumber page với tọa độ x0, x1, top, bottom."""
    words = []
    try:
        page_words = page.extract_words(keep_blank_chars=False, use_text_flow=False) or []
    except Exception:
        return words
    for w in page_words:
        words.append(
            {
                "text": w.get("text", ""),
                "x0": w.get("x0", 0),
                "x1": w.get("x1", 0),
                "top": w.get("top", 0),
                "bottom": w.get("bottom", 0),
            }
        )
    return words


def _group_words_by_yband(words: list[dict], y_tolerance: float = 3.0) -> list[list[dict]]:
    """Nhóm words thành các dải y (y-band) gần nhau."""
    if not words:
        return []
    sorted_words = sorted(words, key=lambda w: (w["top"], w["x0"]))
    bands: list[list[dict]] = []
    current_band: list[dict] = []
    current_top = None
    for w in sorted_words:
        if current_top is None or abs(w["top"] - current_top) <= y_tolerance:
            current_band.append(w)
            current_top = w["top"] if current_top is None else current_top
        else:
            bands.append(current_band)
            current_band = [w]
            current_top = w["top"]
    if current_band:
        bands.append(current_band)
    return bands


# ============================================================================
# TikTok Shop table detection (coordinate-based, no extract_tables() dependency)
# ============================================================================

_HEADER_KEYWORDS = {
    "product_name": {"product", "tensanpham", "tensp", "sanpham"},
    "name": {"name", "ten"},
    "sku": {"sku", "ma", "m\u00e3"},
    "seller": {"seller", "nguoiban", "ng\u01b0\u1eddi b\u00e1n"},
    "qty": {"qty", "sl", "soluong", "s\u1ed1 l\u01b0\u1ee3ng"},
}

_STOP_MARKERS = ("qty total:", "order id:")


def _word_type(text: str) -> str | None:
    """Phân loại 1 từ header theo từ khóa (không dấu, hoa thường)."""
    t = _strip_diacritics(text or "").lower().strip()
    for key, kws in _HEADER_KEYWORDS.items():
        if t in kws:
            return key
    return None


def _same_line(a: dict, b: dict, y_tol: float = 6.0) -> bool:
    return abs(a["top"] - b["top"]) <= y_tol


def _span(w: dict) -> tuple[float, float]:
    return (w["x0"], w["x1"])


def _merge_span(words: list[dict]) -> tuple[float, float]:
    return (min(w["x0"] for w in words), max(w["x1"] for w in words))


def _identify_header_columns(header_words: list[dict]) -> list[dict]:
    """Xác định các cột từ các từ header.

    Hỗ trợ header bẻ 2 dòng (Product / Name). Ưu tiên ghép "Seller" + "SKU"
    trước khi gán "SKU" đơn lẻ, tránh nhầm cột. Trả về danh sách dict
    {key, span, label} sắp xếp theo x_center của span tăng dần.
    """
    classified: dict[str, list[dict]] = {k: [] for k in _HEADER_KEYWORDS}
    for w in header_words:
        key = _word_type(w["text"])
        if key:
            classified[key].append(w)

    columns: list[dict] = []
    used_sku: set[int] = set()

    # Ưu tiên ghép "Seller" + "SKU" trước khi gán "SKU".
    for s in classified["seller"]:
        paired = False
        for i, sk in enumerate(classified["sku"]):
            if i in used_sku:
                continue
            if _same_line(s, sk) and sk["x0"] >= s["x1"] - 2.0:
                columns.append(
                    {
                        "key": "seller_sku",
                        "span": _merge_span([s, sk]),
                        "label": "Seller SKU",
                    }
                )
                used_sku.add(i)
                paired = True
                break
        if not paired:
            columns.append(
                {"key": "seller_sku", "span": _span(s), "label": "Seller SKU"}
            )

    for i, sk in enumerate(classified["sku"]):
        if i not in used_sku:
            columns.append({"key": "sku", "span": _span(sk), "label": "SKU"})

    pn_words = classified["product_name"] + classified["name"]
    if pn_words:
        columns.append(
            {
                "key": "product_name",
                "span": _merge_span(pn_words),
                "label": "Product Name",
            }
        )

    for q in classified["qty"]:
        columns.append({"key": "qty", "span": _span(q), "label": "Qty"})

    columns.sort(key=lambda c: (c["span"][0] + c["span"][1]) / 2)
    return columns


def _compute_col_ranges(
    columns: list[dict], page, header_bottom: float
) -> list[tuple[float, float]]:
    """Tính biên cột.

    Ưu tiên dùng các đoạn đường kẻ ngang ngay dưới header (horizontal_edges /
    lines) làm ranh giới cột; ngược lại dùng x0 của các cột header liền kề.
    Cột đầu mở rộng về mép trái, cột cuối mở rộng tới mép phải.
    """
    page_width = getattr(page, "width", 0) or 0
    segs: set[tuple[float, float]] = set()
    for e in getattr(page, "horizontal_edges", None) or []:
        if header_bottom - 2.0 <= e["top"] <= header_bottom + 6.0:
            segs.add((round(e["x0"], 1), round(e["x1"], 1)))
    for l in getattr(page, "lines", None) or []:
        if abs(l["top"] - l["bottom"]) < 1.0 and header_bottom - 2.0 <= l[
            "top"
        ] <= header_bottom + 6.0:
            segs.add((round(l["x0"], 1), round(l["x1"], 1)))

    merged: list[list[float]] = []
    for s0, s1 in sorted(segs):
        if merged and s0 < merged[-1][1]:  # chỉ gộp khi chồng lấp thực sự
            merged[-1][1] = max(merged[-1][1], s1)
        else:
            merged.append([s0, s1])
    merged = [(round(a, 1), round(b, 1)) for a, b in merged]

    n = len(columns)
    ranges: list[tuple[float, float]] | None = None
    if len(merged) == n:
        ranges = list(merged)
    elif len(merged) > n:
        picked: list[tuple[float, float]] = []
        for c in columns:
            cmid = (c["span"][0] + c["span"][1]) / 2
            best = min(merged, key=lambda s: abs((s[0] + s[1]) / 2 - cmid))
            picked.append(best)
        uniq = sorted(set(picked))
        if len(uniq) == n:
            ranges = list(uniq)
    if ranges is None:
        # Fallback: ranh giới theo x0 của các cột header liền kề
        effective_width = page_width or max(c["span"][1] for c in columns)
        starts = [c["span"][0] for c in columns]
        ranges = [
            (starts[i], starts[i + 1]) for i in range(n - 1)
        ] + [(starts[-1], effective_width)]

    # Cột đầu mở rộng về mép trái, cột cuối mở rộng tới mép phải.
    if ranges:
        left = min(c["span"][0] for c in columns)
        right = max(page_width, max(c["span"][1] for c in columns))
        ranges[0] = (min(left, ranges[0][0]), ranges[0][1])
        ranges[-1] = (ranges[-1][0], max(right, ranges[-1][1]))
    return ranges


def _compute_y_bottom(
    page, bands: list[list[dict]], header_band_idx: int, y_top: float, col_ranges: list[tuple[float, float]]
) -> float:
    """Xác định y_bottom: đường kẻ ngang đóng bảng hoặc mốc dừng chữ đầu tiên."""
    table_width = (
        (col_ranges[-1][1] - col_ranges[0][0]) if col_ranges else getattr(page, "width", 0)
    )
    y_bottom = float(getattr(page, "height", 0) or 0)
    # Đường kẻ ngang rộng (khung dưới bảng) ngay dưới header.
    for e in getattr(page, "horizontal_edges", None) or []:
        if (
            e["top"] > y_top + 1.0
            and (e["x1"] - e["x0"]) >= 0.7 * table_width
            and e["top"] < y_bottom
        ):
            y_bottom = e["top"]
    for l in getattr(page, "lines", None) or []:
        if (
            abs(l["top"] - l["bottom"]) < 1.0
            and l["top"] > y_top + 1.0
            and (l["x1"] - l["x0"]) >= 0.7 * table_width
            and l["top"] < y_bottom
        ):
            y_bottom = l["top"]
    # Mốc dừng từ chữ: "Qty Total:", "Order ID:" chân trang.
    for i in range(header_band_idx + 1, len(bands)):
        band_text = " ".join(w["text"] for w in bands[i])
        band_norm = _strip_diacritics(band_text.lower())
        if any(m in band_norm for m in _STOP_MARKERS):
            band_top = min(w["top"] for w in bands[i])
            if band_top < y_bottom:
                y_bottom = band_top
            break
    if y_bottom <= y_top:
        y_bottom = max(w["bottom"] for w in [w for b in bands for w in b])
    return y_bottom


def _row_starts(
    data_words: list[dict],
    col_ranges: list[tuple[float, float]],
    qty_key_idx: int | None,
    col_keys: list[str],
    y_top: float,
    y_bottom: float,
) -> list[float]:
    """Lấy tọa độ y neo chia hàng (cột Qty, fallback đầu cột Product Name)."""
    starts: set[float] = set()

    def tops_of(col_idx: int | None) -> list[float]:
        if col_idx is None:
            return []
        c0, c1 = col_ranges[col_idx]
        found = []
        for w in data_words:
            xc = (w["x0"] + w["x1"]) / 2
            if c0 <= xc <= c1:
                found.append(w["top"])
        return found

    if qty_key_idx is not None:
        starts.update(tops_of(qty_key_idx))
    if not starts and "product_name" in col_keys:
        pn_idx = col_keys.index("product_name")
        starts.update(tops_of(pn_idx))
    return sorted(t for t in starts if y_top <= t < y_bottom)


def _assign_column(w: dict, col_ranges: list[tuple[float, float]], tol: float = 3.0) -> int | None:
    """Gán 1 từ vào cột theo x_center (x0 với nới nhẹ làm dự phòng)."""
    xc = (w["x0"] + w["x1"]) / 2.0
    for i, (c0, c1) in enumerate(col_ranges):
        if c0 <= xc <= c1:
            return i
    for i, (c0, c1) in enumerate(col_ranges):
        if c0 - tol <= w["x0"] <= c1 + tol:
            return i
    return None


def _detect_tiktok_by_words(
    page, page_idx: int
) -> DetectedProductTable | None:
    """Cách 2: Tìm header TikTok Shop bằng tọa độ words (không cần extract_tables()).

    - Dùng page.extract_words(keep_blank_chars=False, use_text_flow=False).
    - Ghép từ cùng cụm theo dải top (±5pt) để nhận diện Product Name, SKU,
      Seller SKU, Qty (hỗ trợ cụm tách 2 dòng "Product"/"Name"; ưu tiên ghép
      "Seller" + "SKU" trước khi gán "SKU").
    - Sắp xếp header theo x_center tăng dần, tính biên cột bằng midpoint giữa
      các cột liền kề (hoặc đoạn đường kẻ ngang dưới header khi có).
    - Khoanh ROI [y_top, y_bottom], phân dải hàng theo đường kẻ ngang /
      tọa độ cột Qty, gán ô và nối nội bộ không trộn cột.
    - Kiểm tra hợp lệ: tối thiểu 3/4 header, ít nhất 1 Qty dạng số.
    """
    words = _words_by_y(page)
    if not words:
        return None

    bands = _group_words_by_yband(words, y_tolerance=5.0)

    # ---- Tìm band header (chứa qty và ít nhất một từ định danh cột) ----
    header_band_idx: int | None = None
    for i, band in enumerate(bands):
        types = {_word_type(w["text"]) for w in band if _word_type(w["text"])}
        if "qty" in types and types & {
            "product_name",
            "name",
            "sku",
            "seller",
        }:
            header_band_idx = i
            break
    if header_band_idx is None:
        return None

    # Hỗ trợ header bẻ 2 dòng: gom band kế tiếp nếu cách nhau <=6pt và có từ header.
    header_words = list(bands[header_band_idx])
    if header_band_idx + 1 < len(bands):
        nxt = bands[header_band_idx + 1]
        gap = min(w["top"] for w in nxt) - max(w["bottom"] for w in bands[header_band_idx])
        if 0 <= gap <= 6.0 and any(_word_type(w["text"]) for w in nxt):
            header_words.extend(nxt)

    columns = _identify_header_columns(header_words)
    col_keys = [c["key"] for c in columns]
    required = {"product_name", "sku", "seller_sku", "qty"}
    matched = sum(1 for k in required if k in col_keys)
    if "product_name" not in col_keys or "qty" not in col_keys or matched < 3:
        return None

    header_bottom = max(w["bottom"] for w in header_words)
    col_ranges = _compute_col_ranges(columns, page, header_bottom)

    qty_key_idx = col_keys.index("qty") if "qty" in col_keys else None

    # ---- Vùng dữ liệu [y_top, y_bottom] ----
    y_top = header_bottom + 3.0
    y_bottom = _compute_y_bottom(page, bands, header_band_idx, y_top, col_ranges)

    data_words = [w for w in words if y_top <= w["top"] < y_bottom]
    if not data_words:
        return None

    # ---- Phân dải hàng và gán ô ----
    starts = _row_starts(data_words, col_ranges, qty_key_idx, col_keys, y_top, y_bottom)
    if not starts:
        starts = [y_top]
    edges = starts + [y_bottom]

    rows: list[dict] = []
    for i in range(len(starts)):
        b0, b1 = edges[i], edges[i + 1]
        row_words = [w for w in data_words if b0 - 1.0 <= w["top"] < b1]
        if not row_words:
            continue
        cells: dict[int, list[dict]] = {ci: [] for ci in range(len(columns))}
        for w in row_words:
            ci = _assign_column(w, col_ranges)
            if ci is not None:
                cells[ci].append(w)
        row: dict = {}
        for ci, key in enumerate(col_keys):
            cell_words = sorted(cells[ci], key=lambda w: (round(w["top"], 1), w["x0"]))
            row[key] = _norm_cell(" ".join(w["text"] for w in cell_words))
        if any(v.strip() for v in row.values()):
            rows.append(row)

    # ---- Kiểm tra hợp lệ ----
    if not rows:
        return None
    if qty_key_idx is not None:
        has_numeric_qty = any(
            row["qty"].strip()
            and row["qty"].strip().replace(".", "", 1).isdigit()
            for row in rows
        )
        if not has_numeric_qty:
            return None

    headers = list(col_keys)
    lines = [" | ".join(headers)]
    lines.extend(" | ".join(row.get(h, "") for h in headers) for row in rows)
    raw_section = "\n".join(lines)
    return DetectedProductTable(
        source="tiktok_shop",
        page=page_idx,
        headers=headers,
        rows=rows,
        raw_section=raw_section,
    )


def detect_tiktok_shop_tables(pdf_path: str) -> list[DetectedProductTable]:
    """Phát hiện bảng TikTok Shop bằng 3 cách (ưu tiên theo thứ tự):

    Cách 1: pdfplumber extract_tables() (có viền).
    Cách 2: Tìm header theo tọa độ words trên cùng một vùng y (không cần viền).
    Cách 3: Fallback trong text - nếu text chứa đồng thời ("product name" và "qty")
            hoặc ("qty total:" và "order id:") -> source="tiktok_shop".

    Trả về danh sách DetectedProductTable (có thể nhiều trang).
    """
    results: list[DetectedProductTable] = []
    try:
        import pdfplumber
    except ImportError:
        logger.error("Thiếu thư viện pdfplumber, không thể phát hiện bảng TikTok Shop")
        return results

    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                result: DetectedProductTable | None = None

                # ---- Cách 1: extract_tables() ----
                try:
                    tables = page.extract_tables() or []
                except Exception as exc:
                    logger.warning(
                        "extract_tables lỗi trang %d: %s", page_idx, exc
                    )
                    tables = []

                for table in tables:
                    if not table or len(table) < 2:
                        continue
                    raw_headers = table[0]
                    headers = [
                        _norm_cell(str(h)) if h is not None else ""
                        for h in raw_headers
                    ]
                    if not _looks_like_tiktok_header(headers):
                        continue
                    rows = _clean_table_rows(table[1:], headers)
                    raw_section = "\n".join(
                        " | ".join(
                            _norm_cell(str(c)) if c is not None else ""
                            for c in row
                        )
                        for row in table
                    )
                    result = DetectedProductTable(
                        source="tiktok_shop",
                        page=page_idx,
                        headers=headers,
                        rows=rows,
                        raw_section=raw_section,
                    )
                    break  # tìm thấy qua cách 1, dừng

                # ---- Cách 2: words by y-band (nếu cách 1 chưa tìm thấy) ----
                if result is None:
                    result = _detect_tiktok_by_words(page, page_idx)

                if result is not None:
                    logger.info(
                        "PHAT HIEN TIKTOK_SHOP trang %d: %d hang",
                        page_idx,
                        len(result.rows),
                    )
                    results.append(result)

                # ---- Cách 3: text fallback (nếu cả 1 và 2 chưa tìm thấy) ----
                if result is None:
                    try:
                        page_text = page.extract_text() or ""
                    except Exception:
                        page_text = ""
                    if _looks_like_tiktok_text(page_text):
                        result = DetectedProductTable(
                            source="tiktok_shop",
                            page=page_idx,
                            headers=[],
                            rows=[],
                            raw_section=page_text[:500],
                        )
                        logger.info(
                            "PHAT HIEN TIKTOK_SHOP (text fallback) trang %d",
                            page_idx,
                        )
                        results.append(result)

    except Exception as exc:
        logger.error("Lỗi mở PDF bằng pdfplumber: %s", exc)

    return results


def _extract_order_id_from_words(words: list[dict]) -> str:
    """Trích xuất Order ID từ danh sách words của 1 trang.

    Tìm từ "Order" hoặc "ID:" rồi lấy từ liền sau chứa số.
    """
    order_id = ""
    for i, w in enumerate(words):
        t = (w.get("text") or "").strip()
        if t.lower() in ("order", "order id", "id:"):
            # Lấy từ kế tiếp có chứa chữ số
            for j in range(i + 1, min(i + 4, len(words))):
                nt = (words[j].get("text") or "").strip()
                if nt and any(c.isdigit() for c in nt):
                    order_id = nt.rstrip(",")
                    break
            if order_id:
                break
    return order_id


def _row_signature(row: dict, order_id: str) -> tuple:
    """Tạo khóa dedup: (order_id, sku_chuan_hoa, qty_chuan_hoa)."""
    sku = re.sub(r"\s+", " ", (row.get("sku") or "")).strip()
    qty = re.sub(r"\s+", " ", (row.get("qty") or "")).strip()
    return (order_id, sku, qty)


def merge_tiktok_tables(
    results: list[DetectedProductTable],
) -> DetectedProductTable:
    """Nối rows từ nhiều trang (DetectedProductTable) thành 1 bảng.

    - Giữ thứ tự trang tăng dần, trong mỗi trang giữ thứ tự hàng.
    - Chỉ loại bỏ hàng trùng lặp hoàn toàn: cùng Order ID + cùng SKU +
      cùng Qty (sau chuẩn hóa khoảng trắng).
    - KHÔNG deduplicate theo Product Name hoặc tiền tố SKU.
    """
    merged_rows: list[dict] = []
    seen: set[tuple] = set()
    order_id = ""
    all_headers: list[str] = []
    source_pages: list[int] = []

    # Sap xep theo trang de dam bao thu tu page 0, 1, 2...
    ordered = sorted(results, key=lambda r: r.page)

    for res in ordered:
        if res.source != "tiktok_shop" or not res.rows:
            continue
        if not order_id:
            order_id = getattr(res, "_order_id", "") or ""
        all_headers = list(res.headers) or all_headers
        source_pages.append(res.page)
        for row in res.rows:
            page_order_id = getattr(row, "_order_id", None) or order_id
            sig = _row_signature(row, page_order_id)
            if sig in seen:
                continue
            seen.add(sig)
            merged_rows.append(row)

    headers = all_headers or ["product_name", "sku", "seller_sku", "qty"]
    raw_section = "\n".join(
        [" | ".join(headers)]
        + [" | ".join(row.get(h, "") for h in headers) for row in merged_rows]
    )
    combined = DetectedProductTable(
        source="tiktok_shop",
        page=source_pages[0] if source_pages else 0,
        headers=headers,
        rows=merged_rows,
        raw_section=raw_section,
    )
    combined._order_id = order_id
    return combined


def detect_tiktok_shop_all_pages(pdf_path: str) -> DetectedProductTable | None:
    """Phát hiện bảng TikTok Shop trên TẤT CẢ trang, sau đó gộprows.

    Mỗi trang có header lap lai duoc tao ROI moi, khong bo qua trang 2.
    Sau do gộp rows theo thuong trang va khử trùng lặp an toàn.
    """
    results = detect_tiktok_shop_tables(pdf_path)
    if not results:
        return None
    # Gán order_id cho từng kết quả từ trang của nó
    try:
        import pdfplumber

        with pdfplumber.open(pdf_path) as pdf:
            for res in results:
                if res.page < len(pdf.pages):
                    page = pdf.pages[res.page]
                    words = page.extract_words(
                        keep_blank_chars=False, use_text_flow=False
                    )
                    res._order_id = _extract_order_id_from_words(words)
    except Exception:
        for res in results:
            res._order_id = getattr(res, "_order_id", "") or ""

    merged = merge_tiktok_tables(results)
    return merged if merged.rows else None


# ============================================================================
# Shopee/SPX block detection (text-based)
# ============================================================================


def detect_shopee_spx_block(text: str, page_idx: int = 0) -> DetectedProductTable | None:
    """Phát hiện khối 'Nội dung hàng' trong text PDF Shopee/SPX.

    Trả về DetectedProductTable(source="shopee_spx", ...) hoặc None.
    Mỗi row có các trường: ten_san_pham, so_luong, raw_line.
    """
    if not text:
        return None

    # Xac dinh co ton tai khoi "Noi dung hang" (de tra None neu khong co).
    norm_for_search = text.replace("\ufeff", " ")
    norm_for_search = re.sub(r"\s+", " ", norm_for_search)

    # Tim vi tri bat dau "Noi dung hang" (khong dau)
    start_marker_norm = _strip_diacritics("Noi dung hang").lower()
    text_norm = _strip_diacritics(norm_for_search.lower())
    start_pos = text_norm.find(start_marker_norm)
    if start_pos == -1:
        # Thu tim linh khoang (khoang trang giua cac ky tu)
        marker_chars = [c for c in start_marker_norm if c != " "]
        pattern = r"\s*".join(re.escape(c) for c in marker_chars)
        m = re.search(pattern, text_norm, flags=re.IGNORECASE)
        if not m:
            return None
        start_pos = m.start()

    # Bo tach cac san pham va ngay dat hang tu toan bo text
    parsed = parse_shopee_products(text)
    products = parsed.get("products", [])
    if not products:
        return None

    # Xac dinh header (dong "Tong SL...") neu co
    header = None
    for p in products:
        line_norm = _norm_cell(p.get("raw_line", ""))
        if _strip_diacritics("tong sl") in _strip_diacritics(line_norm.lower()):
            header = line_norm
            break

    rows: list[dict] = []
    for p in products:
        rows.append(
            {
                "ten_san_pham": p.get("ten_san_pham", ""),
                "so_luong": p.get("so_luong", ""),
                "raw_line": p.get("raw_line", ""),
            }
        )

    # Luu ngay dat hang vao bang de handler su dung
    ngay_dat_hang = parsed.get("ngay_dat_hang", "") or ""
    raw_section = "\n".join(p.get("raw_line", "") for p in products)
    result = DetectedProductTable(
        source="shopee_spx",
        page=page_idx,
        headers=[header] if header else [],
        rows=rows,
        raw_section=raw_section,
    )
    result._order_date = ngay_dat_hang
    return result


# ============================================================================
# Multi-platform detection entry point
# ============================================================================


def detect_product_table(pdf_path: str, page_idx: int = 0) -> DetectedProductTable:
    """Điểm vào chính: phát hiện bảng/sản phẩm từ 1 trang PDF.

    Ưu tiên:
      1. TikTok Shop (bảng có cột Product Name / SKU / Qty qua pdfplumber extract_tables)
      2. Shopee/SPX (khối 'Nội dung hàng' qua text)
      3. unknown (trả về rows rỗng để luồng cũ xử lý tiếp)
    """
    # Thử TikTok Shop trên toàn bộ trang (hỗ trợ bảng lặp lại trên nhiều trang)
    tiktok_results = detect_tiktok_shop_tables(pdf_path)
    if tiktok_results:
        merged = detect_tiktok_shop_all_pages(pdf_path)
        if merged is not None:
            logger.info(
                "PHAT HIEN TIKTOK_SHOP tat ca trang: %d hang (trang %s)",
                len(merged.rows),
                ", ".join(str(r.page) for r in tiktok_results),
            )
            return merged

    # Nếu không có bảng TikTok, thử Shopee/SPX qua extract_text
    try:
        text = pdf_utils.extract_text(pdf_path)
    except Exception as exc:
        logger.error("Lỗi extract_text cho %s: %s", pdf_path, exc)
        text = ""

    shopee_result = detect_shopee_spx_block(text, page_idx)
    if shopee_result is not None:
        logger.info(
            "PHAT HIEN SHOPEE_SPX trang %d: %d hang", page_idx, len(shopee_result.rows)
        )
        return shopee_result

    # Unknown
    logger.info("KHONG PHAT HIEN BANG/SAN PHAM trang %d", page_idx)
    return DetectedProductTable(
        source="unknown",
        page=page_idx,
        headers=[],
        rows=[],
        raw_section="",
    )


def detect_product_table_all_pages(pdf_path: str) -> list[DetectedProductTable]:
    """Phát hiện trên toàn bộ trang PDF, trả về danh sách kết quả.

    Với TikTok Shop: gộp tất cả trang thành 1 kết quả (không trùng lặp).
    Với các nguồn khác: trả về kết quả theo từng trang.
    """
    # TikTok Shop luôn xử lý toàn bộ trang và gộp rows
    tiktok_result = detect_tiktok_shop_all_pages(pdf_path)
    if tiktok_result is not None:
        return [tiktok_result]

    results: list[DetectedProductTable] = []
    try:
        import pdfplumber

        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
    except Exception:
        total_pages = 1

    for page_idx in range(total_pages):
        results.append(detect_product_table(pdf_path, page_idx))
    return results
