import html
import os
import types
from typing import Optional, Set

from telegram import Update, Bot
from telegram.ext import ContextTypes

from bot import config
from bot import pdf_utils
from bot import shopee_parser
from bot.table_detector import detect_product_table, get_source_label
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
from bot.order_logger import OrderLogger, _clean_product_name, _extract_name_from_raw_line

# Luu ID tin nhan bot da xu ly de chong trung lap trong cung mot chieu chay
_processed_message_ids: Set[int] = set()

# Order logger (dung chung cung config.json voi GUI, chong ghi trung qua file CSV)
_order_logger = OrderLogger(config._cfg)


def _is_bot_own_message(update: Update) -> bool:
    if not update.effective_user or not update.effective_message:
        return False
    bot_id = (update.get_bot().id if update.get_bot() else None)
    if bot_id is None:
        return False
    return update.effective_user.id == bot_id


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Xu ly tin nhuan chua file PDF trong nhom / supergroup.

    Luong toi thieu:
      1. Kiem tra document la PDF, trong nhom/supergroup, khong cua chinh bot.
      2. Tai file ve, trich xuat text bang pypdf.
      3. Chuan hoa text bang normalize_pdf_text().
      4. Gui ten file + noi dung da chuan hoa ve Telegram (parse_mode="HTML").
      5. Neu dai qua 4096 ky tu, chia nhieu tin nhan lien tiep.
      6. Luon xoa file tam sau khi xu ly xong.
    """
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

    # Thong bao dang xu ly
    processing_msg = None
    try:
        processing_msg = await message.reply_text(
            "Dang tai va xu ly PDF... vui long cho.",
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

        # 2. Trich xuat van ban bang pypdf
        text = pdf_utils.extract_text(local_path)
        is_empty = not text
        log_extract_result(local_path, len(text), is_empty)
        if is_empty:
            await _safe_edit_or_reply(
                processing_msg, message,
                "Khong trich xuat duoc van ban tu file PDF nay. "
                "Co the file la PDF scan (anh) khong co lop van ban (text layer). "
                "Vui long su dung PDF co the chon/copy chu hoac chay qua OCR truoc.",
                parse_mode="HTML",
            )
            return

        # 3. Chuan hoa text (toi thieu: xoa ky dieu khien, gom khoang trang)
        norm_text = shopee_parser.normalize_pdf_text(text)

        # 4. Phat hien nguon don (TikTok Shop / Shopee-SPX / unknown)
        detection = detect_product_table(local_path)
        source_label = get_source_label(detection.source)

        # Chuuan hoa ten san pham Shopee (noi lienn cac munci bi tach bo boi line-wrap PDF)
        # de tin nhan Telegram va log CSV dung cung chuoi ten san pham.
        if detection.rows:
            for row in detection.rows:
                raw_line = row.get("raw_line", "") or ""
                if raw_line:
                    extracted = _extract_name_from_raw_line(raw_line)
                    if extracted:
                        row["ten_san_pham"] = _clean_product_name(extracted)
                    else:
                        row["ten_san_pham"] = _clean_product_name(row.get("ten_san_pham", ""))
                else:
                    row["ten_san_pham"] = _clean_product_name(row.get("ten_san_pham", ""))

        # 5. Gui ten file + phan loai don + noi dung da chuan hoa (HTML escape an toàn)
        file_name = document.file_name or "tep PDF"
        safe_name = html.escape(file_name)
        safe_label = html.escape(source_label)

        # Trich xuat ngay dat hang tu text PDF (neu co) de hien thi o cau lenh phan hoi.
        order_date = shopee_parser.extract_order_date(norm_text)

        # Uu tien dinh dang bang TikTok Shop neu co rows da tach cot;
        # neu rows trong giu nguyen co che phan hoi hien tai (raw text thô).
        if detection.source == "tiktok_shop" and detection.rows:
            # Formatter da sap xep HTML (the <b>, escape SKU/Q'ty) va san sang
            # gui voi parse_mode="HTML", khong duoc escape lai lan nua.
            body = shopee_parser.format_tiktok_shop_message(
                detection.rows, order_date=order_date
            )
        elif detection.source == "shopee_spx" and detection.rows:
            # Formatter Shopee/SPX da sap xep HTML (the <b>, escape ten/so luong)
            # va san sang gui voi parse_mode="HTML", khong duoc escape lai lan nua.
            shopee_date = getattr(detection, "_order_date", "") or shopee_parser.extract_shopee_order_date(
                norm_text
            )
            body = shopee_parser.format_shopee_message(
                detection.rows, order_date=shopee_date
            )
        else:
            body = html.escape(norm_text) if norm_text else "(không có nội dung)"
        caption = (
            f"📄 Tóm tắt tệp: <b>{safe_name}</b>\n"
            f"🏷 Phân loại đơn:  <b>{safe_label}</b>\n\n{body}"
        )

        # 5. Chia nhieu tin neu vuot gioi han Telegram (~4096 ky tu)
        parts = shopee_parser.split_text_for_telegram(caption, max_chars=4000)
        for idx, part in enumerate(parts):
            await _safe_edit_or_reply(
                processing_msg if idx == 0 else None,
                message,
                part,
                parse_mode="HTML",
            )

        try:
            log_response_sent(chat.id, message.message_id, message.message_id, len(caption))
        except Exception:
            pass
        log_info("PDF_XU_LY", f"Da gui noi dung PDF cho file {file_name} ({len(parts)} tin)")

        # Luu log don hang da gui thanh cong len Telegram (bo qua neu loi, khong lam sao luong luong gui)
        try:
            _order_logger.log_order(
                types.SimpleNamespace(
                    file_name=document.file_name or "tep PDF",
                    source=detection.source,
                    source_label=get_source_label(detection.source),
                    rows=detection.rows or [],
                )
            )
        except Exception as exc:
            log_warn("ORDER_LOGGER", f"Khong ghi duoc log don hang: {exc}")

    except Exception as exc:
        log_error("XU_LY_PDF", exc)
        await _safe_edit_or_reply(
            processing_msg,
            message,
            "Da xay ra loi khi xu ly file PDF. Vui long thu lai sau hoac lien he quan tri vien bot.",
            parse_mode="HTML",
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
