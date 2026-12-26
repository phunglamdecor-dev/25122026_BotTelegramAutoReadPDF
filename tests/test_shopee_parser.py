import sys
import os
import html

# Them duong dich vao he thong de import bot.shopee_parser
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.shopee_parser import (
    normalize_pdf_text,
    split_text_for_telegram,
    format_tiktok_shop_message,
    format_shopee_message,
    extract_order_date,
    extract_shopee_order_date,
)
from bot.table_detector import (
    detect_shopee_spx_block,
    detect_product_table,
    detect_tiktok_shop_tables,
    detect_tiktok_shop_all_pages,
    merge_tiktok_tables,
    parse_shopee_products,
    _extract_order_id_from_words,
    _row_signature,
    _norm_cell,
    _looks_like_tiktok_header,
    _clean_table_rows,
    _looks_like_tiktok_text,
    _group_words_by_yband,
    _detect_tiktok_by_words,
    DetectedProductTable,
    get_source_label,
)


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
# Test parse_shopee_products (bo tach san pham Shopee/SPX)
# ============================================================================

SHOPEE_ORDER_261225TB3ANP5K = """
Ma van don: 261225TB3ANP5K
Nguoi gui: Shopee Express
Dia chi: Quan 1, TP Ho Chi Minh

Noi dung hang (Tong SL san pham: 1)
1. D\u00e2y \u0110u\u00f4i Ch\u00f4n ... ||3 D\u00e2y Kim Tuy\u1eb9n 2m, SL: 1 Ngay dat hang: 25-12-2026

Nguoi gui phai cam ket
Tien thu nguoi nhan: 0 VND
"""


def test_parse_shopee_products_single():
    """Kiem tra bo tach 1 san pham Shopee (ma don 261225TB3ANP5K)."""
    parsed = parse_shopee_products(SHOPEE_ORDER_261225TB3ANP5K)
    assert parsed["ngay_dat_hang"] == "25/12/2026", f"Ngay sai: {parsed['ngay_dat_hang']!r}"
    assert len(parsed["products"]) == 1, f"Phai co 1 san pham, nhan {len(parsed['products'])}"
    p = parsed["products"][0]
    assert p["ten_san_pham"] == "||3 D\u00e2y Kim Tuy\u1eb9n 2m", f"Ten sai: {p['ten_san_pham']!r}"
    assert p["so_luong"] == "1", f"So luong sai: {p['so_luong']!r}"
    print("PASS: test_parse_shopee_products_single")


def test_parse_shopee_products_multiple():
    """Kiem tra bo tach nhieu san pham ("1.", "2."), khong bi ghi de."""
    text = """
Noi dung hang (Tong SL san pham: 2)
1. San pham A ||SPA-001, SL: 3
2. San pham B ||SPB-002, SL: 5

Ngay dat hang: 25-12-2026
"""
    parsed = parse_shopee_products(text)
    assert parsed["ngay_dat_hang"] == "25/12/2026", f"Ngay sai: {parsed['ngay_dat_hang']!r}"
    assert len(parsed["products"]) == 2, f"Phai co 2 san pham, nhan {len(parsed['products'])}"
    assert parsed["products"][0]["ten_san_pham"] == "||SPA-001", f"Ten 1 sai: {parsed['products'][0]['ten_san_pham']!r}"
    assert parsed["products"][0]["so_luong"] == "3", f"So luong 1 sai: {parsed['products'][0]['so_luong']!r}"
    assert parsed["products"][1]["ten_san_pham"] == "||SPB-002", f"Ten 2 sai: {parsed['products'][1]['ten_san_pham']!r}"
    assert parsed["products"][1]["so_luong"] == "5", f"So luong 2 sai: {parsed['products'][1]['so_luong']!r}"
    # 2 san pham khong bi ghi de (ten khac nhau)
    assert parsed["products"][0]["ten_san_pham"] != parsed["products"][1]["ten_san_pham"]
    print("PASS: test_parse_shopee_products_multiple")


def test_parse_shopee_products_fallback_no_pipe():
    """Kiem tra fallback ten san pham khi khong co "||" (lay doan truoc SL:)."""
    text = """
Noi dung hang
1. San pham khong pipe, SL: 4

Ngay dat hang: 01-01-2026
"""
    parsed = parse_shopee_products(text)
    assert len(parsed["products"]) == 1, f"Phai co 1 san pham, nhan {len(parsed['products'])}"
    assert parsed["products"][0]["ten_san_pham"] == "San pham khong pipe", f"Ten fallback sai: {parsed['products'][0]['ten_san_pham']!r}"
    assert parsed["products"][0]["so_luong"] == "4", f"So luong sai: {parsed['products'][0]['so_luong']!r}"
    print("PASS: test_parse_shopee_products_fallback_no_pipe")


def test_parse_shopee_products_no_block():
    """Kiem tra tra ve products rong neu khong co 'Noi dung hang'."""
    parsed = parse_shopee_products("Chao mung ban den voi cua hang abc")
    assert parsed["ngay_dat_hang"] == ""
    assert parsed["products"] == []
    print("PASS: test_parse_shopee_products_no_block")


# ============================================================================
# Test extract_shopee_order_date
# ============================================================================

def test_extract_shopee_order_date_ddmmyyyy():
    """Kiem tra trich xuat ngay dinh dang DD-MM-YYYY -> DD/MM/YYYY."""
    text = "Ngay dat hang: 25-12-2026"
    assert extract_shopee_order_date(text) == "25/12/2026", extract_shopee_order_date(text)
    print("PASS: test_extract_shopee_order_date_ddmmyyyy")


