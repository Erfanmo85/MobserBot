"""میان‌افزار تزریق Session دیتابیس.

این میان‌افزار باید به‌صورت Outer Middleware ثبت شود (نه Inner)، چون فیلترهای
نقش (IsCompanyOwner و ...) پیش از اجرای خود هندلر به session نیاز دارند و
Outer Middleware، برخلاف Inner، پیش از بررسی فیلترها اجرا می‌شود.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from ..database.db import get_session


class DbSessionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with get_session() as session:
            data["session"] = session
            return await handler(event, data)
