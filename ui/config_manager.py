"""Quản lý cấu hình ứng dụng desktop (token, chat_id, dry_run, v.v.)."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class AppConfig:
    """Lưu và đọc cấu hình ứng dụng desktop từ file JSON.

    Luôn resolve đường dẫn config.json theo thư mục gốc của app (tuyệt đối),
    không phụ thuộc working directory khi chạy qua Windows autostart.
    Hỗ trợ map các tên khóa phổ biến:
      - token / bot_token -> telegram_bot_token
      - chat_id / default_chat_id / allowed_chat_ids -> telegram_chat_id
    Không ghi log token/secret.
    """

    DEFAULT_CONFIG = {
        "telegram_bot_token": "",
        "telegram_chat_id": "",
        "dry_run": True,
        "autostart": False,
        "window_width": 1000,
        "window_height": 700,
        "order_log_dir": "",
        "order_log_enabled": True,
    }

    # Tên khóa thay thế -> tên chuẩn
    _TOKEN_ALIASES = ("token", "bot_token", "telegram_bot_token")
    _CHAT_ID_ALIASES = ("chat_id", "default_chat_id", "allowed_chat_ids", "telegram_chat_id")

    def __init__(self, config_path: str | None = None):
        if config_path is None:
            # Luôn resolve theo thư mục gốc của app (ui/ -> ../)
            project_root = Path(__file__).resolve().parent.parent
            config_path = project_root / "config.json"
        self.config_path = Path(config_path)
        self._data: dict[str, Any] = dict(self.DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        try:
            if self.config_path.exists():
                with open(self.config_path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                self._merge_aliases(data)
        except Exception:
            self._data = dict(self.DEFAULT_CONFIG)

    def _merge_aliases(self, data: dict[str, Any]) -> None:
        """Gộp dữ liệu từ các khóa thay thế vào tên chuẩn, không ghi log token."""
        # Token: ưu tiên khóa chuẩn, sau đó các alias
        token = self._data.get("telegram_bot_token", "")
        for alias in self._TOKEN_ALIASES:
            val = data.get(alias)
            if val:
                token = val
                break
        self._data["telegram_bot_token"] = token or ""

        # Chat ID: ưu tiên khóa chuẩn, sau đó các alias. Nếu là list thì lấy phần tử đầu.
        chat_id = self._data.get("telegram_chat_id", "")
        for alias in self._CHAT_ID_ALIASES:
            val = data.get(alias)
            if val:
                if isinstance(val, list):
                    val = val[0] if val else ""
                if val:
                    chat_id = str(val)
                    break
        self._data["telegram_chat_id"] = chat_id or ""

        # Các khóa khác giữ nguyên
        for key, val in data.items():
            if key not in self._TOKEN_ALIASES and key not in self._CHAT_ID_ALIASES:
                self._data[key] = val

    def save(self) -> None:
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            # Luôn ghi UTF-8 KHÔNG BOM (không ghi BOM dù đọc cho phép cả hai)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    @property
    def is_configured(self) -> bool:
        token = self.get("telegram_bot_token", "")
        chat_id = self.get("telegram_chat_id", "")
        return bool(
            token
            and chat_id
            and token != "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
        )


# ---------------------------------------------------------------------------
# Trang thai / cau hinh hen gio gui tin nhan (bot_state.json)
# ---------------------------------------------------------------------------

DEFAULT_BOT_STATE = {
    "daily_greeting_enabled": False,
    "daily_greeting_time": "06:30",
    "daily_greeting_timezone": "Asia/Ho_Chi_Minh",
    "daily_greeting_target_chat_id": "",
    "daily_greeting_catchup": True,
    "last_daily_greeting_date": "",
}


class BotStateConfig:
    """Luu/trang thai cau hinh hen gio gui tin nhan (bot_state.json).

    Doc utf-8-sig, ghi UTF-8 khong BOM. Khong ghi log token/secret.
    """

    def __init__(self, state_path: str | None = None):
        if state_path is None:
            project_root = Path(__file__).resolve().parent.parent
            state_path = project_root / "config" / "bot_state.json"
        self.state_path = Path(state_path)
        self._data: dict[str, Any] = dict(DEFAULT_BOT_STATE)
        self.load()

    def load(self) -> None:
        try:
            if self.state_path.exists():
                with open(self.state_path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                for key, val in DEFAULT_BOT_STATE.items():
                    if key in data:
                        self._data[key] = data[key]
        except Exception:
            self._data = dict(DEFAULT_BOT_STATE)

    def save(self) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.state_path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    def to_dict(self) -> dict[str, Any]:
        return dict(self._data)
