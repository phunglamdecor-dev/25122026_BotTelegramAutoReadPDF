import logging
import logging.handlers
import os
import sys
from typing import Optional

from bot import config


LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs")
LOG_FILE = os.path.join(LOG_DIR, "bot.log")
LOG_MAX_BYTES = 5 * 1024 * 1024  # 5 MB per file
LOG_BACKUP_COUNT = 5


def _mask_token(token: str) -> str:
    if not token:
        return ""
    parts = token.split(":", 1)
    if len(parts) == 2:
        return f"{parts[0]}:***"
    return token[:3] + "***" if len(token) > 3 else "***"


def _ensure_utf8_stdout() -> None:
    """Ep sys.stdout/sys.stderr ve UTF-8 tren Windows de khong bao giay
    vung UnicodeEncodeError ('cp1252' ... '\u1ebf') khi log ten file co dau.
    Co the goi nhieu lan an toan."""
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        try:
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(
                    encoding="utf-8", errors="replace"
                )
        except Exception:
            try:
                import io
                if not isinstance(stream, io.TextIOWrapper):
                    continue
                stream.buffer = io.TextIOWrapper(
                    stream.buffer,
                    encoding="utf-8",
                    errors="replace",
                    write_through=True,
                )
            except Exception:
                pass


def setup_logging(log_level: Optional[str] = None) -> logging.Logger:
    """Cau hinh logging: xuat ra console va file (co xoay luot)."""
    _ensure_utf8_stdout()
    os.makedirs(LOG_DIR, exist_ok=True)

    level_name = (log_level or config.LOG_LEVEL or "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    logger = logging.getLogger("telegram_pdf_bot")
    logger.setLevel(level)
    logger.propagate = False

    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler - ep UTF-8 an toan tren Windows
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler with rotation
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


logger = setup_logging()


def log_bot_start(token: str, poll_interval: float, request_timeout: int) -> None:
    logger.info("=" * 60)
    logger.info("BOT KHOI DONG - Che do polling")
    logger.info("Token: %s", _mask_token(token))
    logger.info("Poll interval: %s giay | Request timeout: %s giay", poll_interval, request_timeout)
    logger.info("Thu muc taml: %s", config.TEMP_DIR)
    logger.info("Gioi han file: %s MB", config.MAX_FILE_SIZE_MB)
    logger.info("Max chunk: %s ky tu", config.MAX_CHUNK_CHARS)
    logger.info("Su dung LLM: %s", bool(config.SUMMARY_LLM_API_KEY))
    logger.info("=" * 60)


def log_bot_stop() -> None:
    logger.info("BOT DUNG HOAT DONG")


def log_pdf_received(user_id: int, user_name: str, chat_id: int, chat_type: str,
                     file_name: str, file_size: int, message_id: int) -> None:
    size_mb = file_size / (1024 * 1024) if file_size else 0
    logger.info(
        "NHAN PDF | user_id=%s user=%s chat_id=%s chat_type=%s msg_id=%s file=%s size=%.2f MB",
        user_id, user_name, chat_id, chat_type, message_id, file_name, size_mb,
    )


def log_download_start(file_id: str, local_path: str) -> None:
    logger.info("TAU FILE BAT DAU | file_id=%s local=%s", file_id, local_path)


def log_download_done(file_id: str, local_path: str, size_bytes: int) -> None:
    size_mb = size_bytes / (1024 * 1024) if size_bytes else 0
    logger.info("TAU FILE THANH CONG | file_id=%s local=%s size=%.2f MB",
                file_id, local_path, size_mb)


def log_download_fail(file_id: str, error: str) -> None:
    logger.error("TAU FILE THAT BAI | file_id=%s loi=%s", file_id, error)


def log_extract_result(pdf_path: str, char_count: int, is_empty: bool) -> None:
    if is_empty:
        logger.warning("TRICH XUAT TEXT RONG | file=%s (PDF khong co text layer / scan)",
                       pdf_path)
    else:
        logger.info("TRICH XUAT TEXT | file=%s ky_tu=%d", pdf_path, char_count)


def log_chunking(char_count: int, chunk_count: int, max_chunk_chars: int) -> None:
    logger.info("CHIA DOAN | ky_tu=%d so_doan=%d max_chunk=%d",
                char_count, chunk_count, max_chunk_chars)


def log_summarize(chunk_index: int, total_chunks: int, method: str, success: bool) -> None:
    if success:
        logger.info("TOM TAT | doan=%d/%d phuong_phap=%s ket_qua=thanh_cong",
                    chunk_index, total_chunks, method)
    else:
        logger.error("TOM TAT | doan=%d/%d phuong_phap=%s ket_qua=that_bai",
                     chunk_index, total_chunks, method)


def log_response_sent(chat_id: int, message_id: int, reply_to: int, char_count: int) -> None:
    logger.info("GUI TRA LOI | chat_id=%s msg_id=%s tra_loi_den=%s ky_tu=%d",
                chat_id, message_id, reply_to, char_count)


def log_cleanup(local_path: str, removed: bool) -> None:
    if removed:
        logger.info("DON FILE TAM | file=%s da_xoa", local_path)
    else:
        logger.warning("DON FILE TAM | file=%s khong_xoa_duoc", local_path)


def log_error(context: str, error: Exception, exc_info: bool = True) -> None:
    logger.error("LOI | bo_phan=%s loi=%s", context, error, exc_info=exc_info)


def log_warn(context: str, message: str) -> None:
    logger.warning("CANH BAO | bo_phan=%s %s", context, message)


def log_info(context: str, message: str) -> None:
    logger.info("THONG BAO | bo_phan=%s %s", context, message)
