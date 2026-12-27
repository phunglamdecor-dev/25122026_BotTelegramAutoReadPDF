"""Unit tests for bot/order_logger.py - STT reset theo ngay + phan biet Tiktok/Shopee."""
import sys
import os
import csv
import tempfile
from datetime import datetime, time
from pathlib import Path

sys.path.insert(0, ".")

# Force offscreen Qt before importing desktop_app modules
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from ui.config_manager import AppConfig
from bot.order_logger import (
    OrderLogger,
    _shop_label,
    _product_name,
    _clean_product_name,
    _extract_name_from_raw_line,
    _quantity,
    _today_str,
    _today_iso,
    SHOP_LABEL_TIKTOK,
    SHOP_LABEL_SHOPEE,
)


class FakeResult:
    """Giai ma ParseResult cho test."""
    def __init__(self, file_name, source, source_label, rows):
        self.file_name = file_name
        self.source = source
        self.source_label = source_label
        self.rows = rows


def test_shop_label_tiktok():
    assert _shop_label("tiktok_shop", "Tiktok Shop") == SHOP_LABEL_TIKTOK
    assert _shop_label("tiktok", "Tiktok Shop") == SHOP_LABEL_TIKTOK
    print("PASS: test_shop_label_tiktok")


def test_shop_label_shopee():
    assert _shop_label("shopee_spx", "Shopee Shop") == SHOP_LABEL_SHOPEE
    assert _shop_label("shopee", "Shopee Shop") == SHOP_LABEL_SHOPEE
    print("PASS: test_shop_label_shopee")


def test_product_name_tiktok_uses_sku():
    row = {"sku": "SP-001", "product_name": "Ao thun nam"}
    name = _product_name(row, "tiktok_shop")
    assert name == "SP-001", f"Expected SKU, got {name}"
    print("PASS: test_product_name_tiktok_uses_sku")


def test_product_name_shopee_uses_name():
    row = {"sku": "SP-001", "product_name": "Ao thun nam"}
    name = _product_name(row, "shopee_spx")
    assert name == "Ao thun nam", f"Expected product name, got {name}"
    print("PASS: test_product_name_shopee_uses_name")


def test_product_name_shopee_raw_line_full():
    """Shopee: ten_san_pham bi cat dau cham '.', lay du lieu tu raw_line."""
    row = {
        "ten_san_pham": "C.Chó",  # Bi cat tai dau cham
        "so_luong": "2",
        "raw_line": "||C.Chó ng 4Cánh-4SAO,30 Cái + 10m Dây, SL: 2",
    }
    name = _product_name(row, "shopee_spx")
    assert name == "C.Chó ng 4Cánh-4SAO,30 Cái + 10m Dây", f"Expected full name, got {name!r}"
    print("PASS: test_product_name_shopee_raw_line_full")


def test_product_name_shopee_raw_line_no_pipe():
    """Shopee: raw_line khong co '||', lay toan bo dong."""
    row = {
        "ten_san_pham": "C.Chó",  # Bi cat
        "so_luong": "2",
        "raw_line": "C.Chó ng 4Cánh-4SAO,30 Cái + 10m Dây, SL: 2",
    }
    name = _product_name(row, "shopee_spx")
    assert name == "C.Chó ng 4Cánh-4SAO,30 Cái + 10m Dây", f"Expected full name, got {name!r}"
    print("PASS: test_product_name_shopee_raw_line_no_pipe")


def test_product_name_shopee_raw_line_with_sl_marker():
    """Shopee: raw_line co 'SL:' marker, cat dung tai day."""
    row = {
        "ten_san_pham": "C.Chó",  # Bi cat
        "so_luong": "2",
        "raw_line": "||C.Chó ng 4Cánh-4SAO,30 Cái + 10m Dây SL: 2",
    }
    name = _product_name(row, "shopee_spx")
    assert name == "C.Chó ng 4Cánh-4SAO,30 Cái + 10m Dây", f"Expected full name, got {name!r}"
    print("PASS: test_product_name_shopee_raw_line_with_sl_marker")


