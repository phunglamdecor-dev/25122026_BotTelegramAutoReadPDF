import os

from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    MessageHandler,
    ContextTypes,
    filters,
)

from bot import config
from bot.logger import logger, log_bot_start, log_bot_stop
from bot.handlers import handle_document, error_handler
from bot.scheduler import run_scheduler_job


def build_application():
    cfg = config.load_config()
    config_errors = config.validate_config(cfg)
    if config_errors:
        for err in config_errors:
            logger.error("Loi cau hinh: %s", err)
        raise RuntimeError("Cau hinh khong hop le: " + "; ".join(config_errors))

    os.makedirs(config.TEMP_DIR, exist_ok=True)

    application = (
        ApplicationBuilder()
        .token(config.TELEGRAM_BOT_TOKEN)
        .connect_timeout(config.REQUEST_TIMEOUT)
        .read_timeout(config.REQUEST_TIMEOUT)
        .write_timeout(config.REQUEST_TIMEOUT)
        .pool_timeout(config.REQUEST_TIMEOUT)
        .build()
    )

    # Chi xu ly tin nhuan chua document trong nhom/supergroup
    application.add_handler(
        MessageHandler(filters.Document.ALL & (filters.ChatType.GROUPS), handle_document)
    )

    # Error handler toan cuc
    application.add_error_handler(error_handler)

    # Lich hen gui tin chao ngay hang ngay (chay cung voi polling, moi phut)
    if application.job_queue is not None:
        application.job_queue.run_repeating(run_scheduler_job, interval=60, first=10)
        logger.info("Lich hen: Da dang ky run_scheduler_job moi 60s (first=10s)")
    else:
        logger.warning("Lich hen: job_queue khong co the, lich hen gui tin chao se khong chay")

    return application


def main() -> None:
    application = build_application()

    if not config.SUMMARY_LLM_API_KEY:
        logger.warning("SUMMARY_LLM_API_KEY trong - su dung che do tom tat trich xuat (pypdf) de test.")

    log_bot_start(
        token=config.TELEGRAM_BOT_TOKEN,
        poll_interval=config.POLL_INTERVAL,
        request_timeout=config.REQUEST_TIMEOUT,
    )
    try:
        application.run_polling(poll_interval=config.POLL_INTERVAL)
    except KeyboardInterrupt:
        logger.info("Nhan tin hieu dung tu nguoi dung (Ctrl+C)")
    finally:
        log_bot_stop()


if __name__ == "__main__":
    main()
