import sys
import os
import html

# Them duong dich vao he thong de import bot.shopee_parser
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.shopee_parser import (
    normalize_pdf_text,
    split_text_for_telegram,
)
from bot.table_detector import (
    detect_shopee_spx_block,
    detect_product_table,
    _norm_cell,
    _looks_like_tiktok_header,
    _clean_table_rows,
    _looks_like_tiktok_text,
    _group_by_yband,
    _split_columns_by_x,
    _extract_tiktok_by_x_coords,
    _words_of_page,
    _find_tiktok_header_band,
    _find_stop_marker_y,
    DetectedProductTable,
    get_source_label,
)


# ============================================================================
# Mock classes (duoc dinh nghia truoc cac ham su dung chung)
# ============================================================================

class _MockWord(dict):
    """Mock word object like pdfplumber extract_words()."""
    def __init__(self, text, x0, x1, top, bottom):
        super().__init__(
            text=text,
            x0=x0,
            x1=x1,
            top=top,
            bottom=bottom,
        )


class _MockPage:
    """Mock pdfplumber page with extract_words()."""
    def __init__(self, words, page_number=0):
        self._words = words
        self.page_number = page_number

    def extract_words(self):
        return self._words

    def extract_text(self):
        return "\n".join(w.text for w in self._words)


# ============================================================================
# Test normalize_pdf_text (giu nguyen tu phien truoc)
# ============================================================================

def test_normalize_pdf_text_basic():
    """Kiem tra normalize_pdf_text xoa khoang trang thua lien tiep."""
    result = normalize_pdf_text("  Xin   chao   cac   ban  ")
    assert result == "Xin chao cac ban", f"Ket qua: {repr(result)}"
    print("PASS: test_normalize_pdf_text_basic")


def test_normalize_pdf_text_newlines_and_tabs():
    """Kiem tra xu ly xuong dong va tab thanh khoang trang don."""
    result = normalize_pdf_text("Dong 1\n\nDong 2\t\tDong 3")
    assert result == "Dong 1 Dong 2 Dong 3", f"Ket qua: {repr(result)}"
    print("PASS: test_normalize_pdf_text_newlines_and_tabs")


def test_normalize_pdf_text_bom():
    """Kiem tra xoa ky tu BOM (U+FEFF)."""
    result = normalize_pdf_text("\ufeffXin chao")
    assert result == "Xin chao", f"Ket qua: {repr(result)}"
    print("PASS: test_normalize_pdf_text_bom")


def test_normalize_pdf_text_control_chars():
    """Kiem tra xoa ky dieu khien (\\x00-\\x1f, \\x7f-\\x9f)."""
    result = normalize_pdf_text("Xin\x01chao\x7f")
    assert result == "Xin chao", f"Ket qua: {repr(result)}"
    print("PASS: test_normalize_pdf_text_control_chars")


def test_normalize_pdf_text_preserves_pipe_and_sl():
    """Kiem tra KHONG xoa dau || hay SL:."""
    text = "1. San pham ||Loai hang, SL: 5"
    result = normalize_pdf_text(text)
    assert "||" in result, f"Khong xoa duoc ||: {result}"
    assert "SL: 5" in result, f"Khong xoa duoc SL: 5: {result}"
    assert "SLsan" not in result, f"Khong bi dinh dinh SLsan: {result}"
    print("PASS: test_normalize_pdf_text_preserves_pipe_and_sl")


def test_normalize_pdf_text_preserves_vietnamese():
    """Kiem tra Giu nguyen chu tieng Viet, khong xoa dau."""
    result = normalize_pdf_text("T\u1ed5ng SL s\u1ea3n ph\u1ea9m: 2")
    assert "T\u1ed5ng" in result, f"Khong giu dau tieng Viet: {result}"
    assert "s\u1ea3n ph\u1ea9m" in result, f"Khong giu dau tieng Viet: {result}"
    print("PASS: test_normalize_pdf_text_preserves_vietnamese")