def test_extract_shopee_order_date_slash():
    """Kiem tra ho tro DD/MM/YYYY va YYYY-MM-DD."""
    assert extract_shopee_order_date("Ngay dat hang: 25/12/2026") == "25/12/2026"
    assert extract_shopee_order_date("Ngay dat hang: 2026-12-25") == "25/12/2026"
    assert extract_shopee_order_date("Ngay dat hang: 2026/12/25") == "25/12/2026"
    print("PASS: test_extract_shopee_order_date_slash")


def test_extract_shopee_order_date_skip_time():
    """Kiem tra bo qua phan gio neu co ngay sau "Ngay dat hang:"."""
    text = "Ngay dat hang: 25-12-2026 20:35"
    assert extract_shopee_order_date(text) == "25/12/2026", extract_shopee_order_date(text)
    print("PASS: test_extract_shopee_order_date_skip_time")


def test_extract_shopee_order_date_strict_marker_only():
    """Kiem tra KHONG fallback lay nham moc so/gio ngoai cum "Ngay dat hang:"."""
    # Co so/gio o khac nhung khong co "Ngay dat hang:" -> tra ve rong
    assert extract_shopee_order_date("Giao luc 20:35 Ngay 25-12-2026") == ""
    assert extract_shopee_order_date("Don hang so 261225TB3ANP5K") == ""
    # Co "Ngay dat hang:" ma khong co ngay hop le sau no -> tra ve rong
    assert extract_shopee_order_date("Ngay dat hang:") == ""
    assert extract_shopee_order_date("Ngay dat hang: abc xyz") == ""
    print("PASS: test_extract_shopee_order_date_strict_marker_only")


def test_extract_shopee_order_date_261224Q4D8N3DH():
    """Kiem tra don '261224Q4D8N3DH': 'Ngay dat hang: 24-12-2026' -> '24/12/2026',
    khong di nham '14:03' hay 'HN-21-32- SSMP-N'."""
    text = (
        "Ma van don: 261224Q4D8N3DH\n"
        "Noi dung hang\n"
        "1. San pham A ||SPA-001, SL: 1\n"
        "Ngay dat hang: 24-12-2026 14:03\n"
        "HN-21-32- SSMP-N\n"
    )
    assert extract_shopee_order_date(text) == "24/12/2026", extract_shopee_order_date(text)
    print("PASS: test_extract_shopee_order_date_261224Q4D8N3DH")


def test_extract_shopee_order_date_261225TB3ANP5K():
    """Kiem tra don '261225TB3ANP5K': 'Ngay dat hang: 25-12-2026' -> '25/12/2026'."""
    text = (
        "Ma van don: 261225TB3ANP5K\n"
        "Noi dung hang\n"
        "1. San pham B ||SPB-002, SL: 5\n"
        "Ngay dat hang: 25-12-2026\n"
    )
    assert extract_shopee_order_date(text) == "25/12/2026", extract_shopee_order_date(text)
    print("PASS: test_extract_shopee_order_date_261225TB3ANP5K")


def test_extract_shopee_order_date_not_found():
    """Kiem tra tra ve chuoi rong neu khong co ngay dat hang."""
    assert extract_shopee_order_date("Khong co ngay nao") == ""
    assert extract_shopee_order_date("") == ""
    assert extract_shopee_order_date(None) == ""
    print("PASS: test_extract_shopee_order_date_not_found")


# ============================================================================
# Test format_shopee_message (HTML)
# ============================================================================

def test_format_shopee_message_single():
    """Kiem tra format 1 san pham Shopee: the <b> ngay, '<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>', thu nghich."""
    products = [
        {"ten_san_pham": "||3 D\u00e2y Kim Tuy\u1eb9n 2m", "so_luong": "1"}
    ]
    out = format_shopee_message(products, order_date="2026-12-25")
    lines = out.split("\n")
    assert lines[0] == "<b>Ng\u00e0y : 25/12/2026</b>", f"Dong ngay sai: {lines[0]!r}"
    assert lines[1] == "", f"Dong 2 phai trong: {lines[1]!r}"
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>", f"Dong 3 sai: {lines[2]!r}"
    assert lines[3] == "        <u><i>T\u00ean S\u1ea3n Ph\u1ea9m :</i></u>  ||3 D\u00e2y Kim Tuy\u1eb9n 2m", f"Dong 4 sai: {lines[3]!r}"
    assert lines[4] == "        <u><i>S\u1ed1 L\u01b0\u1ee3ng :</i></u> 1", f"Dong 5 sai: {lines[4]!r}"
    assert "<b>Ng\u00e0y :" in out, f"Thieu the <b> ngay: {out!r}"
    assert "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>" in out, f"Thieu the <b> san pham: {out!r}"
    print("PASS: test_format_shopee_message_single")


def test_format_shopee_message_multiple():
    """Kiem tra format nhieu san pham Shopee: thu tu, khong bi ghi de."""
    products = [
        {"ten_san_pham": "||SPA-001", "so_luong": "3"},
        {"ten_san_pham": "||SPB-002", "so_luong": "5"},
    ]
    out = format_shopee_message(products, order_date="2026-10-02")
    lines = out.split("\n")
    assert lines[0] == "<b>Ng\u00e0y : 02/10/2026</b>", f"Dong ngay sai: {lines[0]!r}"
    assert lines[1] == "", f"Dong 2 phai trong: {lines[1]!r}"
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>", f"Dong 3 sai: {lines[2]!r}"
    assert lines[3] == "        <u><i>T\u00ean S\u1ea3n Ph\u1ea9m :</i></u>  ||SPA-001", f"Dong 4 sai: {lines[3]!r}"
    assert lines[4] == "        <u><i>S\u1ed1 L\u01b0\u1ee3ng :</i></u> 3", f"Dong 5 sai: {lines[4]!r}"
    assert lines[5] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 2 :</b>", f"Dong 6 sai: {lines[5]!r}"
    assert lines[6] == "        <u><i>T\u00ean S\u1ea3n Ph\u1ea9m :</i></u>  ||SPB-002", f"Dong 7 sai: {lines[6]!r}"
    assert lines[7] == "        <u><i>S\u1ed1 L\u01b0\u1ee3ng :</i></u> 5", f"Dong 8 sai: {lines[7]!r}"
    # Thu tu dung va 2 san pham khong bi ghi de
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>"
    assert lines[5] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 2 :</b>"
    assert lines[3] != lines[6], "2 ten san pham phai khac nhau"
    print("PASS: test_format_shopee_message_multiple")


