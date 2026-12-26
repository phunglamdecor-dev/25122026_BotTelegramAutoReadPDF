"""Quản lý cấu hình ứng dụng desktop (token, chat_id, dry_run, v.v.)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


class AppConfig:
    """Lưu và đọc cấu hình ứng dụng desktop từ file JSON."""

    DEFAULT_CONFIG = {
        "telegram_bot_token": "",
        "telegram_chat_id": "",
        "dry_run": True,
        "autostart": False,
        "window_width": 1000,
        "window_height": 700,
    }

    def __init__(self, config_path: str | None = None):
        if config_path is None:
            # Luôn resolve theo thư mục gốc của app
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
                self._data.update(data)
        except Exception:
            self._data = dict(self.DEFAULT_CONFIG)

    def save(self) -> None:
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8-sig") as f:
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
        return bool(token and chat_id and token != "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11")
