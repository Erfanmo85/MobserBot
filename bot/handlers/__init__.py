"""تجمیع تمام روترهای هندلر در یک روتر ریشه."""

from __future__ import annotations

from aiogram import Router

from .common import router as common_router
from .employee import router as employee_router
from .owner import router as owner_router
from .super_admin import router as super_admin_router


def get_root_router() -> Router:
    """روتر ریشه را با ترتیب درست اولویت می‌سازد.

    ترتیب مهم است: روتر ادمین کل ابتدا بررسی می‌شود (چون فیلتر خودش را دارد و
    برای غیر-ادمین‌ها بی‌اثر است)، سپس common (که /start و ثبت‌نام‌ها را مدیریت
    می‌کند)، و در پایان owner/employee که فیلترهای نقش‌محور خودشان را دارند.
    """
    root = Router(name="root")
    root.include_router(super_admin_router)
    root.include_router(common_router)
    root.include_router(owner_router)
    root.include_router(employee_router)
    return root