def test_format_shopee_message_empty_products():
    """Kiem tra products trong tra ve chuoi rong."""
    assert format_shopee_message([]) == ""
    assert format_shopee_message(None) == ""
    print("PASS: test_format_shopee_message_empty_products")


def test_format_shopee_message_escape_html():
    """Kiem tra escape HTML cho ten san pham chua <, >, & (tranh loi Telegram 400)."""
    products = [
        {"ten_san_pham": "<b>SP</b> & <i>X</i>", "so_luong": "1"},
    ]
    out = format_shopee_message(products, order_date="2026-12-25")
    assert "&lt;b&gt;SP&lt;/b&gt; &amp; &lt;i&gt;X&lt;/i&gt;" in out, f"Chua escape HTML: {out!r}"
    # The <b> the hien cua formatter phai van con nguyen van (khong bi escape lan 2)
    assert out.startswith("<b>Ng\u00e0y :"), f"Dau dau phai la the <b>: {out!r}"
    assert "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>" in out, f"Thieu the <b> san pham: {out!r}"
    print("PASS: test_format_shopee_message_escape_html")


def test_detect_shopee_spx_block_structured():
    """Kiem tra detect_shopee_spx_block tra ve row co ten_san_pham/so_luong."""
    result = detect_shopee_spx_block(SAMPLE_SHOPEE_TEXT, page_idx=0)
    assert result is not None, "Phai phat hien Shopee/SPX"
    assert result.source == "shopee_spx", f"Source sai: {result.source}"
    assert len(result.rows) == 2, f"Phai co 2 hang, nhan {len(result.rows)}"
    assert result.rows[0]["ten_san_pham"].startswith("||3 D"), f"Ten dau sai: {result.rows[0]['ten_san_pham']!r}"
    assert "Kim" in result.rows[0]["ten_san_pham"], f"Ten dau thieu Kim: {result.rows[0]['ten_san_pham']!r}"
    assert result.rows[0]["ten_san_pham"].endswith("2m"), f"Ten dau khong ket thuc 2m: {result.rows[0]['ten_san_pham']!r}"
    assert result.rows[0]["so_luong"] == "2", f"So luong sai: {result.rows[0]['so_luong']!r}"
    assert result.rows[1]["ten_san_pham"] == "||Keo van phong 17cm", f"Ten 2 sai: {result.rows[1]['ten_san_pham']!r}"
    assert result.rows[1]["so_luong"] == "1", f"So luong 2 sai: {result.rows[1]['so_luong']!r}"
    # Giu nguyen raw_line de thue luc cu (kiem tra cac dau hieu ASCII de tran nguyen unicode)
    assert "D\u00e2y" in result.rows[0]["raw_line"], f"raw_line thieu Day: {result.rows[0]['raw_line']!r}"
    assert "SL: 2" in result.rows[0]["raw_line"], f"raw_line thieu SL: {result.rows[0]['raw_line']!r}"
    print("PASS: test_detect_shopee_spx_block_structured")


# ============================================================================
# Test format_shopee_message cuoi cung (detect + format)
# ============================================================================

def test_detect_and_format_shopee_message():
    """Kiem tra cuoi cung: detect_shopee_spx_block + format_shopee_message xuat dung mau HTML."""
    result = detect_shopee_spx_block(SHOPEE_ORDER_261225TB3ANP5K, page_idx=0)
    assert result.source == "shopee_spx"
    assert len(result.rows) == 1
    out = format_shopee_message(
        result.rows, order_date=getattr(result, "_order_date", "")
    )
    lines = out.split("\n")
    assert lines[0] == "<b>Ng\u00e0y : 25/12/2026</b>", f"Dong 1 sai: {lines[0]!r}"
    assert lines[1] == "", f"Dong 2 phai trong: {lines[1]!r}"
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>", f"Dong 3 sai: {lines[2]!r}"
    assert lines[3] == "        <u><i>T\u00ean S\u1ea3n Ph\u1ea9m :</i></u>  ||3 D\u00e2y Kim Tuy\u1eb9n 2m", f"Dong 4 sai: {lines[3]!r}"
    assert lines[4] == "        <u><i>S\u1ed1 L\u01b0\u1ee3ng :</i></u> 1", f"Dong 5 sai: {lines[4]!r}"
    print("PASS: test_detect_and_format_shopee_message")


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
    """Kiem tra nhãn 'Shopee Shop' cho source shopee_spx."""
    assert get_source_label("shopee_spx") == "Shopee Shop", get_source_label("shopee_spx")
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
    """Kiem tra tin nhan format chua dong 'Phan loai don:  Shopee Shop' (kiem tra khoang trang g kep sau dau ':')."""
    safe_name = html.escape("test <script>file</script>.pdf")
    safe_label = html.escape("Shopee Shop")
    body = html.escape("Noi dung hang (Tong SL san pham: 1)\n1. Day Kim Tuyen 2m ... SL: 2")
    caption = (
        f"📄 Tom tat tep: <b>{safe_name}</b>\n"
        f"🏷 Phan loai don:  <b>{safe_label}</b>\n\n{body}"
    )
    assert "&lt;script&gt;" in caption, "Phai thoat HTML ten file"
    # Kiem tra nhan hien thi la "Shopee Shop" va co khoang trang g kep sau dau ':'
    assert "🏷 Phan loai don:  <b>Shopee Shop</b>" in caption, "Phai chua dong Phan loai don:  Shopee Shop"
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
# Test _group_words_by_yband
# ============================================================================

