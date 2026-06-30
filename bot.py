import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

import config
import db
from handlers import admin, user
from middlewares import TrackUserMiddleware
from scheduler import setup_scheduler
from storages import SQLiteStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("podpiski")


async def set_commands(bot: Bot) -> None:
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="menu", description="Главное меню"),
    ])


async def main() -> None:
    if not config.BOT_TOKEN:
        log.error("❌ Не задан BOT_TOKEN бота подписок. Заполните .env (см. .env.example).")
        return
    if not config.ADMIN_ID:
        log.warning("⚠️ Не задан ADMIN_ID — уведомления админу отключены.")
    if not config.PROVIDER_TOKEN:
        log.warning("⚠️ Не задан PROVIDER_TOKEN — оплата работать не будет, "
                    "пока его не добавите в .env.")

    db.init_db()

    # Через прокси, если задан (на VPS в РФ Telegram доступен только так).
    session = AiohttpSession(proxy=config.PROXY_URL) if config.PROXY_URL else None
    bot = Bot(
        token=config.BOT_TOKEN,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=SQLiteStorage())
    dp.message.outer_middleware(TrackUserMiddleware())
    dp.callback_query.outer_middleware(TrackUserMiddleware())
    dp.include_router(admin.router)
    dp.include_router(user.router)

    scheduler = setup_scheduler(bot)
    scheduler.start()

    await set_commands(bot)
    me = await bot.get_me()
    log.info("Бот подписок @%s запущен.", me.username)

    try:
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Бот остановлен.")