def test_normalize_pdf_text_preserves_broken_diacritics():
    """Kiem tra KHONG tu ý gom nhung chu bi tach dau."""
    result = normalize_pdf_text("T ổ ng s ả n ph ẩ m")
    assert "T ổ ng" in result, f"Khong giu nguyen: {result}"
    print("PASS: test_normalize_pdf_text_preserves_broken_diacritics")


def test_normalize_pdf_text_empty():
    """Kiem tra tra ve chuoi rong neu dau vao rong."""
    assert normalize_pdf_text("") == ""
    assert normalize_pdf_text("   ") == ""
    print("PASS: test_normalize_pdf_text_empty")


# ============================================================================
# Test split_text_for_telegram (giu nguyen tu phien truoc)
# ============================================================================

def test_split_text_for_telegram_short():
    """Kiem tra text ngan khong duoc chia."""
    text = "Xin chao"
    parts = split_text_for_telegram(text, max_chars=4000)
    assert parts == ["Xin chao"], f"Ket qua: {parts}"
    print("PASS: test_split_text_for_telegram_short")


def test_split_text_for_telegram_long():
    """Kiem tra text dai duoc chia thanh cac phan <= max_chars."""
    text = "A" * 5000
    parts = split_text_for_telegram(text, max_chars=1000)
    assert len(parts) == 5, f"Phai co 5 phan, nhan duoc {len(parts)}"
    for p in parts:
        assert len(p) <= 1000, f"Phan vuot gioi han: {len(p)}"
    print("PASS: test_split_text_for_telegram_long")


def test_split_text_for_telegram_splits_at_newline():
    """Kiem tra cat tai xuong dong neu co."""
    text = "Dong 1\nDong 2\nDong 3\nDong 4"
    parts = split_text_for_telegram(text, max_chars=20)
    for p in parts:
        assert len(p) <= 20, f"Phan vuot gioi han: {repr(p)} ({len(p)})"
    print("PASS: test_split_text_for_telegram_splits_at_newline")


def test_split_text_for_telegram_empty():
    """Kiem tra tra ve [''] neu dau vao rong."""
    parts = split_text_for_telegram("")
    assert parts == [""], f"Ket qua: {parts}"
    print("PASS: test_split_text_for_telegram_empty")


# ============================================================================
# Test _norm_cell (chuan hoa o)
# ============================================================================

def test_norm_cell_collapses_newlines():
    """Kiem tra _norm_cell gop xuong dong trong o thanh 1 khoang trang."""
    result = _norm_cell("Dong 1\nDong 2\n   Dong 3  ")
    assert result == "Dong 1 Dong 2 Dong 3", f"Ket qua: {repr(result)}"
    print("PASS: test_norm_cell_collapses_newlines")


def test_norm_cell_empty():
    """Kiem tra _norm_cell voi o trong."""
    assert _norm_cell("") == ""
    assert _norm_cell(None) == ""
    assert _norm_cell("   ") == ""
    print("PASS: test_norm_cell_empty")


# ============================================================================
# Test _looks_like_tiktok_header
# ============================================================================

def test_looks_like_tiktok_header_true():
    """Kiem tra header TikTok Shop duoc nhan dang."""
    headers = ["Product Name", "SKU", "Seller SKU", "Qty"]
    assert _looks_like_tiktok_header(headers) is True
    print("PASS: test_looks_like_tiktok_header_true")


def test_looks_like_tiktok_header_false():
    """Kiem tra header khong phai TikTok Shop tra ve False."""
    assert _looks_like_tiktok_header(["Name", "Price", "Date"]) is False
    assert _looks_like_tiktok_header([]) is False
    print("PASS: test_looks_like_tiktok_header_false")


# ============================================================================
# Test _clean_table_rows
# ============================================================================

