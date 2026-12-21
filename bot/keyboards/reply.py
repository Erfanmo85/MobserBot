"""کیبوردهای Reply — دکمه‌های ثابت زیر کادر پیام."""

from __future__ import annotations

from aiogram.types import (
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)

# --- متن دکمه‌های اصلی منو (یک‌جا تعریف شده تا هم کیبوردها و هم فیلتر
# NotMenuButton در filters.py از همین منبع واحد استفاده کنند) ---
BTN_ADD_EMPLOYEE = "👥 افزودن کارمند"
BTN_LIST_EMPLOYEES = "📄 لیست کارمندان"
BTN_REMOVE_EMPLOYEE = "🗑 حذف کارمند"
BTN_COMPANY_SETTINGS = "⚙️ تنظیمات شرکت"
BTN_WEEKLY_REPORT = "📊 گزارش این هفته"
BTN_EMPLOYEE_LOCATION = "📍 لوکیشن اختصاصی کارمند"
BTN_BROADCAST = "📢 پیام به کارمندان"
BTN_GUIDE = "📚 آموزش"
BTN_CHECK_IN = "✅ ثبت ورود"
BTN_CHECK_OUT = "🚪 ثبت خروج"
BTN_WEEKLY_HISTORY = "📋 سابقه این هفته"

OWNER_MENU_TEXTS = frozenset(
    {
        BTN_ADD_EMPLOYEE,
        BTN_LIST_EMPLOYEES,
        BTN_REMOVE_EMPLOYEE,
        BTN_COMPANY_SETTINGS,
        BTN_WEEKLY_REPORT,
        BTN_EMPLOYEE_LOCATION,
        BTN_BROADCAST,
        BTN_GUIDE,
    }
)
EMPLOYEE_MENU_TEXTS = frozenset({BTN_CHECK_IN, BTN_CHECK_OUT, BTN_WEEKLY_HISTORY, BTN_GUIDE})
ALL_MENU_TEXTS = OWNER_MENU_TEXTS | EMPLOYEE_MENU_TEXTS


def contact_request_kb() -> ReplyKeyboardMarkup:
    """دکمه‌ی رسمی تلگرام برای ارسال شماره تماس (بدون امکان تایپ دستی)."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="☎️ ارسال شماره تماس من", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def location_request_kb(label: str) -> ReplyKeyboardMarkup:
    """دکمه‌ی رسمی تلگرام برای ارسال موقعیت مستقیم از GPS دستگاه.

    توجه: این دکمه (request_location=True) جلوی انتخاب دستی نقطه از روی نقشه را *در همان
    جریان خودش* می‌گیرد، ولی چون تلگرام فیلد قابل‌اعتمادی برای اثبات این موضوع به ربات
    نمی‌دهد، همچنان نمی‌توان صددرصد مطمئن بود. برای اطمینان قطعی از webapp_location_kb
    (Mini App) استفاده کنید.
    """
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=label, request_location=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def webapp_location_kb(label: str, webapp_url: str, action: str) -> ReplyKeyboardMarkup:
    """دکمه‌ای که یک Mini App تلگرام را باز می‌کند — تنها راه ارسال موقعیت داخل آن صفحه،
    فراخوانی مستقیم GPS مرورگر است (بدون هیچ امکان انتخاب دستی)، پس نتیجه‌اش قطعی است.
    """
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=label, web_app=WebAppInfo(url=f"{webapp_url}/?action={action}"))]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def employee_main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_CHECK_IN), KeyboardButton(text=BTN_CHECK_OUT)],
            [KeyboardButton(text=BTN_WEEKLY_HISTORY), KeyboardButton(text=BTN_GUIDE)],
        ],
        resize_keyboard=True,
    )


def owner_main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_ADD_EMPLOYEE), KeyboardButton(text=BTN_LIST_EMPLOYEES)],
            [KeyboardButton(text=BTN_REMOVE_EMPLOYEE), KeyboardButton(text=BTN_EMPLOYEE_LOCATION)],
            [KeyboardButton(text=BTN_COMPANY_SETTINGS), KeyboardButton(text=BTN_WEEKLY_REPORT)],
            [KeyboardButton(text=BTN_BROADCAST), KeyboardButton(text=BTN_GUIDE)],
        ],
        resize_keyboard=True,
    )


def remove_kb() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()