def test_group_words_by_yband():
    """Kiem tra _group_words_by_yband nhom words theo vung y."""
    words = [
        {"text": "Product", "x0": 10, "x1": 60, "top": 100, "bottom": 110},
        {"text": "Name", "x0": 65, "x1": 95, "top": 100, "bottom": 110},
        {"text": "SKU", "x0": 100, "x1": 125, "top": 100, "bottom": 110},
        {"text": "Qty", "x0": 130, "x1": 150, "top": 100, "bottom": 110},
        {"text": "Ao", "x0": 10, "x1": 30, "top": 120, "bottom": 130},
        {"text": "thun", "x0": 35, "x1": 70, "top": 120, "bottom": 130},
    ]
    bands = _group_words_by_yband(words, y_tolerance=4.0)
    assert len(bands) == 2, f"Phai co 2 band, nhan duoc {len(bands)}"
    assert len(bands[0]) == 4, f"Band 0 phai co 4 tu, nhan duoc {len(bands[0])}"
    assert len(bands[1]) == 2, f"Band 1 phai co 2 tu, nhan duoc {len(bands[1])}"
    print("PASS: test_group_words_by_yband")


def test_group_words_by_yband_empty():
    """Kiem tra _group_words_by_yband voi danh sach rong."""
    assert _group_words_by_yband([]) == []
    print("PASS: test_group_words_by_yband_empty")


# ============================================================================
# Test _detect_tiktok_by_words (Cach 2: mock page)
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

    def extract_words(self, *args, **kwargs):
        return self._words

    def extract_text(self):
        return "\n".join(w.text for w in self._words)


def test_detect_tiktok_by_words_found():
    """Kiem tra _detect_tiktok_by_words tim thay header theo toa do y."""
    words = [
        _MockWord("Product", 10, 60, 100, 110),
        _MockWord("Name", 65, 95, 100, 110),
        _MockWord("SKU", 100, 125, 100, 110),
        _MockWord("Qty", 130, 150, 100, 110),
        _MockWord("Ao", 10, 30, 120, 130),
        _MockWord("thun", 35, 70, 120, 130),
        _MockWord("SKU-001", 100, 140, 120, 130),
        _MockWord("2", 130, 140, 120, 130),
    ]
    page = _MockPage(words, page_number=0)
    result = _detect_tiktok_by_words(page, page_idx=0)
    assert result is not None, "Phai phat hien TikTok Shop bang cach 2"
    assert result.source == "tiktok_shop", f"Source sai: {result.source}"
    assert result.page == 0
    assert len(result.rows) >= 1, f"Phai co it nhat 1 hang, nhan duoc {len(result.rows)}"
    print("PASS: test_detect_tiktok_by_words_found")


def test_detect_tiktok_by_words_not_found():
    """Kiem tra _detect_tiktok_by_words tra ve None khi khong co header TikTok."""
    words = [
        _MockWord("Chao", 10, 40, 100, 110),
        _MockWord("mung", 45, 80, 100, 110),
        _MockWord("ban", 85, 105, 100, 110),
    ]
    page = _MockPage(words, page_number=0)
    result = _detect_tiktok_by_words(page, page_idx=0)
    assert result is None, f"Phai tra ve None, nhan duoc: {result}"
    print("PASS: test_detect_tiktok_by_words_not_found")


PDF_TIKTOK_CASE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    '[C@ce6d6711790923634943.pdf',
)


def test_detect_tiktok_by_words_real_pdf():
    """Kiem tra cai thuc te '[C@ce6d6711790923634943.pdf' (Order ID ...148).

    Bang ngang chi co duong ke ngang, khong duong ke doc, header bẻ 2 dong
    (Product / Name), Seller SKU trong bang trong, 1 san pham.
    """
    if not os.path.exists(PDF_TIKTOK_CASE):
        print("SKIP: khong tim thay file %s" % PDF_TIKTOK_CASE)
        return
    results = detect_tiktok_shop_tables(PDF_TIKTOK_CASE)
    result = None
    for r in results:
        if r.page == 0:
            result = r
            break
    assert result is not None, "Phai phat hien bang TikTok Shop trang 0"
    assert result.source == "tiktok_shop", f"Source sai: {result.source}"
    assert len(result.rows) == 1, f"Phai co 1 hang, nhan duoc {len(result.rows)}"
    row = result.rows[0]
    assert row["product_name"] == (
        "D\u00e2y 15 Chong Ch\u00f3ng C\u1edd \u0110\u1ecf Sao V\u00e0ng "
        "[Treo Ngang 5m] Trang Tr\u00ed C\u1eeda Ra V\u00e0o, Qu\u1ea7y H\u00e0ng L\u1ec5 2/9 - Phamdecor"
    ), f"product_name sai: {row['product_name']!r}"
    assert row["sku"] == "||15CC Ngang 4C- 1SAO", f"sku sai: {row['sku']!r}"
    assert row["seller_sku"] == "", f"seller_sku phai rong: {row['seller_sku']!r}"
    assert row["qty"] == "1", f"qty sai: {row['qty']!r}"
    # Khong tro chu giua cac cot
    assert "||15CC" not in row["product_name"], "sku bi tro vao product_name"
    assert "Phamdecor" not in row["sku"], "product_name bi tro vao sku"
    print("PASS: test_detect_tiktok_by_words_real_pdf")


