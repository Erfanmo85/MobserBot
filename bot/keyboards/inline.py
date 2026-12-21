"""کیبوردهای شیشه‌ای (Inline) — دکمه‌های زیر خود پیام."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def welcome_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏢 ثبت‌نام شرکت جدید", callback_data="register_company")]
        ]
    )


def approve_reject_kb(company_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ تأیید", callback_data=f"approve_company:{company_id}"),
                InlineKeyboardButton(text="❌ رد", callback_data=f"reject_company:{company_id}"),
            ]
        ]
    )


def confirm_remove_employee_kb(employee_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗑 بله، حذف شود", callback_data=f"confirm_remove_employee:{employee_id}"
                ),
                InlineKeyboardButton(text="انصراف", callback_data="cancel_remove_employee"),
            ]
        ]
    )