def test_clean_product_name_no_cut_at_dot():
    """_clean_product_name KHONG duoc cat theo dau cham '.'."""
    assert _clean_product_name("C.Chó ng 4Cánh-4SAO") == "C.Chó ng 4Cánh-4SAO"
    assert _clean_product_name("||C.Chó ng 4Cánh-4SAO") == "C.Chó ng 4Cánh-4SAO"
    assert _clean_product_name("  |  Ao thun  |  ") == "Ao thun"
    print("PASS: test_clean_product_name_no_cut_at_dot")


def test_clean_product_name_joins_line_wrap():
    """_clean_product_name noi cac dong bi biet ngang (line-wrap) tu PDF."""
    wrapped = "C.Ch\nóng 4Cánh-4SAO,15\nCái + 5m Dây"
    result = _clean_product_name(wrapped)
    assert result == "C.Chóng 4Cánh-4SAO,15 Cái + 5m Dây", f"Got: {result!r}"
    print("PASS: test_clean_product_name_joins_line_wrap")


def test_clean_product_name_does_not_overjoin():
    """_clean_product_name KHONG noi lienn cac tu khac nhau (khong bi line-wrap)."""
    # So truoc khoang trang -> giu khoang trang
    assert _clean_product_name("15 Cái") == "15 Cái", f"Got: {_clean_product_name('15 Cái')!r}"
    # Dau phuong trinh truoc khoang trang -> giu khoang trang
    assert _clean_product_name("+ 5m") == "+ 5m", f"Got: {_clean_product_name('+ 5m')!r}"
    # Chu cai hoa sau khoang trang -> giu khoang trang (tu moi)
    assert _clean_product_name("5m Dây") == "5m Dây", f"Got: {_clean_product_name('5m Dây')!r}"
    # Hai tu Viet Nam nguyen am + phu am -> giu khoang trang
    assert _clean_product_name("điện thoại") == "điện thoại", f"Got: {_clean_product_name('điện thoại')!r}"
    assert _clean_product_name("Số Lượng") == "Số Lượng", f"Got: {_clean_product_name('Số Lượng')!r}"
    print("PASS: test_clean_product_name_does_not_overjoin")


def test_product_name_shopee_raw_line_wrap():
    """Shopee: raw_line co line-wrap (ngat dong) trong ten SP, noi lai thanh toan bo."""
    row = {
        "ten_san_pham": "C.Ch",  # Bi cut tai dau cham
        "so_luong": "5",
        "raw_line": "||C.Ch\nóng 4Cánh-4SAO,15\nCái + 5m Dây, SL: 5",
    }
    name = _product_name(row, "shopee_spx")
    assert name == "C.Chóng 4Cánh-4SAO,15 Cái + 5m Dây", f"Expected full wrapped name, got {name!r}"
    print("PASS: test_product_name_shopee_raw_line_wrap")


def test_product_name_shopee_raw_line_wrap_no_pipe():
    """Shopee: raw_line khong co '||' nhung co line-wrap trong ten SP."""
    row = {
        "ten_san_pham": "C.Ch",  # Bi cut
        "so_luong": "5",
        "raw_line": "C.Ch\nóng 4Cánh-4SAO,15\nCái + 5m Dây, SL: 5",
    }
    name = _product_name(row, "shopee_spx")
    assert name == "C.Chóng 4Cánh-4SAO,15 Cái + 5m Dây", f"Expected full wrapped name, got {name!r}"
    print("PASS: test_product_name_shopee_raw_line_wrap_no_pipe")


