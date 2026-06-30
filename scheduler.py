import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import config
import db
import texts

log = logging.getLogger(__name__)


async def expire_subscriptions(bot: Bot) -> None:
    """Отключает мастеров с истёкшей подпиской и уведомляет их + админа."""
    expired = db.deactivate_expired()
    if not expired:
        return
    log.info("Подписка истекла у мастеров: %s", expired)
    for master_id in expired:
        try:
            await bot.send_message(
                master_id,
                "⌛ Срок вашей подписки истёк, бот записи приостановлен.\n"
                "Нажмите «💳 Оформить / продлить подписку», чтобы возобновить работу.",
            )
        except Exception:
            pass
    if config.ADMIN_ID:
        try:
            await bot.send_message(
                config.ADMIN_ID,
                "⌛ Истекли подписки: " + ", ".join(str(m) for m in expired),
            )
        except Exception:
            pass


async def remind_expiring(bot: Bot) -> None:
    """Напоминает мастерам об окончании подписки за 7 дней и за 1 день."""
    for item in db.reminders_due():
        master_id = item["master_id"]
        kind = item["kind"]
        if kind == "1d":
            text = texts.reminder_1d(item["paid_until"])
        elif kind == "3d":
            text = texts.reminder_3d(item["paid_until"])
        else:
            text = texts.reminder_7d(item["paid_until"])
        try:
            await bot.send_message(master_id, text)
        except Exception:
            # Не помечаем отправленным — попробуем снова при следующей проверке.
            log.warning("Не удалось отправить напоминание %s мастеру %s", kind, master_id)
            continue
        db.mark_reminded(master_id, kind, item["raw"])
        log.info("Напоминание %s отправлено мастеру %s", kind, master_id)


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=config.TIMEZONE)
    # Проверяем истечение раз в час.
    scheduler.add_job(expire_subscriptions, "interval", hours=1, args=[bot],
                      id="expire", max_instances=1)
    # Напоминания об окончании подписки — тоже раз в час.
    scheduler.add_job(remind_expiring, "interval", hours=1, args=[bot],
                      id="remind", max_instances=1)
    return scheduler
