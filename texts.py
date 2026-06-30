from datetime import datetime

import config
import db

MONTHS = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


def fmt_dt(dt: datetime) -> str:
    return f"{dt.day} {MONTHS[dt.month - 1]} {dt.year}, {dt.strftime('%H:%M')}"


def fmt_date(dt: datetime) -> str:
    return f"{dt.day} {MONTHS[dt.month - 1]} {dt.year}"


WELCOME = (
    "👋 Привет! Это бот для оформления подписки на «{product}».\n\n"
    "Подписка активирует вашего личного бота онлайн-записи: клиенты "
    "записываются сами, а вы управляете расписанием, услугами и финансами.\n\n"
    "Нажмите «💳 Оформить / продлить подписку», чтобы начать, или "
    "«ℹ️ Что входит» — чтобы узнать подробнее."
)

# Ссылки на документы (Telegraph). Меняются здесь — больше нигде не нужно.
OFFER_URL = "https://telegra.ph/Dogovor-oferta-06-21-4"
TERMS_URL = "https://telegra.ph/Polzovatelskoe-soglashenie-06-21-31"
PRIVACY_URL = "https://telegra.ph/Politika-konfidencialnosti-06-21-39"

# Экран согласия при первом входе. Синие пункты — кликабельные ссылки (parse_mode=HTML).
CONSENT = (
    "✅ <b>ТРЕБУЕТСЯ ВАШЕ СОГЛАСИЕ</b>\n\n"
    "Для использования бота необходимо ознакомиться и принять следующие документы:\n\n"
    f"• <a href=\"{OFFER_URL}\">Договор-оферта</a>\n"
    f"• <a href=\"{TERMS_URL}\">Пользовательское соглашение</a>\n"
    f"• <a href=\"{PRIVACY_URL}\">Политика конфиденциальности</a>\n\n"
    "Нажмите «ПРИНИМАЮ» для подтверждения согласия со всеми документами."
)

# Подпись над инлайн-меню. Дефолт; мастер может переопределить её в админке
# («✏️ Текст меню»), значение хранится в sub_settings['menu_prompt'].
MENU_PROMPT_DEFAULT = (
    "💎 <b>Личный бот онлайн-записи для вашего дела</b>\n\n"
    "Для мастеров и салонов: клиенты записываются сами 24/7, "
    "а вы держите под рукой расписание, услуги, клиентов и финансы — "
    "без звонков и переписок.\n\n"
    "Выберите действие 👇"
)


def menu_prompt() -> str:
    return db.get_setting("menu_prompt") or MENU_PROMPT_DEFAULT

# Описание того, что покупает мастер — по тарифам.
def what_included() -> str:
    lines = [
        "ℹ️ <b>Что вы покупаете</b>\n",
        f"Подписка на «{config.PRODUCT_NAME}» — ваш личный Telegram-бот "
        "онлайн-записи под вашим брендом. Чем выше тариф — тем больше функций:\n",
    ]
    for t in config.TIERS.values():
        lines.append(f"<b>{t.title}</b> — {db.tier_monthly(t.code)} ₽/мес")
        lines.append(f"{t.features}\n")
    lines.append(
        "Срок — 1, 3 или 12 месяцев (за 3 и 12 месяцев действует скидка).\n"
        "После оплаты бот активируется автоматически."
    )
    return "\n".join(lines)

ABOUT = (
    "👨‍💻 <b>Создатель бота</b>\n\n"
    "Бот разработан и поддерживается <b>@kn0wnasangel</b>.\n\n"
    "По всем вопросам — подключение, оплата, тарифы, идеи и предложения — "
    "пишите напрямую: @kn0wnasangel.\n\n"
    "Нажмите кнопку ниже, чтобы написать."
)

