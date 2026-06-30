import asyncio
import re

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message,
)

import config
import content
import db
import keyboards as kb
import texts
from states import (
    AdminBroadcast, AdminContent, AdminDiscount, AdminGrant, AdminIncluded,
    AdminMaster, AdminMenuText, AdminParam, AdminPrice, AdminPromo,
)

PROMO_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{2,32}$")

router = Router()
# Все хэндлеры этого роутера — только для администратора сервиса.
router.message.filter(F.from_user.id == config.ADMIN_ID)
router.callback_query.filter(F.from_user.id == config.ADMIN_ID)


# ───────────────────────── Вход в админку ─────────────────────────

@router.message(Command("admin"))
@router.message(F.text == kb.BTN_ADMIN)
async def admin_entry(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🛠 <b>Админка</b>\nВыберите раздел:",
        reply_markup=kb.admin_menu(),
    )


@router.message(F.text == kb.BTN_ADM_BACK)
async def admin_back(message: Message, state: FSMContext):
    await state.clear()
    # Возвращаем нижнюю клавиатуру к одной кнопке «Админка» и показываем инлайн-меню.
    await message.answer("Главное меню.", reply_markup=kb.bottom_kb(admin=True))
    await message.answer(texts.menu_prompt(), reply_markup=kb.main_inline_menu())


@router.message(F.text == kb.BTN_ADM_STATS)
async def stats_btn(message: Message, state: FSMContext):
    await state.clear()
    await _send_stats(message)


# ───────────────────────── Начисление бонусов ─────────────────────────

@router.message(F.text == kb.BTN_ADM_GRANT)
async def grant_ask(message: Message, state: FSMContext):
    await state.set_state(AdminGrant.data)
    await message.answer(
        "🎁 <b>Начисление бонусов</b>\n\n"
        "Пришлите <b>@username</b> или <b>ID</b> пользователя и <b>сумму</b> через пробел.\n"
        "Например: <code>@ivan 500</code> или <code>707876113 500</code>\n"
        "Отрицательная сумма — списать (например <code>@ivan -100</code>).\n\n"
        "⚠️ По @username получится, только если пользователь уже писал боту "
        "(нажимал /start). Иначе используйте числовой ID из уведомления об оплате."
    )


async def _grant_show_confirm(message: Message, state: FSMContext,
                             uid: int, amount: int) -> None:
    u = db.get_bot_user(uid)
    name = (u["name"] if u and u["name"] else "—")
    uname = f"@{u['username']}" if u and u["username"] else "—"
    await state.update_data(grant_uid=uid, grant_amount=amount)
    await state.set_state(AdminGrant.confirm)
    await message.answer(
        "Проверьте получателя:\n\n"
        f"👤 Имя: <b>{name}</b>\n"
        f"🔗 Username: {uname}\n"
        f"🆔 ID: <code>{uid}</code>\n"
        f"🎁 Текущий баланс: <b>{db.get_balance(uid)}</b>\n\n"
        f"Изменить баланс на <b>{amount:+d}</b>?",
        reply_markup=kb.admin_grant_confirm_kb(),
    )


