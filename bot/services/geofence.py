"""محاسبه‌ی فاصله‌ی جغرافیایی برای اعتبارسنجی موقعیت (Geofence)."""

from __future__ import annotations

import math

EARTH_RADIUS_M = 6_371_000  # شعاع میانگین کره‌ی زمین بر حسب متر


def haversine_distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """فاصله‌ی بین دو نقطه‌ی جغرافیایی را بر حسب متر با فرمول Haversine محاسبه می‌کند."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def is_within_geofence(
    lat: float, lng: float, office_lat: float, office_lng: float, radius_m: float
) -> tuple[bool, float]:
    """بررسی می‌کند که آیا نقطه‌ی داده‌شده داخل شعاع مجاز اطراف دفتر شرکت است یا نه.

    خروجی: (درون‌محدوده‌بودن، فاصله‌ی دقیق بر حسب متر)
    """
    distance = haversine_distance_m(lat, lng, office_lat, office_lng)
    return distance <= radius_m, distance


def classify_employee_location(
    horizontal_accuracy: float | None,
    live_period: int | None,
    is_forwarded: bool,
) -> tuple[bool, str | None]:
    """تعیین می‌کند که آیا یک موقعیتِ ارسالیِ کارمند قابل قبول است یا نه.

    محدودیت واقعی پلتفرم: Telegram Bot API هیچ فیلدی ندارد که بگوید «این پیام از دکمه‌ی
    request_location آمده یا از منوی پیوست». پس نمی‌توان صددرصد فهمید. اما دو سیگنال
    واقعی و قابل‌اتکا وجود دارد که ترفندهای رایج را می‌گیرد:

    ۱) پیام فوروارد شده: اگر کارمند موقعیت کسِ دیگری را فوروارد کند، حتماً باید رد شود.
       این حالت قطعی است و همیشه بررسی می‌شود.

    ۲) horizontal_accuracy یا live_period: وقتی موقعیت واقعاً از حسگر GPS خوانده شده باشد
       (چه با دکمه‌ی معمولی، چه به‌صورت Live Location)، تلگرامِ موبایل یکی از این دو را
       پر می‌کند. نقطه‌ای که دستی روی نقشه انتخاب شده هیچ‌کدام را ندارد.

    خروجی: (قابل‌قبول بودن، دلیل رد در صورت رد شدن)
    """
    if is_forwarded:
        return False, "forwarded"
    if horizontal_accuracy is None and live_period is None:
        return False, "no_gps_signal"
    return True, None
