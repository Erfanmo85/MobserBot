"""منطق کسب‌وکاری ثبت ورود/خروج کارمندان."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.models import AttendanceRecord, AttendanceStatus, Company, Employee
from .geofence import is_within_geofence


class AttendanceError(Exception):
    """خطای منطق حضور و غیاب — پیام آن مستقیماً قابل نمایش به کاربر است."""


def _now_in_company_tz(company: Company) -> dt.datetime:
    return dt.datetime.now(ZoneInfo(company.timezone))


def _parse_hhmm(value: str) -> dt.time:
    hour, minute = value.split(":")
    return dt.time(int(hour), int(minute))


def _resolve_reference_location(employee: Employee, company: Company) -> tuple[float, float, int] | None:
    """مبنای اعتبارسنجی موقعیت را برمی‌گرداند: محل کار اختصاصی کارمند در صورت وجود، وگرنه دفتر مرکزی شرکت.

    خروجی: (lat, lng, radius_m) یا None اگر هیچ‌کدام تنظیم نشده باشد.
    """
    if employee.has_custom_work_location:
        radius = employee.work_radius_m or company.geofence_radius_m
        return employee.work_lat, employee.work_lng, radius

    if company.office_lat is not None and company.office_lng is not None:
        return company.office_lat, company.office_lng, company.geofence_radius_m

    return None


async def _get_today_record(
    session: AsyncSession, employee: Employee, today: dt.date
) -> AttendanceRecord | None:
    result = await session.execute(
        select(AttendanceRecord).where(
            AttendanceRecord.employee_id == employee.id,
            AttendanceRecord.date == today,
        )
    )
    return result.scalar_one_or_none()


async def check_in(
    session: AsyncSession,
    employee: Employee,
    company: Company,
    lat: float | None,
    lng: float | None,
    gps_verified: bool | None = None,
) -> AttendanceRecord:
    """ثبت ورود کارمند. در صورت خطا AttendanceError صادر می‌شود.

    gps_verified صرفاً برای گزارش ذخیره می‌شود و هیچ‌وقت باعث رد شدن ثبت نمی‌شود.

    اگر company.require_location فعال باشد، موقعیت حتماً باید ارسال و در محدوده‌ی مجاز باشد.
    اگر مدیر این الزام را غیرفعال کرده باشد، موقعیت (در صورت ارسال) صرفاً برای درج در گزارش
    ذخیره می‌شود و اعتبارسنجی فاصله انجام نمی‌گیرد.
    """
    if company.require_location:
        reference = _resolve_reference_location(employee, company)
        if reference is None:
            raise AttendanceError(
                "⚠️ موقعیت محل کار هنوز توسط مدیر تنظیم نشده است. لطفاً موضوع را با مدیر خود مطرح کنید."
            )
        if lat is None or lng is None:
            raise AttendanceError("⚠️ ارسال موقعیت برای ثبت ورود در این شرکت الزامی است.")

        ref_lat, ref_lng, radius_m = reference
        within, distance = is_within_geofence(lat, lng, ref_lat, ref_lng, radius_m)
        if not within:
            raise AttendanceError(
                f"❌ موقعیت شما حدود {int(distance)} متر با محل کار تعیین‌شده فاصله دارد "
                f"(محدوده‌ی مجاز: {radius_m} متر). ثبت ورود انجام نشد."
            )

    now = _now_in_company_tz(company)
    today = now.date()

    record = await _get_today_record(session, employee, today)
    if record is not None and record.check_in_time is not None:
        raise AttendanceError("⚠️ شما امروز قبلاً ورود خود را ثبت کرده‌اید.")

    scheduled_start = dt.datetime.combine(today, _parse_hhmm(company.work_start), tzinfo=now.tzinfo)
    delay_minutes = max(0, int((now - scheduled_start).total_seconds() // 60))

    if record is None:
        record = AttendanceRecord(company_id=company.id, employee_id=employee.id, date=today)
        session.add(record)

    record.check_in_time = now.replace(tzinfo=None)
    record.check_in_lat = lat
    record.check_in_lng = lng
    record.check_in_gps_verified = gps_verified
    record.delay_minutes = delay_minutes
    record.status = (
        AttendanceStatus.LATE if delay_minutes > company.grace_minutes else AttendanceStatus.PRESENT
    )

    await session.commit()
    return record


async def check_out(
    session: AsyncSession,
    employee: Employee,
    company: Company,
    lat: float | None,
    lng: float | None,
    gps_verified: bool | None = None,
) -> AttendanceRecord:
    """ثبت خروج کارمند. در صورت خطا AttendanceError صادر می‌شود (به همان منطق require_location در check_in).

    gps_verified صرفاً برای گزارش ذخیره می‌شود و هیچ‌وقت باعث رد شدن ثبت نمی‌شود."""
    if company.require_location:
        reference = _resolve_reference_location(employee, company)
        if reference is None:
            raise AttendanceError("⚠️ موقعیت محل کار هنوز توسط مدیر تنظیم نشده است.")
        if lat is None or lng is None:
            raise AttendanceError("⚠️ ارسال موقعیت برای ثبت خروج در این شرکت الزامی است.")

        ref_lat, ref_lng, radius_m = reference
        within, distance = is_within_geofence(lat, lng, ref_lat, ref_lng, radius_m)
        if not within:
            raise AttendanceError(
                f"❌ موقعیت شما حدود {int(distance)} متر با محل کار تعیین‌شده فاصله دارد. ثبت خروج انجام نشد."
            )

    now = _now_in_company_tz(company)
    today = now.date()

    record = await _get_today_record(session, employee, today)
    if record is None or record.check_in_time is None:
        raise AttendanceError("⚠️ شما هنوز برای امروز ورود ثبت نکرده‌اید.")
    if record.check_out_time is not None:
        raise AttendanceError("⚠️ شما امروز قبلاً خروج خود را ثبت کرده‌اید.")

    scheduled_end = dt.datetime.combine(today, _parse_hhmm(company.work_end), tzinfo=now.tzinfo)
    early_leave_minutes = max(0, int((scheduled_end - now).total_seconds() // 60))

    record.check_out_time = now.replace(tzinfo=None)
    record.check_out_lat = lat
    record.check_out_lng = lng
    record.check_out_gps_verified = gps_verified
    record.early_leave_minutes = early_leave_minutes

    await session.commit()
    return record
