import logging
from typing import Optional

import requests

logger = logging.getLogger(__name__)

SYSTEM_PROMPT_VI = (
    "Bạn là trợ lý tóm tắt văn bản tiếng Việt. "
    "Nhiệm vụ: tóm tắt ngắn gọn, rõ ràng, giữ ý điểm chính của nội dung được cung cấp. "
    "Trả lời bằng tiếng Việt. Không bịa thêm thông tin không có trong văn bản."
)


def _extractive_fallback(text: str, max_chars: int = 1200) -> str:
    """Tóm tắt đơn giản không cần LLM: lấy các câu đầu tiên cho đến khi đủ dài."""
    if not text:
        return ""
    sentences = [s.strip() for s in text.replace("\n", " ").split(". ") if s.strip()]
    summary_parts: list[str] = []
    total = 0
    for s in sentences:
        piece = s + (". " if not s.endswith(".") else " ")
        if total + len(piece) > max_chars:
            break
        summary_parts.append(piece)
        total += len(piece)
    if not summary_parts:
        return text[:max_chars]
    return "".join(summary_parts).strip()


def summarize_via_llm(
    text: str,
    api_key: str,
    base_url: str,
    model: str,
    language: str = "vi",
    timeout: int = 60,
) -> Optional[str]:
    """Gọi LLM (OpenAI-compatible chat/completions) để tóm tắt. Trả về None nếu lỗi."""
    if not api_key:
        return None

    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    user_prompt = (
        f"Hãy tóm tắt nội dung sau bằng tiếng {language}, ngắn gọn và dễ hiểu. "
        f"Giữ lại ý chính, kết luận quan trọng (nếu có).\n\n---\n{text}\n---"
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT_VI},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 800,
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        if content:
            return content.strip()
        return None
    except requests.exceptions.RequestException as exc:
        logger.error("Lỗi gọi LLM tóm tắt: %s", exc)
        return None
    except (ValueError, KeyError, IndexError) as exc:
        logger.error("Lỗi phân tích phản hồi LLM: %s", exc)
        return None


def summarize(
    text: str,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
    language: str = "vi",
    timeout: int = 60,
) -> str:
    """
    Tóm tắt văn bản.
    Ưu tiên LLM nếu có API key; ngược lại dùng tóm tắt trích xuất nội giản.
    Luôn trả về chuỗi (không bao giờ ném ngoại lệ ra ngoài).
    """
    if not text or not text.strip():
        return "Không có văn bản để tóm tắt."

    # Thử LLM trước
    if api_key and base_url and model:
        llm_result = summarize_via_llm(
            text=text,
            api_key=api_key,
            base_url=base_url,
            model=model,
            language=language,
            timeout=timeout,
        )
        if llm_result:
            return llm_result
        # Nếu LLM lỗi, log đã ghi trong summarize_via_llm, fallback sang nội giản

    # Fallback: tóm tắt trích xuất
    return _extractive_fallback(text)
