import logging
import re
import unicodedata

from bot import pdf_utils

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

# ============================================================================
# TikTok Shop table detection (ROI by Y + split columns by X of header)
# ============================================================================

TIKO_HEADER_KEYWORDS = ("product name", "sku", "seller sku", "qty")
TIKTOK_STOP_MARKERS = ("qty total:", "order id:", "order date:")
TIKO_HEADER_Y_TOLERANCE = 8.0  # cho phép từ rời trên cùng dòng header (tăng từ 6.0)


def _words_of_page(page) -> list[dict]:
    """Trả về danh sách words từ pdfplumber page với tọa độ x0, x1, top, bottom."""
    words: list[dict] = []
    try:
        page_words = page.extract_words() or []
    except Exception:
        return words
    for w in page_words:
        words.append(
            {
                "text": w.get("text", ""),
                "x0": float(w.get("x0", 0)),
                "x1": float(w.get("x1", 0)),
                "top": float(w.get("top", 0)),
                "bottom": float(w.get("bottom", 0)),
            }
        )
    return words


def _group_by_yband(words: list[dict], y_tolerance: float = 3.0) -> list[list[dict]]:
    """Nhóm words thành các dải y (y-band) gần nhau, sắp xếp theo (top, x0).

    Sử dụng chuỗi: từ mới được gộp vào band nếu khoảng cách top với từ TRUỚC ĐÓ
    <= y_tolerance (không so sánh với từ đầu tiên của band).
    """
    if not words:
        return []
    sorted_words = sorted(words, key=lambda w: (round(w["top"], 1), w["x0"]))
    bands: list[list[dict]] = []
    current_band: list[dict] = []
    current_top: float | None = None
    for w in sorted_words:
        if current_top is None or abs(w["top"] - current_top) <= y_tolerance:
            current_band.append(w)
            current_top = w["top"]
        else:
            bands.append(current_band)
            current_band = [w]
            current_top = w["top"]
    if current_band:
        bands.append(current_band)
    return bands


def _band_text(band: list[dict]) -> str:
    """Nối văn bản của 1 y-band, sắp xếp theo x0."""
    return " ".join(w["text"] for w in sorted(band, key=lambda w: w["x0"]))


def _identify_header_columns(header_words: list[dict]) -> list[dict] | None:
    """Xác định các cột header từ các từ header.

    Gộp các từ header kề nhau (khoảng cách < 15px) thành tên cột duy nhất.
    Trả về: [{"text": "Product Name", "x0": <x0 của từ đầu>, "x1": <x1 của từ cuối>}, ...]
    """
    if not header_words:
        return None
    sorted_words = sorted(header_words, key=lambda w: w["x0"])
    merged: list[dict] = []
    current = dict(sorted_words[0])
    for w in sorted_words[1:]:
        if w["x0"] - current["x1"] < 15:
            current["text"] = current["text"] + " " + w["text"]
            current["x1"] = w["x1"]
        else:
            merged.append(current)
            current = dict(w)
    if current is not None:
        merged.append(current)
    return merged


def _compute_column_boundaries(merged_headers: list[dict]) -> list[tuple[float, float]]:
    """Tính ranh giới cột từ x0 của các merged header.

    Ranh giới giữa cột i và cột i+1 là midpoint(x0[i], x0[i+1]).
    Cột đầu mở rộng từ -inf, cột cuối mở rộng tới +inf.
    """
    n = len(merged_headers)
    if n == 0:
        return []
    boundaries: list[tuple[float, float]] = []
    for i in range(n):
        if i == 0:
            left = float("-inf")
        else:
            left = (merged_headers[i - 1]["x0"] + merged_headers[i]["x0"]) / 2.0
        if i + 1 < n:
            right = (merged_headers[i]["x0"] + merged_headers[i + 1]["x0"]) / 2.0
        else:
            right = float("inf")
        boundaries.append((left, right))
    return boundaries


