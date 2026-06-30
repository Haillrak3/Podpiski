from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

import config
import db

BTN_SUBSCRIBE = "💳 Оформить / продлить подписку"
# ID кастом-эмодзи для кнопки (поле icon_custom_emoji_id, эмодзи перед текстом).
# Заработает, когда у ВЛАДЕЛЬЦА бота (аккаунт в @BotFather) будет Telegram Premium
# (Bot API 9.4+). Чтобы включить: убрать 💳 из BTN_SUBSCRIBE выше и раскомментировать
# icon_custom_emoji_id=SUBSCRIBE_ICON в main_inline_menu().
SUBSCRIBE_ICON = "5224693974597387612"  # 🥳
BTN_STATUS = "📊 Моя подписка"
BTN_BONUSES = "🎁 Мои бонусы"
BTN_INCLUDED = "ℹ️ Что входит"
BTN_HELP = "❓ Как это работает"
BTN_ABOUT = "👨‍💻 Создатель / связаться"
BTN_ADMIN = "🛠 Админка"

# Контакт создателя для связи по всем вопросам.
CONTACT_USERNAME = "kn0wnasangel"

# Админ-меню
BTN_ADM_GRANT = "🎁 Начислить бонусы"
BTN_ADM_MASTERS = "👥 Мастера"
BTN_ADM_PROMO = "🎟 Промокоды"
BTN_ADM_PRICES = "💰 Цены подписок"
BTN_ADM_INCLUDED = "ℹ️ «Что входит»"
BTN_ADM_CONTENT = "📝 Описания тарифов"
BTN_ADM_DISCOUNT = "🏷 Скидки"
BTN_ADM_PARAMS = "⚙️ Параметры"
BTN_ADM_STATS = "📊 Статистика"
BTN_ADM_BROADCAST = "📢 Рассылка"
BTN_ADM_WINBACK = "♻️ Реактивация"
BTN_ADM_MENUTEXT = "📝 Текст меню"
BTN_ADM_BACK = "⬅️ В меню"


def is_admin(user_id: int) -> bool:
    return config.ADMIN_ID != 0 and user_id == config.ADMIN_ID


def main_inline_menu(show_trial: bool = False) -> InlineKeyboardMarkup:
    """Главное меню как инлайн-кнопки под сообщением (а не нижняя клавиатура)."""
    kb = InlineKeyboardBuilder()
    if show_trial:
        kb.row(InlineKeyboardButton(
            text="🎁 7 дней бесплатно (Тариф 3)", callback_data="menu:trial",
            style="primary",
        ))
    kb.row(InlineKeyboardButton(
        text=BTN_SUBSCRIBE, callback_data="menu:subscribe", style="success",
        # icon_custom_emoji_id=SUBSCRIBE_ICON,  # вкл., когда у владельца бота будет Premium
    ))
    kb.row(
        InlineKeyboardButton(text=BTN_STATUS, callback_data="menu:status"),
        InlineKeyboardButton(text=BTN_BONUSES, callback_data="menu:bonuses"),
    )
    kb.row(
        InlineKeyboardButton(text=BTN_INCLUDED, callback_data="menu:included"),
        InlineKeyboardButton(text=BTN_HELP, callback_data="menu:help"),
    )
    kb.row(InlineKeyboardButton(text=BTN_ABOUT, callback_data="menu:about"))
    return kb.as_markup()


def about_kb() -> InlineKeyboardMarkup:
    """Экран «Создатель / связаться»: кнопка-ссылка на ЛС + возврат в меню."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="✍️ Написать создателю", url=f"https://t.me/{CONTACT_USERNAME}"))
    kb.row(InlineKeyboardButton(text="« В меню", callback_data="menu:home"))
    return kb.as_markup()


def menu_back_kb() -> InlineKeyboardMarkup:
    """Кнопка возврата к главному меню."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="« В меню", callback_data="menu:home"))
    return kb.as_markup()


