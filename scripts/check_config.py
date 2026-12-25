import json
import os
import sys


CONFIG_PATH = os.getenv("BOT_CONFIG_PATH", "config.json")
SAMPLE_TOKEN_MARKERS = ("ABC-DEF", "123456:ABC", "123456:", "ABC-DEF1234")


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def validate_token(cfg: dict) -> tuple[bool, str]:
    token = cfg.get("telegram_bot_token")

    if token is None:
        return False, "Thieu telegram_bot_token trong config.json"

    if not isinstance(token, str):
        return False, "telegram_bot_token phai la chuoi (string) trong config.json"

    token = token.strip()

    if not token:
        return False, "telegram_bot_token trong config.json bo trong sau khi loai bo khoang trang"

    for marker in SAMPLE_TOKEN_MARKERS:
        if marker in token:
            return False, (
                "telegram_bot_token trong config.json chua duoc thay bang gia tri thuc "
                "(van chua giong gia tri mau). Vui long lay token tu @BotFather."
            )

    return True, ""


def check_llm_key(cfg: dict) -> str:
    key = cfg.get("summary_llm_api_key", "")
    if not key or not str(key).strip():
        return "[CANH BAO] summary_llm_api_key trong - bot chay che do tom tat trich xuat (pypdf) de test."
    return ""


def main() -> int:
    check_llm = "--check-llm" in sys.argv

    if not os.path.exists(CONFIG_PATH):
        print(f"[LOI] Khong tim thay tap tin cau hinh: {CONFIG_PATH}")
        print("      Vui long sao chep config.example.json thanh config.json va sua telegram_bot_token.")
        return 1

    try:
        cfg = load_config(CONFIG_PATH)
    except json.JSONDecodeError as exc:
        print(f"[LOI] File config.json khong dung dinh dang JSON: {exc}")
        return 1
    except OSError as exc:
        print(f"[LOI] Khong the doc file config.json: {exc}")
        return 1

    ok, msg = validate_token(cfg)
    if not ok:
        print(f"[LOI] {msg}")
        return 1

    print("[OK] telegram_bot_token da kiem tra hop le trong config.json")

    if check_llm:
        llm_msg = check_llm_key(cfg)
        if llm_msg:
            print(llm_msg)

    return 0


if __name__ == "__main__":
    sys.exit(main())