HOW_IT_WORKS = (
    "❓ <b>Как это работает</b>\n\n"
    "Вам нужен <b>свой бот</b> — это бесплатно и занимает 2 минуты. "
    "Создаётся он в Telegram, ничего скачивать не надо. Делается один раз.\n\n"

    "<b>Шаг 1. Откройте @BotFather</b>\n"
    "Это официальный бот Telegram для создания ботов. Нажмите на ссылку "
    "@BotFather или впишите его в поиск Telegram (вверху). У настоящего "
    "BotFather есть синяя галочка ✅. Откройте его и нажмите «Запустить» (Start).\n\n"

    "<b>Шаг 2. Создайте бота командой</b>\n"
    "Отправьте ему сообщение <code>/newbot</code> (можно выбрать в меню).\n\n"

    "<b>Шаг 3. Придумайте имя</b>\n"
    "BotFather спросит <b>название</b> бота — это то, что увидят клиенты "
    "(например: <i>Салон Лилии — запись</i>). Можно русскими буквами, с пробелами.\n\n"

    "<b>Шаг 4. Придумайте адрес (username)</b>\n"
    "Теперь он попросит <b>username</b> — это короткий адрес бота. "
    "Требования: только латинские буквы/цифры и обязательно "
    "заканчивается на <b>bot</b> (например: <code>liliya_zapis_bot</code>). "
    "Если имя занято — просто придумайте другое.\n\n"

    "<b>Шаг 5. Скопируйте токен</b>\n"
    "После этого BotFather пришлёт сообщение с <b>токеном</b> — это длинная "
    "строка-ключ вида:\n"
    "<code>1234567890:AAHk9xY..._long_key</code>\n"
    "🔒 Токен — как пароль от бота. Никому его не показывайте.\n\n"

    "<b>Шаг 6. Пришлите токен сюда</b>\n"
    "Скопируйте токен (нажмите на него — он скопируется) и отправьте его "
    "<b>в этот чат</b>. Мы сразу проверим его.\n\n"

    "<b>Шаг 7. Выберите тариф и оплатите</b>\n"
    "После проверки выберите тариф и срок, оплатите картой или бонусами.\n\n"

    "<b>Готово!</b> Ваш бот записи включится автоматически — клиенты смогут "
    "записываться сами, а вы управляете всем из админки.\n\n"

    "💡 <b>Если что-то не получилось:</b>\n"
    "• Потеряли токен — в @BotFather команда <code>/mybots</code> → ваш бот → "
    "API Token.\n"
    "• Токен «утёк» — там же можно его сбросить (Revoke), потом пришлите новый.\n"
    "• Продлить подписку можно в любой момент — дни добавятся к текущему сроку."
)

ASK_TOKEN = (
    "🔑 Пришлите <b>токен</b> вашего бота от @BotFather.\n\n"
    "Это строка вида <code>1234567890:AAH...xyz</code>.\n"
    "Если бота ещё нет — создайте его в @BotFather командой /newbot."
)

TOKEN_BAD_FORMAT = (
    "Это не похоже на токен. Он выглядит так: <code>1234567890:AAH...</code>\n"
    "Пришлите токен ещё раз или нажмите «Отмена»."
)

TOKEN_INVALID = (
    "❌ Telegram не принял этот токен (бот не найден или токен отозван).\n"
    "Проверьте токен в @BotFather и пришлите снова."
)

TOKEN_CHECK_FAILED = (
    "⚠️ Не удалось проверить токен — похоже, временные неполадки со связью.\n"
    "Токен мог быть верным. Пожалуйста, пришлите его ещё раз через минуту."
)

ASK_PROMO = (
    "🎟 <b>Промокод</b>\n\n"
    "Пришлите промокод одним сообщением — начислим бонусы на ваш счёт.\n"
    "1 бонус = 1 ₽, бонусами можно оплатить подписку."
)


def discount_banner() -> str:
    if not db.discount_active():
        return ""
    return (
        f"🏷 <b>Акция: −{db.discount_percent()}%</b> на все тарифы "
        f"до {fmt_date(db.discount_until())}!\n\n"
    )


def first_purchase_banner(pct: int) -> str:
    if pct and pct > 0:
        return f"🎁 <b>−{pct}% на первую покупку</b> уже учтено в ценах!\n\n"
    return ""


