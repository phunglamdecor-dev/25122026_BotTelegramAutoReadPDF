import os
from dotenv import load_dotenv

load_dotenv()


def _getenv(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def _getenv_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


def _getenv_float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


# Telegram
TELEGRAM_BOT_TOKEN = _getenv("TELEGRAM_BOT_TOKEN", "")

# LLM tóm tắt (tùy chọn)
SUMMARY_LLM_API_KEY = _getenv("SUMMARY_LLM_API_KEY", "")
SUMMARY_LLM_BASE_URL = _getenv("SUMMARY_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
SUMMARY_LLM_MODEL = _getenv("SUMMARY_LLM_MODEL", "gpt-4o-mini")

# Giới hạn file
MAX_FILE_SIZE_MB = _getenv_int("MAX_FILE_SIZE_MB", 20)
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

# Chunking
MAX_CHUNK_CHARS = _getenv_int("MAX_CHUNK_CHARS", 4000)

# Thư mục tạm
TEMP_DIR = _getenv("TEMP_DIR", "./temp")

# Bot
POLL_INTERVAL = _getenv_float("POLL_INTERVAL", 1.0)
REQUEST_TIMEOUT = _getenv_int("REQUEST_TIMEOUT", 30)

# Logging
LOG_LEVEL = _getenv("LOG_LEVEL", "INFO")

# Ngôn ngữ tóm tắt
SUMMARY_LANGUAGE = _getenv("SUMMARY_LANGUAGE", "vi")


def validate_config() -> list[str]:
    errors: list[str] = []
    if not TELEGRAM_BOT_TOKEN:
        errors.append("Thiếu TELEGRAM_BOT_TOKEN trong biến môi trường / .env")
    if MAX_FILE_SIZE_MB <= 0:
        errors.append("MAX_FILE_SIZE_MB phải lớn hơn 0")
    if MAX_CHUNK_CHARS <= 0:
        errors.append("MAX_CHUNK_CHARS phải lớn hơn 0")
    if not TEMP_DIR:
        errors.append("TEMP_DIR không được để trống")
    return errors
