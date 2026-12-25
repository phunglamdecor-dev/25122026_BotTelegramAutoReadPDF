import json
import os


_CONFIG_PATH = os.getenv("BOT_CONFIG_PATH", "config.json")
_PLACEHOLDER_TOKEN = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"


def _get_env_override(key: str, default):
    """Ghi đè tùy chọn qua biến môi trường nếu được thiết lập."""
    env_val = os.getenv(key)
    if env_val is None or env_val == "":
        return default
    return env_val


def load_config(path: str = _CONFIG_PATH) -> dict:
    """Đọc cấu hình từ file JSON (UTF-8, hỗ trợ BOM utf-8-sig).
    Biến môi trường chỉ dùng để ghi đè tùy chọn, không phải nguồn chính."""
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)

    # Ghi đè tùy chọn từ biến môi trường (nếu có)
    if os.getenv("TELEGRAM_BOT_TOKEN"):
        data["telegram_bot_token"] = os.getenv("TELEGRAM_BOT_TOKEN")
    if os.getenv("SUMMARY_LLM_API_KEY"):
        data["summary_llm_api_key"] = os.getenv("SUMMARY_LLM_API_KEY")
    if os.getenv("SUMMARY_LLM_BASE_URL"):
        data["summary_llm_base_url"] = os.getenv("SUMMARY_LLM_BASE_URL")
    if os.getenv("SUMMARY_LLM_MODEL"):
        data["summary_llm_model"] = os.getenv("SUMMARY_LLM_MODEL")
    if os.getenv("MAX_FILE_SIZE_MB"):
        data["max_file_size_mb"] = int(os.getenv("MAX_FILE_SIZE_MB"))
    if os.getenv("MAX_CHUNK_CHARS"):
        data["max_chunk_chars"] = int(os.getenv("MAX_CHUNK_CHARS"))
    if os.getenv("TEMP_DIR"):
        data["temp_dir"] = os.getenv("TEMP_DIR")
    if os.getenv("POLL_INTERVAL"):
        data["poll_interval"] = float(os.getenv("POLL_INTERVAL"))
    if os.getenv("REQUEST_TIMEOUT"):
        data["request_timeout"] = int(os.getenv("REQUEST_TIMEOUT"))
    if os.getenv("LOG_LEVEL"):
        data["log_level"] = os.getenv("LOG_LEVEL")

    return data


def validate_config(cfg: dict) -> list[str]:
    errors: list[str] = []
    token = cfg.get("telegram_bot_token", "")
    if not token:
        errors.append("Thiếu telegram_bot_token trong config.json")
    elif token == _PLACEHOLDER_TOKEN:
        errors.append("telegram_bot_token trong config.json chưa được thay bằng giá trị thực")
    if cfg.get("max_file_size_mb", 0) <= 0:
        errors.append("max_file_size_mb phải lớn hơn 0")
    if cfg.get("max_chunk_chars", 0) <= 0:
        errors.append("max_chunk_chars phải lớn hơn 0")
    if not cfg.get("temp_dir"):
        errors.append("temp_dir không được để trống")
    return errors


# --- Module-level config (loaded once at import) ---
_cfg = load_config()

TELEGRAM_BOT_TOKEN = _cfg.get("telegram_bot_token", "")
SUMMARY_LLM_API_KEY = _cfg.get("summary_llm_api_key", "")
SUMMARY_LLM_BASE_URL = _cfg.get("summary_llm_base_url", "https://api.openai.com/v1").rstrip("/")
SUMMARY_LLM_MODEL = _cfg.get("summary_llm_model", "gpt-4o-mini")

MAX_FILE_SIZE_MB = int(_cfg.get("max_file_size_mb", 20))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

MAX_CHUNK_CHARS = int(_cfg.get("max_chunk_chars", 4000))

TEMP_DIR = _cfg.get("temp_dir", "./temp")

POLL_INTERVAL = float(_cfg.get("poll_interval", 1.0))
REQUEST_TIMEOUT = int(_cfg.get("request_timeout", 30))

SUMMARY_LANGUAGE = _cfg.get("summary_language", "vi")
LOG_LEVEL = _cfg.get("log_level", "INFO")

PLACEHOLDER_TOKEN = _PLACEHOLDER_TOKEN
