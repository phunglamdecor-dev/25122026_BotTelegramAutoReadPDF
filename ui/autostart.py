"""Helper tu khoi dong cung Windows qua shortcut Startup (shell:startup).

Khong su dung Registry Run (HKCU\...\Run) de tranh quyen han va
van de khi dang nhap. Tao shortcut BotTelegramAutoReadPDF.lnk trong
Thu muc Startup cua user goi wscript.exe start_bot.vbs (an console).
Xoa value cu BotTelegramAutoReadPDF khoi HKCU\Run neu da co.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

import winreg

APP_NAME = "BotTelegramAutoReadPDF"
SHORTCUT_NAME = f"{APP_NAME}.lnk"
REG_VALUE_NAME = APP_NAME
REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _get_startup_folder() -> Optional[Path]:
    """Lay duong dan thu muc Startup cua user (shell:startup)."""
    # Thuong thu: %APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
    try:
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            p = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
            if p.exists():
                return p
    except Exception:
        pass
    # Fallback: SHGetFolderPathW CSIDL_STARTUP
    try:
        buf = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x0005, None, 0, buf)
        if buf.value:
            return Path(buf.value)
    except Exception:
        pass
    return None


def _get_repo_root() -> Path:
    """Duong dan tuyen doi den goc repo (ui/ -> ../)."""
    return Path(__file__).resolve().parent.parent


def _get_vbs_path() -> Path:
    return _get_repo_root() / "start_bot.vbs"


def _get_shortcut_path() -> Optional[Path]:
    folder = _get_startup_folder()
    if folder is None:
        return None
    return folder / SHORTCUT_NAME


def _read_reg_value() -> Optional[str]:
    """Doc gia tri cu BotTelegramAutoReadPDF tu HKCU\\Run (de migrate)."""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ)
        try:
            val, _ = winreg.QueryValueEx(key, REG_VALUE_NAME)
            return str(val)
        except FileNotFoundError:
            return None
        finally:
            winreg.CloseKey(key)
    except Exception:
        return None


def _delete_reg_value() -> None:
    """Xoa gia tri BotTelegramAutoReadPDF khoi HKCU\\Run neu co."""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE)
        try:
            winreg.DeleteValue(key, REG_VALUE_NAME)
        except FileNotFoundError:
            pass
        finally:
            winreg.CloseKey(key)
    except Exception:
        pass


def _make_shortcut_script(lnk_path: Path, vbs_path: Path) -> str:
    """Tao noi dung VBScript tao shortcut .lnk (khong can pywin32)."""
    icon_path = _get_repo_root() / "assets" / "bot_icon.ico"
    return (
        'Set shell = CreateObject("WScript.Shell")\n'
        'Set sc = shell.CreateShortcut("' + str(lnk_path) + '")\n'
        'sc.TargetPath = "wscript.exe"\n'
        'sc.Arguments = """' + str(vbs_path) + '"""\n'
        'sc.WorkingDirectory = "' + str(_get_repo_root()) + '"\n'
        'sc.Description = "Bot Telegram Auto Read PDF"\n'
        'sc.IconLocation = "' + str(icon_path) + '", 0\n'
        'sc.WindowStyle = 7\n'
        'sc.Save\n'
    )


def is_autostart_enabled() -> bool:
    """Tra ve True neu shortcut Startup ton hoa.

    Fallback: kiem tra key Run cu (de migrate tu cai dat truoc do).
    """
    sc_path = _get_shortcut_path()
    if sc_path is not None and sc_path.exists():
        return True
    return _read_reg_value() is not None


def enable_autostart(app_path: Optional[str] = None) -> bool:
    """Tao shortcut Startup goi start_bot.vbs, xoa key Run cu.

    app_path duoc bo qua (luon su dung wscript.exe + start_bot.vbs).
    """
    try:
        sc_path = _get_shortcut_path()
        if sc_path is None:
            return False
        vbs_path = _get_vbs_path()
        if not vbs_path.exists():
            return False

        # Tao shortcut bang VBScript (tranh phai cai dat pywin32)
        script = _make_shortcut_script(sc_path, vbs_path)
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".vbs", delete=False, encoding="utf-8"
        ) as f:
            f.write(script)
            tmp_script = f.name
        try:
            result = subprocess.run(
                ["cscript.exe", "//NoLogo", tmp_script],
                capture_output=True,
                timeout=15,
            )
            if result.returncode != 0:
                return False
        finally:
            try:
                os.unlink(tmp_script)
            except Exception:
                pass

        # Xoa key Run cu neu co (chuyen sang Startup shortcut)
        _delete_reg_value()
        return True
    except Exception:
        return False


def disable_autostart() -> bool:
    """Xoa shortcut Startup va xoa key Run cu neu con con."""
    try:
        sc_path = _get_shortcut_path()
        if sc_path is not None and sc_path.exists():
            sc_path.unlink()
        _delete_reg_value()
        return True
    except Exception:
        return False


def get_autostart_command() -> Optional[str]:
    """Tra ve mo ta lenh autostart hien tai (hoac None)."""
    sc_path = _get_shortcut_path()
    if sc_path is not None and sc_path.exists():
        vbs_path = _get_vbs_path()
        return f'wscript.exe "{vbs_path}"'
    # Fallback: key Run cu
    return _read_reg_value()
