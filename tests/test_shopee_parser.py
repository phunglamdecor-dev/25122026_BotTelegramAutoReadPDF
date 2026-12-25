import sys
import os

# Them duong dich vao he thong de import bot.shopee_parser
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.shopee_parser import (
    extract_noi_dung_hang,
    extract_content_blocks,
    format_noi_dung_hang_message,
    filter_footer_ads,
    _normalize_broken_words,
    _strip_diacritics,
)

SAMPLE_SHOPEE_TEXT = """
Ma van don: 1234567890
Nguoi gui: Nguyen Van A
Nguoi nhan: Tran Thi B
Dia chi: Quan 1, TP Ho Chi Minh
Dien thoai: 0901234567

Noi dung hang (Tong SL san pham: 2)
1. Ao thun nam cottontrang co vien - Mau: Xanh - Size: L - SL: 1
   Bien the: Chat lieu cotton thoi trang
2. Quan jean nam skinny - Mau: Xanh den - Size: 32 - SL: 1
   Bien the: Co duong vien da
Tong tien: 250.000 VND

Nguoi gui phai cam ket
Tien thu Nguoi nhan: 0 VND
Chi dan giao hang: Giao tang tac
Chu ky nguoi nhan: ____________
Chuyen hoan sau 7 ngay neu khong lien lac duoc

Giao hang toan quoc
Tuyen NV Giao hang
Theo dieu kien dieu khoan
"""

SAMPLE_BROKEN_TEXT = """
Noi dung hang (Tong SL san pham: 1)
1. Bo loc dien giai
   Bien the: Loc khoang trang co nen
   SL: 1

Nguoi gui phai cam ket
"""

SAMPLE_NO_SHOPEE_TEXT = """
Chao mung ban den voi cua hang abc
Day la mot file thong thuong khong co khoang thong tin don hang
Cam on ban da su dich vu
"""

SAMPLE_AD_TEXT = """
Noi dung hang
1. San pham test - SL: 1

Giao hang toan quoc
Tuyen NV Giao hang
Theo dieu kien dieu khoan
"""

def test_extract_noi_dung_hang_basic():
    """Kiem tra trich xuat khoang 'Noi dung hang' co trong."""
    result = extract_noi_dung_hang(SAMPLE_SHOPEE_TEXT)
    assert result is not None, "Phai tim thay 'Noi dung hang'"
    assert "Ao thun nam cottontrang co vien" in result, "Phai chua san pham 1"
    assert "Quan jean nam skinny" in result, "Phai chua san pham 2"
    assert "SL: 1" in result, "Phai chua so luong"
    assert "Nguoi gui phai cam ket" not in result, "Khong duot qua dau hieu ket thuc"
    print("PASS: test_extract_noi_dung_hang_basic")


def test_extract_noi_dung_hang_stops_at_end_markers():
    """Kiem tra dung luon khi gap cac dau hieu ket thuc."""
    result = extract_noi_dung_hang(SAMPLE_SHOPEE_TEXT)
    assert result is not None
    # Tat ca cac end marker khong duoc xuat hien trong ket qua
    for marker in ["Nguoi gui phai cam ket", "Tien thu Nguoi nhan", "Chi dan giao hang", "Chu ky nguoi nhan", "Chuyen hoan sau"]:
        assert marker not in result, f"Khong duoc chua end marker: {marker}"
    print("PASS: test_extract_noi_dung_hang_stops_at_end_markers")


def test_extract_noi_dung_hang_stops_at_ad_blocks():
    """Kiem tra dung khi gap khoang quang bao."""
    result = extract_noi_dung_hang(SAMPLE_AD_TEXT)
    assert result is not None, "Phai tim thay 'Noi dung hang'"
    assert "San pham test" in result, "Phai chua san pham"
    assert "Giao hang toan quoc" not in result, "Khong duoc chua quang bao"
    assert "Tuyen NV Giao hang" not in result, "Khong duoc chua tuyen dung"
    print("PASS: test_extract_noi_dung_hang_stops_at_ad_blocks")


def test_normalize_broken_words():
    """Kiem tra chuan hoa tu bi tach / be dong."""
    # Gop tu bi be dong qua dong: "P\nhamDecor" -> "PhamDecor"
    result = _normalize_broken_words("P\nhamDecor")
    assert "PhamDecor" in result, f"Chua gop duoc 'P\\nhamDecor': {result}"

    # Xoa khoang trang thua giua cac tu
    result = _normalize_broken_words("Ao   thun   nam")
    assert result == "Ao thun nam", f"Khong xoa khoang trang thua: '{result}'"

    # Gom nhieu dong thanh mot khoang noi dung
    result = _normalize_broken_words("1. San pham A\n   Bien the: Mau xanh")
    assert "1. San pham A" in result, f"Chua chua dong san pham: {result}"
    assert "Bien the: Mau xanh" in result, f"Chua chua dong bien the: {result}"
    print("PASS: test_normalize_broken_words")


def test_no_shopee_returns_none():
    """Kiem tra tra ve None neu khong co 'Noi dung hang'."""
    result = extract_noi_dung_hang(SAMPLE_NO_SHOPEE_TEXT)
    assert result is None, f"Phai tra ve None, nhan duoc: {result}"
    print("PASS: test_no_shopee_returns_none")


def test_extract_content_blocks_structure():
    """Kiem tra tra ve dict co chinh xac."""
    blocks = extract_content_blocks(SAMPLE_SHOPEE_TEXT)
    assert "noi_dung_hang" in blocks, "Phai co khoa 'noi_dung_hang'"
    assert blocks["noi_dung_hang"] is not None, "noi_dung_hang khong duoc None"
    print("PASS: test_extract_content_blocks_structure")


def test_format_message_html_escape():
    """Kiem tra dinh dang tin nhan thoat HTML an toan."""
    msg = format_noi_dung_hang_message("test <script>file</script>.pdf", "Ao <b>thun</b>")
    assert "&lt;script&gt;" in msg, "Phai thoat HTML ten file"
    assert "&lt;b&gt;thun&lt;/b&gt;" in msg, "Phai thoat HTML noi dung"
    assert "Noi dung hang" in _strip_diacritics(msg), "Phai co tieu de 'Noi dung hang'"
    print("PASS: test_format_message_html_escape")


def test_filter_footer_ads():
    """Kiem tra loc bo footer/quang bao khi fallback."""
    text = "San pham chinh\nGiao hang toan quoc\nTuyen NV Giao hang\nSan pham 2"
    result = filter_footer_ads(text)
    assert "San pham chinh" in result, "Phai giu san pham chinh"
    assert "San pham 2" in result, "Phai giu san pham 2"
    assert "Giao hang toan quoc" not in result, "Khong duoc chua quang bao"
    assert "Tuyen NV Giao hang" not in result, "Khong duoc chua tuyen dung"
    print("PASS: test_filter_footer_ads")


if __name__ == "__main__":
    test_extract_noi_dung_hang_basic()
    test_extract_noi_dung_hang_stops_at_end_markers()
    test_extract_noi_dung_hang_stops_at_ad_blocks()
    test_normalize_broken_words()
    test_no_shopee_returns_none()
    test_extract_content_blocks_structure()
    test_format_message_html_escape()
    test_filter_footer_ads()
    print("\nTat ca test da thuc hien thanh cong!")
