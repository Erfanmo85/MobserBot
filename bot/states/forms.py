"""تعریف State های FSM برای فرآیندهای چندمرحله‌ای."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class CompanyRegistration(StatesGroup):
    """فرآیند ثبت‌نام شرکت جدید توسط مدیر."""

    waiting_name = State()
    waiting_phone = State()


class EmployeeRegistration(StatesGroup):
    """فرآیند اتصال حساب تلگرام کارمند به رکورد از پیش ثبت‌شده در شرکت."""

    waiting_contact = State()


class AddEmployee(StatesGroup):
    """فرآیند افزودن کارمند جدید توسط مدیر شرکت."""

    waiting_name = State()
    waiting_phone = State()


class BroadcastMessage(StatesGroup):
    """فرآیند نگارش پیام همگانی مدیر شرکت به کارمندان خودش."""

    waiting_text = State()


class AdminBroadcast(StatesGroup):
    """فرآیند نگارش پیام همگانیِ ادمین کل به همه‌ی شرکت‌ها.

    عمداً از BroadcastMessage جداست: اگر ادمین کل هم‌زمان مدیر یک شرکت هم باشد و هر دو
    از یک State استفاده کنند، چون روتر ادمین کل زودتر ثبت شده، پیامِ «فقط برای کارمندان
    شرکت خودم» به اشتباه برای همه‌ی شرکت‌های سامانه ارسال می‌شد.
    """

    waiting_text = State()


class SubscriptionApproval(StatesGroup):
    """فرآیند تأیید شرکت توسط ادمین کل، شامل تعیین دستی مدت اشتراک."""

    waiting_days = State()


class EmployeeLocation(StatesGroup):
    """فرآیند تعیین محل کار اختصاصی برای یک کارمند (برای شرکت‌های چندشعبه‌ای)."""

    waiting_phone = State()
    waiting_location = State()


class RemoveEmployee(StatesGroup):
    """فرآیند حذف (غیرفعال‌سازی) یک کارمند توسط مدیر شرکت."""

    waiting_phone = State()


class ManagerAccess(StatesGroup):
    """فرآیند افزودن/حذف دسترسی پنل مدیریت برای یکی دیگر از اعضای شرکت."""

    waiting_phone_add = State()
    waiting_phone_remove = State()


class CompanySettings(StatesGroup):
    """فرآیندهایی که باید صریحاً با یک دستور شروع شوند تا با پیام‌های دیگر (مثل ثبت ورود
    خودِ مدیر در صورتی که هم‌زمان کارمند شرکت هم باشد) اشتباه گرفته نشوند."""

    waiting_office_location = State()
