"""مدل‌های SQLAlchemy — طرح دیتابیس SQL برای مبصر.

سازگار با هر دیتابیس SQL پشتیبانی‌شده توسط SQLAlchemy (پیش‌فرض: SQLite، برای Production: PostgreSQL).
"""

from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _utcnow_naive() -> dt.datetime:
    """زمان فعلی UTC را بدون tzinfo برمی‌گرداند (برای فیلدهای صرفاً ثبت‌وقایع مثل created_at)."""
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def _enum_column(enum_cls: type[enum.Enum], **kwargs):
    """ستون Enum که مقدار (value) به‌جای نام (name) عضو در دیتابیس ذخیره می‌شود."""
    return SAEnum(enum_cls, values_callable=lambda e: [member.value for member in e], **kwargs)


# ---------------------------------------------------------------------------
# شرکت‌ها
# ---------------------------------------------------------------------------


class CompanyStatus(str, enum.Enum):
    PENDING = "pending"        # در انتظار تأیید ادمین کل
    ACTIVE = "active"          # فعال و دارای اشتراک معتبر
    REJECTED = "rejected"      # درخواست رد شده
    EXPIRED = "expired"        # اشتراک منقضی شده
    SUSPENDED = "suspended"    # به‌صورت دستی توسط ادمین کل معلق شده


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    owner_telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    owner_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)

    status: Mapped[CompanyStatus] = mapped_column(
        _enum_column(CompanyStatus), default=CompanyStatus.PENDING, index=True
    )

    # موقعیت دفتر — مبنای محاسبه‌ی Geofence. اگر مدیر اصلاً نخواهد موقعیت‌سنجی کند،
    # require_location را False می‌کند و دیگر نیازی به مقداردهی این دو فیلد نیست.
    office_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    office_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    geofence_radius_m: Mapped[int] = mapped_column(Integer, default=150)
    require_location: Mapped[bool] = mapped_column(Boolean, default=True)

    # ساعات کاری به فرمت "HH:MM"
    work_start: Mapped[str] = mapped_column(String(5), default="08:30")
    work_end: Mapped[str] = mapped_column(String(5), default="17:00")
    grace_minutes: Mapped[int] = mapped_column(Integer, default=15)

    # روزهای تعطیل هفتگی: رشته‌ای از اعداد جدا شده با کاما (0=دوشنبه ... 6=یکشنبه). پیش‌فرض «4» یعنی جمعه.
    weekly_off_days: Mapped[str] = mapped_column(String(20), default="4")

    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Tehran")
    subscription_expiry: Mapped[dt.date | None] = mapped_column(Date, nullable=True)

    # آخرین تاریخی که گزارش خودکار غایبان پایان‌روز برای این شرکت ارسال شده (جلوگیری از ارسال تکراری)
    last_absentee_report_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)

    invite_token: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow_naive)

    employees: Mapped[list[Employee]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    attendance_records: Mapped[list[AttendanceRecord]] = relationship(back_populates="company")
    managers: Mapped[list[CompanyManager]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )

    def weekly_off_set(self) -> set[int]:
        return {int(x) for x in self.weekly_off_days.split(",") if x.strip().isdigit()}


# ---------------------------------------------------------------------------
# مدیران کمکی شرکت (دسترسی پنل مدیریت، غیر از مالک اصلی)
# ---------------------------------------------------------------------------


class CompanyManager(Base):
    __tablename__ = "company_managers"
    __table_args__ = (UniqueConstraint("company_id", "telegram_id", name="uq_company_manager"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    added_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow_naive)

    company: Mapped[Company] = relationship(back_populates="managers")


# ---------------------------------------------------------------------------
# کارمندان
# ---------------------------------------------------------------------------


class EmployeeStatus(str, enum.Enum):
    INVITED = "invited"    # توسط مدیر اضافه شده، هنوز ربات را استارت نکرده
    ACTIVE = "active"      # هویتش تأیید و به تلگرام متصل شده
    INACTIVE = "inactive"  # غیرفعال‌شده توسط مدیر شرکت


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (UniqueConstraint("company_id", "phone_number", name="uq_company_phone"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)

    telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    phone_number: Mapped[str] = mapped_column(String(32), index=True)

    status: Mapped[EmployeeStatus] = mapped_column(
        _enum_column(EmployeeStatus), default=EmployeeStatus.INVITED, index=True
    )
    joined_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)

    # محل کار اختصاصی (اختیاری) — برای کارمندانی که در شعبه/سایتی جدا از دفتر مرکزی شرکت کار می‌کنند.
    # اگر مقداردهی نشود، ورود/خروج این کارمند نسبت به موقعیت دفتر مرکزی شرکت اعتبارسنجی می‌شود.
    work_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    work_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    work_radius_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    work_location_label: Mapped[str | None] = mapped_column(String(120), nullable=True)

    company: Mapped[Company] = relationship(back_populates="employees")
    attendance_records: Mapped[list[AttendanceRecord]] = relationship(
        back_populates="employee", cascade="all, delete-orphan"
    )

    @property
    def has_custom_work_location(self) -> bool:
        return self.work_lat is not None and self.work_lng is not None


# ---------------------------------------------------------------------------
# رکوردهای حضور و غیاب
# ---------------------------------------------------------------------------


class AttendanceStatus(str, enum.Enum):
    PRESENT = "present"
    LATE = "late"
    ABSENT = "absent"
    LEAVE = "leave"
    MANUAL = "manual"   # اصلاح دستی توسط مدیر شرکت


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("employee_id", "date", name="uq_employee_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)

    date: Mapped[dt.date] = mapped_column(Date, index=True)

    check_in_time: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    check_in_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    check_in_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    check_out_time: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    check_out_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    check_out_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    # هیچ‌وقت باعث رد شدن ثبت نمی‌شود — فقط یک نشانه‌ی نرم برای گزارش مدیر است:
    # True یعنی موقعیت نشانه‌ی خوانشِ واقعیِ GPS داشته (از دکمه‌ی رسمی)، False یعنی این
    # نشانه‌ها را نداشته (احتمال انتخاب دستی از نقشه یا فوروارد شدن)، None یعنی هنوز موقعیتی
    # برای این رویداد ثبت نشده.
    check_in_gps_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    check_out_gps_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    delay_minutes: Mapped[int] = mapped_column(Integer, default=0)
    early_leave_minutes: Mapped[int] = mapped_column(Integer, default=0)

    status: Mapped[AttendanceStatus] = mapped_column(
        _enum_column(AttendanceStatus), default=AttendanceStatus.PRESENT, index=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    company: Mapped[Company] = relationship(back_populates="attendance_records")
    employee: Mapped[Employee] = relationship(back_populates="attendance_records")


# ---------------------------------------------------------------------------
# لاگ عملیات حساس (برای اصلاحات دستی و اقدامات ادمین)
# ---------------------------------------------------------------------------


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    action: Mapped[str] = mapped_column(String(255))
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow_naive)
