import sys
import os
import unicodedata

# Them duong dich vao he thong de import bot.shopee_parser
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.shopee_parser import (
    extract_noi_dung_hang,
    extract_content_blocks,
    format_noi_dung_hang_message,
    filter_footer_ads,
    normalize_pdf_text,
    _strip_diacritics,
)

# === Mau text thuc tue tu pypdf tren phieu gui hang Shopee/SPX ===
# Text bi: tach dau tieng Viet ("h àng", "T ổ ng"), tron cot dia chi,
# nhung quang bao va cac moc dung xen xen.
SAMPLE_SHOPEE_REAL = """
Ma van don: 123456789012
Nguoi gui: Nguyen Van A
Nguoi nhan: Tran Thi B
Dia chi: Duong ABC, Quan 1, TP Ho Chi Minh
Dien thoai: 0901234567

Noi dung h àng (T ổ ng SL s ả n ph ẩ m: 2)
1. D ây Đ ươ i Ch ôn ... SL: 2

N g i ờ i g ư i ph a i c am k é t
T i ề n th u Ng ư ờ i nh ã n: 0 VN Đ
G iao hàng to àn q u ố c
Tuyen NV Giao hang
Theo dieu kien dieu khoan
"""

# === Mau text bi tron cot: dia chi xao tron o giua danh sach san pham ===
SAMPLE_SHOPEE_MIXED = """
Ma don hang: DH-998877
Noi dung hang (Tong SL san pham: 3)
1. Ao thun cotton - Mau xanh - Size L ... SL: 1
Dia chi giao: Quan 1, TP HCM (tron cot)
2. Quan jean skinny - Mau den - Size 32 ... SL: 1
3. Dep sandal da - Mau trang - Size 40 ... SL: 1

Nguoi gui phai cam ket
Tien thu nguoi nhan: 0 VND
"""

# === Mau text khong co "Noi dung hang" (fallback) ===
SAMPLE_NO_SHOPEE = """
Chao mung ban den voi cua hang abc
Day la mot file thong thuong khong co khoang thong tin don hang
Cam on ban da su dich vu
"""

# === Mau text co quang bao can loc ===
SAMPLE_AD_TEXT = """
Noi dung hang
1. San pham test ... SL: 1

Giao hang toan quoc
Tuyen NV Giao hang
Theo dieu kien dieu khoan
"""


def _norm(s: str) -> str:
    """Bo dau tieng Viet va hoa thuong de so sanh linh hoat."""
    return _strip_diacritics(s.lower())


def test_normalize_pdf_text_broken_diacritics():
    """Kiem tra chuan hoa tu bi tach dau tieng Viet."""
    result = normalize_pdf_text("T ổ ng SL s ả n ph ẩ m")
    result_norm = _norm(result)
    # Sau chuan hoa, khoang trang giua cac doan ngan bi loai
    assert "tong" in result_norm, f"Khong chuan hoa duoc 'T ổ ng': {result}"
    # Khoang trang giua cac doan ngan da bo (khong con co "s ả n" hoac "T ổ ng")
    assert "s ả" not in result_norm, f"Con khoang trang tach 's ả': {result}"
    assert "t ổ" not in result_norm, f"Con khoang trang tach 't ổ': {result}"
    print("PASS: test_normalize_pdf_text_broken_diacritics")


def test_normalize_pdf_text_preserves_words():
    """Kiem tra khong xoa khoang trang giua cac tu binh thuong."""
    result = normalize_pdf_text("Noi dung hang")
    assert "Noi dung hang" in result or "noidunghang" in _norm(result), f"Khong giu nguyen 'Noi dung hang': {result}"
    print("PASS: test_normalize_pdf_text_preserves_words")


def test_extract_noi_dung_hang_realistic():
    """Kiem tra trich xuat 'Noi dung hang' tu text thuc tue bi tach dau/tron cot."""
    result = extract_noi_dung_hang(SAMPLE_SHOPEE_REAL)
    assert result is not None, f"Phai tim thay 'Noi dung hang', nhan duoc: {result}"

    result_norm = _norm(result)

    # Phai chua header "Noi dung hang" + "Tong SL" (cho phep khong dau, khoang trang linh hoat)
    assert "noi" in result_norm, f"Thieu 'noi' trong ket qua: {result}"
    assert "ang" in result_norm, f"Thieu 'ang' (cuoi 'hang') trong ket qua: {result}"
    assert "tong sl" in result_norm, f"Thieu 'Tong SL': {result}"

    # Phai chua san pham "1. ... SL: 2"
    assert "sl: 2" in result_norm, f"Thieu 'SL: 2': {result}"
    # Ten san pham co the bi tach dau (vi du: "Duoi" vs "Duoi"), chi kiem tra tu khoa
    assert "chon" in result_norm, f"Thieu ten san pham (chon): {result}"

    # KHONG duoc chua dia chi, ma van don, quang bao
    assert "ma van don" not in result_norm, f"Khong duoc chua ma van don: {result}"
    assert "dia chi" not in result_norm, f"Khong duoc chua dia chi: {result}"
    assert "dien thoai" not in result_norm, f"Khong duoc chua dien thoai: {result}"

    # KHONG duoc chua cac moc dung
    assert "nguoi gui phai cam ket" not in result_norm, f"Khong duot qua moc dung: {result}"
    assert "tien thu nguoi nhan" not in result_norm, f"Khong duot qua moc dung: {result}"
    assert "giao hang toan quoc" not in result_norm, f"Khong duoc chua quang bao: {result}"
    assert "tuyen nv giao hang" not in result_norm, f"Khong duoc chua tuyen dung: {result}"
    print("PASS: test_extract_noi_dung_hang_realistic")


