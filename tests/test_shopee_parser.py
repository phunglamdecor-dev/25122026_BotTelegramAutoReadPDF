import sys
import os
import unicodedata

# Them duong dich vao he thong de import bot.shopee_parser
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.shopee_parser import (
    extract_noi_dung_hang,
    extract_products_from_section,
    format_noi_dung_hang_message,
    filter_footer_ads,
    normalize_pdf_text,
    _strip_diacritics,
)


def _norm(s: str) -> str:
    """Bo dau tieng Viet va hoa thuong de so sanh linh hoat."""
    return _strip_diacritics(s or "").lower()


# === Mau 1: Co "||" (dinh dang rut gon) ===
SAMPLE_WITH_PIPE = """
Ma van don: 123456789012
Nguoi gui: Nguyen Van A
Dia chi: Duong ABC, Quan 1, TP Ho Chi Minh
Dien thoai: 0901234567

Noi dung hang (Tong SL san pham: 1)
1. Dây Đuôi Chồn ... ||3 Dây Kim Tuyến 2m, SL: 2

Nguoi gui phai cam ket
Tien thu nguoi nhan: 0 VND
"""

# === Mau 2: Nhieu san pham co "||" ===
SAMPLE_MULTI_PIPE = """
Ma don hang: DH-998877
Noi dung hang (Tong SL san pham: 3)
1. Ao thun cotton ||Ao thun nam cotton, SL: 1
2. Quan jean skinny ||Quan jean nam skinny, SL: 2
3. Dep sandal da ||Dep da trang, SL: 1

Nguoi gui phai cam ket
Tien thu nguoi nhan: 0 VND
"""

# === Mau 3: Bi tach dau tieng Viet do pypdf ===
SAMPLE_BROKEN_DIACRITICS = """
Noi dung h àng (T ổ ng SL s ả n ph ẩ m: 1)
1. D ây Đ ươ i Ch ôn ... ||3 Dây Kim Tuyến 2m, SL: 2
"""

# === Mau 3b: Thuc te pypdf - "SL san pham" bi gom nhung, can phai duoc phuc hoi ===
# Sau normalize, "SL s ả n ph ẩ m" tro thanh "SL san pham" (khong bi "SLsan pham")
SAMPLE_REAL_PYPDF = """
Ma van don: 123456789012
Nguoi gui: Nguyen Van A
Dia chi: Duong ABC, Quan 1, TP Ho Chi Minh
Dien thoai: 0901234567

Noi dung hang (Tong SL san pham: 2)
1. Dây Đuôi Chồn ... ||3 Dây Kim Tuyến 2m, SL: 2
2. Kéo cắt giấy ||Kéo văn phòng 17cm, SL: 1

Nguoi gui phai cam ket
Tien thu nguoi nhan: 0 VND
Chuyen hoan sau 7 ngay
"""

# === Mau 3c: "||" bi xuong ngang do pypdf ===
SAMPLE_PIPE_NEWLINE = """
Noi dung hang (Tong SL san pham: 1)
1. San pham test ... ||3 Dây Kim Tuyến
2m, SL: 5

Nguoi gui phai cam ket
"""

# === Mau 4: Khong co "||" (fallback) ===
SAMPLE_NO_PIPE = """
Noi dung hang (Tong SL san pham: 1)
1. San pham test thuong, SL: 5

Nguoi gui phai cam ket
"""

# === Mau 5: Khong co "Noi dung hang" / "SL:" (fallback ve cu) ===
SAMPLE_NOT_SHOPEE = """
Chao mung ban den voi cua hang abc
Day la mot file thong thuong khong co khoang thong tin don hang
Cam on ban da su dich vu
"""

# === Mau 6: Co "||" nhung khong co SL: ===
SAMPLE_PIPE_NO_SL = """
Noi dung hang
1. San pham khong co SL ||Loai hang khong co SL
"""

# === Mau 7: Co "||" nhung khong co ten truoc pipe ===
SAMPLE_PIPE_EMPTY_NAME = """
Noi dung hang
1. ... ||Chỉ loại hàng, SL: 3
"""


