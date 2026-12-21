"""فیلترهای تشخیص نقش کاربر (ادمین کل / مدیر شرکت / کارمند فعال).

فیلترهایی که دیکشنری برمی‌گردانند، مقادیرشان به‌صورت خودکار توسط aiogram
به آرگومان‌های هندلر (مثل company یا employee) تزریق می‌شوند.
"""

from __future__ import annotations

from typing import Any

from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings
from .database.models import (
    Company,
    CompanyManager,
    CompanyStatus,
    Employee,
    EmployeeStatus,
)
from .keyboards.reply import ALL_MENU_TEXTS


class IsSuperAdmin(BaseFilter):
    """کاربر را در صورت بودن در فهرست ادمین‌های کل تأیید می‌کند."""

    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user and user.id in settings.super_admin_ids)


class IsCompanyOwner(BaseFilter):
    """کاربر را در صورت مدیر اصلی یا مدیر کمکیِ یک شرکتِ فعال بودن تأیید می‌کند.

    رکورد شرکت را در data['company'] و اینکه آیا مالک اصلی است یا مدیر کمکی را
    در data['is_primary_owner'] تزریق می‌کند (برخی اقدامات حساس مثل افزودن/حذف
    مدیر کمکی، فقط برای مالک اصلی مجاز است).
    """

    async def __call__(self, event: TelegramObject, session: AsyncSession) -> bool | dict[str, Any]:
        user = getattr(event, "from_user", None)
        if not user:
            return False

        result = await session.execute(
            select(Company).where(
                Company.status == CompanyStatus.ACTIVE,
                or_(
                    Company.owner_telegram_id == user.id,
                    Company.id.in_(
                        select(CompanyManager.company_id).where(CompanyManager.telegram_id == user.id)
                    ),
                ),
            )
        )
        # .first() و نه scalar_one_or_none(): اگر کاربری هم‌زمان مالک یک شرکت و مدیر کمکی
        # شرکت دیگری باشد، scalar_one_or_none خطای MultipleResultsFound می‌داد و عملاً ربات
        # برای آن کاربر در هر پیام کرش می‌کرد. مالکیتِ خود فرد در اولویت است.
        companies = result.scalars().all()
        if not companies:
            return False
        company = next((c for c in companies if c.owner_telegram_id == user.id), companies[0])
        return {"company": company, "is_primary_owner": company.owner_telegram_id == user.id}


async def find_managed_company(session: AsyncSession, telegram_id: int) -> Company | None:
    """شرکتی را که این کاربر مالک اصلی یا مدیر کمکیِ آن است برمی‌گرداند (صرفاً اگر شرکت فعال باشد).

    برای مسیرهایی مثل /start و نمایش راهنما استفاده می‌شود که خارج از زنجیره‌ی فیلترهای
    router قرار دارند و باید همان منطق تشخیص نقش IsCompanyOwner را مستقیماً صدا بزنند.
    """
    result = await session.execute(
        select(Company).where(
            Company.status == CompanyStatus.ACTIVE,
            or_(
                Company.owner_telegram_id == telegram_id,
                Company.id.in_(
                    select(CompanyManager.company_id).where(CompanyManager.telegram_id == telegram_id)
                ),
            ),
        )
    )
    companies = result.scalars().all()
    if not companies:
        return None
    return next((c for c in companies if c.owner_telegram_id == telegram_id), companies[0])


class IsActiveEmployee(BaseFilter):
    """کاربر را در صورت کارمندِ فعالِ یک شرکتِ فعال بودن تأیید می‌کند و رکوردها را تزریق می‌کند."""

    async def __call__(self, event: TelegramObject, session: AsyncSession) -> bool | dict[str, Any]:
        user = getattr(event, "from_user", None)
        if not user:
            return False

        result = await session.execute(
            select(Employee).where(
                Employee.telegram_id == user.id,
                Employee.status == EmployeeStatus.ACTIVE,
            )
        )
        employee = result.scalar_one_or_none()
        if employee is None:
            return False

        company_result = await session.execute(
            select(Company).where(
                Company.id == employee.company_id,
                Company.status == CompanyStatus.ACTIVE,
            )
        )
        company = company_result.scalar_one_or_none()
        if company is None:
            return False

        return {"employee": employee, "company": company}


class NotMenuButton(BaseFilter):
    """جلوگیری از قورت‌شدن یک پیام توسط هندلرهای FSM، وقتی متن ارسالی در واقع یکی از
    دکمه‌های ثابت منو یا یک دستور اسلش (/...) است.

    بدون این فیلتر، اگر کاربر وسط یک فرآیند چندمرحله‌ای (مثل افزودن کارمند) به‌اشتباه
    دکمه‌ی دیگری از منو را بزند، آن هندلرِ در-حال-انتظار متن دکمه را به‌عنوان ورودی
    (مثلاً به‌عنوان نام یا شماره‌ی کارمند) قبول می‌کند و کاربر گیر می‌افتد. با این فیلتر،
    چنین پیامی رد می‌شود تا هندلر واقعیِ آن دکمه (که جایی دیگر ثبت شده) اجرا شود.
    """

    async def __call__(self, event: TelegramObject) -> bool:
        text = getattr(event, "text", None)
        if text is None:
            return True
        if text.startswith("/"):
            return False
        return text not in ALL_MENU_TEXTS