def _find_tiktok_header_band(words: list[dict]) -> list[dict] | None:
    """Tìm y-band chứa header TikTok Shop: Product Name, SKU, Qty (có thể có Seller SKU).

    Cho phép từ rời (ví dụ: "Seller" + "SKU" tách nhau) với sai số top
    ±TIKO_HEADER_Y_TOLERANCE pt. Sử dụng chuỗi: từ mới được gộp vào band nếu
    khoảng cách top với từ TRUỚC ĐÓ <= y_tolerance.
    """
    bands = _group_by_yband(words, y_tolerance=TIKO_HEADER_Y_TOLERANCE)
    for band in bands:
        band_norm = _strip_diacritics(_band_text(band).lower())
        has_product = "product name" in band_norm
        has_sku = "sku" in band_norm
        has_qty = "qty" in band_norm
        if has_product and has_sku and has_qty:
            return band
    return None


def _find_stop_marker_y(
    words: list[dict], header_bottom: float
) -> float | None:
    """Tìm y của dòng chứa 'Qty Total:' hoặc 'Order ID:' ngay dưới header."""
    for w in words:
        if w["top"] < header_bottom:
            continue
        w_norm = _strip_diacritics(w["text"].lower())
        if any(marker in w_norm for marker in TIKTOK_STOP_MARKERS):
            return w["bottom"]
    return None


def _split_columns_by_x(
    header_words: list[dict], data_words: list[dict]
) -> list[dict]:
    """Chia cột theo tọa độ X thực tế của header (dùng midpoint làm ranh giới).

    Quy trình:
      1. Gộp các từ header kề nhau thành tên cột duy nhất (Product Name, SKU, Seller SKU, Qty).
      2. Tính ranh giới cột từ midpoint(x0[i], x0[i+1]). Cột "Qty" mở rộng tới +inf.
      3. Gán từng word dữ liệu vào cột chứa word["x0"].
      4. Sắp xếp bucket theo (top, x0), nối thành chuỗi liền mạch trong từng ô.
      5. KHÔNG trộn chữ sang cột khác.
    """
    if not header_words:
        return []

    merged_headers = _identify_header_columns(header_words)
    if not merged_headers:
        return []

    headers = [w["text"] for w in merged_headers]
    col_edges = _compute_column_boundaries(merged_headers)
    n_cols = len(col_edges)

    # Sắp xếp data words theo (top, x0)
    data_sorted = sorted(data_words, key=lambda w: (round(w["top"], 1), w["x0"]))

    rows: dict[float, list[str]] = {}  # top -> [col_values...]
    for w in data_sorted:
        wx0 = w["x0"]
        col_idx = -1
        for ci, (c0, c1) in enumerate(col_edges):
            if c0 <= wx0 < c1 or (ci == n_cols - 1 and wx0 >= c0):
                col_idx = ci
                break
        if col_idx < 0:
            continue
        key = round(w["top"], 1)
        if key not in rows:
            rows[key] = [""] * n_cols
        if rows[key][col_idx]:
            rows[key][col_idx] += " " + w["text"]
        else:
            rows[key][col_idx] = w["text"]

    # Xây dựng danh sách rows, sắp xếp theo top
    result_rows: list[dict] = []
    for key in sorted(rows.keys()):
        col_values = rows[key]
        row_dict: dict = {}
        for ci, h in enumerate(headers):
            row_dict[h] = _norm_cell(col_values[ci]) if ci < len(col_values) else ""
        if any(v.strip() for v in col_values):
            result_rows.append(row_dict)
    return result_rows