def test_extract_products_with_pipe():
    """Kiem tra trich xuat san pham co dinh dang '||'."""
    result = extract_noi_dung_hang(SAMPLE_WITH_PIPE)
    assert result is not None, f"Phai tim thay 'Noi dung hang', nhan duoc: {result}"
    products = result.get("products", [])
    assert len(products) == 1, f"Phai co 1 san pham, nhan duoc {len(products)}"
    p = products[0]
    assert p["index"] == "1", f"Chi so phai la '1', nhan duoc: {p['index']}"
    assert _norm(p["loai_hang"]) == _norm("3 Dây Kim Tuyến 2m"), f"Loai hang sai: {p['loai_hang']}"
    assert p["so_luong"] == "2", f"So luong phai la '2', nhan duoc: {p['so_luong']}"
    print("PASS: test_extract_products_with_pipe")


def test_extract_products_multi_pipe():
    """Kiem tra trich xuat nhieu san pham co '||'."""
    result = extract_noi_dung_hang(SAMPLE_MULTI_PIPE)
    assert result is not None
    products = result.get("products", [])
    assert len(products) == 3, f"Phai co 3 san pham, nhan duoc {len(products)}"
    assert products[0]["index"] == "1"
    assert _norm(products[0]["loai_hang"]) == _norm("Ao thun nam cotton")
    assert products[0]["so_luong"] == "1"
    assert products[1]["index"] == "2"
    assert _norm(products[1]["loai_hang"]) == _norm("Quan jean nam skinny")
    assert products[1]["so_luong"] == "2"
    assert products[2]["index"] == "3"
    assert "trang" in _norm(products[2]["loai_hang"]), f"Thieu san pham 3: {products[2]['loai_hang']}"
    assert products[2]["so_luong"] == "1"
    print("PASS: test_extract_products_multi_pipe")


def test_extract_products_broken_diacritics():
    """Kiem tra trich xuat khi tieng Viet bi tach dau do pypdf."""
    result = extract_noi_dung_hang(SAMPLE_BROKEN_DIACRITICS)
    assert result is not None, f"Phai tim thay 'Noi dung hang', nhan duoc: {result}"
    products = result.get("products", [])
    assert len(products) == 1, f"Phai co 1 san pham, nhan duoc {len(products)}"
    assert products[0]["index"] == "1"
    assert products[0]["so_luong"] == "2"
    print("PASS: test_extract_products_broken_diacritics")


def test_real_pypdf_sl_san_pham():
    """Kiem tra thuc te pypdf: 'SL san pham' KHONG bi gom thanh 'SLsan pham'."""
    result = extract_noi_dung_hang(SAMPLE_REAL_PYPDF)
    assert result is not None, f"Phai tim thay 'Noi dung hang', nhan duoc: {result}"
    products = result.get("products", [])
    assert len(products) == 2, f"Phai co 2 san pham, nhan duoc {len(products)}: {products}"
    # San pham 1
    assert products[0]["index"] == "1"
    assert products[0]["so_luong"] == "2"
    # Kiem tra loai hang chua "kim tuyen" (bo dau)
    assert "kim tuyen" in _norm(products[0]["loai_hang"]), f"Thieu loai hang 1: {products[0]['loai_hang']}"
    # San pham 2
    assert products[1]["index"] == "2"
    assert products[1]["so_luong"] == "1"
    assert "keo" in _norm(products[1]["loai_hang"]), f"Thieu loai hang 2: {products[1]['loai_hang']}"
    print("PASS: test_real_pypdf_sl_san_pham")


def test_pipe_newline():
    """Kiem tra khi '||' bi xuong ngang do pypdf."""
    result = extract_noi_dung_hang(SAMPLE_PIPE_NEWLINE)
    assert result is not None, f"Phai tim thay 'Noi dung hang', nhan duoc: {result}"
    products = result.get("products", [])
    assert len(products) == 1, f"Phai co 1 san pham, nhan duoc {len(products)}"
    p = products[0]
    assert p["index"] == "1"
    assert p["so_luong"] == "5", f"So luong phai la '5', nhan duoc: {p['so_luong']}"
    print("PASS: test_pipe_newline")


def test_extract_products_no_pipe_fallback():
    """Kiem tra fallback khi khong co '||'."""
    result = extract_noi_dung_hang(SAMPLE_NO_PIPE)
    assert result is not None
    products = result.get("products", [])
    assert len(products) == 1, f"Phai co 1 san pham, nhan duoc {len(products)}"
    p = products[0]
    assert p["index"] == "1"
    assert _norm(p["loai_hang"]) == _norm("San pham test thuong")
    assert p["so_luong"] == "5"
    print("PASS: test_extract_products_no_pipe_fallback")