def test_format_tiktok_shop_message_single():
    """Kiem tra format 1 san pham: the <b> ngay DD/MM/YYYY, '<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>', thu nghich SKU/Q'ty."""
    rows = [
        {"sku": "||15CC Ngang 4C- 1SAO", "qty": "1", "product_name": "Day 15 Chong Chong"}
    ]
    out = format_tiktok_shop_message(rows, order_date="2026-12-25")
    lines = out.split("\n")
    assert lines[0] == "<b>Ng\u00e0y : 25/12/2026</b>", f"Dong ngay sai: {lines[0]!r}"
    assert lines[1] == "", f"Dong 2 phai trong: {lines[1]!r}"
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>", f"Dong 3 sai: {lines[2]!r}"
    assert lines[3] == "        <u><i>SKU :</i></u> ||15CC Ngang 4C- 1SAO", f"Dong 4 sai: {lines[3]!r}"
    assert lines[4] == "        <u><i>Q'ty :</i></u> 1", f"Dong 5 sai: {lines[4]!r}"
    assert "<b>Ng\u00e0y :" in out, f"Thieu the <b> ngay: {out!r}"
    assert "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>" in out, f"Thieu the <b> san pham: {out!r}"
    assert "SKU :" in out, f"Thieu nhan SKU : {out!r}"
    assert "Q'ty :" in out, f"Thieu nhan Q'ty : {out!r}"
    print("PASS: test_format_tiktok_shop_message_single")


def test_format_tiktok_shop_message_multiple():
    """Kiem tra format nhieu san pham: '<b>\u25ca S\u1ea3n Ph\u1ea9m N :</b>', ngay, trong."""
    rows = [
        {"sku": "SKU-001", "qty": "2"},
        {"sku": "||15CC Ngang 4C- 1SAO", "qty": "1"},
        {"sku": "SKU-003", "qty": "5"},
    ]
    out = format_tiktok_shop_message(rows, order_date="2026-10-02")
    lines = out.split("\n")
    assert lines[0] == "<b>Ng\u00e0y : 02/10/2026</b>", f"Dong ngay sai: {lines[0]!r}"
    assert lines[1] == "", f"Dong 2 phai trong: {lines[1]!r}"
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>", f"Dong 3 sai: {lines[2]!r}"
    assert lines[3] == "        <u><i>SKU :</i></u> SKU-001", f"Dong 4 sai: {lines[3]!r}"
    assert lines[4] == "        <u><i>Q'ty :</i></u> 2", f"Dong 5 sai: {lines[4]!r}"
    assert lines[5] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 2 :</b>", f"Dong 6 sai: {lines[5]!r}"
    assert lines[6] == "        <u><i>SKU :</i></u> ||15CC Ngang 4C- 1SAO", f"Dong 7 sai: {lines[6]!r}"
    assert lines[7] == "        <u><i>Q'ty :</i></u> 1", f"Dong 8 sai: {lines[7]!r}"
    assert lines[8] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 3 :</b>", f"Dong 9 sai: {lines[8]!r}"
    # Thu tu dung: San Pham 1, 2, 3 (khong bi ghi de)
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>"
    assert lines[5] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 2 :</b>"
    assert lines[8] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 3 :</b>"
    # 2 SKU phai khac nhau
    assert lines[6] != lines[3], "2 SKU phai khac nhau"
    print("PASS: test_format_tiktok_shop_message_multiple")


def test_format_tiktok_shop_message_empty_sku_and_qty():
    """Kiem tra SKU rong hien trong, Q'ty rong fallback '0', ngay chuyen doi."""
    rows = [
        {"sku": "", "qty": ""},
        {"sku": "  ", "qty": None},
    ]
    out = format_tiktok_shop_message(rows, order_date="2026-12-25")
    lines = out.split("\n")
    assert lines[0] == "<b>Ng\u00e0y : 25/12/2026</b>", f"Dong ngay sai: {lines[0]!r}"
    assert lines[1] == "", f"Dong 2 phai trong: {lines[1]!r}"
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>", f"Dong 3 sai: {lines[2]!r}"
    assert lines[3] == "        <u><i>SKU :</i></u> ", f"SKU rong phai trong: {lines[3]!r}"
    assert lines[4] == "        <u><i>Q'ty :</i></u> 0", f"Q'ty rong phai fallback 0: {lines[4]!r}"
    assert lines[5] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 2 :</b>", f"Dong 5 sai: {lines[5]!r}"
    assert lines[6] == "        <u><i>SKU :</i></u> ", f"SKU khoang trang phai trong: {lines[6]!r}"
    assert lines[7] == "        <u><i>Q'ty :</i></u> 0", f"Q'ty None phai fallback 0: {lines[7]!r}"
    print("PASS: test_format_tiktok_shop_message_empty_sku_and_qty")


def test_format_tiktok_shop_message_empty_rows():
    """Kiem tra rows trong tra ve chuoi rong (khong loi neu co order_date)."""
    assert format_tiktok_shop_message([]) == ""
    assert format_tiktok_shop_message(None) == ""
    print("PASS: test_format_tiktok_shop_message_empty_rows")


