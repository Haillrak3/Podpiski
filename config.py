import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

# Токен бота, который продаёт подписки (отдельный бот от BotFather).
BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()

# Telegram ID администратора сервиса (получает уведомления об оплатах).
ADMIN_ID: int = int(os.getenv("ADMIN_ID", "0") or 0)

# provider_token платёжного провайдера (ЮKassa/Stripe), выдаётся через BotFather.
# Для тестов BotFather выдаёт токен вида 381764678:TEST:....
PROVIDER_TOKEN: str = os.getenv("PROVIDER_TOKEN", "").strip()
CURRENCY: str = os.getenv("CURRENCY", "RUB")

# Минимальная сумма счёта (в рублях): Telegram отклоняет слишком маленькие счета.
# Используется при частичной оплате бонусами, чтобы остаток к доплате был валиден.
MIN_INVOICE_RUB: int = int(os.getenv("MIN_INVOICE_RUB", "60"))

# Путь к ОБЩЕЙ базе данных с проектом бота записи (FullClearBot).
# Подписочный бот пишет в таблицу `masters` той же БД, активируя мастеров.
DB_PATH: str = os.getenv(
    "DB_PATH", r"D:\Desktop\Proects\FullClearBot\lashes.db"
)

# Прокси для доступа к Telegram (нужен на VPS в РФ, где Telegram заблокирован).
# Формат URL: http://user:pass@host:port (или socks5://...). Пусто = без прокси.
PROXY_URL: str = os.getenv("PROXY_URL", "").strip()

TIMEZONE: str = os.getenv("TIMEZONE", "Europe/Moscow")
TZ = ZoneInfo(TIMEZONE)


class Tier:
    """Тариф доступа (1/2/3) — определяет набор функций бота записи."""

    def __init__(self, code: str, title: str, monthly_rub: int, features: str):
        self.code = code            # "1" / "2" / "3"
        self.tier = int(code)
        self.title = title
        self.monthly_rub = monthly_rub
        self.features = features


class Duration:
    """Срок подписки с множителем цены (скидка за длительный период)."""

    def __init__(self, code: str, title: str, days: int, mult: float):
        self.code = code            # "m1" / "m3" / "m12"
        self.title = title
        self.days = days
        self.mult = mult


# Тарифы доступа. Месячные цены и набор функций правьте здесь.
TIERS: dict[str, Tier] = {
    "1": Tier("1", "Тариф 1", 500,
              "Запись 24/7, услуги и цены, контакты. Админка: расписание, "
              "услуги, профиль, часы записи."),
    "2": Tier("2", "Тариф 2", 1000,
              "Всё из Тарифа 1 + профиль клиента, как дойти, акции, ТГК, уход, "
              "напоминания и возвращающие, отзывы, срок записи, блокировки."),
    "3": Tier("3", "Тариф 3", 1500,
              "Всё из Тарифа 2 + финансы, база клиентов, рассылка, чаевые, "
              "бонусы и промокоды, ручная запись."),
}

# Сроки. Множитель = во сколько раз цена больше месячной (со скидкой).
DURATIONS: dict[str, Duration] = {
    "m1": Duration("m1", "1 месяц", 30, 1.0),
    "m3": Duration("m3", "3 месяца", 90, 2.7),     # 3 × 0.90 → −10%
    "m6": Duration("m6", "6 месяцев", 180, 5.1),   # 6 × 0.85 → −15%
    "m12": Duration("m12", "12 месяцев", 365, 9.6),  # 12 × 0.80 → −20%
}


class Plan:
    """Конкретная покупка: тариф + срок. Код вида «2:m3». Цена приходит из БД."""

    def __init__(self, tier_code: str, dur_code: str, price_rub: int):
        t = TIERS[tier_code]
        d = DURATIONS[dur_code]
        self.tier_code = tier_code
        self.dur_code = dur_code
        self.code = f"{tier_code}:{dur_code}"
        self.tier = t.tier
        self.days = d.days
        self.title = f"{t.title} · {d.title}"
        self.price_rub = price_rub

    @property
    def amount_kopecks(self) -> int:
        return self.price_rub * 100


# Цены и расчёт тарифов живут в db (их можно менять из админки), см. db.plan_price /
# db.get_plan / db.tier_monthly.

# Название продукта для счёта и текстов.
PRODUCT_NAME: str = os.getenv("PRODUCT_NAME", "Бот онлайн-записи")