def bonuses_kb(share_url: str = "") -> InlineKeyboardMarkup:
    """Экран «Мои бонусы»: ввод промокода, поделиться приглашением, назад."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🎟 Ввести промокод", callback_data="menu:promo"))
    if share_url:
        kb.row(InlineKeyboardButton(text="📤 Поделиться приглашением", url=share_url))
    kb.row(InlineKeyboardButton(text="« В меню", callback_data="menu:home"))
    return kb.as_markup()


def consent_kb() -> InlineKeyboardMarkup:
    """Кнопка принятия документов на экране согласия при первом входе."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="✅ ПРИНИМАЮ", callback_data="consent:accept", style="success"))
    return kb.as_markup()


def bottom_kb(admin: bool = False):
    """Нижняя клавиатура: для админа — только «Админка», для остальных убирается."""
    if not admin:
        return ReplyKeyboardRemove()
    kb = ReplyKeyboardBuilder()
    kb.row(KeyboardButton(text=BTN_ADMIN))
    return kb.as_markup(resize_keyboard=True)


def admin_menu() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardBuilder()
    kb.row(KeyboardButton(text=BTN_ADM_GRANT))
    kb.row(KeyboardButton(text=BTN_ADM_MASTERS), KeyboardButton(text=BTN_ADM_PROMO))
    kb.row(KeyboardButton(text=BTN_ADM_PRICES), KeyboardButton(text=BTN_ADM_DISCOUNT))
    kb.row(KeyboardButton(text=BTN_ADM_PARAMS), KeyboardButton(text=BTN_ADM_STATS))
    kb.row(KeyboardButton(text=BTN_ADM_INCLUDED), KeyboardButton(text=BTN_ADM_CONTENT))
    kb.row(KeyboardButton(text=BTN_ADM_BROADCAST), KeyboardButton(text=BTN_ADM_WINBACK))
    kb.row(KeyboardButton(text=BTN_ADM_MENUTEXT))
    kb.row(KeyboardButton(text=BTN_ADM_BACK))
    return kb.as_markup(resize_keyboard=True)


def admin_menutext_kb(custom: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if custom:
        kb.row(InlineKeyboardButton(
            text="🗑 Сбросить к стандартному", callback_data="adm:menutext_reset"))
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="adm:menutext_cancel"))
    return kb.as_markup()


def admin_stats_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:stats_refresh"))
    return kb.as_markup()


def admin_broadcast_confirm_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Отправить всем", callback_data="adm:bc_send", style="success"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="adm:bc_cancel", style="danger"),
    )
    return kb.as_markup()


def admin_broadcast_button_kb() -> InlineKeyboardMarkup:
    """Шаг рассылки: добавить кнопку-ссылку или отправить без неё."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="➡️ Без кнопки", callback_data="adm:bc_nobtn"))
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="adm:bc_cancel", style="danger"))
    return kb.as_markup()


# ───────────────────────── Мастера (админ-карточка) ─────────────────────────

def admin_masters_kb(masters: list[tuple]) -> InlineKeyboardMarkup:
    """Список мастеров: [(master_id, label), ...]."""
    kb = InlineKeyboardBuilder()
    for mid, label in masters:
        kb.row(InlineKeyboardButton(text=label, callback_data=f"adm:m:{mid}"))
    return kb.as_markup()


def admin_master_card_kb(master_id: int, is_active: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="➕ 30 дней", callback_data=f"adm:mext:{master_id}:30"),
        InlineKeyboardButton(text="➕ 90 дней", callback_data=f"adm:mext:{master_id}:90"),
        InlineKeyboardButton(text="➕ 365", callback_data=f"adm:mext:{master_id}:365"),
    )
    kb.row(
        InlineKeyboardButton(text="Тариф 1", callback_data=f"adm:mtier:{master_id}:1"),
        InlineKeyboardButton(text="Тариф 2", callback_data=f"adm:mtier:{master_id}:2"),
        InlineKeyboardButton(text="Тариф 3", callback_data=f"adm:mtier:{master_id}:3"),
    )
    kb.row(InlineKeyboardButton(text="🎁 Начислить бонусы", callback_data=f"adm:mbonus:{master_id}"))
    if is_active:
        kb.row(InlineKeyboardButton(
            text="⛔ Деактивировать", callback_data=f"adm:mtog:{master_id}:0", style="danger"))
    else:
        kb.row(InlineKeyboardButton(
            text="✅ Активировать", callback_data=f"adm:mtog:{master_id}:1", style="success"))
    kb.row(InlineKeyboardButton(text="« К списку", callback_data="adm:mlist"))
    return kb.as_markup()


# ───────────────────────── Промокоды (админ) ─────────────────────────

def admin_promo_list_kb(promos: list[tuple]) -> InlineKeyboardMarkup:
    """promos: [(code, label), ...]."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="➕ Создать промокод", callback_data="adm:promo_new"))
    for code, label in promos:
        kb.row(InlineKeyboardButton(text=label, callback_data=f"adm:promo_v:{code}"))
    return kb.as_markup()


