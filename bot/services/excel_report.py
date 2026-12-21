"""تولید فایل اکسل گزارش هفتگی حضور و غیاب با openpyxl (تاریخ شمسی + لینک نقشه‌ی موقعیت‌ها)."""

from __future__ import annotations

import datetime as dt
from io import BytesIO

import jdatetime
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.models import AttendanceRecord, Company, Employee

STATUS_LABELS_FA = {
    "present": "حاضر",
    "late": "تأخیر",
    "absent": "غایب",
    "leave": "مرخصی",
    "manual": "اصلاح دستی",
}

HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF")

MAP_LINK_LABEL = "نمایش روی نقشه"

GPS_VERIFIED_LABEL = "✅ دکمه‌ی رسمی"
GPS_UNVERIFIED_LABEL = "⚠️ نامشخص/احتمالاً دستی"
GPS_NA_LABEL = "—"


def _gps_flag_label(verified: bool | None) -> str:
    if verified is None:
        return GPS_NA_LABEL
    return GPS_VERIFIED_LABEL if verified else GPS_UNVERIFIED_LABEL


def _status_label(status: object) -> str:
    value = status.value if hasattr(status, "value") else str(status)
    return STATUS_LABELS_FA.get(value, value)


def to_jalali_str(value: dt.date) -> str:
    """تاریخ میلادی را به فرمت شمسی YYYY-MM-DD تبدیل می‌کند."""
    return jdatetime.date.fromgregorian(date=value).strftime("%Y-%m-%d")


def _google_maps_url(lat: float | None, lng: float | None) -> str | None:
    if lat is None or lng is None:
        return None
    return f"https://maps.google.com/?q={lat},{lng}"


def _set_map_link_cell(sheet, row: int, col: int, lat: float | None, lng: float | None) -> None:
    cell = sheet.cell(row=row, column=col)
    url = _google_maps_url(lat, lng)
    if url is None:
        cell.value = "—"
        return
    cell.value = MAP_LINK_LABEL
    cell.hyperlink = url
    cell.style = "Hyperlink"


async def build_weekly_report(
    session: AsyncSession, company: Company, week_start: dt.date, week_end: dt.date
) -> BytesIO:
    """گزارش اکسل حضور و غیاب یک شرکت را در بازه‌ی مشخص می‌سازد و به‌صورت BytesIO برمی‌گرداند.

    تاریخ‌ها به شمسی نمایش داده می‌شوند و در صورت وجود مختصات، دو ستون «موقعیت ورود» و
    «موقعیت خروج» به‌صورت لینک قابل‌کلیک به گوگل‌مپ اضافه می‌شوند.
    """
    result = await session.execute(
        select(AttendanceRecord, Employee)
        .join(Employee, Employee.id == AttendanceRecord.employee_id)
        .where(
            AttendanceRecord.company_id == company.id,
            AttendanceRecord.date >= week_start,
            AttendanceRecord.date <= week_end,
        )
        .order_by(Employee.full_name, AttendanceRecord.date)
    )
    rows = result.all()

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "گزارش هفتگی"
    sheet.sheet_view.rightToLeft = True

    headers = [
        "نام کارمند",
        "تاریخ (شمسی)",
        "ساعت ورود",
        "ساعت خروج",
        "دقایق تأخیر",
        "دقایق تعجیل",
        "وضعیت",
        "موقعیت ورود",
        "موقعیت خروج",
        "تأیید GPS ورود",
        "تأیید GPS خروج",
    ]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center")

    map_in_col = headers.index("موقعیت ورود") + 1
    map_out_col = headers.index("موقعیت خروج") + 1

    for record, employee in rows:
        row_idx = sheet.max_row + 1
        sheet.append(
            [
                employee.full_name,
                to_jalali_str(record.date),
                record.check_in_time.strftime("%H:%M") if record.check_in_time else "—",
                record.check_out_time.strftime("%H:%M") if record.check_out_time else "—",
                record.delay_minutes,
                record.early_leave_minutes,
                _status_label(record.status),
                None,
                None,
                _gps_flag_label(record.check_in_gps_verified),
                _gps_flag_label(record.check_out_gps_verified),
            ]
        )
        _set_map_link_cell(sheet, row_idx, map_in_col, record.check_in_lat, record.check_in_lng)
        _set_map_link_cell(sheet, row_idx, map_out_col, record.check_out_lat, record.check_out_lng)

    for column_cells in sheet.columns:
        values = [str(cell.value) for cell in column_cells if cell.value is not None]
        max_len = max((len(v) for v in values), default=10)
        sheet.column_dimensions[column_cells[0].column_letter].width = max(12, max_len + 4)

    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer
