import json
import sqlite3
from datetime import datetime, timedelta
from typing import Optional

import config

_conn: Optional[sqlite3.Connection] = None

FMT = "%Y-%m-%d %H:%M"  # тот же формат времени, что и в боте записи


def fmt(dt: datetime) -> str:
    return dt.strftime(FMT)


def parse(ts: str) -> datetime:
    return datetime.strptime(ts, FMT)


def now() -> datetime:
    return datetime.now(config.TZ).replace(tzinfo=None)


def bot_id_from_token(token: str) -> int:
    return int(token.split(":", 1)[0])


def init_db() -> None:
    """Открывает ОБЩУЮ с ботом записи БД и гарантирует нужную схему.

    Таблица `masters` совпадает со схемой FullClearBot; здесь к ней добавляется
    колонка paid_until (срок действия подписки). Также создаётся журнал платежей.
    """
    global _conn
    _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    # WAL уменьшает конфликты при одновременном доступе двух процессов к файлу.
    _conn.execute("PRAGMA journal_mode = WAL")
    _conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS masters (
            master_id  INTEGER PRIMARY KEY,
            bot_id     INTEGER UNIQUE,
            bot_token  TEXT NOT NULL,
            is_active  INTEGER DEFAULT 1,
            created_ts TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS payments (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            master_id  INTEGER NOT NULL,
            plan_code  TEXT NOT NULL,
            days       INTEGER NOT NULL,
            amount     INTEGER NOT NULL,
            currency   TEXT NOT NULL,
            charge_id  TEXT DEFAULT '',
            ts         TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bonuses (
            user_id    INTEGER PRIMARY KEY,
            balance    INTEGER DEFAULT 0,
            updated_ts TEXT
        );

        CREATE TABLE IF NOT EXISTS bonus_log (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            delta   INTEGER NOT NULL,
            reason  TEXT DEFAULT '',
            ts      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sub_settings (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bot_users (
            user_id    INTEGER PRIMARY KEY,
            username   TEXT,
            name       TEXT,
            updated_ts TEXT
        );

        CREATE TABLE IF NOT EXISTS fsm (
            key   TEXT PRIMARY KEY,
            state TEXT,
            data  TEXT DEFAULT '{}'
        );

        -- Префикс sub_, т.к. БД общая с FullClearBot, где уже есть свои
        -- promo_codes/promo_redemptions (клиентские промокоды мастеров).
        CREATE TABLE IF NOT EXISTS sub_promo_codes (
            code       TEXT PRIMARY KEY,
            bonus      INTEGER NOT NULL,
            max_uses   INTEGER DEFAULT 0,
            used       INTEGER DEFAULT 0,
            active     INTEGER DEFAULT 1,
            created_ts TEXT
        );

        CREATE TABLE IF NOT EXISTS sub_promo_redemptions (
            code    TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            ts      TEXT,
            PRIMARY KEY (code, user_id)
        );
        """
    )
    for col in ("name TEXT", "bot_token TEXT", "bot_username TEXT",
                "trial_used INTEGER DEFAULT 0", "referred_by INTEGER",
                "ref_rewarded INTEGER DEFAULT 0", "consent_given INTEGER DEFAULT 0"):
        try:
            _conn.execute(f"ALTER TABLE bot_users ADD COLUMN {col}")
        except sqlite3.OperationalError:
            pass
    # paid_until добавляем безопасной миграцией (в схеме FullClearBot его нет).
    try:
        _conn.execute("ALTER TABLE masters ADD COLUMN paid_until TEXT")
    except sqlite3.OperationalError:
        pass
    # Сколько бонусов (в рублях) было списано в счёт оплаты.
    try:
        _conn.execute("ALTER TABLE payments ADD COLUMN bonus_used INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    # Тариф мастера (1/2/3) — общий с FullClearBot.
    try:
        _conn.execute("ALTER TABLE masters ADD COLUMN tier INTEGER DEFAULT 1")
    except sqlite3.OperationalError:
        pass
    # Маркеры отправленных напоминаний об окончании подписки. Хранят то
    # paid_until, для которого напоминание уже отправлено: при продлении
    # paid_until меняется → маркер перестаёт совпадать → можно напомнить снова.
    for col in ("remind_7d TEXT", "remind_3d TEXT", "remind_1d TEXT"):
        try:
            _conn.execute(f"ALTER TABLE masters ADD COLUMN {col}")
        except sqlite3.OperationalError:
            pass
    # Идемпотентность платежей: один charge_id обрабатывается один раз.
    # Частичный уникальный индекс (пустые charge_id — бонусные/триал — не ограничены).
    try:
        _conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_charge "
            "ON payments(charge_id) WHERE charge_id != ''"
        )
    except sqlite3.OperationalError:
        pass
    _conn.commit()


def conn() -> sqlite3.Connection:
    assert _conn is not None, "init_db() ещё не вызван"
    return _conn


# ───────────────────────── Настройки / цены / контент ─────────────────────────

def get_setting(key: str) -> Optional[str]:
    row = conn().execute(
        "SELECT value FROM sub_settings WHERE key = ?", (key,)
    ).fetchone()
    return row["value"] if row else None


def set_setting(key: str, value) -> None:
    conn().execute(
        "INSERT INTO sub_settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )
    conn().commit()


def tier_monthly(tier_code: str) -> int:
    """Месячная цена тарифа: переопределение из БД или дефолт из config."""
    v = get_setting(f"tier_{tier_code}_price")
    if v is not None and v.isdigit():
        return int(v)
    return config.TIERS[tier_code].monthly_rub


def set_tier_monthly(tier_code: str, price: int) -> None:
    set_setting(f"tier_{tier_code}_price", int(price))


def discount_percent() -> int:
    v = get_setting("discount_percent")
    return int(v) if v and v.isdigit() else 0


def discount_until() -> Optional[datetime]:
    v = get_setting("discount_until")
    return parse(v) if v else None


def discount_active() -> bool:
    u = discount_until()
    return discount_percent() > 0 and u is not None and u > now()


def set_discount(percent: int, days: int) -> datetime:
    until = now() + timedelta(days=days)
    set_setting("discount_percent", int(percent))
    set_setting("discount_until", fmt(until))
    return until


def clear_discount() -> None:
    set_setting("discount_percent", 0)
    set_setting("discount_until", "")


def apply_discount(price: int) -> int:
    if discount_active():
        return int(round(price * (100 - discount_percent()) / 100))
    return price


def plan_price(tier_code: str, dur_code: str) -> int:
    base = int(round(tier_monthly(tier_code) * config.DURATIONS[dur_code].mult))
    return apply_discount(base)


def plan_savings(tier_code: str, dur_code: str) -> int:
    """Сколько клиент экономит на этом сроке против помесячной оплаты (с учётом акции)."""
    months = int(dur_code[1:])  # "m3" → 3
    full = tier_monthly(tier_code) * months
    return max(0, full - plan_price(tier_code, dur_code))


def bonus_apply_amount(balance: int, price: int) -> int:
    """Сколько бонусов реально спишется, если клиент нажмёт «Списать бонусы».

    Остаток к доплате не опускается ниже MIN_INVOICE_RUB (Telegram отклоняет
    слишком маленькие счета), кроме случая полной оплаты бонусами.
    """
    applied = min(max(balance, 0), price)
    remaining = price - applied
    if 0 < remaining < config.MIN_INVOICE_RUB:
        applied = max(0, price - config.MIN_INVOICE_RUB)
    return applied


def first_purchase_percent() -> int:
    """Размер скидки на первую покупку нового пользователя (%). Дефолт 25."""
    v = get_setting("first_purchase_percent")
    return int(v) if v is not None and v.isdigit() else 25


def is_first_purchase(user_id: int) -> bool:
    """True, если у пользователя ещё не было платной покупки (триал не считается)."""
    row = conn().execute(
        "SELECT 1 FROM payments WHERE master_id = ? AND plan_code != 'trial' LIMIT 1",
        (user_id,),
    ).fetchone()
    return row is None


def user_first_discount(user_id: int) -> int:
    """Скидка на первую покупку для конкретного пользователя (% или 0)."""
    return first_purchase_percent() if is_first_purchase(user_id) else 0


def user_plan_price(user_id: int, tier_code: str, dur_code: str) -> int:
    """Цена плана с учётом скидки на первую покупку (поверх обычных скидок)."""
    price = plan_price(tier_code, dur_code)
    pct = user_first_discount(user_id)
    if pct:
        price = int(round(price * (100 - pct) / 100))
    return price


def get_plan(code: str, user_id: Optional[int] = None) -> "config.Plan | None":
    parts = code.split(":")
    if len(parts) != 2:
        return None
    tier_code, dur_code = parts
    if tier_code in config.TIERS and dur_code in config.DURATIONS:
        price = (user_plan_price(user_id, tier_code, dur_code) if user_id is not None
                 else plan_price(tier_code, dur_code))
        return config.Plan(tier_code, dur_code, price)
    return None


def remember_user(user_id: int, username: str, name: str = "") -> None:
    """Запоминает username и имя пользователя — чтобы начислять бонусы по @."""
    u = (username or "").strip().lstrip("@").lower()
    if not u:
        return
    conn().execute(
        "INSERT INTO bot_users (user_id, username, name, updated_ts) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET "
        "username = excluded.username, name = excluded.name, updated_ts = excluded.updated_ts",
        (user_id, u, (name or "").strip(), fmt(now())),
    )
    conn().commit()


def find_user_by_username(username: str) -> Optional[int]:
    u = (username or "").strip().lstrip("@").lower()
    if not u:
        return None
    row = conn().execute(
        "SELECT user_id FROM bot_users WHERE username = ? ORDER BY updated_ts DESC LIMIT 1",
        (u,),
    ).fetchone()
    return row["user_id"] if row else None


def get_bot_user(user_id: int) -> Optional[sqlite3.Row]:
    return conn().execute(
        "SELECT * FROM bot_users WHERE user_id = ?", (user_id,)
    ).fetchone()


def set_user_token(user_id: int, token: str, bot_username: str) -> None:
    """Привязывает токен бота к аккаунту, чтобы не спрашивать его повторно."""
    conn().execute(
        "INSERT INTO bot_users (user_id, bot_token, bot_username, updated_ts) "
        "VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET "
        "bot_token = excluded.bot_token, bot_username = excluded.bot_username, "
        "updated_ts = excluded.updated_ts",
        (user_id, token, bot_username, fmt(now())),
    )
    conn().commit()


def get_user_token(user_id: int) -> Optional[tuple[str, str]]:
    """Сохранённый (token, bot_username) аккаунта. Сначала из bot_users, потом из masters."""
    row = get_bot_user(user_id)
    if row is not None:
        try:
            tok = row["bot_token"]
        except (KeyError, IndexError):
            tok = None
        if tok:
            uname = ""
            try:
                uname = row["bot_username"] or ""
            except (KeyError, IndexError):
                uname = ""
            return tok, uname
    m = get_master(user_id)
    if m and m["bot_token"]:
        return m["bot_token"], ""
    return None


def get_content(key: str) -> list[dict]:
    """Список кастомных элементов (текст/фото/видео) для произвольного экрана."""
    v = get_setting(key)
    if not v:
        return []
    try:
        items = json.loads(v)
        return items if isinstance(items, list) else []
    except (ValueError, TypeError):
        return []


def set_content(key: str, items: list[dict]) -> None:
    set_setting(key, json.dumps(items, ensure_ascii=False))


def included_items() -> list[dict]:
    return get_content("included_items")


def set_included_items(items: list[dict]) -> None:
    set_content("included_items", items)


# ───────────────────────── Мастера / подписки ─────────────────────────

def get_master(master_id: int) -> Optional[sqlite3.Row]:
    return conn().execute(
        "SELECT * FROM masters WHERE master_id = ?", (master_id,)
    ).fetchone()


def get_master_by_bot_id(bot_id: int) -> Optional[sqlite3.Row]:
    return conn().execute(
        "SELECT * FROM masters WHERE bot_id = ?", (bot_id,)
    ).fetchone()


def all_masters() -> list[sqlite3.Row]:
    return conn().execute(
        "SELECT * FROM masters ORDER BY created_ts"
    ).fetchall()


def subscription_status(master_id: int) -> dict:
    m = get_master(master_id)
    if not m:
        return {"exists": False, "active": False, "paid_until": None, "days_left": None}
    paid_until = None
    days_left = None
    try:
        raw = m["paid_until"]
    except (KeyError, IndexError):
        raw = None
    if raw:
        paid_until = parse(raw)
        days_left = (paid_until - now()).days
    return {
        "exists": True,
        "active": bool(m["is_active"]),
        "paid_until": paid_until,
        "days_left": days_left,
    }


def _compute_new_until(master_id: int, new_tier: int, days: int,
                       cur_now: datetime) -> datetime:
    """Вычисляет новый срок подписки с учётом текущей (продление/смена тарифа).

      • тот же тариф — дни добавляются к текущему сроку (продление);
      • другой тариф — остаток старого тарифа пересчитывается в дни нового
        по стоимости (остаток_дней × старая_цена / новая_цена), потом
        прибавляются купленные дни.
    Если активной подписки нет — срок отсчитывается от текущего момента.
    """
    existing = get_master(master_id)
    base = cur_now
    if existing:
        try:
            raw = existing["paid_until"]
        except (KeyError, IndexError):
            raw = None
        try:
            old_tier = int(existing["tier"] or new_tier)
        except (KeyError, IndexError, TypeError, ValueError):
            old_tier = new_tier
        if raw:
            cur_until = parse(raw)
            if cur_until > cur_now:
                if old_tier == new_tier:
                    base = cur_until  # продление того же тарифа
                else:
                    remaining = cur_until - cur_now
                    old_monthly = tier_monthly(str(old_tier))
                    new_monthly = tier_monthly(str(new_tier))
                    if new_monthly > 0:
                        remaining = remaining * (old_monthly / new_monthly)
                    base = cur_now + remaining
    return base + timedelta(days=days)


def activate_subscription(master_id: int, bot_token: str, days: int,
                          tier: int = 1) -> datetime:
    """Создаёт/продлевает подписку мастера, ставит тариф и активирует его бота."""
    bot_id = bot_id_from_token(bot_token)
    cur_now = now()
    new_until = _compute_new_until(master_id, int(tier), days, cur_now)
    conn().execute(
        "INSERT INTO masters (master_id, bot_id, bot_token, is_active, created_ts, paid_until, tier) "
        "VALUES (?, ?, ?, 1, ?, ?, ?) "
        "ON CONFLICT(master_id) DO UPDATE SET "
        "bot_id = excluded.bot_id, bot_token = excluded.bot_token, "
        "is_active = 1, paid_until = excluded.paid_until, tier = excluded.tier",
        (master_id, bot_id, bot_token, fmt(cur_now), fmt(new_until), int(tier)),
    )
    conn().commit()
    return new_until


def charge_processed(charge_id: str) -> bool:
    """True, если платёж с таким telegram charge_id уже зафиксирован (защита от дублей)."""
    if not charge_id:
        return False
    row = conn().execute(
        "SELECT 1 FROM payments WHERE charge_id = ? LIMIT 1", (charge_id,)
    ).fetchone()
    return row is not None


def purchase(master_id: int, bot_token: str, plan_code: str, days: int, tier: int,
             amount: int, currency: str, charge_id: str = "",
             bonus_to_spend: int = 0) -> Optional[tuple[datetime, int]]:
    """Атомарно фиксирует покупку: активация подписки + списание бонусов + запись
    платежа в ОДНОЙ транзакции. Если что-то падает — откатывается всё.

    Возвращает (новый_срок, фактически_списано_бонусов) или None, если такой
    charge_id уже обработан (идемпотентность).
    """
    c = conn()
    if charge_id and charge_processed(charge_id):
        return None
    cur_now = now()
    bot_id = bot_id_from_token(bot_token)
    new_until = _compute_new_until(master_id, int(tier), days, cur_now)
    # Фактическое списание ограничиваем доступным балансом на момент покупки.
    bonus_used = max(0, min(int(bonus_to_spend or 0), get_balance(master_id)))
    try:
        c.execute("BEGIN")
        c.execute(
            "INSERT INTO masters (master_id, bot_id, bot_token, is_active, created_ts, paid_until, tier) "
            "VALUES (?, ?, ?, 1, ?, ?, ?) "
            "ON CONFLICT(master_id) DO UPDATE SET "
            "bot_id = excluded.bot_id, bot_token = excluded.bot_token, "
            "is_active = 1, paid_until = excluded.paid_until, tier = excluded.tier",
            (master_id, bot_id, bot_token, fmt(cur_now), fmt(new_until), int(tier)),
        )
        if bonus_used > 0:
            new_balance = max(0, get_balance(master_id) - bonus_used)
            c.execute(
                "INSERT INTO bonuses (user_id, balance, updated_ts) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET balance = excluded.balance, "
                "updated_ts = excluded.updated_ts",
                (master_id, new_balance, fmt(cur_now)),
            )
            c.execute(
                "INSERT INTO bonus_log (user_id, delta, reason, ts) VALUES (?, ?, ?, ?)",
                (master_id, -bonus_used, f"Оплата подписки {plan_code}", fmt(cur_now)),
            )
        c.execute(
            "INSERT INTO payments "
            "(master_id, plan_code, days, amount, currency, charge_id, ts, bonus_used) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (master_id, plan_code, days, amount, currency, charge_id, fmt(cur_now), bonus_used),
        )
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
    return new_until, bonus_used


def set_master_tier(master_id: int, tier: int) -> bool:
    """Меняет тариф мастера без изменения срока (для админ-карточки)."""
    if not get_master(master_id):
        return False
    conn().execute(
        "UPDATE masters SET tier = ? WHERE master_id = ?", (int(tier), master_id)
    )
    conn().commit()
    return True


def extend_subscription(master_id: int, days: int) -> Optional[datetime]:
    """Ручное продление подписки существующего мастера (без оплаты)."""
    m = get_master(master_id)
    if not m:
        return None
    cur_now = now()
    base = cur_now
    try:
        raw = m["paid_until"]
    except (KeyError, IndexError):
        raw = None
    if raw and parse(raw) > cur_now:
        base = parse(raw)
    new_until = base + timedelta(days=days)
    conn().execute(
        "UPDATE masters SET is_active = 1, paid_until = ? WHERE master_id = ?",
        (fmt(new_until), master_id),
    )
    conn().commit()
    return new_until


def set_active(master_id: int, active: bool) -> bool:
    if not get_master(master_id):
        return False
    conn().execute(
        "UPDATE masters SET is_active = ? WHERE master_id = ?",
        (int(active), master_id),
    )
    conn().commit()
    return True


def record_payment(master_id: int, plan_code: str, days: int, amount: int,
                   currency: str, charge_id: str = "", bonus_used: int = 0) -> int:
    cur = conn().execute(
        "INSERT INTO payments "
        "(master_id, plan_code, days, amount, currency, charge_id, ts, bonus_used) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (master_id, plan_code, days, amount, currency, charge_id, fmt(now()), bonus_used),
    )
    conn().commit()
    return cur.lastrowid


# ───────────────────────── Бонусы (1 бонус = 1 рубль) ─────────────────────────

def get_balance(user_id: int) -> int:
    row = conn().execute(
        "SELECT balance FROM bonuses WHERE user_id = ?", (user_id,)
    ).fetchone()
    return row["balance"] if row else 0


def change_bonus(user_id: int, delta: int, reason: str = "") -> int:
    """Меняет баланс бонусов на delta (может быть отрицательным). Баланс не уходит в минус.

    Возвращает новый баланс.
    """
    current = get_balance(user_id)
    new_balance = max(0, current + delta)
    applied = new_balance - current  # фактическое изменение (с учётом ограничения снизу)
    conn().execute(
        "INSERT INTO bonuses (user_id, balance, updated_ts) VALUES (?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET balance = excluded.balance, "
        "updated_ts = excluded.updated_ts",
        (user_id, new_balance, fmt(now())),
    )
    if applied != 0:
        conn().execute(
            "INSERT INTO bonus_log (user_id, delta, reason, ts) VALUES (?, ?, ?, ?)",
            (user_id, applied, reason, fmt(now())),
        )
    conn().commit()
    return new_balance


def spend_bonus(user_id: int, amount: int, reason: str = "") -> bool:
    """Списывает amount бонусов, если их достаточно. Возвращает True при успехе."""
    if amount <= 0:
        return True
    if get_balance(user_id) < amount:
        return False
    change_bonus(user_id, -amount, reason)
    return True


def deactivate_expired() -> list[int]:
    """Отключает мастеров с истёкшей подпиской. Возвращает их master_id."""
    cur_now = fmt(now())
    rows = conn().execute(
        "SELECT master_id FROM masters "
        "WHERE is_active = 1 AND paid_until IS NOT NULL AND paid_until < ?",
        (cur_now,),
    ).fetchall()
    ids = [r["master_id"] for r in rows]
    if ids:
        conn().execute(
            "UPDATE masters SET is_active = 0 "
            "WHERE is_active = 1 AND paid_until IS NOT NULL AND paid_until < ?",
            (cur_now,),
        )
        conn().commit()
    return ids


def reminders_due() -> list[dict]:
    """Активные подписки, которым пора напомнить об окончании.

    Возвращает по элементу на мастера: kind = '1d' (≤1 дня), '3d' (≤3 и >1) или
    '7d' (≤7 и >3 дней). Каждое напоминание шлётся один раз на период —
    маркеры remind_1d/remind_3d/remind_7d хранят paid_until, для которого уже
    напомнили. Уже истёкшими займётся deactivate_expired().
    """
    cur_now = now()
    rows = conn().execute(
        "SELECT master_id, paid_until, remind_7d, remind_3d, remind_1d FROM masters "
        "WHERE is_active = 1 AND paid_until IS NOT NULL"
    ).fetchall()
    due: list[dict] = []
    for r in rows:
        raw = r["paid_until"]
        paid_until = parse(raw)
        days_left = (paid_until - cur_now).total_seconds() / 86400
        if days_left <= 0:
            continue
        if days_left <= 1:
            if r["remind_1d"] != raw:
                due.append({"master_id": r["master_id"], "paid_until": paid_until,
                            "raw": raw, "kind": "1d"})
        elif days_left <= 3:
            if r["remind_3d"] != raw:
                due.append({"master_id": r["master_id"], "paid_until": paid_until,
                            "raw": raw, "kind": "3d"})
        elif days_left <= 7:
            if r["remind_7d"] != raw:
                due.append({"master_id": r["master_id"], "paid_until": paid_until,
                            "raw": raw, "kind": "7d"})
    return due


def mark_reminded(master_id: int, kind: str, paid_until_raw: str) -> None:
    """Помечает, что напоминание kind ('1d'/'3d'/'7d') отправлено для paid_until."""
    col = {"1d": "remind_1d", "3d": "remind_3d"}.get(kind, "remind_7d")
    conn().execute(
        f"UPDATE masters SET {col} = ? WHERE master_id = ?",
        (paid_until_raw, master_id),
    )
    conn().commit()


def payments_stats() -> dict:
    c = conn()
    total = c.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
    revenue = c.execute("SELECT COALESCE(SUM(amount), 0) FROM payments").fetchone()[0]
    active = c.execute("SELECT COUNT(*) FROM masters WHERE is_active = 1").fetchone()[0]
    masters = c.execute("SELECT COUNT(*) FROM masters").fetchone()[0]
    return {"payments": total, "revenue": revenue, "active": active, "masters": masters}


# ───────────────────────── Пробный период ─────────────────────────

def trial_used(user_id: int) -> bool:
    row = get_bot_user(user_id)
    if row is None:
        return False
    try:
        return bool(row["trial_used"])
    except (KeyError, IndexError):
        return False


def mark_trial_used(user_id: int) -> None:
    conn().execute(
        "INSERT INTO bot_users (user_id, trial_used, updated_ts) VALUES (?, 1, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET trial_used = 1, updated_ts = excluded.updated_ts",
        (user_id, fmt(now())),
    )
    conn().commit()


# ───────────────────────── Согласие с документами ─────────────────────────

def consent_given(user_id: int) -> bool:
    row = get_bot_user(user_id)
    if row is None:
        return False
    try:
        return bool(row["consent_given"])
    except (KeyError, IndexError):
        return False


def mark_consent(user_id: int) -> None:
    conn().execute(
        "INSERT INTO bot_users (user_id, consent_given, updated_ts) VALUES (?, 1, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET consent_given = 1, updated_ts = excluded.updated_ts",
        (user_id, fmt(now())),
    )
    conn().commit()


def trial_available(user_id: int) -> bool:
    """Пробный доступен, если не использован и нет активной подписки."""
    if trial_used(user_id):
        return False
    return not subscription_status(user_id)["active"]


# ───────────────────────── Реферальная программа ─────────────────────────

def referral_bonus() -> int:
    v = get_setting("referral_bonus")
    return int(v) if v and v.isdigit() else 200


def set_referrer(user_id: int, referrer_id: int) -> bool:
    """Запоминает, кто пригласил пользователя (один раз, если ещё не задано)."""
    if user_id == referrer_id:
        return False
    if get_master(user_id) is not None:
        return False  # уже клиент сервиса — реферальная награда не применяется
    row = get_bot_user(user_id)
    if row is not None:
        try:
            if row["referred_by"]:
                return False  # реферер уже зафиксирован
        except (KeyError, IndexError):
            pass
    conn().execute(
        "INSERT INTO bot_users (user_id, referred_by, updated_ts) VALUES (?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET referred_by = excluded.referred_by, "
        "updated_ts = excluded.updated_ts",
        (user_id, referrer_id, fmt(now())),
    )
    conn().commit()
    return True


def get_referrer(user_id: int) -> Optional[int]:
    row = get_bot_user(user_id)
    if row is None:
        return None
    try:
        return row["referred_by"] or None
    except (KeyError, IndexError):
        return None


def referral_count(user_id: int) -> int:
    return conn().execute(
        "SELECT COUNT(*) FROM bot_users WHERE referred_by = ?", (user_id,)
    ).fetchone()[0]


def reward_referral(user_id: int, paid_rubles: int) -> Optional[dict]:
    """Награда за первую подписку приглашённого (один раз).

    • приглашённый получает фиксированные `referral_bonus()` бонусов (приветственные);
    • пригласивший получает 50% от стоимости первой подписки приглашённого.

    `paid_rubles` — полная цена оформленной подписки (₽), независимо от того,
    оплачена она картой или бонусами. Возвращает dict или None.
    """
    referrer = get_referrer(user_id)
    if not referrer:
        return None
    row = get_bot_user(user_id)
    try:
        if row and row["ref_rewarded"]:
            return None
    except (KeyError, IndexError):
        pass
    referred_amount = referral_bonus()
    referrer_amount = max(0, int(paid_rubles) // 2)
    change_bonus(user_id, referred_amount, "Реферал: приветственный бонус")
    if referrer_amount > 0:
        change_bonus(referrer, referrer_amount,
                     "Реферал: 50% с первой подписки приглашённого")
    conn().execute(
        "UPDATE bot_users SET ref_rewarded = 1 WHERE user_id = ?", (user_id,)
    )
    conn().commit()
    return {"referrer": referrer, "referrer_amount": referrer_amount,
            "referred_amount": referred_amount}


# ───────────────────────── Аналитика ─────────────────────────

def all_bot_user_ids() -> list[int]:
    return [r["user_id"] for r in
            conn().execute("SELECT user_id FROM bot_users").fetchall()]


def active_by_tier() -> dict[int, int]:
    rows = conn().execute(
        "SELECT COALESCE(tier, 1) AS tier, COUNT(*) AS cnt FROM masters "
        "WHERE is_active = 1 GROUP BY COALESCE(tier, 1)"
    ).fetchall()
    return {int(r["tier"]): r["cnt"] for r in rows}


def mrr() -> int:
    """Месячная регулярная выручка (₽).

    Считаем только активные подписки, чья ПОСЛЕДНЯЯ оплата была деньгами
    (amount > 0). Подписки, оформленные бонусами/триалом, и внешне засеянные
    мастера без оплат — это «комп»-аккаунты, в MRR не входят.
    """
    rows = conn().execute(
        "SELECT m.tier FROM masters m "
        "WHERE m.is_active = 1 AND m.paid_until IS NOT NULL AND ("
        "  SELECT p.amount FROM payments p WHERE p.master_id = m.master_id "
        "  ORDER BY p.ts DESC, p.id DESC LIMIT 1) > 0"
    ).fetchall()
    return sum(tier_monthly(str(r["tier"] or 1)) for r in rows)


def revenue_by_month(limit: int = 6) -> list[tuple[str, int]]:
    """[(YYYY-MM, сумма в рублях)] за последние месяцы (по оплатам картой/бонусами)."""
    rows = conn().execute(
        "SELECT substr(ts, 1, 7) AS m, COALESCE(SUM(amount), 0) AS rev "
        "FROM payments GROUP BY m ORDER BY m DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [(r["m"], r["rev"] // 100) for r in rows]


def revenue_for_prefix(prefix: str) -> int:
    """Выручка (₽) за период, заданный префиксом ts ('YYYY-MM' или 'YYYY-MM-DD')."""
    row = conn().execute(
        "SELECT COALESCE(SUM(amount), 0) FROM payments WHERE substr(ts, 1, ?) = ?",
        (len(prefix), prefix),
    ).fetchone()
    return row[0] // 100


def paying_masters() -> int:
    """Число мастеров, у которых была хотя бы одна денежная оплата (amount > 0)."""
    return conn().execute(
        "SELECT COUNT(DISTINCT master_id) FROM payments WHERE amount > 0"
    ).fetchone()[0]


def arpu() -> int:
    """Средняя выручка на платящего мастера (₽)."""
    pm = paying_masters()
    if pm == 0:
        return 0
    total = conn().execute("SELECT COALESCE(SUM(amount), 0) FROM payments").fetchone()[0]
    return total // 100 // pm


def expiring_count(days: int = 7) -> int:
    """Сколько активных подписок истекает в ближайшие `days` дней."""
    cur = now()
    horizon = fmt(cur + timedelta(days=days))
    return conn().execute(
        "SELECT COUNT(*) FROM masters WHERE is_active = 1 AND paid_until IS NOT NULL "
        "AND paid_until >= ? AND paid_until <= ?",
        (fmt(cur), horizon),
    ).fetchone()[0]


def inactive_count() -> int:
    return conn().execute(
        "SELECT COUNT(*) FROM masters WHERE is_active = 0"
    ).fetchone()[0]


def trials_issued() -> int:
    return conn().execute(
        "SELECT COUNT(*) FROM bot_users WHERE trial_used = 1"
    ).fetchone()[0]


def trials_converted() -> int:
    """Сколько мастеров после триала оформили платную подписку (не-trial оплату)."""
    return conn().execute(
        "SELECT COUNT(*) FROM bot_users u WHERE u.trial_used = 1 AND EXISTS ("
        "  SELECT 1 FROM payments p WHERE p.master_id = u.user_id AND p.plan_code != 'trial')"
    ).fetchone()[0]


def total_bonus_balance() -> int:
    return conn().execute(
        "SELECT COALESCE(SUM(balance), 0) FROM bonuses"
    ).fetchone()[0]


def referred_total() -> int:
    return conn().execute(
        "SELECT COUNT(*) FROM bot_users WHERE referred_by IS NOT NULL"
    ).fetchone()[0]


def inactive_master_ids() -> list[int]:
    """master_id всех отключённых (истёкших/деактивированных) мастеров — для win-back."""
    return [r["master_id"] for r in conn().execute(
        "SELECT master_id FROM masters WHERE is_active = 0"
    ).fetchall()]


# ───────────────────────── Промокоды ─────────────────────────

def _norm_code(code: str) -> str:
    return (code or "").strip().upper()


def create_promo(code: str, bonus: int, max_uses: int = 0) -> bool:
    """Создаёт промокод (бонусы за активацию). max_uses=0 — без лимита. False, если уже есть."""
    code = _norm_code(code)
    if not code or bonus <= 0:
        return False
    if conn().execute("SELECT 1 FROM sub_promo_codes WHERE code = ?", (code,)).fetchone():
        return False
    conn().execute(
        "INSERT INTO sub_promo_codes (code, bonus, max_uses, used, active, created_ts) "
        "VALUES (?, ?, ?, 0, 1, ?)",
        (code, int(bonus), int(max_uses), fmt(now())),
    )
    conn().commit()
    return True


def get_promo(code: str) -> Optional[sqlite3.Row]:
    return conn().execute(
        "SELECT * FROM sub_promo_codes WHERE code = ?", (_norm_code(code),)
    ).fetchone()


def list_promos() -> list[sqlite3.Row]:
    return conn().execute(
        "SELECT * FROM sub_promo_codes ORDER BY created_ts DESC"
    ).fetchall()


def set_promo_active(code: str, active: bool) -> bool:
    code = _norm_code(code)
    if not get_promo(code):
        return False
    conn().execute(
        "UPDATE sub_promo_codes SET active = ? WHERE code = ?", (int(active), code)
    )
    conn().commit()
    return True


def delete_promo(code: str) -> bool:
    code = _norm_code(code)
    if not get_promo(code):
        return False
    conn().execute("DELETE FROM sub_promo_codes WHERE code = ?", (code,))
    conn().execute("DELETE FROM sub_promo_redemptions WHERE code = ?", (code,))
    conn().commit()
    return True


def redeem_promo(user_id: int, code: str) -> dict:
    """Активирует промокод пользователю: начисляет бонусы (один раз на пользователя).

    Возвращает {'ok': bool, 'reason': str, 'bonus': int, 'balance': int}.
    """
    code = _norm_code(code)
    p = get_promo(code)
    if not p or not p["active"]:
        return {"ok": False, "reason": "Промокод не найден или отключён.",
                "bonus": 0, "balance": get_balance(user_id)}
    if p["max_uses"] and p["used"] >= p["max_uses"]:
        return {"ok": False, "reason": "Лимит активаций этого промокода исчерпан.",
                "bonus": 0, "balance": get_balance(user_id)}
    already = conn().execute(
        "SELECT 1 FROM sub_promo_redemptions WHERE code = ? AND user_id = ?",
        (code, user_id),
    ).fetchone()
    if already:
        return {"ok": False, "reason": "Вы уже активировали этот промокод.",
                "bonus": 0, "balance": get_balance(user_id)}
    conn().execute(
        "INSERT INTO sub_promo_redemptions (code, user_id, ts) VALUES (?, ?, ?)",
        (code, user_id, fmt(now())),
    )
    conn().execute(
        "UPDATE sub_promo_codes SET used = used + 1 WHERE code = ?", (code,)
    )
    conn().commit()
    bonus = int(p["bonus"])
    balance = change_bonus(user_id, bonus, f"Промокод {code}")
    return {"ok": True, "reason": "", "bonus": bonus, "balance": balance}


def promo_stats() -> dict:
    """Сводка по промокодам: всего кодов, активных, активаций, начислено бонусов."""
    c = conn()
    codes = c.execute("SELECT COUNT(*) FROM sub_promo_codes").fetchone()[0]
    active = c.execute("SELECT COUNT(*) FROM sub_promo_codes WHERE active = 1").fetchone()[0]
    redemptions = c.execute("SELECT COUNT(*) FROM sub_promo_redemptions").fetchone()[0]
    bonus_granted = c.execute(
        "SELECT COALESCE(SUM(used * bonus), 0) FROM sub_promo_codes"
    ).fetchone()[0]
    return {"codes": codes, "active": active, "redemptions": redemptions,
            "bonus_granted": bonus_granted}


def promo_usage(limit: int = 6) -> list[tuple[str, int, int]]:
    """Топ промокодов по числу активаций: [(code, used, bonus), ...]."""
    rows = conn().execute(
        "SELECT code, used, bonus FROM sub_promo_codes "
        "WHERE used > 0 ORDER BY used DESC, code LIMIT ?",
        (limit,),
    ).fetchall()
    return [(r["code"], r["used"], r["bonus"]) for r in rows]


def promo_converted() -> int:
    """Сколько активировавших промокод позже сделали платную покупку (не-trial)."""
    return conn().execute(
        "SELECT COUNT(DISTINCT r.user_id) FROM sub_promo_redemptions r "
        "WHERE EXISTS (SELECT 1 FROM payments p "
        "             WHERE p.master_id = r.user_id AND p.plan_code != 'trial')"
    ).fetchone()[0]
