"""نقطه‌ی شروع برنامه — راه‌اندازی ربات، دیتابیس و زمان‌بند."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from .config import settings
from .database.db import init_db
from .handlers import get_root_router
from .middlewares.db_session import DbSessionMiddleware
from .scheduler.jobs import setup_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("mobser")


async def main() -> None:
    if not settings.bot_token:
        raise RuntimeError(
            "توکن ربات (BOT_TOKEN) تنظیم نشده است. فایل .env.example را به .env کپی کرده "
            "و توکن دریافتی از @BotFather را در آن قرار دهید."
        )

    await init_db()
    logger.info("دیتابیس آماده شد (%s).", settings.database_url)

    bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher(storage=MemoryStorage())

    # نکته‌ی مهم: باید Outer Middleware باشد (نه middleware ساده)، چون فیلترهای
    # نقش‌محور (IsCompanyOwner و ...) پیش از اجرای هندلر به session نیاز دارند
    # و Outer Middleware پیش از بررسی فیلترها اجرا می‌شود.
    db_middleware = DbSessionMiddleware()
    dispatcher.message.outer_middleware(db_middleware)
    dispatcher.callback_query.outer_middleware(db_middleware)

    dispatcher.include_router(get_root_router())

    scheduler = setup_scheduler(bot)
    scheduler.start()
    logger.info("زمان‌بند وظایف پس‌زمینه با موفقیت راه‌اندازی شد.")

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("مبصر با موفقیت راه‌اندازی شد و در حال گوش‌دادن به پیام‌هاست...")
        await dispatcher.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
