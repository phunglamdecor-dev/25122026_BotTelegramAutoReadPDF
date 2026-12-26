"""Helper tự khởi động cùng Windows (Registry Run key, không cần quyền Admin)."""

from __future__ import annotations

import sys
import winreg
from pathlib import Path
from typing import Optional

APP_NAME = "BotTelegramAutoReadPDF"


def _reg_key():
    return winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_ALL_ACCESS,
    )


def is_autostart_enabled() -> bool:
    """Trả về True nếu ứng dụng đã được đăng ký tự khởi động cùng Windows."""
    try:
        key = _reg_key()
        try:
            winreg.QueryValueEx(key, APP_NAME)
            return True
        except FileNotFoundError:
            return False
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


def enable_autostart(app_path: Optional[str] = None) -> bool:
    """Đăng ký tự khởi động cùng Windows (trỏ tới executable kèm --minimized)."""
    try:
        if app_path is None:
            app_path = str(Path(sys.executable).resolve())
        quoted = f'"{app_path}" --minimized'
        key = _reg_key()
        try:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, quoted)
            return True
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


def disable_autostart() -> bool:
    """Xóa đăng ký tự khởi động cùng Windows."""
    try:
        key = _reg_key()
        try:
            winreg.DeleteValue(key, APP_NAME)
            return True
        except FileNotFoundError:
            return True  # Chưa có thì coi như đã tắt
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


def get_autostart_command() -> Optional[str]:
    """Trả về lệnh đã đăng ký (hoặc None nếu chưa đăng ký)."""
    try:
        key = _reg_key()
        try:
            val, _ = winreg.QueryValueEx(key, APP_NAME)
            return str(val)
        except FileNotFoundError:
            return None
        finally:
            winreg.CloseKey(key)
    except Exception:
        return None