def test_telegram_and_csv_use_same_name():
    """Tin nhan Telegram va log CSV dung cung ten san pham da chuan hoa.

    Gia su handlers.py da chung _extract_name_from_raw_line + _clean_product_name
    len ten_san_pham trong detection.rows truoc khi gui ca 2 (Telegram va OrderLogger).
    """
    # Simulate detection.rows from PDF with line-wrap
    raw_rows = [
        {
            "ten_san_pham": "C.Ch",  # Bi cut boi line-wrap
            "so_luong": "5",
            "raw_line": "||C.Ch\nóng 4Cánh-4SAO,15\nCái + 5m Dây, SL: 5",
        },
        {
            "ten_san_pham": "Meo bo 4 chan",
            "so_luong": "1",
            "raw_line": "||Meo bo 4 chan,5 Cái, SL: 1",
        },
    ]

    # handlers.py: extract tu raw_line + _clean_product_name len ten_san_pham
    for row in raw_rows:
        raw_line = row.get("raw_line", "") or ""
        if raw_line:
            extracted = _extract_name_from_raw_line(raw_line)
            if extracted:
                row["ten_san_pham"] = _clean_product_name(extracted)
            else:
                row["ten_san_pham"] = _clean_product_name(row.get("ten_san_pham", ""))
        else:
            row["ten_san_pham"] = _clean_product_name(row.get("ten_san_pham", ""))

    # Telegram message (format_shopee_message) dung ten_san_pham da chuan hoa
    # OrderLogger._product_name() cung dung chung gia tri da chuan hoa
    for row in raw_rows:
        telegram_name = row["ten_san_pham"]  # Noi dung gui len Telegram
        csv_name = _product_name(row, "shopee_spx")  # Noi dung ghi vao CSV log
        assert telegram_name == csv_name, f"Mismatch: telegram={telegram_name!r}, csv={csv_name!r}"
        if row["ten_san_pham"].startswith("C.Ch"):
            assert telegram_name == "C.Chóng 4Cánh-4SAO,15 Cái + 5m Dây", f"Got: {telegram_name!r}"
        else:
            assert telegram_name == "Meo bo 4 chan,5 Cái", f"Got: {telegram_name!r}"
    print("PASS: test_telegram_and_csv_use_same_name")


def test_multiple_products_shopee_one_pdf_with_wrap():
    """Test 1 PDF Shopee co nhieu san pham, mot trong do bi line-wrap."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_dir = Path(tmpdir)
        config = AppConfig()
        config.set("order_log_dir", str(log_dir))
        config.set("order_log_enabled", True)
        config.save()

        logger = OrderLogger(config)

        r = FakeResult("don_shopee_wrap.pdf", "shopee_spx", "Shopee Shop",
                       [
                           {
                               "ten_san_pham": "C.Ch",
                               "so_luong": "5",
                               "raw_line": "||C.Ch\nóng 4Cánh-4SAO,15\nCái + 5m Dây, SL: 5",
                           },
                           {
                               "ten_san_pham": "Meo bo 4 chan",
                               "so_luong": "1",
                               "raw_line": "||Meo bo 4 chan,5 Cái, SL: 1",
                           },
                       ])
        logger.log_order(r)

        today_iso = __import__("bot.order_logger", fromlist=["_today_iso"])._today_iso()
        path = log_dir / f"orders_log_{today_iso}.csv"
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            next(reader)
            rows = list(reader)
            assert len(rows) == 2, f"Expected 2 rows, got {len(rows)}"
            assert rows[0][1] == "#1", f"Expected #1, got {rows[0][1]}"
            assert rows[1][1] == "#2", f"Expected #2, got {rows[1][1]}"
            # Ten SP duoc lay tu raw_line va noi cac dong bi biet ngang
            assert rows[0][4] == "C.Chóng 4Cánh-4SAO,15 Cái + 5m Dây", f"Got: {rows[0][4]!r}"
            assert rows[1][4] == "Meo bo 4 chan,5 Cái", f"Got: {rows[1][4]!r}"
            assert rows[0][5] == "5"
            assert rows[1][5] == "1"
        print("PASS: test_multiple_products_shopee_one_pdf_with_wrap")


def test_quantity():
    row = {"qty": "2"}
    assert _quantity(row) == "2"
    row2 = {"q'ty": "5"}
    assert _quantity(row2) == "5"
    row3 = {}
    assert _quantity(row3) == ""
    print("PASS: test_quantity")


def test_stt_reset_per_day():
    """Test STT reset ve #1 theo tung ngay."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_dir = Path(tmpdir)
        config = AppConfig()
        config.set("order_log_dir", str(log_dir))
        config.set("order_log_enabled", True)
        config.save()

        logger = OrderLogger(config)

        # Ngay 1: ghi 2 don
        r1 = FakeResult("don1.pdf", "tiktok_shop", "Tiktok Shop",
                        [{"sku": "A-001", "qty": "1"}])
        r2 = FakeResult("don2.pdf", "shopee_spx", "Shopee Shop",
                        [{"product_name": "Ao", "qty": "3"}])

        logger.log_order(r1)
        logger.log_order(r2)

        # Doc file ngay hom nay
        today_iso = __import__("bot.order_logger", fromlist=["_today_iso"])._today_iso()
        path = log_dir / f"orders_log_{today_iso}.csv"
        assert path.exists(), f"File {path} khong ton tai"

        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
            assert header == ["Ngay", "So Thu Tu", "Loai Shop", "Ma Don Hang", "Ten San Pham", "So Luong"]
            rows = list(reader)
            assert len(rows) == 2, f"Expected 2 rows, got {len(rows)}"
            assert rows[0][1] == "#1", f"Expected #1, got {rows[0][1]}"
            assert rows[1][1] == "#2", f"Expected #2, got {rows[1][1]}"
            assert rows[0][2] == "Tiktok Shop"
            assert rows[1][2] == "Shopee Shop"
            assert rows[0][4] == "A-001"  # Tiktok uses SKU
            assert rows[1][4] == "Ao"  # Shopee uses product name
        print("PASS: test_stt_reset_per_day")


