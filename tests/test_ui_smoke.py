"""Smoke test cho ui/desktop_app.py và logic autostart/format.

Chạy trong môi trường headless (QT_QPA_PLATFORM=offscreen) để kiểm tra:
  - Import được các module UI.
  - Logic autostart (bật/tắt) không phá vỡ.
  - Các hàm format Telegram của cả 2 luồng vẫn hoạt động.
  - Không làm hỏng unit test cũ của Shopee Shop & TikTok Shop.
"""

import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

# Khởi tạo QApplication (bắt buộc trước khi import các module dùng Qt)
app = QApplication.instance() or QApplication([])  # noqa: F841


def test_ui_desktop_app_importable():
    """Kiểm tra import được ui/desktop_app.py."""
    from ui.desktop_app import DesktopApp, APP_TITLE  # noqa: F401
    assert APP_TITLE == "Bot Telegram Auto Read PDF"
    print("PASS: test_ui_desktop_app_importable")


def test_ui_config_manager():
    """Kiểm tra AppConfig import và đọc/ghi cấu hình."""
    from ui.config_manager import AppConfig  # noqa: F401
    import tempfile, os
    # Dùng config tạm để kiểm tra giá trị mặc định (không bị ảnh hưởng bởi config.json thật)
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8")
    tmp.write("{}")
    tmp.close()
    config = AppConfig(tmp.name)
    assert config.get("dry_run") is True
    assert config.is_configured is False
    os.unlink(tmp.name)
    print("PASS: test_ui_config_manager")


def test_ui_autostart_logic():
    """Kiểm tra logic autostart (bật/tắt) không lỗi."""
    from ui.autostart import is_autostart_enabled, enable_autostart, disable_autostart  # noqa: F401
    # Chỉ kiểm tra không crash; giá trị thực phụ thuộc Registry của máy
    enabled = is_autostart_enabled()
    assert isinstance(enabled, bool)
    print(f"PASS: test_ui_autostart_logic (enabled={enabled})")


def test_tiktok_formatter_unchanged():
    """Kiểm tra formatter TikTok Shop không bị thay đổi định dạng."""
    from bot.shopee_parser import format_tiktok_shop_message  # noqa: F401
    rows = [{"sku": "||15CC Ngang 4C- 1SAO", "qty": "1"}]
    out = format_tiktok_shop_message(rows, order_date="2026-10-02")
    assert "<b>Ngày : 02/10/2026</b>" in out
    assert "<b>◊ Sản Phẩm 1 :</b>" in out
    assert "<u><i>SKU :</i></u> ||15CC Ngang 4C- 1SAO" in out
    assert "<u><i>Q'ty :</i></u> 1" in out
    print("PASS: test_tiktok_formatter_unchanged")


def test_shopee_formatter_unchanged():
    """Kiểm tra formatter Shopee Shop không bị thay đổi định dạng."""
    from bot.shopee_parser import format_shopee_message  # noqa: F401
    products = [{"ten_san_pham": "||3 Dây Kim Tuyến 2m", "so_luong": "1"}]
    out = format_shopee_message(products, order_date="25-12-2026")
    assert "<b>Ngày : 25/12/2026</b>" in out
    assert "<b>◊ Sản Phẩm 1 :</b>" in out
    assert "<u><i>Tên Sản Phẩm :</i></u>  ||3 Dây Kim Tuyến 2m" in out
    assert "<u><i>Số Lượng :</i></u> 1" in out
    print("PASS: test_shopee_formatter_unchanged")


def test_shopee_order_date_strict():
    """Kiểm tra extract_shopee_order_date strict."""
    from bot.shopee_parser import extract_shopee_order_date  # noqa: F401
    assert extract_shopee_order_date("Ngày đặt hàng: 24-12-2026") == "24/12/2026"
    assert extract_shopee_order_date("Ngày đặt hàng: 25-12-2026 14:03") == "25/12/2026"
    assert extract_shopee_order_date("Không có ngày") == ""
    print("PASS: test_shopee_order_date_strict")


if __name__ == "__main__":
    test_ui_desktop_app_importable()
    test_ui_config_manager()
    test_ui_autostart_logic()
    test_tiktok_formatter_unchanged()
    test_shopee_formatter_unchanged()
    test_shopee_order_date_strict()
    print("\nTat ca smoke test UI da thuc hien thanh cong!")
