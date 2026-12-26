"""Helper tự khởi động cùng Windows (Registry Run key, không cần quyền Admin)."""

from __future__ import annotations

import sys
import winreg
from pathlib import Path
from typing import Optional

APP_NAME = "BotTelegramAutoReadPDF"


def _find_pythonw() -> Optional[str]:
    """Tim pythonw.exe trong cung thu muc voi python.exe hien tai."""
    try:
        exe = Path(sys.executable).resolve()
        pythonw = exe.parent / "pythonw.exe"
        if pythonw.exists():
            return str(pythonw)
    except Exception:
        pass
    return None


def _reg_key():
    return winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_ALL_ACCESS,
    )


def is_autostart_enabled() -> bool:
    """Tra ve True neu ung dung da duoc dang ky tu khoi dong cung Windows."""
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
    """Dang ky tu khoi dong cung Windows.

    Su dung pythonw.exe (an console) neu co, kèm --minimized de an xuong tray.
    """
    try:
        if app_path is None:
            pythonw = _find_pythonw()
            if pythonw:
                app_path = pythonw
            else:
                app_path = str(Path(sys.executable).resolve())
        # Luon chay o che do --minimized (an xuong tray) khi tu khoi dong
        quoted = f'"{app_path}" -m ui.desktop_app --minimized'
        key = _reg_key()
        try:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, quoted)
            return True
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


def disable_autostart() -> bool:
    """Xoa dang ky tu khoi dong cung Windows."""
    try:
        key = _reg_key()
        try:
            winreg.DeleteValue(key, APP_NAME)
            return True
        except FileNotFoundError:
            return True  # Chua co thi coi nhu da tat
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


def get_autostart_command() -> Optional[str]:
    """Tra ve lenh da dang ky (hoac None neu chua dang ky)."""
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
