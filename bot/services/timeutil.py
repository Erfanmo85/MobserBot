"""کمک‌تابع‌های زمان — همه‌ی محاسبات تاریخ باید بر اساس منطقه‌ی زمانی خودِ شرکت باشد.

بدون این، بخشی از کد از زمان سرور (اغلب UTC) استفاده می‌کرد و بخشی از زمان شرکت.
نتیجه‌اش این بود که نزدیک نیمه‌شب، «امروزِ» سرور با «امروزِ» شرکت فرق می‌کرد و
مثلاً کارمند پیام می‌گرفت «شما هنوز ورود ثبت نکرده‌اید» در حالی که ثبت کرده بود.
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from ..database.models import Company


def company_now(company: Company) -> dt.datetime:
    """زمان فعلی به وقت محلیِ همان شرکت."""
    return dt.datetime.now(ZoneInfo(company.timezone))


def company_today(company: Company) -> dt.date:
    """تاریخ امروز به وقت محلیِ همان شرکت."""
    return company_now(company).date()
