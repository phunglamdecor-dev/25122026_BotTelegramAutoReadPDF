import os
import logging
from typing import Optional

from telegram import Bot

logger = logging.getLogger(__name__)

PDF_MIME_TYPES = {"application/pdf"}


def is_pdf_document(document) -> bool:
    """Kiểm tra xem document có phải là file PDF hay không."""
    if document is None:
        return False
    mime_type = getattr(document, "mime_type", None) or ""
    file_name = getattr(document, "file_name", None) or ""
    if mime_type in PDF_MIME_TYPES:
        return True
    if file_name.lower().endswith(".pdf"):
        return True
    return False


def validate_file_size(file_size: Optional[int], max_size_bytes: int) -> tuple[bool, str]:
    """Kiểm tra kích thước file. Trả về (ok, message)."""
    if file_size is None:
        return True, ""
    if file_size > max_size_bytes:
        max_mb = max_size_bytes / (1024 * 1024)
        size_mb = file_size / (1024 * 1024)
        return False, (
            f"File quá lớn ({size_mb:.1f} MB). Giới hạn cho phép: {max_mb:.0f} MB."
        )
    return True, ""


async def download_pdf(bot: Bot, file_id: str, temp_dir: str) -> str:
    """Tải file PDF từ Telegram về thư mục tạm. Trả về đường dẫn file cục bộ."""
    os.makedirs(temp_dir, exist_ok=True)
    file = await bot.get_file(file_id)
    file_name = f"{file_id}.pdf"
    local_path = os.path.join(temp_dir, file_name)
    await file.download_to_drive(local_path)
    logger.info("Đã tải PDF về: %s", local_path)
    return local_path


def extract_text(pdf_path: str) -> str:
    """Trích xuất văn bản từ file PDF. Trả về chuỗi rỗng nếu không có text layer (scan)."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        logger.error("Thiếu thư viện pypdf: %s", exc)
        return ""

    text_parts: list[str] = []
    try:
        reader = PdfReader(pdf_path)
        for page in reader.pages:
            try:
                page_text = page.extract_text() or ""
            except Exception:
                page_text = ""
            if page_text:
                text_parts.append(page_text)
    except Exception as exc:
        logger.error("Lỗi khi trích xuất text từ PDF %s: %s", pdf_path, exc)
        return ""

    full_text = "\n".join(text_parts).strip()
    logger.info("Trích xuất được %d ký tự từ %s", len(full_text), pdf_path)
    return full_text


def cleanup_file(path: str) -> None:
    """Xóa file tạm nếu tồn tại."""
    try:
        if path and os.path.exists(path):
            os.remove(path)
            logger.info("Đã xóa file tạm: %s", path)
    except OSError as exc:
        logger.warning("Không thể xóa file tạm %s: %s", path, exc)


def chunk_text(text: str, max_chars: int) -> list[str]:
    """Chia văn bản thành các đoạn nhỏ không vượt quá max_chars ký tự."""
    if max_chars <= 0:
        return [text]
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    text_len = len(text)
    while start < text_len:
        end = min(start + max_chars, text_len)
        # Cắt ngang dòng gần nhất để không từ bị vét cắt quá nhiều
        if end < text_len:
            newline = text.rfind("\n", start, end)
            if newline != -1 and newline > start:
                end = newline + 1
        chunks.append(text[start:end].strip())
        start = end
    return [c for c in chunks if c]