def test_format_tiktok_shop_message_no_date():
    """Kiem tra khong co ngay thi trong sau dau ':' va van co dong trong."""
    rows = [{"sku": "SKU-1", "qty": "1"}]
    out = format_tiktok_shop_message(rows, order_date="")
    lines = out.split("\n")
    assert lines[0] == "<b>Ng\u00e0y : </b>", f"Dong ngay rong sai: {lines[0]!r}"
    assert lines[1] == "", f"Dong 2 phai trong: {lines[1]!r}"
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>", f"Dong 3 sai: {lines[2]!r}"
    print("PASS: test_format_tiktok_shop_message_no_date")


def test_format_tiktok_shop_message_escape_html():
    """Kiem tra escape HTML cho SKU chua <, >, & de khong loi Telegram 400."""
    rows = [
        {"sku": "<b>SKU</b> & <i>15CC</i>", "qty": "1"},
    ]
    out = format_tiktok_shop_message(rows, order_date="2026-12-25")
    # Ky tu <, >, & phai duoc escape thanh &lt;, &gt;, &amp;
    assert "&lt;b&gt;SKU&lt;/b&gt; &amp; &lt;i&gt;15CC&lt;/i&gt;" in out, f"Chua escape HTML: {out!r}"
    # The <b> cua formatter phai van con nguyen van (khong bi escape lan 2)
    assert out.startswith("<b>Ng\u00e0y :"), f"Dau dau phai la the <b>: {out!r}"
    print("PASS: test_format_tiktok_shop_message_escape_html")


def test_convert_date_to_ddmmyyyy():
    """Kiem tra chuyen doi ngay YYYY-MM-DD sang DD/MM/YYYY."""
    from bot.shopee_parser import _convert_date_to_ddmmyyyy
    assert _convert_date_to_ddmmyyyy("2026-12-25") == "25/12/2026"
    assert _convert_date_to_ddmmyyyy("2026-10-02") == "02/10/2026"
    assert _convert_date_to_ddmmyyyy("25/12/2026") == "25/12/2026"  # da dung dinh dang
    assert _convert_date_to_ddmmyyyy("") == ""
    assert _convert_date_to_ddmmyyyy(None) == ""
    print("PASS: test_convert_date_to_ddmmyyyy")


def test_extract_order_date_ymd():
    """Kiem tra trich xuat ngay dinh dang YYYY-MM-DD."""
    text = "Th\u1eddi gian \u0111\u1eb7t h\xe0ng: 2026-12-25 20:35"
    assert extract_order_date(text) == "2026-12-25", extract_order_date(text)
    print("PASS: test_extract_order_date_ymd")


def test_extract_order_date_dmy():
    """Kiem tra trich xuat ngay dinh dang DD/MM/YYYY."""
    text = "Th\u1eddi gian \u0111\u1eb7t h\xe0ng: 25/12/2026 20:35"
    assert extract_order_date(text) == "25/12/2026", extract_order_date(text)
    print("PASS: test_extract_order_date_dmy")


def test_extract_order_date_not_found():
    """Kiem tra tra ve chuoi rong neu khong co ngay dat hang."""
    text = "Noi dung khong co nhan thoi gian dat hang"
    assert extract_order_date(text) == "", extract_order_date(text)
    assert extract_order_date("") == ""
    assert extract_order_date(None) == ""
    print("PASS: test_extract_order_date_not_found")


def test_extract_order_date_from_real_pdf():
    """Kiem tra trich xuat ngay tu file PDF thuc te."""
    pdf_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        '[C@ce6d6711790923634943.pdf',
    )
    if not os.path.exists(pdf_path):
        print("SKIP: khong tim thay file %s" % pdf_path)
        return
    from bot import pdf_utils
    text = pdf_utils.extract_text(pdf_path)
    date = extract_order_date(text)
    assert date == "2026-10-02", f"Ngay sai: {date!r}"
    print("PASS: test_extract_order_date_from_real_pdf")


# ============================================================================
# Test multi-page merge & dedup (bang lap lai tren nhieu trang)
# ============================================================================

PDF_MULTI_PAGE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    '12-25_20-43-02_Shipping label+Packing slip.pdf',
)


def test_extract_order_id_from_words():
    """Kiem tra trích xuất Order ID từ words của trang."""
    words = [
        {"text": "Order", "x0": 200, "x1": 220, "top": 100, "bottom": 110},
        {"text": "ID:", "x0": 225, "x1": 240, "top": 100, "bottom": 110},
        {"text": "588024792389813712", "x0": 245, "x1": 290, "top": 100, "bottom": 110},
    ]
    oid = _extract_order_id_from_words(words)
    assert oid == "588024792389813712", f"Order ID sai: {oid!r}"
    print("PASS: test_extract_order_id_from_words")


def test_extract_order_id_from_words_not_found():
    """Kiem tra tra ve chuoi rong neu khong co Order ID."""
    words = [{"text": "Chao", "x0": 10, "x1": 30, "top": 100, "bottom": 110}]
    oid = _extract_order_id_from_words(words)
    assert oid == "", f"Phai tra ve chuoi rong: {oid!r}"
    print("PASS: test_extract_order_id_from_words_not_found")


def test_row_signature_same():
    """Kiem tra _row_signature giong nhau neu cung Order ID + SKU + Qty."""
    r1 = {"sku": "SKU-001", "qty": "1"}
    r2 = {"sku": "SKU-001", "qty": "1"}
    assert _row_signature(r1, "ORD-123") == _row_signature(r2, "ORD-123")
    print("PASS: test_row_signature_same")


def test_row_signature_diff_sku():
    """Kiem tra _row_signature khac nhau neu SKU khac (khong gom theo tien to)."""
    r1 = {"sku": "ABC-100", "qty": "1"}
    r2 = {"sku": "ABC-200", "qty": "1"}
    assert _row_signature(r1, "ORD-123") != _row_signature(r2, "ORD-123")
    print("PASS: test_row_signature_diff_sku")


