import html
import os
from typing import Optional, Set

from telegram import Update, Bot
from telegram.ext import ContextTypes

from bot import config
from bot import pdf_utils
from bot import summarizer
from bot import shopee_parser
from bot.logger import (
    logger,
    log_pdf_received,
    log_download_start,
    log_download_done,
    log_download_fail,
    log_extract_result,
    log_chunking,
    log_summarize,
    log_response_sent,
    log_cleanup,
    log_error,
    log_warn,
    log_info,
)

# Luu ID tin nhan bot da xu ly de chong trung lap trong cung mot chieu chay
_processed_message_ids: Set[int] = set()


def _is_bot_own_message(update: Update) -> bool:
    if not update.effective_user or not update.effective_message:
        return False
    bot_id = (update.get_bot().id if update.get_bot() else None)
    if bot_id is None:
        return False
    return update.effective_user.id == bot_id


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Xu ly tin nhuan chua file PDF trong nhom / supergroup."""
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat:
        return

    # Chong trung lap / bo qua tin nhan cua chinh bot
    if _is_bot_own_message(update):
        return
    if message.message_id in _processed_message_ids:
        return
    _processed_message_ids.add(message.message_id)

    # Chi xu ly trong nhom thuong va supergroup
    if chat.type not in ("group", "supergroup"):
        return

    document = message.document
    if document is None or not pdf_utils.is_pdf_document(document):
        return

    user = update.effective_user
    user_name = user.full_name or user.username or str(user.id) if user else "unknown"
    log_pdf_received(
        user_id=user.id if user else 0,
        user_name=user_name,
        chat_id=chat.id,
        chat_type=chat.type,
        file_name=document.file_name or "unknown.pdf",
        file_size=document.file_size or 0,
        message_id=message.message_id,
    )

    # Gioi han dung luong
    ok, size_msg = pdf_utils.validate_file_size(
        document.file_size, config.MAX_FILE_SIZE_BYTES
    )
    if not ok:
        await message.reply_text(size_msg, quote=True)
        log_warn("FILE_QUA_LON", size_msg)
        return

    # Thong bao dang xu ly (tuychon, giup nguoi dung biet bot dang lam viec)
    processing_msg = None
    try:
        processing_msg = await message.reply_text(
            "Dang tai va tom tat PDF... vui long cho.",
            quote=True,
        )
    except Exception as exc:
        log_warn("GUI_THONG_BAO_XU_LY", f"Khong gui duoc tin nhan 'dang xu ly': {exc}")

    local_path: Optional[str] = None
    try:
        # 1. Tai file ve
        log_download_start(document.file_id, "<chua co duong dan>")
        local_path = await pdf_utils.download_pdf(
            context.bot, document.file_id, config.TEMP_DIR
        )
        file_size_on_disk = 0
        try:
            file_size_on_disk = os.path.getsize(local_path)
        except Exception:
            pass
        log_download_done(document.file_id, local_path, file_size_on_disk)

        # 2. Trich xuat van ban
        text = pdf_utils.extract_text(local_path)
        is_empty = not text
        log_extract_result(local_path, len(text), is_empty)
        if is_empty:
            await _safe_edit_or_reply(
                processing_msg, message,
                "Khong trich xuat duoc van ban tu file PDF nay. "
                "Co the file la PDF scan (anh) khong co lop van ban (text layer). "
                "Vui long su dung PDF co the chon/copy chu hoac chay qua OCR truoc."
            )
            return

        # 3. Thu trich xuat khoang "Noi dung hang" (phieu gui hang Shopee/SPX)
        # Neu tim thay -> gui ngay, khong can tom sat chung
        noi_dung_hang = shopee_parser.extract_noi_dung_hang(text)
        logger.debug("SHOPEE_PARSER_RESULT: %s", noi_dung_hang)
        if noi_dung_hang:
            file_name = document.file_name or "tep PDF"
            caption = shopee_parser.format_noi_dung_hang_message(file_name, noi_dung_hang)
            if len(caption) > 4000:
                caption = caption[:4000] + "\n\n... (noi dung bi cat do gioi han do dai tin nhan)"
            await _safe_edit_or_reply(processing_msg, message, caption, parse_mode="HTML")
            try:
                log_response_sent(chat.id, message.message_id, message.message_id, len(caption))
            except Exception:
                pass
            log_info("SHOPEE_PARSER", f"Da gui 'Noi dung hang' cho file {file_name}")
            return

        # 4. Fallback: loc bo quang bao/footer, chunk va tom tat chung neu khong phai phieu gui hang
        filtered_text = shopee_parser.filter_footer_ads(text)
        chunks = pdf_utils.chunk_text(filtered_text, config.MAX_CHUNK_CHARS)
        log_chunking(len(filtered_text), len(chunks), config.MAX_CHUNK_CHARS)

        # 5. Tom sat tung chunk va gap lai
        summaries = []
        for idx, chunk in enumerate(chunks, start=1):
            method = "LLM" if config.SUMMARY_LLM_API_KEY else "trich_xuat_noi_gian"
            summary = summarizer.summarize(
                text=chunk,
                api_key=config.SUMMARY_LLM_API_KEY,
                base_url=config.SUMMARY_LLM_BASE_URL,
                model=config.SUMMARY_LLM_MODEL,
                language=config.SUMMARY_LANGUAGE,
                timeout=config.REQUEST_TIMEOUT,
            )
            success = bool(summary and summary.strip())
            log_summarize(idx, len(chunks), method, success)
            summaries.append(summary or "")

        final_summary = summaries[0] if summaries else ""
        if len(summaries) > 1:
            combined = "\n\n".join(summaries)
            method = "LLM" if config.SUMMARY_LLM_API_KEY else "trich_xuat_noi_gian"
            final_summary = summarizer.summarize(
                text=combined,
                api_key=config.SUMMARY_LLM_API_KEY,
                base_url=config.SUMMARY_LLM_BASE_URL,
                model=config.SUMMARY_LLM_MODEL,
                language=config.SUMMARY_LANGUAGE,
                timeout=config.REQUEST_TIMEOUT,
            )
            success = bool(final_summary and final_summary.strip())
            log_summarize(0, len(chunks), method + "(gop)", success)

        # 5. Gui ket qua vao nhom (reply tin nhan goc)
        file_name = document.file_name or "tep PDF"
        caption = (
            f"📄 Tom tat tep: <b>{html.escape(file_name)}</b>\n\n{final_summary}"
        )
        # Giu duoi gioi han tin nhuan Telegram (4096 ky tu)
        if len(caption) > 4000:
            caption = caption[:4000] + "\n\n... (noi dung bi cat do gioi han do dai tin nhan)"

        await _safe_edit_or_reply(processing_msg, message, caption, parse_mode="HTML")
        try:
            log_response_sent(chat.id, message.message_id, message.message_id, len(caption))
        except Exception:
            pass

    except Exception as exc:
        log_error("XU_LY_PDF", exc)
        await _safe_edit_or_reply(
            processing_msg,
            message,
            "Da xay ra loi khi xu ly file PDF. Vui long thu lai sau hoac lien he quan tri vien bot.",
        )
    finally:
        # 6. Luon xoa file tam sau khi xu ly xong
        if local_path:
            log_cleanup(local_path, True)
            pdf_utils.cleanup_file(local_path)


async def _safe_edit_or_reply(
    processing_msg, message, text: str, parse_mode: str | None = None
) -> None:
    """Chinh sua tin nhan 'dang xu ly' neu co, ngược lai reply tin nhan goc."""
    kwargs = {"parse_mode": parse_mode} if parse_mode else {}
    try:
        if processing_msg is not None:
            await processing_msg.edit_text(text, **kwargs)
            return
    except Exception as exc:
        log_warn("CHINH_SUA_TIN_NHAN", f"Khong chinh sua duoc tin nhan xu ly: {exc}")
    try:
        await message.reply_text(text, quote=True, **kwargs)
    except Exception as exc:
        log_error("GUI_KET_QUA", exc)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Ghi log loi toan cuc tu python-telegram-bot."""
    log_error("TELEGRAM_BOT", context.error)