def test_stt_resets_next_day():
    """Test STT reset ve #1 ngay moi."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_dir = Path(tmpdir)
        config = AppConfig()
        config.set("order_log_dir", str(log_dir))
        config.set("order_log_enabled", True)
        config.save()

        logger = OrderLogger(config)

        # Ghi don hom qua
        yesterday = "2020-01-01"
        path_yesterday = log_dir / f"orders_log_{yesterday}.csv"
        with open(path_yesterday, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Ngay", "So Thu Tu", "Loai Shop", "Ma Don Hang", "Ten San Pham", "So Luong"])
            writer.writerow(["01/01/2020", "#1", "Tiktok Shop", "old.pdf", "OLD-001", "1"])

        # Ghi don hom nay (STT phai bat dau tu #1)
        r1 = FakeResult("don1.pdf", "tiktok_shop", "Tiktok Shop",
                        [{"sku": "A-001", "qty": "1"}])
        logger.log_order(r1)

        today_iso = __import__("bot.order_logger", fromlist=["_today_iso"])._today_iso()
        path_today = log_dir / f"orders_log_{today_iso}.csv"
        assert path_today.exists()

        with open(path_today, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
            rows = list(reader)
            assert len(rows) == 1
            assert rows[0][1] == "#1", f"Expected #1 for new day, got {rows[0][1]}"
        print("PASS: test_stt_resets_next_day")


def test_duplicate_not_logged():
    """Test khong ghi trung khi retry cung don hang + SP cu cung."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_dir = Path(tmpdir)
        config = AppConfig()
        config.set("order_log_dir", str(log_dir))
        config.set("order_log_enabled", True)
        config.save()

        logger = OrderLogger(config)

        r1 = FakeResult("don1.pdf", "tiktok_shop", "Tiktok Shop",
                        [{"sku": "A-001", "qty": "1"}])
        logger.log_order(r1)
        logger.log_order(r1)  # Retry cung don hang

        today_iso = __import__("bot.order_logger", fromlist=["_today_iso"])._today_iso()
        path = log_dir / f"orders_log_{today_iso}.csv"
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            next(reader)  # skip header
            rows = list(reader)
            assert len(rows) == 1, f"Expected 1 row (no duplicate), got {len(rows)}"
        print("PASS: test_duplicate_not_logged")