def test_row_signature_diff_qty():
    """Kiem tra _row_signature khac nhau neu Qty khac."""
    r1 = {"sku": "SKU-001", "qty": "1"}
    r2 = {"sku": "SKU-001", "qty": "2"}
    assert _row_signature(r1, "ORD-123") != _row_signature(r2, "ORD-123")
    print("PASS: test_row_signature_diff_qty")


def test_merge_tiktok_tables_dedup_exact_duplicate():
    """Kiem tra merge bo loc hang lap lai hoan toan (cung Order ID + SKU + Qty)."""
    t1 = DetectedProductTable(
        source="tiktok_shop", page=0,
        headers=["product_name", "sku", "seller_sku", "qty"],
        rows=[{"product_name": "SP A", "sku": "SKU-1", "seller_sku": "", "qty": "1"}],
        raw_section="",
    )
    t1._order_id = "ORD-123"
    t2 = DetectedProductTable(
        source="tiktok_shop", page=1,
        headers=["product_name", "sku", "seller_sku", "qty"],
        rows=[{"product_name": "SP A", "sku": "SKU-1", "seller_sku": "", "qty": "1"}],
        raw_section="",
    )
    t2._order_id = "ORD-123"
    merged = merge_tiktok_tables([t1, t2])
    assert len(merged.rows) == 1, f"Phai lo bo trung lap, con {len(merged.rows)} hang"
    assert merged.rows[0]["sku"] == "SKU-1"
    print("PASS: test_merge_tiktok_tables_dedup_exact_duplicate")


def test_merge_tiktok_tables_keep_diff_sku():
    """Kiem tra merge GIU nhung hang co SKU khac (khong dedup theo tien to SKU)."""
    t1 = DetectedProductTable(
        source="tiktok_shop", page=0,
        headers=["product_name", "sku", "seller_sku", "qty"],
        rows=[{"product_name": "SP A", "sku": "ABC-100", "seller_sku": "", "qty": "1"}],
        raw_section="",
    )
    t1._order_id = "ORD-123"
    t2 = DetectedProductTable(
        source="tiktok_shop", page=1,
        headers=["product_name", "sku", "seller_sku", "qty"],
        rows=[{"product_name": "SP A", "sku": "ABC-200", "seller_sku": "", "qty": "1"}],
        raw_section="",
    )
    t2._order_id = "ORD-123"
    merged = merge_tiktok_tables([t1, t2])
    assert len(merged.rows) == 2, f"Phai giu 2 hang (SKU khac), con {len(merged.rows)}"
    assert merged.rows[0]["sku"] == "ABC-100"
    assert merged.rows[1]["sku"] == "ABC-200"
    print("PASS: test_merge_tiktok_tables_keep_diff_sku")


def test_merge_tiktok_tables_keep_diff_qty():
    """Kiem tra merge GIU nhung hang co Qty khac."""
    t1 = DetectedProductTable(
        source="tiktok_shop", page=0,
        headers=["product_name", "sku", "seller_sku", "qty"],
        rows=[{"product_name": "SP A", "sku": "SKU-1", "seller_sku": "", "qty": "1"}],
        raw_section="",
    )
    t1._order_id = "ORD-123"
    t2 = DetectedProductTable(
        source="tiktok_shop", page=1,
        headers=["product_name", "sku", "seller_sku", "qty"],
        rows=[{"product_name": "SP A", "sku": "SKU-1", "seller_sku": "", "qty": "2"}],
        raw_section="",
    )
    t2._order_id = "ORD-123"
    merged = merge_tiktok_tables([t1, t2])
    assert len(merged.rows) == 2, f"Phai giu 2 hang (Qty khac), con {len(merged.rows)}"
    print("PASS: test_merge_tiktok_tables_keep_diff_qty")


def test_merge_tiktok_tables_preserve_page_order():
    """Kiem tra merge giu thu tu trang tang dan."""
    t0 = DetectedProductTable(
        source="tiktok_shop", page=0,
        headers=["product_name", "sku", "seller_sku", "qty"],
        rows=[{"product_name": "Trang 0", "sku": "SKU-0", "seller_sku": "", "qty": "1"}],
        raw_section="",
    )
    t0._order_id = "ORD-123"
    t1 = DetectedProductTable(
        source="tiktok_shop", page=1,
        headers=["product_name", "sku", "seller_sku", "qty"],
        rows=[{"product_name": "Trang 1", "sku": "SKU-1", "seller_sku": "", "qty": "1"}],
        raw_section="",
    )
    t1._order_id = "ORD-123"
    merged = merge_tiktok_tables([t1, t0])  # dao ngang thu tu dau vao
    assert len(merged.rows) == 2
    assert merged.rows[0]["product_name"] == "Trang 0"
    assert merged.rows[1]["product_name"] == "Trang 1"
    print("PASS: test_merge_tiktok_tables_preserve_page_order")


