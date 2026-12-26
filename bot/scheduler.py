"""Lich hen gui tin chao ngay hang ngay (daily greeting scheduler).

Doc cau hinh tu config/bot_state.json moi chu ky, gui tin chao theo dinh dang:
---------------------
DD/MM/YYYY
---------------------

Chong gui trung bang last_daily_greeting_date (YYYY-MM-DD).
Bo khung try/except, khong log token/secret, khong anh huong luong polling PDF.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, time
from pathlib import Path
from typing import Any, Optional

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover - Python < 3.9 fallback
    ZoneInfo = None  # type: ignore

from telegram import Bot
from telegram.ext import ContextTypes

from ui.config_manager import BotStateConfig  # type: ignore

logger = logging.getLogger(__name__)

APP_ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = APP_ROOT / "config" / "bot_state.json"

LOCAL_TZ_NAME = "Asia/Ho_Chi_Minh"


def _local_now() -> datetime:
    """Tra ve thoi gian hien tai theo mui gio Asia/Ho_Chi_Minh."""
    if ZoneInfo is not None:
        try:
            return datetime.now(ZoneInfo(LOCAL_TZ_NAME))
        except Exception:
            pass
    # Fallback: thoi gian he thong
    return datetime.now()


def _parse_time(value: str) -> Optional[time]:
    """Chuoi 'HH:MM' -> datetime.time. Tra ve None neu sai dinh dang."""
    try:
        parts = value.split(":")
        if len(parts) != 2:
            return None
        return time(hour=int(parts[0]), minute=int(parts[1]))
    except Exception:
        return None


def _today_str() -> str:
    return _local_now().strftime("%Y-%m-%d")


def _date_display_str() -> str:
    return _local_now().strftime("%d/%m/%Y")


def load_state() -> BotStateConfig:
    return BotStateConfig(STATE_PATH)


def build_greeting_message() -> str:
    """Xay dung chuoi tin chao ngay hang ngay theo dinh dang yeu cau."""
    today = _date_display_str()
    return f"---------------------\n{today}\n---------------------"


async def send_daily_greeting(
    bot: Bot, target_chat_id: str | int
) -> bool:
    """Gui tin chao ngay hang ngay den target_chat_id.

    Tra ve True neu gui thanh cong, False neu that bai.
    Khong log token/secret.
    """
    try:
        chat_id = int(target_chat_id)
    except Exception:
        logger.warning("Lich hen: target_chat_id khong hop le: %s", target_chat_id)
        return False

    message = build_greeting_message()
    try:
        await bot.send_message(chat_id=chat_id, text=message)
        logger.info("Lich hen: Da gui tin chao ngay hang ngay den chat_id=%s", chat_id)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Lich hen: Khong gui duoc tin chao den chat_id=%s: %s", chat_id, exc)
        return False


def should_send_today(state: BotStateConfig) -> tuple[bool, str]:
    """Kiem tra co phai den luc gui va chua gui hom nay hay khong.

    Tra ve (co_khong, ly_do) de log ror rang.

    Ly do bo qua:
      - disabled: daily_greeting_enabled = False
      - no_chat_id: chua co target_chat_id
      - invalid_time: gio hen khong hop le
      - not_due: chua den gio hen
      - already_sent: da gui hom nay
    """
    if not state.get("daily_greeting_enabled", False):
        return False, "disabled"

    target_chat_id = state.get("daily_greeting_target_chat_id", "")
    if not target_chat_id:
        return False, "no_chat_id"

    scheduled_time = _parse_time(state.get("daily_greeting_time", "06:30"))
    if scheduled_time is None:
        return False, "invalid_time"

    now = _local_now()
    now_time = now.time()
    if now_time < scheduled_time:
        return False, "not_due"

    last_sent = state.get("last_daily_greeting_date", "")
    if last_sent == _today_str():
        return False, "already_sent"

    return True, "ok"


async def run_scheduler_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Job chay moi phut de kiem tra va gui tin chao ngay hang neu den luc.

    Duoc dang ky voi application.job_queue chay cung voi polling.
    Mỗi nhit kiem tra ghi log ly do bo qua (neu khong gui) de de bao loi.
    """
    try:
        state = load_state()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Lich hen: Khong doc duoc bot_state.json: %s", exc)
        return

    ok, reason = should_send_today(state)

    if not ok:
        logger.info(
            "Lich hen: Bo qua gui (reason=%s, enabled=%s, chat_id=%s, time=%s, last_sent=%s)",
            reason,
            state.get("daily_greeting_enabled", False),
            state.get("daily_greeting_target_chat_id", ""),
            state.get("daily_greeting_time", "06:30"),
            state.get("last_daily_greeting_date", ""),
        )
        return

    target_chat_id = state.get("daily_greeting_target_chat_id", "")
    bot: Bot = context.bot

    send_ok = await send_daily_greeting(bot, target_chat_id)
    if send_ok:
        # Cap nhat last_daily_greeting_date de chong trung lap
        state.set("last_daily_greeting_date", _today_str())
        try:
            state.save()
            logger.info(
                "Lich hen: Da gui thanh cong va cap nhat last_daily_greeting_date=%s",
                _today_str(),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Lich hen: Khong luu duoc bot_state.json: %s", exc)
    else:
        logger.warning("Lich hen: Gui that bai, khong cap nhat last_daily_greeting_date")
