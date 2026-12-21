"""هندلرهای تعامل روزانه‌ی کارمند: ثبت ورود/خروج و مشاهده‌ی سابقه."""

from __future__ import annotations

import datetime as dt
import json

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database.models import AttendanceRecord, Company, Employee
from ..filters import IsActiveEmployee
from ..keyboards.reply import employee_main_kb, location_request_kb, webapp_location_kb
from ..services.attendance import AttendanceError, check_in, check_out
from ..services.excel_report import STATUS_LABELS_FA, to_jalali_str
from ..services.geofence import classify_employee_location
from ..services.timeutil import company_today

router = Router(name="employee")


def _check_in_out_kb(label: str, action: str):
    """اگر مدیر سامانه یک Mini App برای موقعیت پیکربندی کرده باشد (WEBAPP_URL)، از آن استفاده
    می‌شود — قطعی است چون تنها راه ارسال موقعیت در آن صفحه، GPS واقعی مرورگر است. در غیر این
    صورت به دکمه‌ی معمولی تلگرام برمی‌گردیم (که نتیجه‌اش فقط به‌صورت نرم بررسی می‌شود)."""
    if settings.webapp_url:
        return webapp_location_kb(label, settings.webapp_url, action)
    return location_request_kb(label)


@router.message(F.text == "✅ ثبت ورود", IsActiveEmployee())
async def request_check_in_location(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "برای ثبت ورود، موقعیت فعلی خود را با دکمه‌ی زیر ارسال کنید.\n"
        "⚠️ لطفاً حتماً از همین دکمه استفاده کنید تا موقعیت مستقیماً از GPS گوشی شما خوانده شود.",
        reply_markup=_check_in_out_kb("📍 ارسال موقعیت برای ثبت ورود", "check_in"),
    )


@router.message(F.text == "🚪 ثبت خروج", IsActiveEmployee())
async def request_check_out_location(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "برای ثبت خروج، موقعیت فعلی خود را با دکمه‌ی زیر ارسال کنید.",
        reply_markup=_check_in_out_kb("📍 ارسال موقعیت برای ثبت خروج", "check_out"),
    )


# پیامی که به کارمند نشان داده می‌شود وقتی موقعیتش نشانه‌ی خوانش واقعیِ GPS ندارد.
# هیچ‌وقت ثبت را رد نمی‌کند — فقط هشدار می‌دهد و توضیح می‌دهد که این مورد در گزارش دیده می‌شود.
_UNVERIFIED_WARNING = (
    "\n\n⚠️ این موقعیت نشانه‌ی خوانش مستقیم از GPS را نداشت (شبیه انتخاب دستی روی نقشه یا "
    "فوروارد‌شده است). ثبتتان انجام شد، ولی این مورد در گزارش برای مدیرتان قابل مشاهده است. "
    "لطفاً همیشه خودتان همان لحظه روی دکمه‌ی آبیِ ارسال موقعیت بزنید."
)


async def _process_attendance(
    message: Message,
    employee: Employee,
    company: Company,
    session: AsyncSession,
    lat: float,
    lng: float,
    gps_verified: bool,
) -> None:
    """منطق مشترک ثبت ورود/خروج — چه موقعیت از دکمه‌ی معمولی تلگرام آمده باشد، چه از Mini App."""
    warning = "" if gps_verified else _UNVERIFIED_WARNING
    today = company_today(company)  # وقتِ خودِ شرکت، نه سرور — برای جلوگیری از تناقض نزدیک نیمه‌شب

    today_record = (
        await session.execute(
            select(AttendanceRecord).where(
                AttendanceRecord.employee_id == employee.id,
                AttendanceRecord.date == today,
            )
        )
    ).scalar_one_or_none()

    try:
        if today_record is None or today_record.check_in_time is None:
            record = await check_in(session, employee, company, lat, lng, gps_verified=gps_verified)
            extra = f"\n⏰ تأخیر: {record.delay_minutes} دقیقه" if record.delay_minutes > 0 else ""
            await message.answer(
                f"✅ ورود شما ثبت شد.\n🕒 ساعت: {record.check_in_time.strftime('%H:%M')}{extra}{warning}",
                reply_markup=employee_main_kb(),
            )
        else:
            record = await check_out(session, employee, company, lat, lng, gps_verified=gps_verified)
            await message.answer(
                f"✅ خروج شما ثبت شد.\n🕒 ساعت: {record.check_out_time.strftime('%H:%M')}{warning}",
                reply_markup=employee_main_kb(),
            )
    except AttendanceError as exc:
        await message.answer(str(exc), reply_markup=employee_main_kb())


