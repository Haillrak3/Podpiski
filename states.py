from aiogram.fsm.state import State, StatesGroup


class Subscribe(StatesGroup):
    token = State()   # ожидаем токен бота от BotFather
    plan = State()    # выбор тарифа / ожидание оплаты


class AdminGrant(StatesGroup):
    data = State()      # «<@username или ID> <сумма>»
    confirm = State()   # подтверждение начисления конкретному пользователю


class AdminPrice(StatesGroup):
    value = State()   # новая месячная цена (tier_code в data)


class AdminIncluded(StatesGroup):
    collect = State()  # сбор контента «Что входит»


class AdminContent(StatesGroup):
    collect = State()  # сбор контента для экранов выбора тарифа (ключ слота в data)


class AdminDiscount(StatesGroup):
    days = State()
    percent = State()


class AdminBroadcast(StatesGroup):
    content = State()   # текст или фото+подпись рассылки
    button = State()    # опциональная кнопка-ссылка «Текст | URL»
    confirm = State()   # подтверждение перед отправкой


class AdminMenuText(StatesGroup):
    value = State()     # новый текст подписи над главным меню


class AdminMaster(StatesGroup):
    find = State()      # поиск мастера по @username или ID


class AdminPromo(StatesGroup):
    create = State()    # «CODE бонус [лимит]»


class AdminParam(StatesGroup):
    value = State()     # новое значение параметра (имя параметра в data)


class Promo(StatesGroup):
    code = State()      # пользователь вводит промокод
