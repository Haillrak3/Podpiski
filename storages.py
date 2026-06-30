"""Персистентное FSM-хранилище на SQLite (таблица `fsm`).

Особенно важно для бота оплат: при перезапуске процесса между выставлением
счёта и оплатой состояние диалога (выбранный план, токен, бонусы) НЕ теряется,
поэтому `on_paid` активирует подписку автоматически, без ручного вмешательства.
"""
import json
from collections.abc import Mapping
from typing import Any

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StorageKey, StateType

import db


class SQLiteStorage(BaseStorage):
    @staticmethod
    def _key(key: StorageKey) -> str:
        return ":".join(str(p) for p in (
            key.bot_id, key.chat_id, key.user_id, key.thread_id or 0, key.destiny,
        ))

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        s = state.state if isinstance(state, State) else state
        c = db.conn()
        c.execute(
            "INSERT INTO fsm (key, state, data) VALUES (?, ?, '{}') "
            "ON CONFLICT(key) DO UPDATE SET state = excluded.state",
            (self._key(key), s),
        )
        c.commit()

    async def get_state(self, key: StorageKey) -> str | None:
        row = db.conn().execute(
            "SELECT state FROM fsm WHERE key = ?", (self._key(key),)
        ).fetchone()
        return row["state"] if row and row["state"] else None

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        c = db.conn()
        c.execute(
            "INSERT INTO fsm (key, state, data) VALUES (?, NULL, ?) "
            "ON CONFLICT(key) DO UPDATE SET data = excluded.data",
            (self._key(key), json.dumps(data, ensure_ascii=False)),
        )
        c.commit()

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        row = db.conn().execute(
            "SELECT data FROM fsm WHERE key = ?", (self._key(key),)
        ).fetchone()
        if not row or not row["data"]:
            return {}
        return json.loads(row["data"])

    async def close(self) -> None:
        pass