def test_logger_disabled():
    """Test khi order_log_enabled = False thi khong ghi file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_dir = Path(tmpdir)
        config = AppConfig()
        config.set("order_log_dir", str(log_dir))
        config.set("order_log_enabled", False)
        config.save()

        logger = OrderLogger(config)
        assert logger.enabled is False

        r1 = FakeResult("don1.pdf", "tiktok_shop", "Tiktok Shop",
                        [{"sku": "A-001", "qty": "1"}])
        result = logger.log_order(r1)
        assert result is True  # Bo qua duoc chap nhan

        today_iso = __import__("bot.order_logger", fromlist=["_today_iso"])._today_iso()
        path = log_dir / f"orders_log_{today_iso}.csv"
        assert not path.exists(), "File khong duoc duoc tao khi disabled"
        print("PASS: test_logger_disabled")


def test_multiple_rows_in_one_pdf():
    """Test 1 PDF co nhieu hang -> ghi tung dong, tang STT."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_dir = Path(tmpdir)
        config = AppConfig()
        config.set("order_log_dir", str(log_dir))
        config.set("order_log_enabled", True)
        config.save()

        logger = OrderLogger(config)

        r = FakeResult("don_multi.pdf", "tiktok_shop", "Tiktok Shop",
                       [
                           {"sku": "A-001", "qty": "1"},
                           {"sku": "A-002", "qty": "2"},
                           {"sku": "A-003", "qty": "3"},
                       ])
        logger.log_order(r)

        today_iso = __import__("bot.order_logger", fromlist=["_today_iso"])._today_iso()
        path = log_dir / f"orders_log_{today_iso}.csv"
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            next(reader)
            rows = list(reader)
            assert len(rows) == 3, f"Expected 3 rows, got {len(rows)}"
            assert rows[0][1] == "#1" and rows[0][4] == "A-001"
            assert rows[1][1] == "#2" and rows[1][4] == "A-002"
            assert rows[2][1] == "#3" and rows[2][4] == "A-003"
        print("PASS: test_multiple_rows_in_one_pdf")


def test_multiple_products_shopee_one_pdf():
    """Test 1 PDF Shopee co nhieu san pham -> ghi tung dong, tang STT dung."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_dir = Path(tmpdir)
        config = AppConfig()
        config.set("order_log_dir", str(log_dir))
        config.set("order_log_enabled", True)
        config.save()

        logger = OrderLogger(config)

        r = FakeResult("don_shopee_multi.pdf", "shopee_spx", "Shopee Shop",
                       [
                           {
                               "ten_san_pham": "C.Chó",
                               "so_luong": "2",
                               "raw_line": "||C.Chó ng 4Cánh-4SAO,30 Cái + 10m Dây, SL: 2",
                           },
                           {
                               "ten_san_pham": "Meo",
                               "so_luong": "1",
                               "raw_line": "||Meo bo 4 chan,5 Cái, SL: 1",
                           },
                       ])
        logger.log_order(r)

        today_iso = __import__("bot.order_logger", fromlist=["_today_iso"])._today_iso()
        path = log_dir / f"orders_log_{today_iso}.csv"
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            next(reader)
            rows = list(reader)
            assert len(rows) == 2, f"Expected 2 rows, got {len(rows)}"
            # STT khong nhay: #1, #2
            assert rows[0][1] == "#1", f"Expected #1, got {rows[0][1]}"
            assert rows[1][1] == "#2", f"Expected #2, got {rows[1][1]}"
            # Ten SP duoc lay du lieu tu raw_line (ko bi cat dau cham)
            assert rows[0][4] == "C.Chó ng 4Cánh-4SAO,30 Cái + 10m Dây", f"Got: {rows[0][4]!r}"
            assert rows[1][4] == "Meo bo 4 chan,5 Cái", f"Got: {rows[1][4]!r}"
            assert rows[0][5] == "2"
            assert rows[1][5] == "1"
        print("PASS: test_multiple_products_shopee_one_pdf")


if __name__ == "__main__":
    test_shop_label_tiktok()
    test_shop_label_shopee()
    test_product_name_tiktok_uses_sku()
    test_product_name_shopee_uses_name()
    test_product_name_shopee_raw_line_full()
    test_product_name_shopee_raw_line_no_pipe()
    test_product_name_shopee_raw_line_with_sl_marker()
    test_clean_product_name_no_cut_at_dot()
    test_clean_product_name_joins_line_wrap()
    test_clean_product_name_does_not_overjoin()
    test_product_name_shopee_raw_line_wrap()
    test_product_name_shopee_raw_line_wrap_no_pipe()
    test_telegram_and_csv_use_same_name()
    test_quantity()
    test_stt_reset_per_day()
    test_stt_resets_next_day()
    test_duplicate_not_logged()
    test_logger_disabled()
    test_multiple_rows_in_one_pdf()
    test_multiple_products_shopee_one_pdf()
    test_multiple_products_shopee_one_pdf_with_wrap()
    print("\n=== ALL ORDER LOGGER TESTS PASSED ===")