@router.message(AdminGrant.data, F.text)
async def grant_save(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    prefill = data.get("grant_prefill_uid")
    parts = message.text.split()
    # Из карточки мастера получатель уже выбран — ждём только сумму.
    if prefill:
        if len(parts) != 1 or not parts[0].lstrip("-").isdigit():
            await message.answer("Введите сумму бонусов (можно отрицательную):")
            return
        amount = int(parts[0])
        if amount == 0:
            await message.answer("Сумма не может быть 0.")
            return
        await _grant_show_confirm(message, state, int(prefill), amount)
        return

    if len(parts) != 2 or not parts[1].lstrip("-").isdigit():
        await message.answer(
            "Формат: <code>&lt;@username или ID&gt; &lt;сумма&gt;</code>. Попробуйте ещё раз:"
        )
        return
    target, amount = parts[0], int(parts[1])
    if amount == 0:
        await message.answer("Сумма не может быть 0.")
        return

    # Определяем пользователя: по числовому ID или по @username.
    if target.startswith("@") or not target.lstrip("-").isdigit():
        uid = db.find_user_by_username(target)
        if uid is None:
            await message.answer(
                f"Пользователь {target} не найден. Он должен сначала запустить "
                "бота (/start) — после этого начисление по @username сработает. "
                "Либо начислите по числовому ID."
            )
            return
    else:
        uid = int(target)

    await _grant_show_confirm(message, state, uid, amount)


@router.callback_query(AdminGrant.confirm, F.data == "adm:grant_ok")
async def grant_confirm(cb: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    uid = data.get("grant_uid")
    amount = int(data.get("grant_amount", 0) or 0)
    await state.clear()
    if not uid or amount == 0:
        await cb.message.edit_text("Данные истекли, начните заново.")
        await cb.answer()
        return
    new_balance = db.change_bonus(uid, amount, "Начисление администратором")
    await cb.message.edit_text(
        f"🎁 Готово. Баланс пользователя <b>{uid}</b> изменён на {amount:+d}.\n"
        f"Текущий баланс: <b>{new_balance}</b>."
    )
    await cb.message.answer("Главное меню админа.", reply_markup=kb.admin_menu())
    await cb.answer("Готово")
    if amount > 0:
        try:
            await bot.send_message(
                uid,
                f"🎁 Вам начислено <b>{amount}</b> бонус(ов)! "
                f"Баланс: {new_balance}. 1 бонус = 1 ₽, ими можно оплатить подписку.",
            )
        except Exception:
            pass


@router.callback_query(AdminGrant.confirm, F.data == "adm:grant_no")
async def grant_decline(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("Начисление отменено.")
    await cb.message.answer("Главное меню админа.", reply_markup=kb.admin_menu())
    await cb.answer()


# ───────────────────────── Цены подписок ─────────────────────────

def _prices_text() -> str:
    lines = ["💰 <b>Цены подписок</b>\n", "Месячная цена по тарифам:"]
    for t in config.TIERS.values():
        m = db.tier_monthly(t.code)
        lines.append(
            f"• <b>{t.title}</b>: {m} ₽/мес "
            f"(3 мес {db.plan_price(t.code, 'm3')} ₽, 12 мес {db.plan_price(t.code, 'm12')} ₽)"
        )
    lines.append("\nНажмите тариф, чтобы изменить месячную цену:")
    return "\n".join(lines)


@router.message(F.text == kb.BTN_ADM_PRICES)
async def prices_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(_prices_text(), reply_markup=kb.admin_prices_kb())


@router.callback_query(F.data.startswith("adm:price:"))
async def price_ask(cb: CallbackQuery, state: FSMContext):
    tier_code = cb.data.split(":", 2)[2]
    if tier_code not in config.TIERS:
        await cb.answer("Тариф не найден", show_alert=True)
        return
    await state.set_state(AdminPrice.value)
    await state.update_data(tier_code=tier_code)
    t = config.TIERS[tier_code]
    await cb.message.edit_text(
        f"Введите новую <b>месячную</b> цену для «{t.title}» в рублях "
        f"(текущая {db.tier_monthly(tier_code)}):"
    )
    await cb.answer()


@router.message(AdminPrice.value, F.text)
async def price_save(message: Message, state: FSMContext):
    value = message.text.strip()
    if not value.isdigit() or int(value) <= 0:
        await message.answer("Нужно положительное число. Введите цену:")
        return
    data = await state.get_data()
    tier_code = data.get("tier_code")
    await state.clear()
    if tier_code not in config.TIERS:
        await message.answer("Тариф не найден.")
        return
    db.set_tier_monthly(tier_code, int(value))
    await message.answer("✅ Цена обновлена.")
    await message.answer(_prices_text(), reply_markup=kb.admin_prices_kb())


# ───────────────────────── Скидки ─────────────────────────

def _discount_text() -> str:
    if db.discount_active():
        return (
            "🏷 <b>Скидки</b>\n\n"
            f"Активна: <b>−{db.discount_percent()}%</b> на все тарифы\n"
            f"Действует до: <b>{texts.fmt_dt(db.discount_until())}</b>\n\n"
            "Скидка применяется ко всем тарифам и срокам автоматически."
        )
    return (
        "🏷 <b>Скидки</b>\n\n"
        "Сейчас активной скидки нет.\n"
        "Можно задать скидку в % на все тарифы на определённое число дней."
    )


@router.message(F.text == kb.BTN_ADM_DISCOUNT)
async def discount_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        _discount_text(),
        reply_markup=kb.admin_discount_kb(db.discount_active()),
    )


@router.callback_query(F.data == "adm:disc_set")
async def discount_set(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AdminDiscount.days)
    await cb.message.edit_text(
        "🏷 <b>Новая скидка</b>\n\n"
        "На сколько <b>дней</b> установить скидку? Введите число от 1 до 365:"
    )
    await cb.answer()


@router.message(AdminDiscount.days, F.text)
async def discount_days(message: Message, state: FSMContext):
    value = message.text.strip()
    if not value.isdigit() or not (1 <= int(value) <= 365):
        await message.answer("Нужно число от 1 до 365. Сколько дней действует скидка?")
        return
    await state.update_data(disc_days=int(value))
    await state.set_state(AdminDiscount.percent)
    await message.answer("Размер скидки в процентах? Введите число от 1 до 99:")


@router.message(AdminDiscount.percent, F.text)
async def discount_percent_save(message: Message, state: FSMContext):
    value = message.text.strip().rstrip("%").strip()
    if not value.isdigit() or not (1 <= int(value) <= 99):
        await message.answer("Нужно число от 1 до 99. Размер скидки в %?")
        return
    data = await state.get_data()
    days = data.get("disc_days", 0)
    await state.clear()
    until = db.set_discount(int(value), days)
    await message.answer(
        f"✅ Скидка <b>−{int(value)}%</b> на все тарифы установлена "
        f"на {days} дн. (до {texts.fmt_dt(until)}).",
        reply_markup=kb.admin_menu(),
    )


@router.callback_query(F.data == "adm:disc_clear")
async def discount_clear(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    db.clear_discount()
    await cb.answer("Скидка убрана")
    await cb.message.edit_text(
        _discount_text(), reply_markup=kb.admin_discount_kb(False))


# ───────────────────────── Настройка «Что входит» ─────────────────────────

def _included_text() -> str:
    items = db.included_items()
    if items:
        parts = ", ".join(content.item_label(i) for i in items)
        return (
            "ℹ️ <b>«Что входит»</b>\n\n"
            f"Настроен свой контент: <b>{len(items)}</b> вложений ({parts}).\n"
            "Клиенты увидят именно его."
        )
    return (
        "ℹ️ <b>«Что входит»</b>\n\n"
        "Сейчас показывается стандартное описание тарифов.\n"
        "Можно задать свой контент: текст, фото, видео (или всё вместе)."
    )


@router.message(F.text == kb.BTN_ADM_INCLUDED)
async def included_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        _included_text(),
        reply_markup=kb.admin_included_kb(bool(db.included_items())),
    )


@router.callback_query(F.data == "adm:inc_set")
async def included_set(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AdminIncluded.collect)
    await state.update_data(inc_items=[])
    await cb.message.edit_text(
        "Пришлите содержимое «Что входит»: текст, фото, видео — можно несколько "
        "сообщений подряд. Когда закончите — нажмите «Готово».",
        reply_markup=kb.admin_collect_kb(),
    )
    await cb.answer()


@router.callback_query(AdminIncluded.collect, F.data == "adm:inc_done")
async def included_done(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    items = data.get("inc_items", [])
    if not items:
        await cb.answer("Сначала пришлите хотя бы одно сообщение", show_alert=True)
        return
    db.set_included_items(items)
    await state.clear()
    await cb.message.edit_text("✅ «Что входит» сохранено.")
    await cb.message.answer(
        _included_text(), reply_markup=kb.admin_included_kb(True))
    await cb.answer()


@router.callback_query(F.data == "adm:inc_cancel")
async def included_cancel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("Настройка отменена.")
    await cb.message.answer(
        _included_text(), reply_markup=kb.admin_included_kb(bool(db.included_items())))
    await cb.answer()


@router.callback_query(F.data == "adm:inc_clear")
async def included_clear(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    db.set_included_items([])
    await cb.answer("Сброшено")
    await cb.message.edit_text(
        _included_text(), reply_markup=kb.admin_included_kb(False))


@router.callback_query(F.data == "adm:inc_preview")
async def included_preview(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    items = db.included_items()
    if items:
        await content.send_items(bot, cb.message.chat.id, items)
    else:
        await cb.message.answer(texts.what_included())


@router.message(AdminIncluded.collect)
async def included_collect(message: Message, state: FSMContext):
    item = content.extract_item(message)
    if item is None:
        await message.answer("Пришлите текст, фото или видео.")
        return
    data = await state.get_data()
    items = data.get("inc_items", [])
    items.append(item)
    await state.update_data(inc_items=items)
    await message.answer(
        f"Добавлено: {content.item_label(item)} (всего {len(items)}).\n"
        "Пришлите ещё или нажмите «Готово».",
        reply_markup=kb.admin_collect_kb(),
    )


# ───────────────────────── Описания экранов выбора тарифа ─────────────────────────

def _content_slots() -> dict[str, tuple[str, str]]:
    """slot_id → (ключ настройки, заголовок). Общий экран + по одному на каждый тариф."""
    slots = {"tiers": ("content_tiers", "Экран выбора тарифа")}
    for code, t in config.TIERS.items():
        slots[f"t{code}"] = (f"content_tier_{code}", t.title)
    return slots


def _slot_list_text() -> str:
    return (
        "📝 <b>Описания экранов выбора тарифа</b>\n\n"
        "Можно задать свой текст и/или фото/видео для экранов:\n"
        "• <b>Экран выбора тарифа</b> — общий, где клиент выбирает Тариф 1/2/3.\n"
        "• <b>Тариф 1/2/3</b> — описание тарифа (показывается перед выбором срока).\n\n"
        "✅ — задан свой контент, ▫️ — стандартный текст.\nВыберите экран:"
    )


def _slots_with_state() -> list[tuple]:
    return [(sid, title, bool(db.get_content(key)))
            for sid, (key, title) in _content_slots().items()]


def _slot_status_text(slot_id: str) -> str:
    key, title = _content_slots()[slot_id]
    items = db.get_content(key)
    if items:
        parts = ", ".join(content.item_label(i) for i in items)
        return (f"📝 <b>{title}</b>\n\nЗадан свой контент: <b>{len(items)}</b> вложений ({parts}).\n"
                "Клиенты увидят именно его.")
    return (f"📝 <b>{title}</b>\n\nСейчас показывается стандартный текст.\n"
            "Можно задать свой: текст, фото, видео (или всё вместе).")


@router.message(F.text == kb.BTN_ADM_CONTENT)
async def content_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(_slot_list_text(), reply_markup=kb.content_slots_kb(_slots_with_state()))


@router.callback_query(F.data == "cset:menu")
async def content_back_to_list(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text(_slot_list_text(), reply_markup=kb.content_slots_kb(_slots_with_state()))
    await cb.answer()


@router.callback_query(F.data.startswith("cset:pick:"))
async def content_pick(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    slot_id = cb.data.split(":", 2)[2]
    if slot_id not in _content_slots():
        await cb.answer("Экран не найден", show_alert=True)
        return
    key, _ = _content_slots()[slot_id]
    await cb.message.edit_text(
        _slot_status_text(slot_id), reply_markup=kb.content_slot_kb(slot_id, bool(db.get_content(key))))
    await cb.answer()


@router.callback_query(F.data.startswith("cset:edit:"))
async def content_edit(cb: CallbackQuery, state: FSMContext):
    slot_id = cb.data.split(":", 2)[2]
    if slot_id not in _content_slots():
        await cb.answer("Экран не найден", show_alert=True)
        return
    await state.set_state(AdminContent.collect)
    await state.update_data(content_slot=slot_id, content_items=[])
    await cb.message.edit_text(
        "Пришлите содержимое экрана: текст, фото, видео — можно несколько сообщений подряд. "
        "Когда закончите — нажмите «Готово».",
        reply_markup=kb.content_collect_kb(),
    )
    await cb.answer()


@router.callback_query(AdminContent.collect, F.data == "cset:done")
async def content_done(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    slot_id = data.get("content_slot")
    items = data.get("content_items", [])
    if slot_id not in _content_slots():
        await state.clear()
        await cb.answer("Экран не найден", show_alert=True)
        return
    if not items:
        await cb.answer("Сначала пришлите хотя бы одно сообщение", show_alert=True)
        return
    key, _ = _content_slots()[slot_id]
    db.set_content(key, items)
    await state.clear()
    await cb.message.edit_text("✅ Сохранено.")
    await cb.message.answer(_slot_status_text(slot_id), reply_markup=kb.content_slot_kb(slot_id, True))
    await cb.answer()


@router.callback_query(AdminContent.collect, F.data == "cset:cancel")
async def content_cancel(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    slot_id = data.get("content_slot")
    await state.clear()
    await cb.message.edit_text("Настройка отменена.")
    if slot_id in _content_slots():
        key, _ = _content_slots()[slot_id]
        await cb.message.answer(
            _slot_status_text(slot_id), reply_markup=kb.content_slot_kb(slot_id, bool(db.get_content(key))))
    await cb.answer()


@router.callback_query(F.data.startswith("cset:clear:"))
async def content_clear(cb: CallbackQuery, state: FSMContext):
    slot_id = cb.data.split(":", 2)[2]
    if slot_id not in _content_slots():
        await cb.answer("Экран не найден", show_alert=True)
        return
    key, _ = _content_slots()[slot_id]
    db.set_content(key, [])
    await cb.answer("Сброшено")
    await cb.message.edit_text(_slot_status_text(slot_id), reply_markup=kb.content_slot_kb(slot_id, False))


@router.callback_query(F.data.startswith("cset:preview:"))
async def content_preview(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    slot_id = cb.data.split(":", 2)[2]
    if slot_id not in _content_slots():
        return
    key, _ = _content_slots()[slot_id]
    items = db.get_content(key)
    if items:
        await content.send_items(bot, cb.message.chat.id, items)


@router.message(AdminContent.collect)
async def content_collect(message: Message, state: FSMContext):
    item = content.extract_item(message)
    if item is None:
        await message.answer("Пришлите текст, фото или видео.")
        return
    data = await state.get_data()
    items = data.get("content_items", [])
    items.append(item)
    await state.update_data(content_items=items)
    await message.answer(
        f"Добавлено: {content.item_label(item)} (всего {len(items)}).\n"
        "Пришлите ещё или нажмите «Готово».",
        reply_markup=kb.content_collect_kb(),
    )


# ───────────────────────── Текст главного меню ─────────────────────────

@router.message(F.text == kb.BTN_ADM_MENUTEXT)
async def menutext_menu(message: Message, state: FSMContext):
    await state.set_state(AdminMenuText.value)
    custom = bool(db.get_setting("menu_prompt"))
    await message.answer(
        "📝 <b>Текст меню</b>\n\n"
        "Это подпись над главным меню (что вы продаёте). Можно использовать "
        "HTML: <b>жирный</b>, <i>курсив</i>, эмодзи.\n\n"
        "<b>Сейчас показывается так:</b>",
    )
    await message.answer(texts.menu_prompt())
    await message.answer(
        "Пришлите новый текст одним сообщением:",
        reply_markup=kb.admin_menutext_kb(custom),
    )


@router.callback_query(AdminMenuText.value, F.data == "adm:menutext_reset")
async def menutext_reset(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    db.set_setting("menu_prompt", "")  # пусто → используется стандартный текст
    await cb.message.edit_text("🗑 Возвращён стандартный текст меню.")
    await cb.message.answer(texts.menu_prompt(), reply_markup=kb.admin_menu())
    await cb.answer("Сброшено")


@router.callback_query(AdminMenuText.value, F.data == "adm:menutext_cancel")
async def menutext_cancel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("Изменение отменено.")
    await cb.message.answer("Главное меню админа.", reply_markup=kb.admin_menu())
    await cb.answer()


@router.message(AdminMenuText.value, F.text)
async def menutext_save(message: Message, state: FSMContext):
    db.set_setting("menu_prompt", message.html_text)
    await state.clear()
    await message.answer("✅ Текст меню обновлён. Вот как он будет выглядеть:")
    await message.answer(texts.menu_prompt(), reply_markup=kb.admin_menu())


def _stats_text() -> str:
    s = db.payments_stats()
    by_tier = db.active_by_tier()
    cur = config.CURRENCY
    n = db.now()
    tiers = " · ".join(f"Т{t}: {by_tier.get(t, 0)}" for t in (1, 2, 3))
    issued = db.trials_issued()
    conv = db.trials_converted()
    conv_pct = f"{round(conv * 100 / issued)}%" if issued else "—"
    lines = [
        "📊 <b>Статистика сервиса</b>\n",
        "💰 <b>Деньги</b>",
        f"Сегодня: <b>{db.revenue_for_prefix(n.strftime('%Y-%m-%d'))} {cur}</b>",
        f"Этот месяц: <b>{db.revenue_for_prefix(n.strftime('%Y-%m'))} {cur}</b>",
        f"Всего: <b>{s['revenue'] // 100} {cur}</b>",
        f"MRR: <b>{db.mrr()} {cur}</b> · ARPU: <b>{db.arpu()} {cur}</b>",
        "",
        "👥 <b>Мастера</b>",
        f"Всего: <b>{s['masters']}</b> · активных: <b>{s['active']}</b> ({tiers})",
        f"Истекают за 7 дней: <b>{db.expiring_count(7)}</b>",
        f"Неактивных (истёкших): <b>{db.inactive_count()}</b>",
        "",
        "🎁 <b>Триал и рефералы</b>",
        f"Триалов выдано: <b>{issued}</b> · стали платными: <b>{conv}</b> ({conv_pct})",
        f"Бонусов на счетах: <b>{db.total_bonus_balance()}</b>",
        f"Приглашённых: <b>{db.referred_total()}</b>",
        f"Оплат всего: <b>{s['payments']}</b>",
    ]
    ps = db.promo_stats()
    if ps["codes"]:
        p_conv = db.promo_converted()
        p_conv_pct = (f"{round(p_conv * 100 / ps['redemptions'])}%"
                      if ps["redemptions"] else "—")
        lines += [
            "",
            "🎟 <b>Промокоды</b>",
            f"Кодов: <b>{ps['codes']}</b> (активных: <b>{ps['active']}</b>)",
            f"Активаций: <b>{ps['redemptions']}</b> · стали платными: "
            f"<b>{p_conv}</b> ({p_conv_pct})",
            f"Начислено бонусов: <b>{ps['bonus_granted']}</b>",
        ]
        usage = db.promo_usage(5)
        if usage:
            lines.append("Топ кодов: " + " · ".join(
                f"{code} ({used}×{bonus}🎁)" for code, used, bonus in usage))
    months = db.revenue_by_month(6)
    if months:
        lines.append("\n📈 <b>Выручка по месяцам</b>")
        for m, rev in months:
            lines.append(f"• {m}: {rev} {cur}")
    return "\n".join(lines)


async def _send_stats(message: Message) -> None:
    await message.answer(_stats_text(), reply_markup=kb.admin_stats_kb())


@router.callback_query(F.data == "adm:stats_refresh")
async def stats_refresh(cb: CallbackQuery):
    try:
        await cb.message.edit_text(_stats_text(), reply_markup=kb.admin_stats_kb())
    except Exception:
        pass  # «message is not modified», если данные не изменились
    await cb.answer("Обновлено")


# ───────────────────────── Рассылка мастерам ─────────────────────────

@router.message(F.text == kb.BTN_ADM_BROADCAST)
async def broadcast_ask(message: Message, state: FSMContext):
    await state.set_state(AdminBroadcast.content)
    await message.answer(
        "📢 <b>Рассылка</b>\n\n"
        "Пришлите сообщение, которое получат все пользователи бота: "
        "<b>текст</b> (можно с HTML-разметкой) или <b>фото</b> с подписью.\n"
        "Затем можно добавить кнопку-ссылку и подтвердить отправку."
    )


@router.message(AdminBroadcast.content)
async def broadcast_collect(message: Message, state: FSMContext):
    if message.photo:
        await state.update_data(bc_kind="photo", bc_file_id=message.photo[-1].file_id,
                                bc_text=message.html_text or "")
    elif message.text:
        await state.update_data(bc_kind="text", bc_file_id="", bc_text=message.html_text)
    else:
        await message.answer("Пришлите текст или фото с подписью.")
        return
    await state.set_state(AdminBroadcast.button)
    await message.answer(
        "Добавить кнопку-ссылку под сообщением? Пришлите её в формате "
        "<code>Текст кнопки | https://ссылка</code>\n"
        "или нажмите «Без кнопки».",
        reply_markup=kb.admin_broadcast_button_kb(),
    )


async def _broadcast_preview(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    await state.set_state(AdminBroadcast.confirm)
    recipients = len(db.all_bot_user_ids())
    await message.answer(f"Предпросмотр (получателей: <b>{recipients}</b>):")
    await _broadcast_send_one(bot, message.chat.id, data)
    await message.answer("Отправить эту рассылку?", reply_markup=kb.admin_broadcast_confirm_kb())


@router.message(AdminBroadcast.button, F.text)
async def broadcast_button(message: Message, state: FSMContext, bot: Bot):
    parts = message.text.split("|", 1)
    if len(parts) != 2 or not parts[1].strip().startswith("http"):
        await message.answer(
            "Формат: <code>Текст кнопки | https://ссылка</code>. Попробуйте ещё раз "
            "или нажмите «Без кнопки».",
            reply_markup=kb.admin_broadcast_button_kb(),
        )
        return
    await state.update_data(bc_btn_text=parts[0].strip(), bc_btn_url=parts[1].strip())
    await _broadcast_preview(message, state, bot)


@router.callback_query(AdminBroadcast.button, F.data == "adm:bc_nobtn")
async def broadcast_nobtn(cb: CallbackQuery, state: FSMContext, bot: Bot):
    await state.update_data(bc_btn_text="", bc_btn_url="")
    await cb.message.edit_text("Кнопка не добавлена.")
    await _broadcast_preview(cb.message, state, bot)
    await cb.answer()


def _broadcast_markup(data: dict) -> InlineKeyboardMarkup | None:
    url = data.get("bc_btn_url")
    text = data.get("bc_btn_text")
    if url and text:
        return InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=text, url=url)]])
    return None


async def _broadcast_send_one(bot: Bot, chat_id: int, data: dict) -> None:
    markup = _broadcast_markup(data)
    text = data.get("bc_text", "")
    if data.get("bc_kind") == "photo" and data.get("bc_file_id"):
        await bot.send_photo(chat_id, data["bc_file_id"], caption=text or None,
                             reply_markup=markup)
    else:
        await bot.send_message(chat_id, text, reply_markup=markup)


@router.callback_query(AdminBroadcast.confirm, F.data == "adm:bc_cancel")
@router.callback_query(AdminBroadcast.button, F.data == "adm:bc_cancel")
async def broadcast_cancel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.answer("Рассылка отменена.", reply_markup=kb.admin_menu())
    await cb.answer()


@router.callback_query(AdminBroadcast.confirm, F.data == "adm:bc_send")
async def broadcast_send(cb: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    if not data.get("bc_text") and not data.get("bc_file_id"):
        await cb.answer("Пусто", show_alert=True)
        return
    await cb.message.answer("📢 Рассылка запущена…")
    await cb.answer()
    ok = fail = 0
    for uid in db.all_bot_user_ids():
        try:
            await _broadcast_send_one(bot, uid, data)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)  # бережём лимиты Telegram
    await cb.message.answer(
        f"✅ Рассылка завершена.\nДоставлено: <b>{ok}</b>, не доставлено: <b>{fail}</b>.",
        reply_markup=kb.admin_menu(),
    )


# ───────────────────────── Мастера (карточка управления) ─────────────────────────

def _master_card_text(master_id: int) -> str:
    m = db.get_master(master_id)
    if not m:
        return ""
    st = db.subscription_status(master_id)
    u = db.get_bot_user(master_id)
    uname = f"@{u['username']}" if u and u["username"] else "—"
    try:
        tier = int(m["tier"] or 1)
    except (KeyError, IndexError, TypeError, ValueError):
        tier = 1
    if st["paid_until"]:
        until = texts.fmt_dt(st["paid_until"])
        sub = f"активна до {until}" if st["active"] else f"истекла ({until})"
    else:
        sub = "без срока"
    status = "✅ активен" if m["is_active"] else "❌ отключён"
    return (
        f"👤 <b>Мастер</b> {uname}\n"
        f"🆔 ID: <code>{master_id}</code>\n"
        f"🤖 bot_id: <code>{m['bot_id']}</code>\n"
        f"📦 Тариф: <b>{tier}</b>\n"
        f"📊 Подписка: {sub}\n"
        f"🔌 Статус бота: {status}\n"
        f"🎁 Баланс бонусов: <b>{db.get_balance(master_id)}</b>"
    )


def _masters_list_items() -> list[tuple]:
    items = []
    for m in db.all_masters()[:20]:
        mark = "✅" if m["is_active"] else "❌"
        u = db.get_bot_user(m["master_id"])
        label = f"@{u['username']}" if u and u["username"] else f"ID {m['master_id']}"
        items.append((m["master_id"], f"{mark} {label}"))
    return items


async def _show_master_card(target, master_id: int, edit: bool) -> None:
    m = db.get_master(master_id)
    markup = kb.admin_master_card_kb(master_id, bool(m["is_active"]))
    text = _master_card_text(master_id)
    if edit:
        await target.edit_text(text, reply_markup=markup)
    else:
        await target.answer(text, reply_markup=markup)


@router.message(F.text == kb.BTN_ADM_MASTERS)
async def masters_menu(message: Message, state: FSMContext):
    await state.set_state(AdminMaster.find)
    items = _masters_list_items()
    await message.answer(
        "👥 <b>Мастера</b>\n\nВыберите мастера из списка ниже или пришлите "
        "<b>@username</b> либо <b>ID</b> для поиска.",
        reply_markup=kb.admin_masters_kb(items) if items else None,
    )


@router.message(AdminMaster.find, F.text)
async def masters_find(message: Message, state: FSMContext):
    q = message.text.strip()
    uid = int(q) if q.lstrip("-").isdigit() else db.find_user_by_username(q)
    if uid is None or db.get_master(uid) is None:
        await message.answer(
            "Мастер не найден. Пришлите корректный @username или ID, либо выберите из списка."
        )
        return
    await state.clear()
    await _show_master_card(message, uid, edit=False)


@router.callback_query(F.data == "adm:mlist")
async def masters_back(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AdminMaster.find)
    items = _masters_list_items()
    await cb.message.edit_text(
        "👥 <b>Мастера</b>\n\nВыберите мастера из списка ниже или пришлите @username/ID.",
        reply_markup=kb.admin_masters_kb(items) if items else None,
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm:m:"))
async def master_open(cb: CallbackQuery, state: FSMContext):
    master_id = int(cb.data.split(":")[2])
    if db.get_master(master_id) is None:
        await cb.answer("Мастер не найден", show_alert=True)
        return
    await state.clear()
    await _show_master_card(cb.message, master_id, edit=True)
    await cb.answer()


@router.callback_query(F.data.startswith("adm:mext:"))
async def master_extend(cb: CallbackQuery):
    parts = cb.data.split(":")
    mid, days = int(parts[2]), int(parts[3])
    if db.extend_subscription(mid, days) is None:
        await cb.answer("Мастер не найден", show_alert=True)
        return
    await _show_master_card(cb.message, mid, edit=True)
    await cb.answer(f"Продлено на {days} дн.")


@router.callback_query(F.data.startswith("adm:mtier:"))
async def master_set_tier(cb: CallbackQuery):
    parts = cb.data.split(":")
    mid, tier = int(parts[2]), int(parts[3])
    if not db.set_master_tier(mid, tier):
        await cb.answer("Мастер не найден", show_alert=True)
        return
    await _show_master_card(cb.message, mid, edit=True)
    await cb.answer(f"Тариф {tier} установлен")


@router.callback_query(F.data.startswith("adm:mtog:"))
async def master_toggle(cb: CallbackQuery):
    parts = cb.data.split(":")
    mid, active = int(parts[2]), bool(int(parts[3]))
    if not db.set_active(mid, active):
        await cb.answer("Мастер не найден", show_alert=True)
        return
    await _show_master_card(cb.message, mid, edit=True)
    await cb.answer("Активирован" if active else "Деактивирован")


@router.callback_query(F.data.startswith("adm:mbonus:"))
async def master_bonus(cb: CallbackQuery, state: FSMContext):
    mid = int(cb.data.split(":")[2])
    await state.set_state(AdminGrant.data)
    await state.update_data(grant_prefill_uid=mid)
    await cb.message.answer(
        f"🎁 Начисление бонусов мастеру <code>{mid}</code>.\n"
        "Введите сумму (можно отрицательную для списания):"
    )
    await cb.answer()


# ───────────────────────── Промокоды ─────────────────────────

def _promo_list_text() -> str:
    if not db.list_promos():
        return ("🎟 <b>Промокоды</b>\n\nПока нет ни одного промокода.\n"
                "Создайте код — он начислит бонусы тем, кто его активирует "
                "(удобно для блогеров и акций).")
    return ("🎟 <b>Промокоды</b>\n\nФормат строки: <code>КОД · +бонус · активаций[/лимит]</code>.\n"
            "Нажмите код для управления.")


def _promo_list_items() -> list[tuple]:
    items = []
    for p in db.list_promos():
        mark = "✅" if p["active"] else "⏸"
        limit = f"/{p['max_uses']}" if p["max_uses"] else ""
        items.append((p["code"], f"{mark} {p['code']} · +{p['bonus']}🎁 · {p['used']}{limit}"))
    return items


@router.message(F.text == kb.BTN_ADM_PROMO)
async def promo_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(_promo_list_text(), reply_markup=kb.admin_promo_list_kb(_promo_list_items()))


@router.callback_query(F.data == "adm:promo_list")
async def promo_back(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text(_promo_list_text(), reply_markup=kb.admin_promo_list_kb(_promo_list_items()))
    await cb.answer()


@router.callback_query(F.data == "adm:promo_new")
async def promo_new(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AdminPromo.create)
    await cb.message.edit_text(
        "➕ <b>Новый промокод</b>\n\n"
        "Пришлите: <code>КОД бонус [лимит]</code>\n"
        "Например: <code>WELCOME 500</code> (без лимита активаций) или "
        "<code>BLOG500 500 100</code> (не более 100 активаций).\n\n"
        "Код: латиница/цифры/дефис, 2–32 символа. 1 бонус = 1 ₽."
    )
    await cb.answer()


@router.message(AdminPromo.create, F.text)
async def promo_create(message: Message, state: FSMContext):
    parts = message.text.split()
    if not (2 <= len(parts) <= 3):
        await message.answer("Формат: <code>КОД бонус [лимит]</code>")
        return
    code = parts[0]
    if not PROMO_CODE_RE.match(code):
        await message.answer("Код: латиница/цифры/дефис, 2–32 символа. Попробуйте ещё раз:")
        return
    if not parts[1].isdigit() or int(parts[1]) <= 0:
        await message.answer("Бонус — положительное целое число. Попробуйте ещё раз:")
        return
    max_uses = 0
    if len(parts) == 3:
        if not parts[2].isdigit():
            await message.answer("Лимит — целое число (или не указывайте). Попробуйте ещё раз:")
            return
        max_uses = int(parts[2])
    if not db.create_promo(code, int(parts[1]), max_uses):
        await message.answer("Такой код уже существует. Придумайте другой:")
        return
    await state.clear()
    await message.answer(f"✅ Промокод <b>{code.upper()}</b> создан (+{int(parts[1])} бонусов).")
    await message.answer(_promo_list_text(), reply_markup=kb.admin_promo_list_kb(_promo_list_items()))


def _promo_card_text(p) -> str:
    limit = f"{p['max_uses']}" if p["max_uses"] else "без лимита"
    return (
        f"🎟 <b>{p['code']}</b>\n\n"
        f"Бонус за активацию: <b>+{p['bonus']}</b>\n"
        f"Активаций: <b>{p['used']}</b> (лимит: {limit})\n"
        f"Статус: {'✅ активен' if p['active'] else '⏸ отключён'}"
    )


@router.callback_query(F.data.startswith("adm:promo_v:"))
async def promo_view(cb: CallbackQuery):
    code = cb.data.split(":", 2)[2]
    p = db.get_promo(code)
    if not p:
        await cb.answer("Промокод не найден", show_alert=True)
        return
    await cb.message.edit_text(_promo_card_text(p),
                               reply_markup=kb.admin_promo_card_kb(p["code"], bool(p["active"])))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:promo_tog:"))
async def promo_toggle(cb: CallbackQuery):
    parts = cb.data.split(":")
    code, active = parts[2], bool(int(parts[3]))
    db.set_promo_active(code, active)
    p = db.get_promo(code)
    if p:
        await cb.message.edit_text(_promo_card_text(p),
                                   reply_markup=kb.admin_promo_card_kb(p["code"], bool(p["active"])))
    await cb.answer("Включён" if active else "Отключён")


@router.callback_query(F.data.startswith("adm:promo_del:"))
async def promo_delete(cb: CallbackQuery):
    code = cb.data.split(":", 2)[2]
    db.delete_promo(code)
    await cb.answer("Удалён")
    await cb.message.edit_text(_promo_list_text(), reply_markup=kb.admin_promo_list_kb(_promo_list_items()))


# ───────────────────────── Параметры ─────────────────────────

def _params_text() -> str:
    return (
        "⚙️ <b>Параметры</b>\n\n"
        f"🎁 Скидка на первую покупку: <b>{db.first_purchase_percent()}%</b>\n"
        f"👥 Бонус приглашённому (реферал): <b>{db.referral_bonus()}</b>\n\n"
        "Пригласивший получает 50% от первой оплаты приглашённого (не меняется здесь).\n"
        "Нажмите параметр, чтобы изменить."
    )


@router.message(F.text == kb.BTN_ADM_PARAMS)
async def params_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(_params_text(), reply_markup=kb.admin_params_kb())


@router.callback_query(F.data.startswith("adm:param:"))
async def param_ask(cb: CallbackQuery, state: FSMContext):
    name = cb.data.split(":", 2)[2]
    if name not in ("first", "ref"):
        await cb.answer("Неизвестный параметр", show_alert=True)
        return
    await state.set_state(AdminParam.value)
    await state.update_data(param=name)
    if name == "first":
        await cb.message.edit_text("Введите скидку на первую покупку в процентах (0–90):")
    else:
        await cb.message.edit_text("Введите бонус приглашённому (0–100000):")
    await cb.answer()


@router.message(AdminParam.value, F.text)
async def param_save(message: Message, state: FSMContext):
    data = await state.get_data()
    name = data.get("param")
    v = message.text.strip()
    if not v.isdigit():
        await message.answer("Нужно целое неотрицательное число. Попробуйте ещё раз:")
        return
    value = int(v)
    if name == "first":
        if value > 90:
            await message.answer("Скидка не больше 90%. Введите ещё раз:")
            return
        db.set_setting("first_purchase_percent", value)
    elif name == "ref":
        if value > 100000:
            await message.answer("Слишком большое значение. Введите ещё раз:")
            return
        db.set_setting("referral_bonus", value)
    else:
        await state.clear()
        await message.answer("Неизвестный параметр.")
        return
    await state.clear()
    await message.answer("✅ Сохранено.")
    await message.answer(_params_text(), reply_markup=kb.admin_params_kb())


# ───────────────────────── Реактивация ушедших (win-back) ─────────────────────────

@router.message(F.text == kb.BTN_ADM_WINBACK)
async def winback_menu(message: Message, state: FSMContext):
    await state.clear()
    ids = db.inactive_master_ids()
    if not ids:
        await message.answer("Ушедших (отключённых) мастеров нет 👍",
                             reply_markup=kb.admin_menu())
        return
    await message.answer(
        f"♻️ <b>Реактивация</b>\n\nОтключённых мастеров: <b>{len(ids)}</b>.\n"
        "Им уйдёт приглашение вернуться (с учётом текущей акции, если она активна).\n\n"
        "Текст сообщения:"
    )
    await message.answer(texts.winback_text())
    await message.answer("Отправить ушедшим мастерам?", reply_markup=kb.admin_winback_kb())


@router.callback_query(F.data == "adm:wb_cancel")
async def winback_cancel(cb: CallbackQuery):
    await cb.message.edit_text("Реактивация отменена.")
    await cb.message.answer("Главное меню админа.", reply_markup=kb.admin_menu())
    await cb.answer()


@router.callback_query(F.data == "adm:wb_send")
async def winback_send(cb: CallbackQuery, bot: Bot):
    ids = db.inactive_master_ids()
    text = texts.winback_text()
    await cb.message.edit_text("♻️ Рассылка ушедшим запущена…")
    await cb.answer()
    ok = fail = 0
    for uid in ids:
        try:
            await bot.send_message(uid, text)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await cb.message.answer(
        f"✅ Готово. Доставлено: <b>{ok}</b>, не доставлено: <b>{fail}</b>.",
        reply_markup=kb.admin_menu(),
    )


@router.message(Command("stats"))
async def stats(message: Message):
    await _send_stats(message)


@router.message(Command("masters"))
async def masters_list(message: Message):
    rows = db.all_masters()
    if not rows:
        await message.answer("Мастеров пока нет.")
        return
    lines = ["👥 <b>Мастера</b>\n"]
    for m in rows:
        st = db.subscription_status(m["master_id"])
        if st["paid_until"]:
            until = texts.fmt_date(st["paid_until"])
            tail = f"до {until}" if st["active"] else f"истекла ({until})"
        else:
            tail = "без срока"
        mark = "✅" if m["is_active"] else "❌"
        lines.append(f"{mark} ID {m['master_id']} · bot {m['bot_id']} · {tail}")
    await message.answer("\n".join(lines))


@router.message(Command("extend"))
async def extend(message: Message):
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].lstrip("-").isdigit() or not parts[2].isdigit():
        await message.answer("Использование: /extend &lt;master_id&gt; &lt;дней&gt;")
        return
    master_id, days = int(parts[1]), int(parts[2])
    until = db.extend_subscription(master_id, days)
    if until is None:
        await message.answer(f"Мастер {master_id} не найден.")
        return
    await message.answer(
        f"✅ Подписка мастера {master_id} продлена на {days} дн. "
        f"Действует до {texts.fmt_dt(until)}."
    )


@router.message(Command("deactivate"))
async def deactivate(message: Message):
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].lstrip("-").isdigit():
        await message.answer("Использование: /deactivate &lt;master_id&gt;")
        return
    master_id = int(parts[1])
    if db.set_active(master_id, False):
        await message.answer(f"⛔ Мастер {master_id} деактивирован.")
    else:
        await message.answer(f"Мастер {master_id} не найден.")


@router.message(Command("addbonus"))
async def add_bonus(message: Message):
    # /addbonus <user_id> <amount> [причина]  (amount может быть отрицательным)
    parts = (message.text or "").split(maxsplit=3)
    if len(parts) < 3 or not parts[1].lstrip("-").isdigit() or not parts[2].lstrip("-").isdigit():
        await message.answer("Использование: /addbonus &lt;user_id&gt; &lt;кол-во&gt; [причина]")
        return
    user_id, amount = int(parts[1]), int(parts[2])
    reason = parts[3] if len(parts) > 3 else "Начисление администратором"
    new_balance = db.change_bonus(user_id, amount, reason)
    await message.answer(
        f"🎁 Бонусы пользователя {user_id} изменены на {amount:+d}.\n"
        f"Текущий баланс: <b>{new_balance}</b>."
    )
    # Уведомим пользователя, если возможно.
    if amount > 0:
        try:
            await message.bot.send_message(
                user_id,
                f"🎁 Вам начислено <b>{amount}</b> бонус(ов)! "
                f"Баланс: {new_balance}. 1 бонус = 1 ₽, ими можно оплатить подписку.",
            )
        except Exception:
            pass


@router.message(Command("balance"))
async def balance(message: Message):
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].lstrip("-").isdigit():
        await message.answer("Использование: /balance &lt;user_id&gt;")
        return
    user_id = int(parts[1])
    await message.answer(f"🎁 Баланс пользователя {user_id}: <b>{db.get_balance(user_id)}</b> бонус(ов).")