def test_clean_table_rows_basic():
    """Kiem tra _clean_table_rows lam sach cac o, khong tro cot."""
    headers = ["Product Name", "SKU", "Qty"]
    raw_rows = [
        ["Ao thun\ncotton", "SKU-001", "2"],
        [None, "", None],  # dong trong -> bo qua
        ["Quan jean\nskinny", "SKU-002", "1"],
    ]
    rows = _clean_table_rows(raw_rows, headers)
    assert len(rows) == 2, f"Phai co 2 hang, nhan duoc {len(rows)}"
    assert rows[0]["Product Name"] == "Ao thun cotton", f"Ket qua: {rows[0]['Product Name']}"
    assert rows[0]["SKU"] == "SKU-001"
    assert rows[0]["Qty"] == "2"
    assert rows[1]["Product Name"] == "Quan jean skinny"
    print("PASS: test_clean_table_rows_basic")


# ============================================================================
# Test detect_shopee_spx_block
# ============================================================================

SAMPLE_SHOPEE_TEXT = """
Ma van don: 123456789012
Nguoi gui: Nguyen Van A
Dia chi: Duong ABC, Quan 1, TP Ho Chi Minh

Noi dung hang (Tong SL san pham: 2)
1. Dây Đuôi Chồn ... ||3 Dây Kim Tuyến 2m, SL: 2
2. Keo cat giay ||Keo van phong 17cm, SL: 1

Nguoi gui phai cam ket
Tien thu nguoi nhan: 0 VND
"""


def test_detect_shopee_spx_block():
    """Kiem tra phat hien khoi 'Noi dung hang' Shopee/SPX."""
    result = detect_shopee_spx_block(SAMPLE_SHOPEE_TEXT, page_idx=0)
    assert result is not None, "Phai phat hien Shopee/SPX"
    assert result.source == "shopee_spx", f"Source sai: {result.source}"
    assert result.page == 0
    assert len(result.rows) == 2, f"Phai co 2 hang, nhan duoc {len(result.rows)}"
    assert "Dây Đuôi Chồn" in result.rows[0]["raw_line"]
    assert "Keo cat giay" in result.rows[1]["raw_line"]
    print("PASS: test_detect_shopee_spx_block")


def test_detect_shopee_spx_returns_none_when_no_block():
    """Kiem tra tra ve None neu khong co 'Noi dung hang'."""
    text = "Chao mung ban den voi cua hang abc\nDay la file thuong"
    result = detect_shopee_spx_block(text, page_idx=0)
    assert result is None, f"Phai tra ve None, nhan duoc: {result}"
    print("PASS: test_detect_shopee_spx_returns_none_when_no_block")


# ============================================================================
# Test detect_product_table (da san)
# ============================================================================

def test_detect_product_table_unknown():
    """Kiem tra tra ve source='unknown' neu khong phat hien gi."""
    result = detect_product_table("/nonexistent/file.pdf", page_idx=0)
    assert result.source == "unknown", f"Source phai la 'unknown', nhan duoc: {result.source}"
    assert result.rows == []
    print("PASS: test_detect_product_table_unknown")


def test_detect_product_table_shopee_spx():
    """Kiem tra detect_shopee_spx_block phat hien Shopee/SPX qua text."""
    result = detect_shopee_spx_block(SAMPLE_SHOPEE_TEXT, page_idx=0)
    assert result is not None
    assert result.source == "shopee_spx", f"Source phai la 'shopee_spx', nhan duoc: {result.source}"
    assert len(result.rows) >= 1, f"Phai co it nhat 1 hang, nhan duoc {len(result.rows)}"
    print("PASS: test_detect_product_table_shopee_spx")


def test_debug_print_detected_table():
    """Ham debug in ra source va rows de kiem tra truc tiep."""
    result = DetectedProductTable(
        source="tiktok_shop",
        page=0,
        headers=["Product Name", "SKU", "Seller SKU", "Qty"],
        rows=[
            {"Product Name": "Ao thun cotton", "SKU": "SKU-001", "Seller SKU": "", "Qty": "2"},
            {"Product Name": "Quan jean skinny", "SKU": "SKU-002", "Seller SKU": "SSKU-002", "Qty": "1"},
        ],
        raw_section="Product Name | SKU | Seller SKU | Qty\nAo thun cotton | SKU-001 |  | 2\nQuan jean skinny | SKU-002 | SSKU-002 | 1",
    )
    print("DEBUG DETECTED TABLE:")
    print(f"  source: {result.source}")
    print(f"  page: {result.page}")
    print(f"  headers: {result.headers}")
    for i, row in enumerate(result.rows):
        print(f"  row[{i}]: {row}")
    print(f"  raw_section: {result.raw_section[:200]}...")
    print("PASS: test_debug_print_detected_table")


