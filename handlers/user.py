import json
import re
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery, LabeledPrice, LinkPreviewOptions, Message, PreCheckoutQuery,
)
from aiogram.exceptions import TelegramUnauthorizedError

import config
import content
import db
import keyboards as kb
import texts
from states import Promo, Subscribe

router = Router()

TOKEN_RE = re.compile(r"^\d{6,}:[A-Za-z0-9_-]{30,}$")


# ───────────────────────── Меню / инфо ─────────────────────────

@router.message(CommandStart())
@router.message(Command("menu"))
async def cmd_start(message: Message, state: FSMContext, command: CommandObject = None):
    await state.clear()
    uid = message.from_user.id
    # Реферальная ссылка вида /start ref_<id> — фиксируем пригласившего.
    if command and command.args and command.args.startswith("ref_"):
        try:
            db.set_referrer(uid, int(command.args[4:]))
        except (ValueError, TypeError):
            pass
    admin = kb.is_admin(uid)
    # Первое сообщение задаёт нижнюю клавиатуру (для админа — «Админка», иначе убирает её).
    await message.answer(
        texts.WELCOME.format(product=config.PRODUCT_NAME),
        reply_markup=kb.bottom_kb(admin),
    )
    # До принятия документов меню не показываем — только экран согласия.
    if not db.consent_given(uid):
        await message.answer(
            texts.CONSENT,
            reply_markup=kb.consent_kb(),
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return
    # Второе — само меню в виде инлайн-кнопок под текстом.
    await message.answer(
        texts.menu_prompt(),
        reply_markup=kb.main_inline_menu(db.trial_available(uid)),
    )


@router.callback_query(F.data == "consent:accept")
async def consent_accept(cb: CallbackQuery, state: FSMContext):
    db.mark_consent(cb.from_user.id)
    await cb.message.edit_text("✅ Спасибо! Согласие принято.")
    await cb.message.answer(
        texts.menu_prompt(),
        reply_markup=kb.main_inline_menu(db.trial_available(cb.from_user.id)),
    )
    await cb.answer()


async def _replace(cb: CallbackQuery, text: str, reply_markup) -> None:
    """Заменяет сообщение: текстовое — редактирует; медиа (фото/видео) — удаляет и шлёт заново.
    edit_text не работает на медиа-сообщениях (там подпись, а не текст)."""
    if cb.message.text is not None:
        await cb.message.edit_text(text, reply_markup=reply_markup)
    else:
        try:
            await cb.message.delete()
        except Exception:
            pass
        await cb.message.answer(text, reply_markup=reply_markup)


@router.callback_query(F.data == "menu:home")
async def menu_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await _replace(cb, texts.menu_prompt(), kb.main_inline_menu(db.trial_available(cb.from_user.id)))
    await cb.answer()


@router.callback_query(F.data == "menu:help")
async def how_it_works(cb: CallbackQuery):
    await cb.message.edit_text(texts.HOW_IT_WORKS, reply_markup=kb.menu_back_kb())
    await cb.answer()


@router.callback_query(F.data == "menu:about")
async def about(cb: CallbackQuery):
    await _replace(cb, texts.ABOUT, kb.about_kb())
    await cb.answer()


async def _open_content(cb: CallbackQuery, bot: Bot, items: list[dict], reply_markup) -> None:
    """Показывает кастомный контент вместо текущего сообщения: удаляет его и шлёт контент,
    чтобы сообщения не накапливались (текст→фото редактированием не превратить)."""
    try:
        await cb.message.delete()
    except Exception:
        pass
    await content.send_items(bot, cb.message.chat.id, items, reply_markup=reply_markup)


async def _send_screen(bot: Bot, chat_id: int, key: str, fallback_text: str, reply_markup) -> None:
    """Шлёт экран новым сообщением: кастомный контент из админки (если задан) или стандартный текст."""
    items = db.get_content(key)
    if items:
        await content.send_items(bot, chat_id, items, reply_markup=reply_markup)
    else:
        await bot.send_message(chat_id, fallback_text, reply_markup=reply_markup)


async def _show_screen(cb: CallbackQuery, bot: Bot, key: str, fallback_text: str, reply_markup) -> None:
    """Экран по нажатию кнопки: кастомный контент — удаляет текущее сообщение и шлёт заново;
    стандартный текст — редактирует на месте (или пере-создаёт, если текущее было медиа)."""
    items = db.get_content(key)
    if items:
        await _open_content(cb, bot, items, reply_markup)
    else:
        await _replace(cb, fallback_text, reply_markup)


@router.callback_query(F.data == "menu:included")
async def what_included(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    items = db.included_items()
    if items:
        await _open_content(cb, bot, items, kb.menu_back_kb())
    else:
        await cb.message.edit_text(texts.what_included(), reply_markup=kb.menu_back_kb())


@router.callback_query(F.data == "menu:status")
async def my_status(cb: CallbackQuery):
    st = db.subscription_status(cb.from_user.id)
    await cb.message.edit_text(texts.status_text(st), reply_markup=kb.menu_back_kb())
    await cb.answer()


@router.callback_query(F.data == "menu:bonuses")
async def my_bonuses(cb: CallbackQuery, bot: Bot):
    balance = db.get_balance(cb.from_user.id)
    me = await bot.get_me()
    ref_link = f"https://t.me/{me.username}?start=ref_{cb.from_user.id}"
    # Кнопка «Поделиться» открывает диалог пересылки Telegram с готовым текстом.
    share_text = (
        "Личный бот онлайн-записи для мастеров и салонов: клиенты записываются "
        "сами 24/7. Подключайся по моей ссылке — получишь приветственные бонусы 👇"
    )
    share_url = f"https://t.me/share/url?url={quote(ref_link)}&text={quote(share_text)}"
    await cb.message.edit_text(
        texts.bonuses_text(balance, ref_link, db.referral_count(cb.from_user.id),
                           db.referral_bonus()),
        reply_markup=kb.bonuses_kb(share_url),
    )
    await cb.answer()


# ───────────────────────── Промокод ─────────────────────────

@router.callback_query(F.data == "menu:promo")
async def promo_start(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Promo.code)
    await _replace(cb, texts.ASK_PROMO, kb.cancel_kb())
    await cb.answer()


@router.message(Promo.code, F.text)
async def promo_apply(message: Message, state: FSMContext):
    code = message.text.strip()
    res = db.redeem_promo(message.from_user.id, code)
    await state.clear()
    if res["ok"]:
        text = (f"🎉 Промокод применён! Начислено <b>+{res['bonus']}</b> бонус(ов).\n"
                f"Баланс: <b>{res['balance']}</b>.")
    else:
        text = f"❌ {res['reason']}"
    await message.answer(text, reply_markup=kb.main_inline_menu(
        db.trial_available(message.from_user.id)))


# ───────────────────────── Пробный период ─────────────────────────

async def _activate_trial(bot: Bot, user, token: str):
    """Активирует Тариф 3 на 7 дней без оплаты (один раз на мастера)."""
    uid = user.id
    db.mark_trial_used(uid)
    until = db.activate_subscription(uid, token, 7, tier=3)
    db.record_payment(uid, "trial", 7, 0, config.CURRENCY)
    if config.ADMIN_ID:
        try:
            await bot.send_message(
                config.ADMIN_ID,
                "🎁 <b>Пробный период активирован</b>\n"
                f"Мастер: @{user.username or '—'} (ID {uid})\n"
                f"Тариф 3 до {texts.fmt_dt(until)}",
            )
        except Exception:
            pass
    return until


@router.callback_query(F.data == "menu:trial")
async def trial_start(cb: CallbackQuery, state: FSMContext, bot: Bot):
    uid = cb.from_user.id
    if not db.trial_available(uid):
        await cb.answer("Пробный период недоступен (уже использован или есть подписка)",
                        show_alert=True)
        return
    saved = db.get_user_token(uid)
    if saved:
        token, _ = saved
        until = await _activate_trial(bot, cb.from_user, token)
        await state.clear()
        await _replace(cb, texts.trial_success(until),
                       kb.main_inline_menu(db.trial_available(uid)))
        await cb.answer("Активировано")
        return
    # Нужен токен бота — спросим, затем активируем триал (флаг в state).
    await state.set_state(Subscribe.token)
    await state.update_data(trial=True)
    await _replace(cb, texts.ASK_TOKEN, kb.cancel_kb())
    await cb.answer()


# ───────────────────────── Оформление подписки ─────────────────────────

@router.callback_query(F.data == "menu:subscribe")
async def subscribe_start(cb: CallbackQuery, state: FSMContext, bot: Bot):
    uid = cb.from_user.id
    saved = db.get_user_token(uid)
    if saved:
        token, bot_username = saved
        await state.update_data(token=token, bot_username=bot_username)
        await state.set_state(Subscribe.plan)
        await _show_screen(cb, bot, "content_tiers",
                           texts.tiers_screen(bot_username, reused=True,
                                              first_pct=db.user_first_discount(uid)),
                           kb.tiers_kb(uid))
        await cb.answer()
        return
    await state.set_state(Subscribe.token)
    await cb.message.edit_text(texts.ASK_TOKEN, reply_markup=kb.cancel_kb())
    await cb.answer()


@router.callback_query(Subscribe.plan, F.data == "sub:newtoken")
async def change_token(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Subscribe.token)
    await _replace(cb, texts.ASK_TOKEN, kb.cancel_kb())
    await cb.answer()


@router.callback_query(F.data == "sub:cancel")
async def sub_cancel(cb: CallbackQuery, state: FSMContext):
    # «Отмена» не закрывает меню, а возвращает в него — чтобы не писать /start заново.
    await state.clear()
    await _replace(cb, texts.menu_prompt(), kb.main_inline_menu(db.trial_available(cb.from_user.id)))
    await cb.answer()


async def _validate_token(token: str) -> tuple[bool, str, str]:
    """Проверяет токен через getMe. Возвращает (ок, username, error).

    error: '' — успех; 'invalid' — токен отвергнут Telegram (бот не найден/отозван);
    'network' — временный сбой связи (токен мог быть верным, стоит повторить).
    """
    # Проба идёт к Telegram — на VPS в РФ тоже через прокси.
    session = AiohttpSession(proxy=config.PROXY_URL) if config.PROXY_URL else None
    probe = Bot(token=token, session=session)
    try:
        me = await probe.get_me()
        return True, me.username or "", ""
    except TelegramUnauthorizedError:
        return False, "", "invalid"
    except Exception:
        # Сетевой сбой/таймаут и пр. — НЕ считаем токен невалидным.
        return False, "", "network"
    finally:
        await probe.session.close()


@router.message(Subscribe.token, F.text)
async def receive_token(message: Message, state: FSMContext):
    token = message.text.strip()
    if not TOKEN_RE.match(token):
        await message.answer(texts.TOKEN_BAD_FORMAT, reply_markup=kb.cancel_kb())
        return

    bot_id = db.bot_id_from_token(token)
    owner = db.get_master_by_bot_id(bot_id)
    if owner and owner["master_id"] != message.from_user.id:
        await message.answer(
            "Этот бот уже привязан к другому аккаунту. "
            "Используйте другой токен или обратитесь к поддержке.",
            reply_markup=kb.cancel_kb(),
        )
        return

    ok, username, error = await _validate_token(token)
    if not ok:
        msg = texts.TOKEN_CHECK_FAILED if error == "network" else texts.TOKEN_INVALID
        await message.answer(msg, reply_markup=kb.cancel_kb())
        return

    db.set_user_token(message.from_user.id, token, username)
    data = await state.get_data()
    if data.get("trial"):
        # Токен пришёл в рамках активации пробного периода.
        if not db.trial_available(message.from_user.id):
            await state.clear()
            await message.answer("Пробный период недоступен.",
                                 reply_markup=kb.main_inline_menu())
            return
        until = await _activate_trial(message.bot, message.from_user, token)
        await state.clear()
        await message.answer(texts.trial_success(until),
                             reply_markup=kb.main_inline_menu(False))
        return
    await state.update_data(token=token, bot_username=username)
    await state.set_state(Subscribe.plan)
    uid = message.from_user.id
    await _send_screen(message.bot, message.chat.id, "content_tiers",
                       texts.tiers_screen(username, reused=False,
                                          first_pct=db.user_first_discount(uid)),
                       kb.tiers_kb(uid))


@router.callback_query(Subscribe.plan, F.data == "sub:plans")
async def back_to_plans(cb: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    username = data.get("bot_username", "")
    uid = cb.from_user.id
    await _show_screen(cb, bot, "content_tiers",
                       texts.tiers_screen(username, reused=True,
                                          first_pct=db.user_first_discount(uid)),
                       kb.tiers_kb(uid))
    await cb.answer()


@router.callback_query(Subscribe.plan, F.data == "sub:included")
async def included_in_flow(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    items = db.included_items()
    if items:
        await _open_content(cb, bot, items, kb.plan_back_kb())
    else:
        await _replace(cb, texts.what_included(), kb.plan_back_kb())


async def _show_tier(cb: CallbackQuery, bot: Bot, tier_code: str) -> bool:
    if tier_code not in config.TIERS:
        await cb.answer("Тариф не найден", show_alert=True)
        return False
    uid = cb.from_user.id
    first_pct = db.user_first_discount(uid)
    await _show_screen(cb, bot, f"content_tier_{tier_code}",
                       texts.tier_durations_text(tier_code, uid, first_pct),
                       kb.durations_kb(tier_code, uid))
    await cb.answer()
    return True


@router.callback_query(Subscribe.plan, F.data.startswith("tier:"))
async def choose_tier(cb: CallbackQuery, state: FSMContext, bot: Bot):
    await _show_tier(cb, bot, cb.data.split(":", 1)[1])


@router.callback_query(Subscribe.plan, F.data.startswith("sub:durs:"))
async def back_to_durations(cb: CallbackQuery, state: FSMContext, bot: Bot):
    await _show_tier(cb, bot, cb.data.split(":", 2)[2])


@router.callback_query(Subscribe.plan, F.data.startswith("dur:"))
async def show_plan_card(cb: CallbackQuery, state: FSMContext):
    _, tier_code, dur_code = cb.data.split(":")
    plan = db.get_plan(f"{tier_code}:{dur_code}", cb.from_user.id)
    if not plan:
        await cb.answer("Тариф не найден", show_alert=True)
        return
    await state.update_data(plan_code=plan.code, bonus_apply=0)
    balance = db.get_balance(cb.from_user.id)
    first_pct = db.user_first_discount(cb.from_user.id)
    # Текущее сообщение может быть медиа (кастомное описание тарифа) — _replace это учитывает.
    await _replace(
        cb,
        texts.plan_card(plan.title, plan.price_rub, plan.days, balance, 0, first_pct),
        kb.plan_card_kb(plan, balance, 0),
    )
    await cb.answer()


async def _render_plan_card(cb: CallbackQuery, state: FSMContext, applied: int) -> None:
    data = await state.get_data()
    plan = db.get_plan(data.get("plan_code", ""), cb.from_user.id)
    if not plan:
        await cb.answer("Сессия истекла, начните заново", show_alert=True)
        await state.clear()
        return
    balance = db.get_balance(cb.from_user.id)
    applied = min(applied, balance, plan.price_rub)
    await state.update_data(bonus_apply=applied)
    await cb.message.edit_text(
        texts.plan_card(plan.title, plan.price_rub, plan.days, balance, applied,
                        db.user_first_discount(cb.from_user.id)),
        reply_markup=kb.plan_card_kb(plan, balance, applied),
    )


def _invoice_prices(plan_title: str, amount_rub: int) -> list[LabeledPrice]:
    return [LabeledPrice(label=plan_title, amount=amount_rub * 100)]


def _receipt_provider_data(description: str, amount_rub: int) -> str:
    """Данные чека для ЮKassa (54-ФЗ / самозанятый). Сумма чека = фактически
    списываемые деньги (amount_rub, уже за вычетом бонусов). НДС не облагается
    (vat_code=1), предмет расчёта — услуга, полный расчёт."""
    return json.dumps({
        "receipt": {
            "items": [{
                "description": description[:128],
                "quantity": "1.00",
                "amount": {"value": f"{amount_rub}.00", "currency": config.CURRENCY},
                "vat_code": 1,
                "payment_subject": "service",
                "payment_mode": "full_payment",
            }]
        }
    }, ensure_ascii=False)


async def _send_invoice(bot: Bot, chat_id: int, plan, amount_rub: int) -> None:
    title = f"{config.PRODUCT_NAME} — {plan.title}"
    await bot.send_invoice(
        chat_id=chat_id,
        title=title,
        description=texts.invoice_description(plan.title),
        payload=f"sub:{plan.code}",
        provider_token=config.PROVIDER_TOKEN,
        currency=config.CURRENCY,
        prices=_invoice_prices(plan.title, amount_rub),
        start_parameter="subscribe",
        # Фискализация ЮKassa: e-mail клиента нужен для чека, плюс сам чек в provider_data.
        need_email=True,
        send_email_to_provider=True,
        provider_data=_receipt_provider_data(title, amount_rub),
    )


@router.callback_query(Subscribe.plan, F.data.startswith("pay:bonuson:"))
async def bonus_on(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    plan = db.get_plan(data.get("plan_code", ""), cb.from_user.id)
    if not plan:
        await cb.answer("Сессия истекла", show_alert=True)
        await state.clear()
        return
    balance = db.get_balance(cb.from_user.id)
    applied = db.bonus_apply_amount(balance, plan.price_rub)
    await _render_plan_card(cb, state, applied)
    await cb.answer(f"Спишем {applied} бонус(ов)" if applied else "Бонусов нет")


@router.callback_query(Subscribe.plan, F.data.startswith("pay:bonusoff:"))
async def bonus_off(cb: CallbackQuery, state: FSMContext):
    await _render_plan_card(cb, state, 0)
    await cb.answer("Бонусы не списываем")


@router.callback_query(Subscribe.plan, F.data.startswith("pay:go:"))
async def pay_go(cb: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    plan = db.get_plan(data.get("plan_code", ""), cb.from_user.id)
    token = data.get("token")
    if not plan or not token:
        await cb.answer("Сессия истекла, начните заново", show_alert=True)
        await state.clear()
        return

    balance = db.get_balance(cb.from_user.id)
    applied = min(int(data.get("bonus_apply", 0) or 0), balance, plan.price_rub)
    remaining = plan.price_rub - applied

    if remaining <= 0:
        # Полная оплата бонусами — без счёта Telegram.
        if db.get_balance(cb.from_user.id) < applied:
            await cb.answer("Недостаточно бонусов", show_alert=True)
            return
        # Атомарно: подписка + списание бонусов + запись платежа в одной транзакции.
        res = db.purchase(cb.from_user.id, token, plan.code, plan.days, plan.tier,
                          0, config.CURRENCY, bonus_to_spend=applied)
        until, bonus_used = res
        balance_left = db.get_balance(cb.from_user.id)
        await state.clear()
        await cb.message.edit_text(
            texts.bonus_only_success(plan.title, until, bonus_used, balance_left),
            reply_markup=kb.main_inline_menu())
        await cb.answer("Оплачено бонусами")
        await _notify_admin_paid(bot, cb.from_user, plan, 0, bonus_used, until)
        await _reward_referral_notify(bot, cb.from_user.id, plan.price_rub)
        return

    # Частичная/полная оплата картой: остаток — через счёт.
    if not config.PROVIDER_TOKEN:
        await cb.answer("Платежи картой пока не настроены", show_alert=True)
        return
    await state.update_data(bonus_apply=applied)
    await cb.answer()
    await _send_invoice(bot, cb.from_user.id, plan, remaining)


# ───────────────────────── Платёж Telegram ─────────────────────────

@router.pre_checkout_query()
async def pre_checkout(pcq: PreCheckoutQuery, bot: Bot):
    ok = pcq.invoice_payload.startswith("sub:") and \
        db.get_plan(pcq.invoice_payload.split(":", 1)[1]) is not None
    await bot.answer_pre_checkout_query(
        pcq.id, ok=ok,
        error_message=None if ok else "Тариф недоступен. Начните оформление заново.",
    )


@router.message(F.successful_payment)
async def on_paid(message: Message, state: FSMContext, bot: Bot):
    sp = message.successful_payment
    data = await state.get_data()
    plan_code = data.get("plan_code") or sp.invoice_payload.split(":", 1)[-1]
    token = data.get("token")
    bonus_apply = int(data.get("bonus_apply", 0) or 0)
    plan = db.get_plan(plan_code, message.from_user.id)
    await state.clear()

    if not plan or not token:
        await message.answer(
            "Оплата получена, но данные сессии истекли. "
            "Напишите администратору — мы активируем подписку вручную."
        )
        await _notify_admin_raw(bot, message)
        return

    master_id = message.from_user.id
    charge_id = sp.telegram_payment_charge_id or ""
    # Атомарно: активация подписки + списание бонусов + запись платежа.
    # Идемпотентность: повторный успешный платёж с тем же charge_id не дублируется.
    res = db.purchase(master_id, token, plan.code, plan.days, plan.tier,
                      sp.total_amount, sp.currency, charge_id=charge_id,
                      bonus_to_spend=bonus_apply)
    if res is None:
        # Этот платёж уже зачтён ранее — не активируем и не начисляем повторно.
        await message.answer("Эта оплата уже зачтена ✅", reply_markup=kb.main_inline_menu())
        return
    until, bonus_used = res

    await message.answer(
        texts.payment_success(plan.title, until, bonus_used),
        reply_markup=kb.main_inline_menu(),
    )
    await _notify_admin_paid(bot, message.from_user, plan, sp.total_amount,
                             bonus_used, until)
    await _reward_referral_notify(bot, master_id, plan.price_rub)


# ───────────────────────── Реферальные начисления ─────────────────────────

async def _reward_referral_notify(bot: Bot, master_id: int, paid_rubles: int) -> None:
    """Награда за первую подписку приглашённого: приглашённому — 200, пригласившему
    — 50% от стоимости подписки. Уведомляет обоих."""
    res = db.reward_referral(master_id, paid_rubles)
    if not res:
        return
    if res["referrer_amount"] > 0:
        try:
            await bot.send_message(
                res["referrer"],
                "👥 Ваш приглашённый мастер оформил подписку! "
                f"Начислено <b>{res['referrer_amount']}</b> бонус(ов) "
                "(50% от его первой оплаты).",
            )
        except Exception:
            pass
    try:
        await bot.send_message(
            master_id,
            f"🎁 Бонус за регистрацию по приглашению: <b>+{res['referred_amount']}</b>.",
        )
    except Exception:
        pass


# ───────────────────────── Уведомления админу ─────────────────────────

async def _notify_admin_paid(bot: Bot, user, plan, amount: int,
                             bonus_used: int, until) -> None:
    if not config.ADMIN_ID:
        return
    extra = f" (+{bonus_used} бонусов)" if bonus_used else ""
    try:
        await bot.send_message(
            config.ADMIN_ID,
            texts.admin_new_payment(
                user.id, user.username or "", plan.title,
                amount, config.CURRENCY, until,
            ) + extra,
        )
    except Exception:
        pass


async def _notify_admin_raw(bot: Bot, message: Message) -> None:
    if not config.ADMIN_ID:
        return
    sp = message.successful_payment
    try:
        await bot.send_message(
            config.ADMIN_ID,
            "⚠️ Оплата без активной сессии!\n"
            f"Мастер: ID {message.from_user.id} "
            f"(@{message.from_user.username or '—'})\n"
            f"Сумма: {sp.total_amount // 100} {sp.currency}\n"
            f"payload: {sp.invoice_payload}\n"
            f"charge: {sp.telegram_payment_charge_id}",
        )
    except Exception:
        pass