def _extract_tiktok_by_x_coords(
    page, page_idx: int
) -> DetectedProductTable | None:
    """Trích xuất bảng TikTok Shop bằng ROI theo Y + chia cột theo X của header.

    Quy trình:
      1. Tìm y-band header chứa "Product Name", "SKU", "Seller SKU", "Qty".
      2. Xác định y_top = bottom của header band, y_bottom = top của "Qty Total:" / "Order ID:".
      3. Chỉ lấy words nằm trong [y_top, y_bottom] để gán cột (ROI cố định).
      4. Tính ranh giới cột từ midpoint(x0 của header), gán từng word vào đúng cột.
      5. Nối mảnh trong cột theo (top, x0), KHÔNG trộn chữ sang cột khác.
    """
    words = _words_of_page(page)
    if not words:
        return None

    header_band = _find_tiktok_header_band(words)
    if header_band is None:
        logger.debug(
            "TikTok: khong tim thay header band tren trang %d", page_idx
        )
        return None

    header_bottom = max(w["bottom"] for w in header_band)
    stop_y = _find_stop_marker_y(words, header_bottom)

    # Lấy words dữ liệu trong ROI: [header_bottom, stop_y)
    data_words = [
        w for w in words
        if w["bottom"] > header_bottom and (stop_y is None or w["top"] < stop_y)
    ]

    if not data_words:
        logger.debug(
            "TikTok: khong co du lieu trong ROI trang %d (header_bottom=%.1f, stop_y=%s)",
            page_idx, header_bottom, stop_y,
        )
        return None

    # Chia cột theo tọa độ X thực tế của header
    rows = _split_columns_by_x(header_band, data_words)
    if not rows:
        logger.debug(
            "TikTok: khong tach duoc cot tu du lieu trang %d", page_idx
        )
        return None

    # Headers từ merged header words
    merged_headers = _identify_header_columns(header_band)
    headers = [w["text"] for w in merged_headers] if merged_headers else []

    # Chuẩn hóa rows theo headers
    normalized_rows: list[dict] = []
    for row in rows:
        row_dict: dict = {}
        for ci, h in enumerate(headers):
            row_dict[h] = row.get(h, "") if ci < len(headers) else ""
        if any(v.strip() for v in row_dict.values()):
            normalized_rows.append(row_dict)

    if not normalized_rows:
        return None

    raw_section = _band_text(header_band) + "\n" + "\n".join(
        " | ".join(row.get(h, "") for h in headers) for row in normalized_rows
    )
    return DetectedProductTable(
        source="tiktok_shop",
        page=page_idx,
        headers=headers,
        rows=normalized_rows,
        raw_section=raw_section,
    )


def detect_tiktok_shop_tables(pdf_path: str) -> list[DetectedProductTable]:
    """Phát hiện bảng TikTok Shop bằng ROI theo Y + chia cột theo X.

    Ưu tiên:
      1. Chia cột theo tọa độ X của header (ROI theo Y) - cách chính.
      2. extract_tables() trên toàn trang làm đối chiếu (nếu cột số khớp).
      3. Fallback text - nếu text chứa ("product name" và "qty") hoặc
         ("qty total:" và "order id:") -> source="tiktok_shop" nhung rows rong.

    Trả về danh sách DetectedProductTable (có thể nhiều trang).
    """
    results: list[DetectedProductTable] = []
    try:
        import pdfplumber
    except ImportError:
        logger.error("Thieu thu vien pdfplumber, khong the phat hien bang TikTok Shop")
        return results

    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                result: DetectedProductTable | None = None

                # ---- Cách chính: ROI theo Y + chia cột theo X ----
                try:
                    result = _extract_tiktok_by_x_coords(page, page_idx)
                except Exception as exc:
                    logger.warning(
                        "TikTok X-coords loi trang %d: %s", page_idx, exc
                    )
                    result = None

                if result is not None and len(result.rows) > 0:
                    logger.info(
                        "PHAT HIEN TIKTOK_SHOP (X-coords) trang %d: %d hang",
                        page_idx,
                        len(result.rows),
                    )
                    results.append(result)
                    continue

                # ---- Cách đối chiếu: extract_tables() toàn trang ----
                try:
                    tables = page.extract_tables() or []
                except Exception as exc:
                    logger.warning(
                        "extract_tables loi trang %d: %s", page_idx, exc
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
                    logger.info(
                        "PHAT HIEN TIKTOK_SHOP (extract_tables) trang %d: %d hang",
                        page_idx,
                        len(result.rows),
                    )
                    results.append(result)
                    break

                # ---- Cách 3: text fallback ----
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
                            "PHAT HIEN TIKTOK_SHOP (text fallback) trang %d, khong co rows",
                            page_idx,
                        )
                        results.append(result)

    except Exception as exc:
        logger.error("Loi mo PDF bang pdfplumber: %s", exc)

    return results