# ============================================================================
# Test get_source_label (phan loai don)
# ============================================================================

def test_get_source_label_tiktok_shop():
    """Kiem tra nhãn 'TikTok Shop' cho source tiktok_shop."""
    assert get_source_label("tiktok_shop") == "TikTok Shop"
    print("PASS: test_get_source_label_tiktok_shop")


def test_get_source_label_shopee_spx():
    """Kiem tra nhãn 'Shopee / SPX' cho source shopee_spx."""
    assert get_source_label("shopee_spx") == "Shopee / SPX"
    print("PASS: test_get_source_label_shopee_spx")


def test_get_source_label_unknown():
    """Kiem tra nhãn 'Chưa xác định' cho source unknown."""
    assert get_source_label("unknown") == "Chưa xác định"
    print("PASS: test_get_source_label_unknown")


def test_get_source_label_invalid():
    """Kiem tra tra ve 'Chưa xác định' cho source khong xac dinh."""
    assert get_source_label("invalid_source") == "Chưa xác định"
    assert get_source_label("") == "Chưa xác định"
    assert get_source_label(None) == "Chưa xác định"
    print("PASS: test_get_source_label_invalid")


# ============================================================================
# Test format message contains classification line
# ============================================================================

def test_format_noi_dung_hang_message_includes_classification():
    """Kiem tra tin nhan format chua dong 'Phan loai don'."""
    safe_name = html.escape("test <script>file</script>.pdf")
    safe_label = html.escape("Shopee / SPX")
    body = html.escape("Noi dung hang (Tong SL san pham: 1)\n1. Day Kim Tuyen 2m ... SL: 2")
    caption = (
        f"📄 Tom tat tep: <b>{safe_name}</b>\n"
        f"🏷 Phan loai don: <b>{safe_label}</b>\n\n{body}"
    )
    assert "&lt;script&gt;" in caption, "Phai thoat HTML ten file"
    assert "🏷 Phan loai don: <b>Shopee / SPX</b>" in caption, "Phai chua dong Phan loai don"
    assert "Noi dung hang" in caption, "Phai chua noi dung hang"
    print("PASS: test_format_noi_dung_hang_message_includes_classification")


# ============================================================================
# Test _looks_like_tiktok_text (Cach 3: text fallback)
# ============================================================================

def test_looks_like_tiktok_text_product_name_and_qty():
    """Kiem tra _looks_like_tiktok_text tra ve True khi co 'product name' va 'qty'."""
    text = "Product Name: Ao thun\nQty: 2\nSKU: ABC123"
    assert _looks_like_tiktok_text(text) is True
    print("PASS: test_looks_like_tiktok_text_product_name_and_qty")


def test_looks_like_tiktok_text_qty_total_and_order_id():
    """Kiem tra _looks_like_tiktok_text tra ve True khi co 'qty total:' va 'order id:'."""
    text = "Order ID: ORD-998877\nQty Total: 3\nCustomer: Nguyen Van A"
    assert _looks_like_tiktok_text(text) is True
    print("PASS: test_looks_like_tiktok_text_qty_total_and_order_id")


def test_looks_like_tiktok_text_false():
    """Kiem tra _looks_like_tiktok_text tra ve False khi khong du dieu kien."""
    assert _looks_like_tiktok_text("Chao mung ban den voi cua hang abc") is False
    assert _looks_like_tiktok_text("Product Name only") is False
    assert _looks_like_tiktok_text("Qty only") is False
    assert _looks_like_tiktok_text("") is False
    print("PASS: test_looks_like_tiktok_text_false")


