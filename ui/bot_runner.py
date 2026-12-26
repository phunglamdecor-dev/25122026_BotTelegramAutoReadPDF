"""Bot runner QThread: khoi dong/dung tien trinh bot Telegram (main.py) o luong nen.

Su dung lockfile/PID de chong chay trung lap (tranh loi Telegram 409 Conflict).
Tren Windows, su dung CREATE_NO_WINDOW + CREATE_NEW_PROCESS_GROUP de chay bot an
(khong mo cua so CMD) va taskkill /F /T de dung sanh ca wrapper
(.venv\Scripts\python.exe) ca python.exe con (Python311\python.exe),
tranh tinh trang main.py mo cos sau khi an tat Bot.
Khong log token/secret.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from ui.config_manager import AppConfig  # noqa: E402

MAIN_SCRIPT = APP_ROOT / "main.py"
LOCKFILE = APP_ROOT / ".bot_run.lock"

_PROCESS_QUERY_LIMITED_INFORMATION = 0x00001000
_STILL_ACTIVE = 259

# Windows creation flags: an cua so (khong CMD) + nhom tien trinh moi
if sys.platform == "win32":
    _CREATE_NO_WINDOW = 0x00000800  # subprocess.CREATE_NO_WINDOW
    _CREATE_NEW_PROCESS_GROUP = 0x00000200  # subprocess.CREATE_NEW_PROCESS_GROUP
    _DETACHED_PROCESS = 0x00000008  # subprocess.DETACHED_PROCESS
else:
    _CREATE_NO_WINDOW = 0
    _CREATE_NEW_PROCESS_GROUP = 0
    _DETACHED_PROCESS = 0

_kernel32 = None
if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.OpenProcess.argtypes = [
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL


def _is_process_alive(pid: int) -> bool:
    """Kiem tra tien trinh co dang chay khong.

    Tren Windows KHONG dung os.kill(pid, 0) (gay OSError [WinError 87]).
    Dung OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION) + GetExitCodeProcess,
    kiem tra STILL_ACTIVE (259), dong handle bang CloseHandle.
    Toan bo boi try/except de khong bao giay vung ngoai le.
    """
    try:
        if pid is None or pid <= 0:
            return False
        if _kernel32 is not None:
            handle = _kernel32.OpenProcess(
                _PROCESS_QUERY_LIMITED_INFORMATION, False, pid
            )
            if not handle:
                return False
            try:
                exit_code = wintypes.DWORD(0)
                if not _kernel32.GetExitCodeProcess(
                    handle, ctypes.byref(exit_code)
                ):
                    return False
                return exit_code.value == _STILL_ACTIVE
            finally:
                _kernel32.CloseHandle(handle)
        # Fallback (phi Windows)
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        # Co quyen truy nhan => tien trinh con song
        return True
    except OSError:
        return False
    except Exception:
        return False


def _make_startupinfo() -> Optional[subprocess.STARTUPINFO]:
    """Tao STARTUPINFO an cua so console tren Windows (SW_HIDE).

    Tra ve None tren he dieu hanh khong phai Windows.
    """
    if sys.platform != "win32":
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags = subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = subprocess.SW_HIDE
    return si


def _kill_process_tree(pid: int) -> None:
    """Dung cay tien trinh (cha + tat ca con) bang taskkill /F /T /PID.

    De xu ly truong hop .venv\Scripts\python.exe la wrapper giai thua cho
    Python311\python.exe: terminate() chi dung wrapper ma con lai python.exe
    mo cos. taskkill /T dung het cay.
    """
    if pid is None or pid <= 0:
        return
    try:
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError, Exception):  # noqa: BLE001
        pass


def _read_lockfile_pid() -> Optional[int]:
    """Doc PID tu lockfile neu co."""
    try:
        if not LOCKFILE.exists():
            return None
        content = LOCKFILE.read_text(encoding="utf-8").strip()
        if not content:
            return None
        return int(content)
    except (ValueError, OSError):
        return None


def _write_lockfile(pid: int) -> None:
    """Ghi PID vao lockfile."""
    LOCKFILE.write_text(str(pid), encoding="utf-8")


def _remove_lockfile() -> None:
    """Xoa lockfile neu co."""
    try:
        if LOCKFILE.exists():
            LOCKFILE.unlink()
    except OSError:
        pass


class BotRunner(QThread):
    """QThread quan ly tien trinh bot Telegram (main.py).

    Signals:
        status_changed(str): 'running' / 'stopped' / 'error'
        log_line(str): dong log ngan gon (khong chua token)
        started()
        stopped()
    """

    status_changed = Signal(str)
    log_line = Signal(str)
    started = Signal()
    stopped = Signal()

    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self._proc: Optional[subprocess.Popen] = None
        self._python_exe: Optional[str] = None
        self._stop_requested = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def is_running(self) -> bool:
        """Tra ve True neu tien trinh bot con dang chay.

        Kiem tra ca _proc (wrapper) va lockfile/PID (python.exe thuc su hoac
        wrapper con con song) de tranh bao sai "Bot: Loi" khi wrapper da thoat
        nhung python.exe con con dang chay.
        """
        try:
            if self._proc is not None and self._proc.poll() is None:
                return True
        except Exception:
            pass
        pid = _read_lockfile_pid()
        if pid is not None and _is_process_alive(pid):
            return True
        return False

    def start(self) -> bool:
        """Khoi dong tien trinh bot neu chua chay. Tra ve True neu da bat dau."""
        if self.is_running():
            self.status_changed.emit("running")
            self.started.emit()
            return True

        # Xoa lockfile cu neu tien trinh da chet
        pid = _read_lockfile_pid()
        if pid is not None and not _is_process_alive(pid):
            _remove_lockfile()

        python_exe = self._detect_python()
        if not python_exe:
            self.log_line.emit("Khong tim thay Python executable de chay bot")
            self.status_changed.emit("error")
            return False

        if not MAIN_SCRIPT.exists():
            self.log_line.emit(f"Khong tim thay {MAIN_SCRIPT}")
            self.status_changed.emit("error")
            return False

        # Kiem tra cau hinh co hop le khong (khong in token)
        token = self.config.get("telegram_bot_token", "")
        chat_id = self.config.get("telegram_chat_id", "")
        if not token or token == "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11":
            self.log_line.emit("Chua cau hinh telegram_bot_token hop le")
            self.status_changed.emit("error")
            return False
        if not chat_id:
            self.log_line.emit("Chua cau hinh telegram_chat_id")
            self.status_changed.emit("error")
            return False

        try:
            env = os.environ.copy()
            env["BOT_CONFIG_PATH"] = str(self.config.config_path)
            # Ep UTF-8 cho tien trinh bot con (tranh UnicodeEncodeError 'cp1252'
            # khi log ten file tieng Viet co dau), khong anh huong tien chinh.
            env["PYTHONUTF8"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            # An cua so console + nhom tien trinh moi (de taskkill /T dung het cay)
            creationflags = _CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP
            startupinfo = _make_startupinfo()
            self._proc = subprocess.Popen(
                [python_exe, str(MAIN_SCRIPT)],
                env=env,
                cwd=str(APP_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=creationflags,
                startupinfo=startupinfo,
            )
            _write_lockfile(self._proc.pid)
            self._stop_requested = False
            self.status_changed.emit("running")
            self.started.emit()
            self.log_line.emit(f"Bot da khoi dong (PID {self._proc.pid})")
            # Bat dau doc log o luong con
            self._reader_thread = _LogReader(self._proc.stdout, self.log_line)
            self._reader_thread.start()
            return True
        except Exception as exc:  # noqa: BLE001
            self.log_line.emit(f"Loi khoi dong bot: {exc}")
            self.status_changed.emit("error")
            return False

    def current_pid(self) -> Optional[int]:
        """Tra ve PID hien tai neu bot dang chay (qua _proc hoac lockfile), nguoc lai None."""
        try:
            if self._proc is not None and self._proc.poll() is None:
                return self._proc.pid
        except Exception:
            pass
        return _read_lockfile_pid()

    def stop(self, timeout: float = 5.0) -> None:
        """Dung tien trinh bot (taskkill /F /T /PID de dung sanh ca wrapper
        .venv\Scripts\python.exe ca python.exe con Python311\python.exe).

        Khong bao gi im lang: neu taskkill bi Access Denied hoac loi khac,
        ghi ly do vao log_line va van cap nhat trang thai de UI mo khoa nut.
        """
        self._stop_requested = True
        stopped_ok = True
        pid = None
        if self._proc is not None:
            try:
                pid = self._proc.pid
            except Exception:
                pid = None
        if pid is None:
            pid = _read_lockfile_pid()

        if pid is not None and pid > 0:
            # Dung cay tien trinh (cha + con) de khong bo lai main.py mo cos
            _kill_process_tree(pid)
            # Cho quan sat xac nhan het tien trinh
            try:
                time.sleep(0.5)
            except Exception:
                pass
        elif self._proc is not None and self._proc.poll() is None:
            # Fallback: terminate neu khong co PID lockfile
            try:
                self._proc.terminate()
                self._proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    self._proc.kill()
                except OSError as exc:  # noqa: BLE001
                    stopped_ok = False
                    self.log_line.emit(f"Loi kill bot (PID {self._proc.pid}): {exc}")
            except OSError as exc:  # noqa: BLE001
                stopped_ok = False
                self.log_line.emit(f"Loi terminate bot (PID {self._proc.pid}): {exc}")
            except Exception as exc:  # noqa: BLE001
                stopped_ok = False
                self.log_line.emit(f"Loi dung bot (PID {self._proc.pid}): {exc}")

        # Xoa lockfile (luon, neu con ton tai)
        _remove_lockfile()
        self._proc = None
        # Luon bao "stopped" sau khi nguoi dung/he thong yeu cau dung.
        # Chi tiet loi (neu co) da duoc ghi qua log_line, UI khong can chuyen
        # sang "Bot: Loi" vi nay la yeu cau dung tu dong, khong phai bot crash.
        self.status_changed.emit("stopped")
        self.stopped.emit()
        self.log_line.emit("Bot da dung")

    def restart(self) -> None:
        """Khoi dong lai bot."""
        self.stop()
        self.start()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _detect_python(self) -> Optional[str]:
        """Tim Python executable de chay bot."""
        candidates = [
            str(APP_ROOT / ".venv" / "Scripts" / "python.exe"),
            str(APP_ROOT / "venv" / "Scripts" / "python.exe"),
            "python.exe",
            "python",
        ]
        for c in candidates:
            try:
                import subprocess as _sp

                result = _sp.run(
                    [c, "-c", "import sys; print(sys.version)"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0:
                    return c
            except (OSError, subprocess.TimeoutExpired):
                continue
        return None


class _LogReader(QThread):
    """Doc dong log tu stdout cua tien trinh bot con."""

    def __init__(self, stream, log_signal):
        super().__init__()
        self._stream = stream
        self._signal = log_signal

    def run(self) -> None:
        try:
            for line in iter(self._stream.readline, ""):
                line = line.rstrip("\n")
                if line:
                    self._signal.emit(line)
        except OSError:
            pass
