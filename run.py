"""نقطه‌ی ورود جایگزین برای هاست‌هایی مثل KataBump که یک فایل پایتون را مستقیم اجرا
می‌کنند (python run.py) نه با پرچم -m (python -m bot.main).

دلیل نیاز به این فایل: کدهای داخل پوشه‌ی bot/ از importهای نسبی (relative import،
مثل `from ..config import settings`) استفاده می‌کنند. این نوع import فقط وقتی کار
می‌کند که پایتون بسته‌ی bot را به‌عنوان یک package وارد کند — دقیقاً همان کاری که
`python -m bot.main` یا `from bot.main import main` انجام می‌دهد، اما اجرای مستقیم
فایل `bot/main.py` (`python bot/main.py`) این کار را نمی‌کند و با خطای
«attempted relative import with no known parent package» متوقف می‌شود.

روی هاست‌های عادی (مثل VPS خودتان) همچنان از دستور اصلی استفاده کنید:
    python -m bot.main

این فایل را فقط برای هاست‌هایی که اجازه‌ی تعیین دستور دلخواه نمی‌دهند و فقط یک
«فایل اصلی» از شما می‌خواهند (مثل KataBump) لازم دارید — در تنظیمات «Startup» آن‌ها،
همین فایل (run.py) را به‌عنوان فایل اصلی معرفی کنید.
"""

from __future__ import annotations

import asyncio

from bot.main import main

if __name__ == "__main__":
    asyncio.run(main())
