from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

import db


class TrackUserMiddleware(BaseMiddleware):
    """Запоминает username каждого, кто пишет боту, — для начисления бонусов по @."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user and user.username:
            try:
                db.remember_user(user.id, user.username, user.full_name or "")
            except Exception:
                pass
        return await handler(event, data)