def admin_promo_card_kb(code: str, active: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if active:
        kb.row(InlineKeyboardButton(
            text="⏸ Отключить", callback_data=f"adm:promo_tog:{code}:0", style="danger"))
    else:
        kb.row(InlineKeyboardButton(
            text="▶️ Включить", callback_data=f"adm:promo_tog:{code}:1", style="success"))
    kb.row(InlineKeyboardButton(text="🗑 Удалить", callback_data=f"adm:promo_del:{code}", style="danger"))
    kb.row(InlineKeyboardButton(text="« К списку", callback_data="adm:promo_list"))
    return kb.as_markup()


# ───────────────────────── Параметры / реактивация ─────────────────────────

def admin_params_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="✏️ Скидка на первую покупку", callback_data="adm:param:first"))
    kb.row(InlineKeyboardButton(
        text="✏️ Бонус приглашённому", callback_data="adm:param:ref"))
    return kb.as_markup()


def admin_winback_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Отправить ушедшим", callback_data="adm:wb_send", style="success"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="adm:wb_cancel", style="danger"),
    )
    return kb.as_markup()


def content_slots_kb(slots: list[tuple]) -> InlineKeyboardMarkup:
    """Список экранов для редактирования. slots: [(slot_id, title, has_custom), ...]."""
    kb = InlineKeyboardBuilder()
    for slot_id, title, has_custom in slots:
        mark = "✅ " if has_custom else "▫️ "
        kb.row(InlineKeyboardButton(text=f"{mark}{title}", callback_data=f"cset:pick:{slot_id}"))
    return kb.as_markup()