# ============================================================================
# Test _group_by_yband
# ============================================================================

def test_group_by_yband():
    """Kiem tra _group_by_yband nhom words theo vung y."""
    words = [
        {"text": "Product", "x0": 10, "x1": 60, "top": 100, "bottom": 110},
        {"text": "Name", "x0": 65, "x1": 95, "top": 100, "bottom": 110},
        {"text": "SKU", "x0": 100, "x1": 125, "top": 100, "bottom": 110},
        {"text": "Qty", "x0": 130, "x1": 150, "top": 100, "bottom": 110},
        {"text": "Ao", "x0": 10, "x1": 30, "top": 120, "bottom": 130},
        {"text": "thun", "x0": 35, "x1": 70, "top": 120, "bottom": 130},
    ]
    bands = _group_by_yband(words, y_tolerance=4.0)
    assert len(bands) == 2, f"Phai co 2 band, nhan duoc {len(bands)}"
    assert len(bands[0]) == 4, f"Band 0 phai co 4 tu, nhan duoc {len(bands[0])}"
    assert len(bands[1]) == 2, f"Band 1 phai co 2 tu, nhan duoc {len(bands[1])}"
    print("PASS: test_group_by_yband")


def test_group_by_yband_empty():
    """Kiem tra _group_by_yband voi danh sach rong."""
    assert _group_by_yband([]) == []
    print("PASS: test_group_by_yband_empty")


# ============================================================================
# Test _split_columns_by_x
# ============================================================================

def test_split_columns_by_x_basic():
    """Kiem tra _split_columns_by_x phan chung tu vao dung cot."""
    header_words = [
        {"text": "Product", "x0": 10, "x1": 60, "top": 100, "bottom": 110},
        {"text": "Name", "x0": 65, "x1": 95, "top": 100, "bottom": 110},
        {"text": "SKU", "x0": 160, "x1": 185, "top": 100, "bottom": 110},
        {"text": "Qty", "x0": 250, "x1": 275, "top": 100, "bottom": 110},
    ]
    data_words = [
        {"text": "Ao", "x0": 10, "x1": 30, "top": 120, "bottom": 130},
        {"text": "thun", "x0": 35, "x1": 70, "top": 120, "bottom": 130},
        {"text": "SKU-001", "x0": 160, "x1": 200, "top": 120, "bottom": 130},
        {"text": "2", "x0": 250, "x1": 260, "top": 120, "bottom": 130},
    ]
    rows = _split_columns_by_x(header_words, data_words)
    assert len(rows) == 1, f"Phai co 1 hang, nhan duoc {len(rows)}"
    assert rows[0]["Product Name"] == "Ao thun", f"Ket qua: {rows[0]['Product Name']}"
    assert rows[0]["SKU"] == "SKU-001", f"Ket qua: {rows[0]['SKU']}"
    assert rows[0]["Qty"] == "2", f"Ket qua: {rows[0]['Qty']}"
    print("PASS: test_split_columns_by_x_basic")


def test_split_columns_by_x_empty():
    """Kiem tra _split_columns_by_x voi header trong."""
    rows = _split_columns_by_x([], [])
    assert rows == []
    print("PASS: test_split_columns_by_x_empty")


# ============================================================================
# Test TikTok Shop case [C@43219471798015370559 (2).pdf
# ============================================================================