def test_not_shopee_returns_none():
    """Kiem tra tra ve None neu khong co 'Noi dung hang' / 'SL:'."""
    result = extract_noi_dung_hang(SAMPLE_NOT_SHOPEE)
    assert result is None, f"Phai tra ve None, nhan duoc: {result}"
    print("PASS: test_not_shopee_returns_none")


def test_pipe_no_sl():
    """Kiem tra khi co '||' nhung khong co 'SL:'."""
    result = extract_noi_dung_hang(SAMPLE_PIPE_NO_SL)
    assert result is not None
    products = result.get("products", [])
    assert len(products) == 1
    p = products[0]
    assert p["index"] == "1"
    assert _norm(p["loai_hang"]) == _norm("Loai hang khong co SL")
    assert p["so_luong"] == ""
    print("PASS: test_pipe_no_sl")


def test_pipe_empty_name():
    """Kiem tra khi co '||' nhung ten truoc pipe trong."""
    result = extract_noi_dung_hang(SAMPLE_PIPE_EMPTY_NAME)
    assert result is not None
    products = result.get("products", [])
    assert len(products) == 1
    p = products[0]
    assert p["index"] == "1"
    assert _norm(p["loai_hang"]) == _norm("Chi loai hang")
    assert p["so_luong"] == "3"
    print("PASS: test_pipe_empty_name")


def test_format_message():
    """Kiem tra dinh dang tin nhan gui Telegram."""
    data = {
        "header": "Noi dung hang (Tong SL san pham: 1)",
        "products": [
            {"index": "1", "loai_hang": "3 Dây Kim Tuyến 2m", "so_luong": "2"},
        ],
    }
    msg = format_noi_dung_hang_message("test <script>file</script>.pdf", data)
    # Kiem tra thoat HTML
    assert "&lt;script&gt;" in msg, f"Phai thoat HTML ten file: {msg}"
    # Kiem tra ten file
    assert "test" in msg, f"Phai chua ten file: {msg}"
    # Kiem tra dinh dang rut gon
    assert "1," in msg, f"Phai chua '1,': {msg}"
    assert "loại hàng :" in msg, f"Phai chua 'loại hàng :': {msg}"
    assert "Số Lượng : 2" in msg, f"Phai chua 'Số Lượng : 2': {msg}"
    assert "3 Dây Kim Tuyến 2m" in msg, f"Phai chua loai hang: {msg}"
    print("PASS: test_format_message")


def test_format_message_html_escape():
    """Kiem tra thoat HTML an toan trong noi dung hang."""
    data = {
        "products": [
            {"index": "1", "loai_hang": "<b>script</b> inject", "so_luong": "1"},
        ],
    }
    msg = format_noi_dung_hang_message("file.pdf", data)
    assert "&lt;b&gt;" in msg, f"Phai thoat HTML loai hang: {msg}"
    assert "&lt;/b&gt;" in msg, f"Phai thoat HTML loai hang: {msg}"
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


def test_normalize_pdf_text():
    """Kiem tra chuan hoa text bi tach dau tieng Viet."""
    result = normalize_pdf_text("T ổ ng SL s ả n ph ẩ m")
    result_norm = _norm(result)
    assert "tong" in result_norm, f"Khong chuan hoa duoc 'T ổ ng': {result}"
    assert "s ả" not in result_norm, f"Con khoang trang tach 's ả': {result}"
    print("PASS: test_normalize_pdf_text")


if __name__ == "__main__":
    test_extract_products_with_pipe()
    test_extract_products_multi_pipe()
    test_extract_products_broken_diacritics()
    test_real_pypdf_sl_san_pham()
    test_pipe_newline()
    test_extract_products_no_pipe_fallback()
    test_not_shopee_returns_none()
    test_pipe_no_sl()
    test_pipe_empty_name()
    test_format_message()
    test_format_message_html_escape()
    test_filter_footer_ads()
    test_normalize_pdf_text()
    print("\nTat ca test da thuc hien thanh cong!")