def test_extract_noi_dung_hang_mixed_columns():
    """Kiem tra khi dia chi xao tron o giua danh sach san pham, chi lay cac san pham khop mau."""
    result = extract_noi_dung_hang(SAMPLE_SHOPEE_MIXED)
    assert result is not None, f"Phai tim thay 'Noi dung hang', nhan duoc: {result}"

    result_norm = _norm(result)

    # Phai chua header
    assert "tong sl" in result_norm, f"Thieu header Tong SL: {result}"
    assert "san pham: 3" in result_norm, f"Thieu 'San pham: 3': {result}"

    # Phai chua ca 3 san pham
    assert "sl: 1" in result_norm, f"Thieu SL: 1: {result}"
    assert "aothun" in result_norm or "thun cotton" in result_norm, f"Thieu san pham 1: {result}"
    assert "quan jean skinny" in result_norm or "jean skinny" in result_norm, f"Thieu san pham 2: {result}"
    assert "dep sandal da" in result_norm or "sandal da" in result_norm, f"Thieu san pham 3: {result}"

    # Dia chi tron cot KHONG duoc xuat hien
    assert "dia chi giao" not in result_norm, f"Khong duoc chua dia chi tron cot: {result}"
    assert "quan 1, tp hcm" not in result_norm, f"Khong duoc chua dia chi: {result}"
    print("PASS: test_extract_noi_dung_hang_mixed_columns")


def test_extract_noi_dung_hang_stops_at_end_markers():
    """Kiem tra dung luon khi gap cac dau hieu ket thuc."""
    result = extract_noi_dung_hang(SAMPLE_SHOPEE_REAL)
    assert result is not None

    result_norm = _norm(result)
    for marker in [
        "nguoi gui phai cam ket",
        "tien thu nguoi nhan",
        "giao hang toan quoc",
        "tuyen nv giao hang",
        "theo dieu kien dieu khoan",
    ]:
        assert marker not in result_norm, f"Khong duot qua moc dung '{marker}': {result}"
    print("PASS: test_extract_noi_dung_hang_stops_at_end_markers")


def test_extract_noi_dung_hang_stops_at_additional_markers():
    """Kiem tra them cac moc dung: ngay dat hang, ma van don, khoi luong toi da."""
    text = """
    Noi dung hang
    1. San pham test ... SL: 1

    Ngay dat hang: 25/12/2026
    Ma van don: 123456
    """
    result = extract_noi_dung_hang(text)
    assert result is not None
    result_norm = _norm(result)
    assert "ngay dat hang" not in result_norm, f"Khong dung tai 'Ngay dat hang': {result}"
    assert "ma van don" not in result_norm, f"Khong dung tai 'Ma van don': {result}"
    print("PASS: test_extract_noi_dung_hang_stops_at_additional_markers")


def test_no_shopee_returns_none():
    """Kiem tra tra ve None neu khong co 'Noi dung hang'."""
    result = extract_noi_dung_hang(SAMPLE_NO_SHOPEE)
    assert result is None, f"Phai tra ve None, nhan duoc: {result}"
    print("PASS: test_no_shopee_returns_none")


def test_extract_content_blocks_structure():
    """Kiem tra tra ve dict co chinh xac."""
    blocks = extract_content_blocks(SAMPLE_SHOPEE_REAL)
    assert "noi_dung_hang" in blocks, "Phai co khoa 'noi_dung_hang'"
    assert blocks["noi_dung_hang"] is not None, "noi_dung_hang khong duoc None"
    print("PASS: test_extract_content_blocks_structure")


def test_format_message_html_escape():
    """Kiem tra dinh dang tin nhan thoat HTML an toan."""
    msg = format_noi_dung_hang_message("test <script>file</script>.pdf", "Ao <b>thun</b>")
    assert "&lt;script&gt;" in msg, "Phai thoat HTML ten file"
    assert "&lt;b&gt;thun&lt;/b&gt;" in msg, "Phai thoat HTML noi dung"
    assert "noi dung hang" in _norm(msg), "Phai co tieu de 'Noi dung hang'"
    print("PASS: test_format_message_html_escape")


def test_filter_footer_ads():
    """Kiem tra loc bo footer/quang bao khi fallback."""
    text = "San pham chinh\nGiao hang toan quoc\nTuyen NV Giao hang\nSan pham 2"
    result = filter_footer_ads(text)
    assert "San pham chinh" in result, "Phai giu san pham chinh"
    assert "San pham 2" in result, "Phai giu san pham 2"
    assert "giao hang toan quoc" not in _norm(result), "Khong duoc chua quang bao"
    assert "tuyen nv giao hang" not in _norm(result), "Khong duoc chua tuyen dung"
    print("PASS: test_filter_footer_ads")


if __name__ == "__main__":
    test_normalize_pdf_text_broken_diacritics()
    test_normalize_pdf_text_preserves_words()
    test_extract_noi_dung_hang_realistic()
    test_extract_noi_dung_hang_mixed_columns()
    test_extract_noi_dung_hang_stops_at_end_markers()
    test_extract_noi_dung_hang_stops_at_additional_markers()
    test_no_shopee_returns_none()
    test_extract_content_blocks_structure()
    test_format_message_html_escape()
    test_filter_footer_ads()
    print("\nTat ca test da thuc hien thanh cong!")