def test_tiktok_case_43219471798015370559():
    """Kiem tra trich xuat bang TikTok Shop tu file [C@43219471798015370559 (2).pdf.

    Du kien 4 cot:
      Product Name="30 Moc dinh tuong mini sieu chac treo do tien ich Kich thuoc 2x4cm"
      SKU="20 Moc sieu dinh"
      Seller SKU="20MOCTREODO"
      Qty="1"
    """
    # Tao mock page simulation tu du lieu thuc te cua file PDF
    # Header words (cung hang y, cach nhau khoang cach lon de tach cot)
    header_words = [
        {"text": "Product", "x0": 50, "x1": 100, "top": 200, "bottom": 210},
        {"text": "Name", "x0": 105, "x1": 145, "top": 200, "bottom": 210},
        {"text": "SKU", "x0": 250, "x1": 275, "top": 200, "bottom": 210},
        {"text": "Seller", "x0": 350, "x1": 390, "top": 200, "bottom": 210},
        {"text": "SKU", "x0": 395, "x1": 420, "top": 200, "bottom": 210},
        {"text": "Qty", "x0": 500, "x1": 520, "top": 200, "bottom": 210},
    ]
    data_words = [
        # Row 1 - Product Name words (x0 trong khoang 50-145)
        {"text": "30", "x0": 50, "x1": 70, "top": 230, "bottom": 240},
        {"text": "Moc", "x0": 75, "x1": 100, "top": 230, "bottom": 240},
        {"text": "dinh", "x0": 105, "x1": 130, "top": 230, "bottom": 240},
        {"text": "tuong", "x0": 135, "x1": 160, "top": 230, "bottom": 240},
        {"text": "mini", "x0": 165, "x1": 190, "top": 230, "bottom": 240},
        # SKU words (x0 trong khoang 250-275)
        {"text": "20", "x0": 250, "x1": 270, "top": 230, "bottom": 240},
        {"text": "Moc", "x0": 275, "x1": 300, "top": 230, "bottom": 240},
        {"text": "sieu", "x0": 305, "x1": 330, "top": 230, "bottom": 240},
        {"text": "dinh", "x0": 335, "x1": 360, "top": 230, "bottom": 240},
        # Seller SKU words (x0 trong khoang 350-420)
        {"text": "20MOCTREODO", "x0": 350, "x1": 430, "top": 230, "bottom": 240},
        # Qty words (x0 trong khoang 500-520)
        {"text": "1", "x0": 500, "x1": 510, "top": 230, "bottom": 240},
        # Stop marker (x0 trong khoang 500-520, top > header_bottom)
        {"text": "Qty", "x0": 500, "x1": 520, "top": 300, "bottom": 310},
        {"text": "Total:", "x0": 525, "x1": 570, "top": 300, "bottom": 310},
    ]
    page = _MockPage(data_words + header_words, page_number=0)
    result = _extract_tiktok_by_x_coords(page, page_idx=0)
    assert result is not None, "Phai phat hien TikTok Shop"
    assert result.source == "tiktok_shop", f"Source sai: {result.source}"
    assert len(result.rows) >= 1, f"Phai co it nhat 1 hang, nhan duoc {len(result.rows)}"

    row = result.rows[0]
    # Kiem tra Product Name
    product_name = row.get("Product Name", "")
    assert "30" in product_name, f"Product Name phai chua '30': {product_name}"
    assert "Moc" in product_name, f"Product Name phai chua 'Moc': {product_name}"
    assert "dinh" in product_name, f"Product Name phai chua 'dinh': {product_name}"
    assert "tuong" in product_name, f"Product Name phai chua 'tuong': {product_name}"
    assert "mini" in product_name, f"Product Name phai chua 'mini': {product_name}"

    # Kiem tra SKU
    sku = row.get("SKU", "")
    assert "20" in sku, f"SKU phai chua '20': {sku}"
    assert "Moc" in sku, f"SKU phai chua 'Moc': {sku}"
    assert "sieu" in sku, f"SKU phai chua 'sieu': {sku}"
    assert "dinh" in sku, f"SKU phai chua 'dinh': {sku}"

    # Kiem tra Seller SKU
    seller_sku = row.get("Seller SKU", "")
    assert "20MOCTREODO" in seller_sku, f"Seller SKU phai chua '20MOCTREODO': {seller_sku}"

    # Kiem tra Qty
    qty = row.get("Qty", "")
    assert "1" in qty, f"Qty phai chua '1': {qty}"

    print("PASS: test_tiktok_case_43219471798015370559")


# ============================================================================
# Test _extract_tiktok_by_x_coords (Cach chinh: ROI by Y + chia cot theo X)
# ============================================================================