# ============================================================================
# Helper functions (được dùng chung)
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


# ============================================================================
# Shopee/SPX block detection (text-based)
# ============================================================================


def detect_shopee_spx_block(text: str, page_idx: int = 0) -> DetectedProductTable | None:
    """Phát hiện khối 'Nội dung hàng' trong text PDF Shopee/SPX.

    Trả về DetectedProductTable(source="shopee_spx", ...) hoặc None.
    """
    if not text:
        return None

    # Chuẩn hóa chỉ để tìm vị trí bắt đầu / kết thúc
    norm_for_search = text.replace("\ufeff", " ")
    norm_for_search = re.sub(r"\s+", " ", norm_for_search)

    # Tìm vị trí bắt đầu "Nội dung hàng" (không dấu)
    start_marker_norm = _strip_diacritics("Noi dung hang").lower()
    text_norm = _strip_diacritics(norm_for_search.lower())
    start_pos = text_norm.find(start_marker_norm)
    if start_pos == -1:
        # Thử tìm linh hoạt (khoảng trắng giữa các ký tự)
        marker_chars = [c for c in start_marker_norm if c != " "]
        pattern = r"\s*".join(re.escape(c) for c in marker_chars)
        m = re.search(pattern, text_norm, flags=re.IGNORECASE)
        if not m:
            return None
        start_pos = m.start()

    # Lấy đoạn văn bản từ vị trí bắt đầu (dùng text gốc để giữ xuống dòng)
    section = text[start_pos:]

    # Tìm vị trí kết thúc tại các mốc dừng (so sánh sau khi chuẩn hóa)
    end_pos = len(section)
    section_norm = _strip_diacritics(section.lower())
    section_norm = re.sub(r"\s+", " ", section_norm)
    for marker in SHOPEE_END_MARKERS:
        marker_norm = _strip_diacritics(marker.lower())
        pos = section_norm.find(marker_norm)
        if pos != -1 and pos < end_pos:
            end_pos = pos

    # Cắt đoạn nội dung hàng (dùng text gốc để giữ xuống dòng)
    content_section = section[:end_pos].strip()
    if not content_section:
        return None

    # Tách thành các dòng, chuẩn hóa mỗi dòng riêng (không trộn cột)
    lines = content_section.split("\n")
    rows: list[dict] = []
    header = None
    for line in lines:
        line = line.strip()
        if not line:
            continue
        line_norm = _norm_cell(line)
        if not line_norm:
            continue
        if _strip_diacritics("tong sl") in _strip_diacritics(line_norm.lower()):
            header = line_norm
            continue
        # Gán làm 1 row sản phẩm
        rows.append({"raw_line": line_norm})

    raw_section = content_section
    return DetectedProductTable(
        source="shopee_spx",
        page=page_idx,
        headers=[header] if header else [],
        rows=rows,
        raw_section=raw_section,
    )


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
    # Thử TikTok Shop trước
    tiktok_results = detect_tiktok_shop_tables(pdf_path)
    for result in tiktok_results:
        if result.page == page_idx:
            logger.info(
                "PHAT HIEN TIKTOK_SHOP trang %d: %d hang, source=%s",
                page_idx,
                len(result.rows),
                result.source,
            )
            return result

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
    """Phát hiện trên toàn bộ trang PDF, trả về danh sách kết quả."""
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
