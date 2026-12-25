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


def extract_text_with_pdfplumber(pdf_path: str) -> str:
    """Trích xuất văn bản từ PDF bằng pdfplumber (layout=False).

    Ưu tiên pdfplumber vì thường giữ được cấu trúc dòng/cột tốt hơn pypdf,
    giảm nguy cơ dính chữ/tách dấu tiếng Việt trên phiếu gửi hàng Shopee/SPX.
    """
    try:
        import pdfplumber
    except ImportError as exc:
        logger.error("Thiếu thư viện pdfplumber: %s", exc)
        return ""

    text_parts: list[str] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                try:
                    page_text = page.extract_text(layout=False) or ""
                except Exception:
                    page_text = ""
                if page_text:
                    text_parts.append(page_text)
    except Exception as exc:
        logger.error("Lỗi khi trích xuất text bằng pdfplumber từ %s: %s", pdf_path, exc)
        return ""

    full_text = "\n".join(text_parts).strip()
    logger.info("pdfplumber trích xuất được %d ký tự từ %s", len(full_text), pdf_path)
    return full_text


def extract_text_with_pypdf(pdf_path: str) -> str:
    """Trích xuất văn bản từ PDF bằng pypdf (fallback nếu pdfplumber lỗi)."""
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
        logger.error("Lỗi khi trích xuất text bằng pypdf từ %s: %s", pdf_path, exc)
        return ""

    full_text = "\n".join(text_parts).strip()
    logger.info("pypdf trích xuất được %d ký tự từ %s", len(full_text), pdf_path)
    return full_text


def extract_text(pdf_path: str) -> str:
    """Trích xuất văn bản từ file PDF.

    Ưu tiên pdfplumber; nếu lỗi hoặc không có kết quả, fallback về pypdf.
    Trả về chuỗi rỗng nếu không có text layer (PDF scan).
    """
    # Thử pdfplumber trước
    text = extract_text_with_pdfplumber(pdf_path)
    if text:
        return text

    # Fallback về pypdf
    logger.info("pdfplumber không có kết quả, fallback về pypdf cho %s", pdf_path)
    text = extract_text_with_pypdf(pdf_path)
    if text:
        return text

    return ""


def cleanup_file(path: str) -> None:
    """Xóa file tạm nếu tồn tại."""
    try:
        if path and os.path.exists(path):
            os.remove(path)
            logger.info("Đã xóa file tạm: %s", path)
    except OSError as exc:
        logger.warning("Không thể xóa file tạm %s: %s", path, exc)