def test_extract_tiktok_by_x_coords_found():
    """Kiem tra _extract_tiktok_by_x_coords tim thay header va tach cot dung."""
    words = [
        {"text": "Product", "x0": 10, "x1": 60, "top": 100, "bottom": 110},
        {"text": "Name", "x0": 65, "x1": 95, "top": 100, "bottom": 110},
        {"text": "SKU", "x0": 160, "x1": 185, "top": 100, "bottom": 110},
        {"text": "Qty", "x0": 250, "x1": 275, "top": 100, "bottom": 110},
        {"text": "Ao", "x0": 10, "x1": 30, "top": 120, "bottom": 130},
        {"text": "thun", "x0": 35, "x1": 70, "top": 120, "bottom": 130},
        {"text": "SKU-001", "x0": 160, "x1": 200, "top": 120, "bottom": 130},
        {"text": "2", "x0": 250, "x1": 260, "top": 120, "bottom": 130},
    ]
    page = _MockPage(words, page_number=0)
    result = _extract_tiktok_by_x_coords(page, page_idx=0)
    assert result is not None, "Phai phat hien TikTok Shop bang cach chinh"
    assert result.source == "tiktok_shop", f"Source sai: {result.source}"
    assert result.page == 0
    assert len(result.rows) >= 1, f"Phai co it nhat 1 hang, nhan duoc {len(result.rows)}"
    print("PASS: test_extract_tiktok_by_x_coords_found")


def test_extract_tiktok_by_x_coords_not_found():
    """Kiem tra _extract_tiktok_by_x_coords tra ve None khi khong co header TikTok."""
    words = [
        {"text": "Chao", "x0": 10, "x1": 40, "top": 100, "bottom": 110},
        {"text": "mung", "x0": 45, "x1": 80, "top": 100, "bottom": 110},
        {"text": "ban", "x0": 85, "x1": 105, "top": 100, "bottom": 110},
    ]
    page = _MockPage(words, page_number=0)
    result = _extract_tiktok_by_x_coords(page, page_idx=0)
    assert result is None, f"Phai tra ve None, nhan duoc: {result}"
    print("PASS: test_extract_tiktok_by_x_coords_not_found")


if __name__ == "__main__":
    test_normalize_pdf_text_basic()
    test_normalize_pdf_text_newlines_and_tabs()
    test_normalize_pdf_text_bom()
    test_normalize_pdf_text_control_chars()
    test_normalize_pdf_text_preserves_pipe_and_sl()
    test_normalize_pdf_text_preserves_vietnamese()
    test_normalize_pdf_text_preserves_broken_diacritics()
    test_normalize_pdf_text_empty()
    test_split_text_for_telegram_short()
    test_split_text_for_telegram_long()
    test_split_text_for_telegram_splits_at_newline()
    test_split_text_for_telegram_empty()
    test_norm_cell_collapses_newlines()
    test_norm_cell_empty()
    test_looks_like_tiktok_header_true()
    test_looks_like_tiktok_header_false()
    test_clean_table_rows_basic()
    test_detect_shopee_spx_block()
    test_detect_shopee_spx_returns_none_when_no_block()
    test_detect_product_table_unknown()
    test_detect_product_table_shopee_spx()
    test_debug_print_detected_table()
    test_get_source_label_tiktok_shop()
    test_get_source_label_shopee_spx()
    test_get_source_label_unknown()
    test_get_source_label_invalid()
    test_format_noi_dung_hang_message_includes_classification()
    test_looks_like_tiktok_text_product_name_and_qty()
    test_looks_like_tiktok_text_qty_total_and_order_id()
    test_looks_like_tiktok_text_false()
    test_group_by_yband()
    test_group_by_yband_empty()
    test_split_columns_by_x_basic()
    test_split_columns_by_x_empty()
    test_tiktok_case_43219471798015370559()
    test_extract_tiktok_by_x_coords_found()
    test_extract_tiktok_by_x_coords_not_found()
    print("\nTat ca test da thuc hien thanh cong!")
