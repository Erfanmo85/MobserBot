"""وظایف زمان‌بندی‌شده‌ی پس‌زمینه: گزارش پایان‌روز غایبان، گزارش هفتگی، انقضای اشتراک."""

from __future__ import annotations

import datetime as dt
import logging
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.types import BufferedInputFile
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database.db import get_session
from ..database.models import (
    AttendanceRecord,
    AttendanceStatus,
    Company,
    CompanyManager,
    CompanyStatus,
    Employee,
    EmployeeStatus,
)
from ..services.excel_report import build_weekly_report

logger = logging.getLogger("mobser.scheduler")


def _parse_hhmm(value: str) -> dt.time:
    hour, minute = value.split(":")
    return dt.time(int(hour), int(minute))


async def _company_recipients(session: AsyncSession, company: Company) -> list[int]:
    """آیدی تلگرام مالک اصلی به‌همراه همه‌ی مدیران کمکی یک شرکت را برمی‌گرداند."""
    manager_ids = (
        await session.execute(select(CompanyManager.telegram_id).where(CompanyManager.company_id == company.id))
    ).scalars().all()
    return [company.owner_telegram_id, *manager_ids]


async def _mark_company_absences(session: AsyncSession, company: Company, today: dt.date) -> list[Employee]:
    """کارمندان فعالی که امروز ورود ثبت نکرده‌اند را غایب علامت می‌زند و فهرست آن‌ها را برمی‌گرداند."""
    employees = (
        await session.execute(
            select(Employee).where(Employee.company_id == company.id, Employee.status == EmployeeStatus.ACTIVE)
        )
    ).scalars().all()

    absentees: list[Employee] = []
    for employee in employees:
        existing = (
            await session.execute(
                select(AttendanceRecord).where(
                    AttendanceRecord.employee_id == employee.id, AttendanceRecord.date == today
                )
            )
        ).scalar_one_or_none()

        if existing is None:
            session.add(
                AttendanceRecord(
                    company_id=company.id, employee_id=employee.id, date=today, status=AttendanceStatus.ABSENT
                )
            )
            absentees.append(employee)
        elif existing.status == AttendanceStatus.ABSENT:
            absentees.append(employee)

    return absentees


async def send_daily_absentee_reports(bot: Bot) -> None:
    """برای هر شرکت فعال، دقیقاً یک‌بار در روز و کمی پس از پایان ساعت کاریِ همان شرکت (به‌وقت محلی
    خودش)، غایبان امروز را علامت می‌زند و فهرستشان را به مالک و مدیران کمکی شرکت ارسال می‌کند.

    این Job هر چند دقیقه یک‌بار اجرا می‌شود (نه یک ساعت ثابت سراسری)، چون هر شرکت می‌تواند
    ساعت کاری متفاوتی داشته باشد؛ فیلد last_absentee_report_date از ارسال تکراری در یک روز
    جلوگیری می‌کند.
    """
    async with get_session() as session:
        companies = (
            await session.execute(select(Company).where(Company.status == CompanyStatus.ACTIVE))
        ).scalars().all()

        for company in companies:
            now = dt.datetime.now(ZoneInfo(company.timezone))
            today = now.date()

            if company.last_absentee_report_date == today:
                continue
            if today.weekday() in company.weekly_off_set():
                continue

            cutoff = dt.datetime.combine(
                today, _parse_hhmm(company.work_end), tzinfo=now.tzinfo
            ) + dt.timedelta(minutes=company.grace_minutes)
            if now < cutoff:
                continue

            absentees = await _mark_company_absences(session, company, today)
            company.last_absentee_report_date = today
            await session.commit()

            if absentees:
                names = "\n".join(f"• {e.full_name} ({e.phone_number})" for e in absentees)
                text = f"📋 گزارش پایان‌روزِ «{company.name}» ({today}):\n\n❌ غایبان امروز:\n{names}"
            else:
                text = f"📋 گزارش پایان‌روزِ «{company.name}» ({today}):\n\n✅ امروز هیچ غایبی ثبت نشد."

            for chat_id in await _company_recipients(session, company):
                try:
                    await bot.send_message(chat_id, text)
                except Exception:
                    logger.exception("ارسال گزارش پایان‌روز به %s برای شرکت %s ناموفق بود.", chat_id, company.id)


async def send_weekly_reports(bot: Bot) -> None:
    """گزارش هفتگی هر شرکت فعال را می‌سازد و به پیوی مدیر شرکت ارسال می‌کند."""
    async with get_session() as session:
        companies = (
            await session.execute(select(Company).where(Company.status == CompanyStatus.ACTIVE))
        ).scalars().all()

        for company in companies:
            today = dt.datetime.now(ZoneInfo(company.timezone)).date()
            week_start = today - dt.timedelta(days=6)

            buffer = await build_weekly_report(session, company, week_start, today)
            file = BufferedInputFile(buffer.read(), filename=f"report-{company.id}-{today}.xlsx")

            for chat_id in await _company_recipients(session, company):
                try:
                    await bot.send_document(
                        chat_id=chat_id,
                        document=file,
                        caption=(
                            f"📊 گزارش هفتگی حضور و غیاب «{company.name}»\n"
                            f"بازه: {week_start} تا {today}"
                        ),
                    )
                except Exception:
                    logger.exception("ارسال گزارش هفتگی به %s برای شرکت %s ناموفق بود.", chat_id, company.id)


async def check_subscription_expiry(bot: Bot) -> None:
    """اشتراک‌های نزدیک به انقضا را هشدار می‌دهد و اشتراک‌های منقضی‌شده را غیرفعال می‌کند."""
    async with get_session() as session:
        companies = (
            await session.execute(select(Company).where(Company.status == CompanyStatus.ACTIVE))
        ).scalars().all()
        today = dt.date.today()

        for company in companies:
            if company.subscription_expiry is None:
                continue
            days_left = (company.subscription_expiry - today).days

            if days_left == 3:
                try:
                    await bot.send_message(
                        company.owner_telegram_id,
                        f"⏳ اشتراک شرکت «{company.name}» تا ۳ روز دیگر ({company.subscription_expiry}) "
                        "منقضی می‌شود. برای تمدید با ادمین سامانه در تماس باشید.",
                    )
                except Exception:
                    logger.exception("ارسال هشدار انقضا به شرکت %s ناموفق بود.", company.id)

            elif days_left < 0:
                company.status = CompanyStatus.EXPIRED
                try:
                    await bot.send_message(
                        company.owner_telegram_id,
                        f"🔒 اشتراک شرکت «{company.name}» به پایان رسید و دسترسی ربات غیرفعال شد.",
                    )
                except Exception:
                    logger.exception("اطلاع‌رسانی انقضا به شرکت %s ناموفق بود.", company.id)

        await session.commit()


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=settings.default_timezone)

    scheduler.add_job(
        send_daily_absentee_reports,
        IntervalTrigger(minutes=settings.absentee_check_interval_minutes),
        args=[bot],
        id="send_daily_absentee_reports",
    )
    scheduler.add_job(
        send_weekly_reports,
        CronTrigger(
            day_of_week=settings.weekly_report_weekday,
            hour=settings.weekly_report_hour,
            minute=0,
        ),
        args=[bot],
        id="send_weekly_reports",
    )
    scheduler.add_job(
        check_subscription_expiry,
        CronTrigger(hour=1, minute=0),
        args=[bot],
        id="check_subscription_expiry",
    )

    return scheduler