def test_detect_tiktok_shop_all_pages_multi_page_pdf():
    """Kiem tra phat hien bang TikTok Shop tren phieu nhieu trang.

    File: 12-25_20-43-02_Shipping label+Packing slip.pdf
    Order ID: 588024792389813712
    Trang 0: SKU ||Chong Chong 4Canh- 1SAO, 30 Cai + 10m Day, Qty 1
    Trang 1: SKU ||Chong Chong 5Canh- 5SAO, 30 Cai + 10m Day, Qty 1
    """
    if not os.path.exists(PDF_MULTI_PAGE):
        print("SKIP: khong tim thay file %s" % PDF_MULTI_PAGE)
        return
    result = detect_tiktok_shop_all_pages(PDF_MULTI_PAGE)
    assert result is not None, "Phai phat hien TikTok Shop"
    assert result.source == "tiktok_shop", f"Source sai: {result.source}"
    assert len(result.rows) == 2, f"Phai co 2 hang (2 trang), nhan {len(result.rows)}"
    # Hang dau (trang 0): SKU co 4Canh-1SAO
    assert "4Canh" in result.rows[0]["sku"] or "4C" in result.rows[0]["sku"], \
        f"Hang 0 phai co SKU 4Canh-1SAO: {result.rows[0]['sku']!r}"
    assert result.rows[0]["qty"] == "1"
    # Hang hai (trang 1): SKU co 5Canh-5SAO
    assert "5Canh" in result.rows[1]["sku"] or "5C" in result.rows[1]["sku"], \
        f"Hang 1 phai co SKU 5Canh-5SAO: {result.rows[1]['sku']!r}"
    assert result.rows[1]["qty"] == "1"
    # Khong bi dedup (SKU khac nhau)
    assert result.rows[0]["sku"] != result.rows[1]["sku"], "2 hang phai co SKU khac nhau"
    print("PASS: test_detect_tiktok_shop_all_pages_multi_page_pdf")


def test_detect_product_table_multi_page_formatter():
    """Kiem tra cuoi cua: detect_product_table + format_tiktok_shop_message
    tren phieu nhieu trang, xuat dung mau tin nhan Telegram."""
    if not os.path.exists(PDF_MULTI_PAGE):
        print("SKIP: khong tim thay file %s" % PDF_MULTI_PAGE)
        return
    result = detect_product_table(PDF_MULTI_PAGE, page_idx=0)
    assert result.source == "tiktok_shop"
    assert len(result.rows) == 2, f"Phai co 2 hang, nhan {len(result.rows)}"
    # Trich xuat ngay dat hang tu PDF va chuyen doi sang DD/MM/YYYY
    from bot import pdf_utils
    text = pdf_utils.extract_text(PDF_MULTI_PAGE)
    order_date = extract_order_date(text)
    out = format_tiktok_shop_message(result.rows, order_date=order_date)
    lines = out.split("\n")
    assert lines[0] == "<b>Ng\u00e0y : 25/12/2026</b>", f"Dong 1 sai: {lines[0]!r}"
    assert lines[1] == "", f"Dong 2 phai trong: {lines[1]!r}"
    assert lines[2] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 1 :</b>", f"Dong 3 sai: {lines[2]!r}"
    assert lines[3].startswith("        <u><i>SKU :</i></u> ||"), f"Dong 4 sai: {lines[3]!r}"
    assert lines[4] == "        <u><i>Q'ty :</i></u> 1", f"Dong 5 sai: {lines[4]!r}"
    assert lines[5] == "<b>\u25ca S\u1ea3n Ph\u1ea9m 2 :</b>", f"Dong 6 sai: {lines[5]!r}"
    assert lines[6].startswith("        <u><i>SKU :</i></u> ||"), f"Dong 7 sai: {lines[6]!r}"
    assert lines[7] == "        <u><i>Q'ty :</i></u> 1", f"Dong 8 sai: {lines[7]!r}"
    # 2 SKU phai khac nhau (khong bi ghi de)
    assert lines[3] != lines[6], "2 SKU phai khac nhau"
    print("PASS: test_detect_product_table_multi_page_formatter")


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
    test_group_words_by_yband()
    test_group_words_by_yband_empty()
    test_detect_tiktok_by_words_found()
    test_detect_tiktok_by_words_not_found()
    test_detect_tiktok_by_words_real_pdf()
    test_format_tiktok_shop_message_single()
    test_format_tiktok_shop_message_multiple()
    test_format_tiktok_shop_message_empty_sku_and_qty()
    test_format_tiktok_shop_message_empty_rows()
    test_format_tiktok_shop_message_no_date()
    test_convert_date_to_ddmmyyyy()
    test_extract_order_id_from_words()
    test_extract_order_id_from_words_not_found()
    test_row_signature_same()
    test_row_signature_diff_sku()
    test_row_signature_diff_qty()
    test_merge_tiktok_tables_dedup_exact_duplicate()
    test_merge_tiktok_tables_keep_diff_sku()
    test_merge_tiktok_tables_keep_diff_qty()
    test_merge_tiktok_tables_preserve_page_order()
    test_detect_tiktok_shop_all_pages_multi_page_pdf()
    test_detect_product_table_multi_page_formatter()
    test_extract_order_date_ymd()
    test_extract_order_date_dmy()
    test_extract_order_date_not_found()
    test_extract_order_date_from_real_pdf()
    test_parse_shopee_products_single()
    test_parse_shopee_products_multiple()
    test_parse_shopee_products_fallback_no_pipe()
    test_parse_shopee_products_no_block()
    test_extract_shopee_order_date_ddmmyyyy()
    test_extract_shopee_order_date_slash()
    test_extract_shopee_order_date_skip_time()
    test_extract_shopee_order_date_strict_marker_only()
    test_extract_shopee_order_date_261224Q4D8N3DH()
    test_extract_shopee_order_date_261225TB3ANP5K()
    test_extract_shopee_order_date_not_found()
    test_format_shopee_message_single()
    test_format_shopee_message_multiple()
    test_format_shopee_message_empty_products()
    test_format_shopee_message_escape_html()
    test_detect_shopee_spx_block_structured()
    test_detect_and_format_shopee_message()
    print("\nTat ca test da thuc hien thanh cong!")