def tiers_screen(bot_username: str, reused: bool = False, first_pct: int = 0) -> str:
    if reused:
        bot_line = (f"Ваш бот: <b>@{bot_username}</b>\n\n" if bot_username
                    else "Используем вашего ранее привязанного бота.\n\n")
    else:
        bot_line = f"✅ Токен принят — бот @{bot_username}.\n\n"
    return (f"{discount_banner()}{first_purchase_banner(first_pct)}"
            f"{bot_line}Выберите тариф подписки:")


def tier_durations_text(tier_code: str, user_id: int | None = None,
                        first_pct: int = 0) -> str:
    t = config.TIERS[tier_code]
    price_m1 = (db.user_plan_price(user_id, tier_code, "m1") if user_id is not None
                else db.plan_price(tier_code, "m1"))
    return (
        f"{discount_banner()}{first_purchase_banner(first_pct)}"
        f"<b>{t.title}</b> — {price_m1} ₽/мес\n"
        f"{t.features}\n\n"
        "Выберите срок подписки (чем дольше — тем выгоднее):"
    )


def status_text(st: dict, balance: int = 0) -> str:
    # Бонусы здесь не показываем — для них есть отдельная кнопка «🎁 Мои бонусы».
    if not st["exists"] or st["paid_until"] is None:
        return (
            "📊 <b>Ваша подписка</b>\n\n"
            "Активной подписки нет. Нажмите «💳 Оформить / продлить подписку»."
        )
    until = fmt_dt(st["paid_until"])
    if st["active"] and (st["days_left"] is not None and st["days_left"] >= 0):
        return (
            "📊 <b>Ваша подписка</b>\n\n"
            f"Статус: <b>активна ✅</b>\n"
            f"Действует до: <b>{until}</b>\n"
            f"Осталось дней: <b>{max(st['days_left'], 0)}</b>"
        )
    return (
        "📊 <b>Ваша подписка</b>\n\n"
        "Статус: <b>истекла ❌</b>\n"
        f"Действовала до: {until}\n\n"
        "Нажмите «💳 Оформить / продлить подписку», чтобы возобновить."
    )


def invoice_description(plan_title: str) -> str:
    return (
        f"Подписка «{config.PRODUCT_NAME}» — {plan_title}. "
        "Личный бот онлайн-записи: расписание, услуги, напоминания, "
        "база клиентов и финансы."
    )


def bonuses_text(balance: int, ref_link: str = "", ref_count: int = 0,
                 ref_bonus: int = 0) -> str:
    lines = [
        "🎁 <b>Ваши бонусы</b>\n",
        f"Баланс: <b>{balance}</b> бонус(ов)",
        "Курс: <b>1 бонус = 1 ₽</b>\n",
        "Бонусами можно оплатить подписку полностью или частично — "
        "выберите тариф и нажмите «Оплатить бонусами».",
    ]
    if ref_link:
        lines.append(
            "\n👥 <b>Приглашайте мастеров</b>\n"
            f"Приглашённый получает <b>{ref_bonus}</b> бонусов, а вы — "
            "<b>50% от стоимости</b> его первой подписки бонусами.\n"
            f"Приглашено: <b>{ref_count}</b>\n"
            "Ваша ссылка (нажмите, чтобы скопировать):\n"
            f"<code>{ref_link}</code>"
        )
    return "\n".join(lines)


def trial_success(until: datetime) -> str:
    return (
        "🎉 <b>Пробный период активирован!</b>\n\n"
        "Тариф: <b>Тариф 3</b> (все функции)\n"
        f"Бесплатно до: <b>{fmt_dt(until)}</b>\n\n"
        "Ваш бот записи активирован — попробуйте все возможности. "
        "Чтобы продолжить после пробного периода, оформите подписку."
    )