@router.message(F.location, IsActiveEmployee())
async def handle_location(
    message: Message, employee: Employee, company: Company, session: AsyncSession
) -> None:
    # این یک قفل نیست — موقعیت همیشه پذیرفته می‌شود. gps_verified فقط یک نشانه‌ی نرم برای
    # گزارش است، چون هیچ فیلد قابل‌اعتمادی در Bot API برای اثبات قطعیِ «این از دکمه اومد یا
    # نه» وجود ندارد (تجربه‌ی قبلی نشان داد سخت‌گیری روی این فیلدها کاربران واقعی را هم رد می‌کرد).
    gps_verified, _reason = classify_employee_location(
        message.location.horizontal_accuracy,
        message.location.live_period,
        message.forward_origin is not None,
    )
    await _process_attendance(
        message, employee, company, session,
        message.location.latitude, message.location.longitude, gps_verified,
    )


@router.message(F.web_app_data, IsActiveEmployee())
async def handle_webapp_data(
    message: Message, employee: Employee, company: Company, session: AsyncSession
) -> None:
    """موقعیت ارسالی از Mini App — برخلاف دکمه‌ی معمولی، اینجا تنها راه ارسال، فراخوانی
    مستقیم navigator.geolocation در مرورگر است (صفحه‌ی ما هیچ امکان انتخاب دستی نقشه ندارد)،
    پس این سیگنال بسیار قابل‌اعتمادتر از دکمه‌ی معمولی تلگرام است."""
    try:
        payload = json.loads(message.web_app_data.data)
        lat = float(payload["lat"])
        lng = float(payload["lng"])
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        await message.answer(
            "❌ داده‌ی ارسالی از صفحه‌ی موقعیت قابل‌خواندن نبود. لطفاً دوباره تلاش کنید.",
            reply_markup=employee_main_kb(),
        )
        return

    await _process_attendance(message, employee, company, session, lat, lng, gps_verified=True)


@router.message(F.text == "📋 سابقه این هفته", IsActiveEmployee())
async def weekly_history(
    message: Message, employee: Employee, company: Company, session: AsyncSession, state: FSMContext
) -> None:
    await state.clear()
    today = company_today(company)
    week_start = today - dt.timedelta(days=6)

    records = (
        await session.execute(
            select(AttendanceRecord)
            .where(AttendanceRecord.employee_id == employee.id, AttendanceRecord.date >= week_start)
            .order_by(AttendanceRecord.date)
        )
    ).scalars().all()

    if not records:
        await message.answer("رکوردی برای هفت روز اخیر ثبت نشده است.")
        return

    lines = ["📋 سابقه‌ی هفت روز اخیر شما:\n"]
    for r in records:
        check_in_str = r.check_in_time.strftime("%H:%M") if r.check_in_time else "—"
        check_out_str = r.check_out_time.strftime("%H:%M") if r.check_out_time else "—"
        status_fa = STATUS_LABELS_FA.get(r.status.value, r.status.value)
        lines.append(
            f"{to_jalali_str(r.date)} | ورود: {check_in_str} | خروج: {check_out_str} | وضعیت: {status_fa}"
        )

    await message.answer("\n".join(lines))
