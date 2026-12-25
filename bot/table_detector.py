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
# TikTok Shop table detection (pdfplumber extract_tables)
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


def detect_tiktok_shop_tables(pdf_path: str) -> list[DetectedProductTable]:
    """Phát hiện bảng TikTok Shop bằng pdfplumber extract_tables.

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
                    results.append(
                        DetectedProductTable(
                            source="tiktok_shop",
                            page=page_idx,
                            headers=headers,
                            rows=rows,
                            raw_section=raw_section,
                        )
                    )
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
