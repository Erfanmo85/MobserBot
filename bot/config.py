"""تنظیمات کلی ربات، خوانده‌شده از متغیرهای محیطی (فایل .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _parse_admin_ids(raw: str) -> frozenset[int]:
    return frozenset(int(x) for x in raw.split(",") if x.strip().isdigit())


@dataclass(frozen=True)
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    database_url: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///mobser.db")
    super_admin_ids: frozenset[int] = field(
        default_factory=lambda: _parse_admin_ids(os.getenv("SUPER_ADMIN_IDS", ""))
    )
    default_timezone: str = os.getenv("DEFAULT_TIMEZONE", "Asia/Tehran")

    # روز هفته برای ارسال گزارش: 0=دوشنبه ... 4=جمعه ... 6=یکشنبه (مطابق APScheduler و date.weekday())
    weekly_report_weekday: int = int(os.getenv("WEEKLY_REPORT_WEEKDAY", "4"))
    weekly_report_hour: int = int(os.getenv("WEEKLY_REPORT_HOUR", "9"))

    # هر چند دقیقه یک‌بار وضعیت پایان‌روزِ شرکت‌ها بررسی شود (چون هر شرکت ساعت کاری خودش را دارد)
    absentee_check_interval_minutes: int = int(os.getenv("ABSENTEE_CHECK_INTERVAL_MINUTES", "10"))

    default_geofence_radius_m: int = 150
    default_grace_minutes: int = 15
    default_work_start: str = "08:30"
    default_work_end: str = "17:00"
    default_subscription_days: int = 30

    # آیدی تلگرام ادمین برای هماهنگی پرداخت اشتراک، پیش از تأیید ثبت‌نام شرکت
    admin_contact_username: str = os.getenv("ADMIN_CONTACT_USERNAME", "@erfan_Turk2006")

    # آدرس عمومی HTTPS صفحه‌ی Mini App برای ارسال قطعی موقعیت (اختیاری). اگر خالی باشد،
    # کارمندان همچنان با دکمه‌ی معمولی request_location کار می‌کنند (طرح نرمِ فعلی).
    # اگر پر شود، دکمه‌ی ثبت ورود/خروج به‌جای دکمه‌ی معمولی، این Mini App را باز می‌کند —
    # جایی که تنها راه ارسال موقعیت، فراخوانی مستقیم GPS مرورگر است (بدون امکان انتخاب دستی).
    webapp_url: str = os.getenv("WEBAPP_URL", "").strip().rstrip("/")


settings = Settings()
