"""ساخت لینک دعوت اختصاصی هر شرکت برای افزودن کارمند."""

from __future__ import annotations

from aiogram import Bot


async def build_invite_link(bot: Bot, invite_token: str) -> str:
    me = await bot.get_me()
    return f"https://t.me/{me.username}?start={invite_token}"
