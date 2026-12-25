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
        page_words = page.extract_words() or []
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


def _detect_tiktok_by_words(
    page, page_idx: int
) -> DetectedProductTable | None:
    """Cách 2: Tìm header TikTok Shop bằng tọa độ words trên cùng một vùng y.

    Nếu tìm thấy dòng header chứa "Product Name", "SKU", "Seller SKU", "Qty"
    trên cùng một y-band, chia cột theo x0..x1 của các từ header và gán rows
    theo các dải y phía dưới.
    """
    words = _words_by_y(page)
    if not words:
        return None

    bands = _group_words_by_yband(words, y_tolerance=4.0)

    header_band: list[dict] | None = None
    header_text = ""
    for band in bands:
        band_text = " ".join(w["text"] for w in band)
        band_norm = _strip_diacritics(band_text.lower())
        if (
            "product name" in band_norm
            and "sku" in band_norm
            and "qty" in band_norm
        ):
            header_band = band
            header_text = band_text
            break

    if header_band is None:
        return None

    # Sắp xếp header band theo x0 để xác định ranh giới cột
    header_sorted = sorted(header_band, key=lambda w: w["x0"])
    col_boundaries: list[tuple[float, float]] = []
    for w in header_sorted:
        col_boundaries.append((w["x0"], w["x1"]))

    # Xác định tên cột từ header band
    headers = [w["text"] for w in header_sorted]

    # Thu thập rows từ các dải y phía dưới header_band
    header_top = max(w["bottom"] for w in header_band)
    rows: list[dict] = []
    for band in bands:
        band_top = min(w["top"] for w in band)
        if band_top <= header_top:
            continue  # bỏ qua header và các dải trên/trùng header
        band_text = " ".join(w["text"] for w in band)
        band_norm = _strip_diacritics(band_text.lower())
        # Bỏ qua nếu là mốc dừng Shopee/SPX
        if any(
            _strip_diacritics(m.lower()) in band_norm for m in SHOPEE_END_MARKERS
        ):
            continue
        # Phân bổ từng từ vào cột theo x0
        row_values: list[str] = [""] * len(col_boundaries)
        band_sorted = sorted(band, key=lambda w: w["x0"])
        for w in band_sorted:
            wx0 = w["x0"]
            # Tìm cột chứa x0 của từ
            for ci, (c0, c1) in enumerate(col_boundaries):
                if c0 <= wx0 < c1 or (ci == len(col_boundaries) - 1 and wx0 >= c0):
                    if row_values[ci]:
                        row_values[ci] += " " + w["text"]
                    else:
                        row_values[ci] = w["text"]
                    break
        # Chuẩn hóa từng ô
        row_dict: dict = {}
        for ci, h in enumerate(headers):
            row_dict[h] = _norm_cell(row_values[ci]) if ci < len(row_values) else ""
        if any(v.strip() for v in row_dict.values()):
            rows.append(row_dict)

    if not rows:
        # Có header nhưng không có row dữ liệu -> vẫn trả về nếu có header TikTok
        rows = []

    raw_section = header_text + "\n" + "\n".join(
        " | ".join(row.get(h, "") for h in headers) for row in rows
    )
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
                "PHAT HIEN TIKTOK_SHOP trang %d: %d hang", page_idx, len(result.rows)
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
