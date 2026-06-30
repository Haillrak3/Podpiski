"""Юнит-тесты ядра Podpiski. Запуск из корня проекта:

    & <venv-python> -m unittest discover -s tests

Каждый тест работает на свежей временной БД (WAL), без сети и без оплат.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402

TOKEN = "123456789:TESTTOKENtesttokentesttokentesttoken"


def _fresh_db() -> str:
    import db
    if db._conn is not None:
        try:
            db._conn.close()
        except Exception:
            pass
        db._conn = None
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    config.DB_PATH = path
    db.init_db()
    return path


def _cleanup(path: str) -> None:
    import db
    try:
        db._conn.close()
    except Exception:
        pass
    db._conn = None
    for p in (path, path + "-wal", path + "-shm"):
        try:
            os.remove(p)
        except OSError:
            pass


class DbTestCase(unittest.TestCase):
    def setUp(self):
        self.path = _fresh_db()

    def tearDown(self):
        _cleanup(self.path)


class TestPricing(DbTestCase):
    def test_plan_price_default(self):
        import db
        # Тариф 1 = 500/мес, m3 множитель 2.7 → 1350, без скидки.
        self.assertEqual(db.plan_price("1", "m1"), 500)
        self.assertEqual(db.plan_price("1", "m3"), 1350)

    def test_discount(self):
        import db
        db.set_discount(10, 30)
        self.assertTrue(db.discount_active())
        self.assertEqual(db.plan_price("1", "m1"), 450)   # 500 −10%
        self.assertEqual(db.plan_price("1", "m3"), 1215)  # 1350 −10%
        db.clear_discount()
        self.assertFalse(db.discount_active())
        self.assertEqual(db.plan_price("1", "m1"), 500)

    def test_savings(self):
        import db
        # m3: полная помесячно 1500, со скидкой за срок 1350 → экономия 150.
        self.assertEqual(db.plan_savings("1", "m3"), 150)

    def test_custom_tier_price(self):
        import db
        db.set_tier_monthly("1", 700)
        self.assertEqual(db.tier_monthly("1"), 700)
        self.assertEqual(db.plan_price("1", "m1"), 700)


class TestFirstPurchase(DbTestCase):
    def test_first_purchase_discount(self):
        import db
        full = db.plan_price("1", "m1")  # 500
        # Новый пользователь — первая покупка → −25%.
        self.assertTrue(db.is_first_purchase(500))
        self.assertEqual(db.user_first_discount(500), 25)
        self.assertEqual(db.user_plan_price(500, "1", "m1"), round(full * 0.75))
        self.assertEqual(db.get_plan("1:m1", 500).price_rub, round(full * 0.75))
        # После платной покупки скидки нет.
        db.record_payment(500, "1:m1", 30, 37500, "RUB")
        self.assertFalse(db.is_first_purchase(500))
        self.assertEqual(db.user_plan_price(500, "1", "m1"), full)

    def test_trial_is_not_purchase(self):
        import db
        db.record_payment(501, "trial", 7, 0, "RUB")
        self.assertTrue(db.is_first_purchase(501))  # триал не считается покупкой


class TestBonusApply(DbTestCase):
    def test_min_invoice_guard(self):
        import db
        # Полная оплата бонусами разрешена.
        self.assertEqual(db.bonus_apply_amount(500, 500), 500)
        # Остаток ниже MIN_INVOICE_RUB не допускается.
        self.assertEqual(db.bonus_apply_amount(480, 500), 500 - config.MIN_INVOICE_RUB)
        # Нормальный частичный случай.
        self.assertEqual(db.bonus_apply_amount(100, 500), 100)
        self.assertEqual(db.bonus_apply_amount(0, 500), 0)


class TestBonuses(DbTestCase):
    def test_change_and_spend(self):
        import db
        self.assertEqual(db.get_balance(1), 0)
        self.assertEqual(db.change_bonus(1, 300, "test"), 300)
        self.assertFalse(db.spend_bonus(1, 400))   # недостаточно
        self.assertTrue(db.spend_bonus(1, 200))
        self.assertEqual(db.get_balance(1), 100)
        # В минус не уходит.
        self.assertEqual(db.change_bonus(1, -999, "x"), 0)


class TestSubscription(DbTestCase):
    def _days_left(self, until):
        import db
        return (until - db.now()).days

    def test_new(self):
        import db
        until = db.activate_subscription(1001, TOKEN, 30, tier=1)
        self.assertGreaterEqual(self._days_left(until), 29)

    def test_same_tier_extend(self):
        import db
        db.activate_subscription(1002, TOKEN, 30, tier=1)
        until = db.activate_subscription(1002, TOKEN, 30, tier=1)
        self.assertGreaterEqual(self._days_left(until), 58)

    def test_tier_change_recalc(self):
        import db
        # Тариф1 30 дней, затем апгрейд до Тарифа3 +30: остаток 30д пересчитывается
        # 30×500/1500=10 дней, + 30 = ~40.
        db.activate_subscription(1003, TOKEN, 30, tier=1)
        until = db.activate_subscription(1003, TOKEN, 30, tier=3)
        dl = self._days_left(until)
        self.assertTrue(38 <= dl <= 41, f"days_left={dl}")

    def test_extend_manual(self):
        import db
        self.assertIsNone(db.extend_subscription(9999, 10))  # нет мастера
        db.activate_subscription(1004, TOKEN, 10, tier=2)
        until = db.extend_subscription(1004, 10)
        self.assertGreaterEqual(self._days_left(until), 19)


class TestTrial(DbTestCase):
    def test_trial_flow(self):
        import db
        self.assertTrue(db.trial_available(1))
        db.mark_trial_used(1)
        self.assertFalse(db.trial_available(1))
        self.assertTrue(db.trial_used(1))


class TestReferral(DbTestCase):
    def test_reward_once(self):
        import db
        self.assertTrue(db.set_referrer(200, 100))
        self.assertEqual(db.get_referrer(200), 100)
        self.assertEqual(db.referral_count(100), 1)
        # Приглашённый (200) оформил подписку за 1000 ₽.
        r = db.reward_referral(200, 1000)
        self.assertEqual(r["referred_amount"], db.referral_bonus())  # 200 приветственных
        self.assertEqual(r["referrer_amount"], 500)                  # 50% от 1000
        self.assertEqual(db.get_balance(200), db.referral_bonus())   # приглашённый: 200
        self.assertEqual(db.get_balance(100), 500)                   # пригласивший: 500
        self.assertIsNone(db.reward_referral(200, 1000))             # повторно — нет

    def test_reward_zero_price(self):
        import db
        db.set_referrer(201, 101)
        r = db.reward_referral(201, 0)  # подписка за 0 (полностью бонусами с нулевой ценой)
        self.assertEqual(r["referrer_amount"], 0)
        self.assertEqual(db.get_balance(201), db.referral_bonus())   # приглашённый всё равно получает 200

    def test_no_self_and_existing(self):
        import db
        self.assertFalse(db.set_referrer(100, 100))  # сам себя
        db.activate_subscription(300, TOKEN, 30, tier=1)  # уже клиент
        self.assertFalse(db.set_referrer(300, 100))


class TestAnalytics(DbTestCase):
    def test_mrr_only_money(self):
        import db
        # Мастер 1 — Тариф 3, оплата ДЕНЬГАМИ (1500 ₽ = 150000 коп.).
        db.activate_subscription(1, "111:AAAaaaAAAaaaAAAaaaAAAaaaAAAaaaAAA", 30, tier=3)
        db.record_payment(1, "3:m1", 30, 150000, "RUB")
        # Мастер 2 — Тариф 1, оплата БОНУСАМИ (денег 0).
        db.activate_subscription(2, "222:BBBbbbBBBbbbBBBbbbBBBbbbBBBbbbBBB", 30, tier=1)
        db.record_payment(2, "1:m1", 30, 0, "RUB", bonus_used=500)
        by_tier = db.active_by_tier()
        self.assertEqual(by_tier.get(3), 1)
        self.assertEqual(by_tier.get(1), 1)
        # В MRR попадает только оплаченная деньгами (Т3 = 1500). Бонусная — нет.
        self.assertEqual(db.mrr(), 1500)


class TestPurchase(DbTestCase):
    def test_atomic_purchase_with_bonus(self):
        import db
        db.change_bonus(1, 300, "seed")
        res = db.purchase(1, TOKEN, "1:m1", 30, 1, 20000, "RUB",
                          charge_id="ch_1", bonus_to_spend=300)
        self.assertIsNotNone(res)
        until, used = res
        self.assertEqual(used, 300)
        self.assertEqual(db.get_balance(1), 0)
        self.assertTrue(db.subscription_status(1)["active"])
        # Платёж записан.
        self.assertEqual(db.payments_stats()["payments"], 1)

    def test_purchase_clamps_bonus(self):
        import db
        db.change_bonus(2, 100, "seed")
        _, used = db.purchase(2, TOKEN, "1:m1", 30, 1, 40000, "RUB",
                              bonus_to_spend=500)  # запросили больше, чем есть
        self.assertEqual(used, 100)
        self.assertEqual(db.get_balance(2), 0)

    def test_idempotent_charge(self):
        import db
        first = db.purchase(3, TOKEN, "1:m1", 30, 1, 20000, "RUB", charge_id="dup")
        self.assertIsNotNone(first)
        self.assertTrue(db.charge_processed("dup"))
        # Повтор того же charge_id — None, без дублей.
        second = db.purchase(3, TOKEN, "1:m1", 30, 1, 20000, "RUB", charge_id="dup")
        self.assertIsNone(second)
        self.assertEqual(db.payments_stats()["payments"], 1)


class TestPromo(DbTestCase):
    def test_redeem_once_and_limit(self):
        import db
        self.assertTrue(db.create_promo("welcome", 500))
        self.assertFalse(db.create_promo("WELCOME", 100))  # дубликат (регистронезависимо)
        r = db.redeem_promo(10, "welcome")
        self.assertTrue(r["ok"])
        self.assertEqual(r["bonus"], 500)
        self.assertEqual(db.get_balance(10), 500)
        # Повторно тем же пользователем — нельзя.
        self.assertFalse(db.redeem_promo(10, "WELCOME")["ok"])
        # Неизвестный код.
        self.assertFalse(db.redeem_promo(11, "nope")["ok"])

    def test_max_uses(self):
        import db
        db.create_promo("lim", 100, max_uses=1)
        self.assertTrue(db.redeem_promo(20, "lim")["ok"])
        self.assertFalse(db.redeem_promo(21, "lim")["ok"])  # лимит исчерпан

    def test_disabled(self):
        import db
        db.create_promo("off", 100)
        db.set_promo_active("off", False)
        self.assertFalse(db.redeem_promo(30, "off")["ok"])
        db.delete_promo("off")
        self.assertIsNone(db.get_promo("off"))

    def test_stats(self):
        import db
        db.create_promo("a", 100, max_uses=5)
        db.create_promo("b", 50)
        db.set_promo_active("b", False)
        db.redeem_promo(40, "a")
        db.redeem_promo(41, "a")
        db.redeem_promo(42, "b")  # отключён — не активируется
        st = db.promo_stats()
        self.assertEqual(st["codes"], 2)
        self.assertEqual(st["active"], 1)
        self.assertEqual(st["redemptions"], 2)        # только по "a"
        self.assertEqual(st["bonus_granted"], 200)    # 2 × 100
        # Конверсия: пользователь 40 потом заплатил.
        db.record_payment(40, "1:m1", 30, 37500, "RUB")
        self.assertEqual(db.promo_converted(), 1)
        top = db.promo_usage()
        self.assertEqual(top[0], ("A", 2, 100))


class TestReminders(DbTestCase):
    def test_three_day_window(self):
        import db
        from datetime import timedelta
        db.activate_subscription(1, TOKEN, 30, tier=1)
        # Двигаем срок на 2 дня вперёд → попадает в окно '3d'.
        soon = db.fmt(db.now() + timedelta(days=2))
        db.conn().execute("UPDATE masters SET paid_until = ? WHERE master_id = 1", (soon,))
        db.conn().commit()
        due = db.reminders_due()
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0]["kind"], "3d")
        db.mark_reminded(1, "3d", due[0]["raw"])
        self.assertEqual(db.reminders_due(), [])  # повторно не шлём


class TestMasterAdmin(DbTestCase):
    def test_set_tier_and_inactive(self):
        import db
        db.activate_subscription(1, TOKEN, 30, tier=1)
        self.assertTrue(db.set_master_tier(1, 3))
        self.assertEqual(int(db.get_master(1)["tier"]), 3)
        self.assertEqual(db.inactive_master_ids(), [])
        db.set_active(1, False)
        self.assertEqual(db.inactive_master_ids(), [1])


class TestFsmStorage(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.path = _fresh_db()

    def tearDown(self):
        _cleanup(self.path)

    async def test_persist(self):
        from storages import SQLiteStorage
        from aiogram.fsm.storage.base import StorageKey
        key = StorageKey(bot_id=1, chat_id=2, user_id=3)
        s1 = SQLiteStorage()
        await s1.set_state(key, "Subscribe:plan")
        await s1.update_data(key, {"plan_code": "2:m3", "token": "abc"})
        s2 = SQLiteStorage()  # имитация рестарта
        self.assertEqual(await s2.get_state(key), "Subscribe:plan")
        data = await s2.get_data(key)
        self.assertEqual(data["plan_code"], "2:m3")
        self.assertEqual(data["token"], "abc")
        await s2.set_state(key, None)
        self.assertIsNone(await s2.get_state(key))


if __name__ == "__main__":
    unittest.main()