def plan_card(plan_title: str, price_rub: int, days: int, balance: int,
              applied: int = 0, first_pct: int = 0) -> str:
    lines = [f"💳 <b>{config.PRODUCT_NAME} — {plan_title}</b>\n"]
    if first_pct and first_pct > 0:
        lines.append(f"🎁 Скидка −{first_pct}% на первую покупку уже учтена!")
    lines += [
        f"Срок: <b>{days} дней</b>",
        f"Стоимость: <b>{price_rub} ₽</b>",
    ]
    if applied > 0:
        remaining = max(0, price_rub - applied)
        lines.append(f"🎁 Бонусами: <b>−{applied}</b>")
        lines.append(f"💳 К оплате: <b>{remaining} ₽</b>")
    if balance > 0:
        lines.append(f"\n🎁 Бонусов на счету: <b>{balance}</b> (1 бонус = 1 ₽)")
        if applied == 0:
            lines.append("Нажмите «🎁 Списать бонусы», чтобы уменьшить сумму.")
    lines.append("\nЧто входит в подписку — кнопка «ℹ️ Что входит».")
    return "\n".join(lines)


def payment_success(plan_title: str, until: datetime, bonus_used: int = 0) -> str:
    bonus_line = f"Списано бонусов: {bonus_used}\n" if bonus_used else ""
    return (
        "🎉 <b>Оплата прошла!</b>\n\n"
        f"Тариф: {plan_title}\n"
        f"{bonus_line}"
        f"Подписка активна до: <b>{fmt_dt(until)}</b>\n\n"
        "Ваш бот записи активирован. Если он только что добавлен — "
        "он поднимется при ближайшем запуске сервиса."
    )


def bonus_only_success(plan_title: str, until: datetime, bonus_used: int,
                       balance: int) -> str:
    return (
        "🎉 <b>Подписка оформлена бонусами!</b>\n\n"
        f"Тариф: {plan_title}\n"
        f"Списано бонусов: {bonus_used}\n"
        f"Остаток бонусов: {balance}\n"
        f"Подписка активна до: <b>{fmt_dt(until)}</b>\n\n"
        "Ваш бот записи активирован."
    )


def reminder_7d(until: datetime) -> str:
    return (
        "⏳ <b>Подписка заканчивается через неделю</b>\n\n"
        f"Ваш бот записи работает до <b>{fmt_dt(until)}</b>.\n"
        "Чтобы он не отключился, продлите подписку заранее — нажмите "
        "«💳 Оформить / продлить подписку».\n\n"
        "При продлении дни добавятся к текущему сроку."
    )


def reminder_3d(until: datetime) -> str:
    return (
        "⏳ <b>Подписка заканчивается через 3 дня</b>\n\n"
        f"Ваш бот записи работает до <b>{fmt_dt(until)}</b>.\n"
        "Продлите заранее, чтобы он не отключился — нажмите "
        "«💳 Оформить / продлить подписку».\n\n"
        "При продлении дни добавятся к текущему сроку."
    )


def reminder_1d(until: datetime) -> str:
    return (
        "⚠️ <b>Подписка заканчивается завтра</b>\n\n"
        f"Ваш бот записи работает до <b>{fmt_dt(until)}</b>.\n"
        "После этого он приостановится, пока подписка не будет продлена.\n\n"
        "Нажмите «💳 Оформить / продлить подписку», чтобы продлить сейчас."
    )


def winback_text() -> str:
    """Сообщение ушедшим мастерам (подписка истекла). Если активна акция — добавляем её."""
    banner = discount_banner()
    return (
        f"{banner}"
        "👋 <b>Возвращайтесь!</b>\n\n"
        "Ваш бот онлайн-записи сейчас на паузе — подписка закончилась. "
        "Все ваши настройки, услуги и клиенты сохранены: продлите подписку, "
        "и бот снова заработает за пару минут.\n\n"
        "Нажмите «💳 Оформить / продлить подписку», чтобы вернуться."
    )


def admin_new_payment(master_id: int, username: str, plan_title: str,
                      amount: int, currency: str, until: datetime) -> str:
    who = f"@{username}" if username else f"ID {master_id}"
    return (
        "💰 <b>Новая оплата</b>\n\n"
        f"Мастер: {who} (ID {master_id})\n"
        f"Тариф: {plan_title}\n"
        f"Сумма: {amount // 100} {currency}\n"
        f"Подписка до: {fmt_dt(until)}"
    )
