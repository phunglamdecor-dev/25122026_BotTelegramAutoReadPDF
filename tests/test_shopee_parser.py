import sys
import os

# Them duong dich vao he thong de import bot.shopee_parser
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.shopee_parser import (
    normalize_pdf_text,
    split_text_for_telegram,
)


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
    """Kiem tra KHONG tu ý gom nhung chu bi tach dau (ke nguyen nguyen nguyen)."""
    # Sau normalize toi thieu, khoang trang giua cac ky tu bi tach van duoc giu
    result = normalize_pdf_text("T ổ ng s ả n ph ẩ m")
    # Khoang trang giua cac ky tu bi tach van con lai (chi gom nhieu khoang trang thanh mot)
    assert "T ổ ng" in result or "T ổ ng" in result, f"Khong giu nguyen: {result}"
    print("PASS: test_normalize_pdf_text_preserves_broken_diacritics")


def test_normalize_pdf_text_empty():
    """Kiem tra tra ve chuoi rong neu dau vao rong."""
    assert normalize_pdf_text("") == ""
    assert normalize_pdf_text("   ") == ""
    print("PASS: test_normalize_pdf_text_empty")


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
    print("\nTat ca test da thuc hien thanh cong!")
