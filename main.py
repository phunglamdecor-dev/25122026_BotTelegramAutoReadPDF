import asyncio
import os
import threading
from types import SimpleNamespace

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


def _start_background_scheduler(application, stop_event: threading.Event) -> None:
    """Chay vong lap scheduler nen (fallback) khi job_queue khong the duoc su dung.

    Chay o luong nen (daemon), khong chan polling, khong lam sap bot.
    Goi run_scheduler_job moi 60s voi context toi thieu co .bot.
    """

    def _loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            while not stop_event.is_set():
                # Doi 60s hoac cho den khi stop_event duoc dat
                if stop_event.wait(60):
                    break
                try:
                    ctx = SimpleNamespace(bot=application.bot)
                    loop.run_until_complete(run_scheduler_job(ctx))
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Lich hen (fallback): loi chay run_scheduler_job: %s", exc
                    )
        finally:
            loop.close()

    t = threading.Thread(target=_loop, daemon=True, name="scheduler-fallback")
    t.start()
    logger.info("Lich hen: Da khoi dong vong lap nen fallback moi 60s")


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
        logger.warning(
            "Lich hen: job_queue khong the, se su dung vong lap nen fallback"
        )

    return application


def main() -> None:
    application = build_application()

    if not config.SUMMARY_LLM_API_KEY:
        logger.warning("SUMMARY_LLM_API_KEY trong - su dung che do tom tat trich xuat (pypdf) de test.")

    stop_event = threading.Event()
    if application.job_queue is None:
        _start_background_scheduler(application, stop_event)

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
        stop_event.set()
        log_bot_stop()


if __name__ == "__main__":
    main()
