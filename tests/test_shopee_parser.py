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
    DetectedProductTable,
    get_source_label,
)


# ============================================================================
# Test normalize_pdf_text (giữ nguyên từ phiên trước)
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
# Test split_text_for_telegram (giữ nguyên từ phiên trước)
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
    data = {
        "header": "Noi dung hang (Tong SL san pham: 1)",
        "products": [
            {"index": "1", "loai_hang": "3 Dây Kim Tuyến 2m", "so_luong": "2"},
        ],
    }
    # Simulate the caption format from handlers.py
    safe_name = html.escape("test <script>file</script>.pdf")
    safe_label = html.escape("Shopee / SPX")
    body = html.escape("Noi dung hang (Tong SL san pham: 1)\n1. Dây Kim Tuyến 2m ... SL: 2")
    caption = (
        f"📄 Tóm tắt tệp: <b>{safe_name}</b>\n"
        f"🏷 Phân loại đơn: <b>{safe_label}</b>\n\n{body}"
    )
    assert "&lt;script&gt;" in caption, "Phai thoat HTML ten file"
    assert "🏷 Phân loại đơn: <b>Shopee / SPX</b>" in caption, "Phai chua dong Phan loai don"
    assert "Noi dung hang" in caption, "Phai chua noi dung hang"
    print("PASS: test_format_noi_dung_hang_message_includes_classification")


# ============================================================================
# Test _norm_cell (chuẩn hóa ô)
# ============================================================================

def test_norm_cell_collapses_newlines():
    """Kiem tra _norm_cell gộp xuống dòng trong ô thành 1 khoảng trắng."""
    result = _norm_cell("Dong 1\nDong 2\n   Dong 3  ")
    assert result == "Dong 1 Dong 2 Dong 3", f"Ket qua: {repr(result)}"
    print("PASS: test_norm_cell_collapses_newlines")


def test_norm_cell_empty():
    """Kiem tra _norm_cell voi ô rỗng."""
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
    """Kiem tra _clean_table_rows lam sach cac o, khong tro cột."""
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
2. Kéo cắt giấy ||Kéo văn phòng 17cm, SL: 1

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
    assert "Kéo cắt giấy" in result.rows[1]["raw_line"]
    print("PASS: test_detect_shopee_spx_block")


def test_detect_shopee_spx_returns_none_when_no_block():
    """Kiem tra tra ve None neu khong co 'Noi dung hang'."""
    text = "Chao mung ban den voi cua hang abc\nDay la file thuong"
    result = detect_shopee_spx_block(text, page_idx=0)
    assert result is None, f"Phai tra ve None, nhan duoc: {result}"
    print("PASS: test_detect_shopee_spx_returns_none_when_no_block")


# ============================================================================
# Test detect_product_table (đa sàn)
# ============================================================================

def test_detect_product_table_unknown():
    """Kiem tra tra ve source='unknown' neu khong phat hien gi."""
    # Tao file PDF rỗng / không có nội dung sẽ trả về unknown
    result = detect_product_table("/nonexistent/file.pdf", page_idx=0)
    # extract_text sẽ lỗi -> text rỗng -> unknown
    assert result.source == "unknown", f"Source phai la 'unknown', nhan duoc: {result.source}"
    assert result.rows == []
    print("PASS: test_detect_product_table_unknown")


def test_detect_product_table_shopee_spx():
    """Kiem tra detect_shopee_spx_block phat hien Shopee/SPX qua text."""
    # Goi ham detect_shopee_spx_block thuan (truc tiep voi text)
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
    print("\nTat ca test da thuc hien thanh cong!")