def content_slot_kb(slot_id: str, has_custom: bool) -> InlineKeyboardMarkup:
    """Действия для одного экрана: настроить / предпросмотр / сбросить / назад."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="✏️ Настроить (текст/фото/видео)", callback_data=f"cset:edit:{slot_id}"))
    if has_custom:
        kb.row(InlineKeyboardButton(text="👁 Предпросмотр", callback_data=f"cset:preview:{slot_id}"))
        kb.row(InlineKeyboardButton(text="🗑 Сбросить к стандартному", callback_data=f"cset:clear:{slot_id}"))
    kb.row(InlineKeyboardButton(text="« К списку экранов", callback_data="cset:menu"))
    return kb.as_markup()


def content_collect_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✅ Готово", callback_data="cset:done"))
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="cset:cancel"))
    return kb.as_markup()


def admin_grant_confirm_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Начислить", callback_data="adm:grant_ok"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="adm:grant_no"),
    )
    return kb.as_markup()


def admin_discount_kb(active: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✏️ Задать скидку", callback_data="adm:disc_set"))
    if active:
        kb.row(InlineKeyboardButton(text="🗑 Убрать скидку", callback_data="adm:disc_clear"))
    return kb.as_markup()


def admin_prices_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for t in config.TIERS.values():
        kb.row(InlineKeyboardButton(
            text=f"✏️ {t.title} — {db.tier_monthly(t.code)} ₽/мес",
            callback_data=f"adm:price:{t.code}",
        ))
    return kb.as_markup()


def admin_included_kb(has_custom: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text="✏️ Настроить (текст/фото/видео)", callback_data="adm:inc_set"))
    if has_custom:
        kb.row(InlineKeyboardButton(text="👁 Предпросмотр", callback_data="adm:inc_preview"))
        kb.row(InlineKeyboardButton(text="🗑 Сбросить к стандартному", callback_data="adm:inc_clear"))
    return kb.as_markup()


def admin_collect_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✅ Готово", callback_data="adm:inc_done"))
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="adm:inc_cancel"))
    return kb.as_markup()


def tiers_kb(user_id: int | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for t in config.TIERS.values():
        # Цена за 1 месяц с учётом скидок (включая скидку на первую покупку).
        price = (db.user_plan_price(user_id, t.code, "m1") if user_id is not None
                 else db.plan_price(t.code, "m1"))
        kb.row(InlineKeyboardButton(
            text=f"{t.title} — от {price} ₽/мес",
            callback_data=f"tier:{t.code}",
        ))
    kb.row(InlineKeyboardButton(text="ℹ️ Что входит", callback_data="sub:included"))
    kb.row(InlineKeyboardButton(text="🔄 Сменить бота", callback_data="sub:newtoken"))
    kb.row(InlineKeyboardButton(text="« В меню", callback_data="sub:cancel"))
    return kb.as_markup()


def durations_kb(tier_code: str, user_id: int | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for d in config.DURATIONS.values():
        price = (db.user_plan_price(user_id, tier_code, d.code) if user_id is not None
                 else db.plan_price(tier_code, d.code))
        months = int(d.code[1:])
        saved = max(0, db.tier_monthly(tier_code) * months - price)
        label = f"{d.title} — {price} ₽"
        if saved > 0:
            label += f" (экономия {saved} ₽)"
        kb.row(InlineKeyboardButton(
            text=label,
            callback_data=f"dur:{tier_code}:{d.code}",
        ))
    kb.row(InlineKeyboardButton(text="« Тарифы", callback_data="sub:plans"))
    kb.row(InlineKeyboardButton(text="« В меню", callback_data="sub:cancel"))
    return kb.as_markup()


def plan_card_kb(plan, balance: int, applied: int = 0) -> InlineKeyboardMarkup:
    """Карточка (тариф+срок): переключатель бонусов и кнопка оплаты на остаток."""
    kb = InlineKeyboardBuilder()
    remaining = max(0, plan.price_rub - applied)
    # Переключатель списания бонусов.
    if applied > 0:
        kb.row(InlineKeyboardButton(
            text="↩️ Не списывать бонусы", callback_data=f"pay:bonusoff:{plan.code}"))
    elif balance > 0:
        maxb = db.bonus_apply_amount(balance, plan.price_rub)
        if maxb > 0:
            kb.row(InlineKeyboardButton(
                text=f"🎁 Списать {maxb} бонусов", callback_data=f"pay:bonuson:{plan.code}"))
    # Кнопка оплаты с актуальной суммой.
    pay_label = "✅ Оформить бонусами" if remaining <= 0 else f"💳 Оплатить {remaining} ₽"
    kb.row(InlineKeyboardButton(text=pay_label, callback_data=f"pay:go:{plan.code}"))
    kb.row(
        InlineKeyboardButton(text="ℹ️ Что входит", callback_data="sub:included"),
        InlineKeyboardButton(text="« Сроки", callback_data=f"sub:durs:{plan.tier_code}"),
    )
    return kb.as_markup()


def plan_back_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="« К тарифам", callback_data="sub:plans"))
    return kb.as_markup()


def cancel_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="« В меню", callback_data="sub:cancel"))
    return kb.as_markup()
