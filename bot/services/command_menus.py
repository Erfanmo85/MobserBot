"""ثبت خودکار منوی دستورات (Command Menu) مخصوص هر نقش، برای هر کاربر جداگانه.

به‌جای تکیه بر تنظیم دستی و یک‌بارِ /setcommands در BotFather (که با افزودن هر
دستور جدید باید به‌روزرسانی شود و همه‌ی کاربران، فارغ از نقش‌شان، یک منوی یکسان
می‌بینند)، این ماژول با bot.set_my_commands و BotCommandScopeChat، برای هر کاربر
دقیقاً منوی متناسب با نقش خودش را در لحظه ثبت می‌کند.
"""

from __future__ import annotations

from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeChat

SUPER_ADMIN_COMMANDS: list[BotCommand] = [
    BotCommand(command="pending", description="درخواست‌های در انتظار تأیید"),
    BotCommand(command="companies", description="فهرست همه‌ی شرکت‌ها"),
    BotCommand(command="company_employees", description="کارمندان یک شرکت خاص (با شناسه)"),
    BotCommand(command="all_reports", description="گزارش هفتگی همه‌ی شرکت‌های فعال"),
    BotCommand(command="extend", description="تمدید اشتراک یک شرکت"),
    BotCommand(command="broadcast", description="پیام همگانی به همه (متن، عکس یا فایل)"),
    BotCommand(command="cancel", description="لغو عملیات جاری"),
    BotCommand(command="help", description="راهنما"),
]

OWNER_COMMANDS: list[BotCommand] = [
    BotCommand(command="set_location", description="تنظیم موقعیت دفتر"),
    BotCommand(command="toggle_location", description="روشن/خاموش‌کردن الزام موقعیت"),
    BotCommand(command="set_hours", description="تغییر ساعت کاری"),
    BotCommand(command="set_radius", description="تغییر شعاع مجاز موقعیت"),
    BotCommand(command="set_offdays", description="تعیین روزهای تعطیل هفتگی"),
    BotCommand(command="add_manager", description="دادن دسترسی مدیریت به یک کارمند"),
    BotCommand(command="remove_manager", description="گرفتن دسترسی مدیریت از یک مدیر کمکی"),
    BotCommand(command="reset_employee_location", description="حذف لوکیشن اختصاصی یک کارمند"),
    BotCommand(command="cancel", description="لغو عملیات جاری"),
    BotCommand(command="help", description="راهنما"),
]

EMPLOYEE_COMMANDS: list[BotCommand] = [
    BotCommand(command="cancel", description="لغو عملیات جاری"),
    BotCommand(command="help", description="راهنما"),
]

DEFAULT_COMMANDS: list[BotCommand] = [
    BotCommand(command="help", description="راهنما"),
]


async def apply_role_commands(bot: Bot, chat_id: int, commands: list[BotCommand]) -> None:
    """منوی دستورات را برای یک چت مشخص تنظیم می‌کند. خطای شبکه را می‌بلعد چون این یک
    بهبود تجربه‌ی کاربری است، نه یک قدم حیاتی که باید کل فرآیند را متوقف کند."""
    try:
        await bot.set_my_commands(commands, scope=BotCommandScopeChat(chat_id=chat_id))
    except Exception:
        pass
