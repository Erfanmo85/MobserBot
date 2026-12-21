"""هندلرهای مشترک: /start و مسیریابی بر اساس نقش، ثبت‌نام شرکت و اتصال کارمند."""

from __future__ import annotations

import datetime as dt

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..content.guides import EMPLOYEE_GUIDE, OWNER_GUIDE
from ..database.models import Company, CompanyStatus, Employee, EmployeeStatus
from ..filters import find_managed_company
from ..keyboards.inline import welcome_kb
from ..keyboards.reply import (
    contact_request_kb,
    employee_main_kb,
    owner_main_kb,
    remove_kb,
)
from ..services.command_menus import (
    DEFAULT_COMMANDS,
    EMPLOYEE_COMMANDS,
    OWNER_COMMANDS,
    SUPER_ADMIN_COMMANDS,
    apply_role_commands,
)
from ..services.phone import normalize_phone
from ..states.forms import CompanyRegistration, EmployeeRegistration

router = Router(name="common")


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext, session: AsyncSession) -> None:
    token = command.args
    user_id = message.from_user.id

    # ۱) استارت از طریق لینک دعوت یک شرکت (ثبت‌نام کارمند)
    if token:
        result = await session.execute(select(Company).where(Company.invite_token == token))
        company = result.scalar_one_or_none()

        if company is None:
            await message.answer("لینک دعوت نامعتبر است. لطفاً لینک صحیح را از مدیر شرکت خود دریافت کنید.")
            return
        if company.status != CompanyStatus.ACTIVE:
            await message.answer(f"شرکت «{company.name}» در حال حاضر فعال نیست. لطفاً بعداً تلاش کنید.")
            return

        await state.update_data(company_id=company.id)
        await state.set_state(EmployeeRegistration.waiting_contact)
        await message.answer(
            f"👋 به ربات حضور و غیاب «{company.name}» خوش آمدید.\n"
            "برای تکمیل ثبت‌نام، لطفاً شماره تماسی که نزد مدیر شرکت ثبت شده را با دکمه‌ی زیر ارسال کنید.",
            reply_markup=contact_request_kb(),
        )
        return

    # ۲) ادمین کل
    if user_id in settings.super_admin_ids:
        await apply_role_commands(message.bot, user_id, SUPER_ADMIN_COMMANDS)
        await message.answer(
            "🛡️ به پنل ادمین کل *مبصر* خوش آمدید.\n\n"
            "دستورات در دسترس (از منوی دستورات کنار جعبه‌ی پیام هم در دسترس‌اند):\n"
            "/pending — درخواست‌های در انتظار تأیید\n"
            "/companies — فهرست همه‌ی شرکت‌ها\n"
            "/company_employees <شناسه> — کارمندان یک شرکت خاص\n"
            "/all_reports — گزارش هفتگی همه‌ی شرکت‌های فعال\n"
            "/extend — تمدید اشتراک یک شرکت\n"
            "/broadcast — ارسال پیام همگانی (متن، عکس یا فایل) به همه‌ی کاربران",
            parse_mode="Markdown",
        )
        return

    # ۳) مدیر شرکت (شرکتی که خودش ثبت کرده)
    owner_company = (
        await session.execute(select(Company).where(Company.owner_telegram_id == user_id))
    ).scalar_one_or_none()

    if owner_company is not None:
        if owner_company.status == CompanyStatus.PENDING:
            await message.answer("⏳ درخواست ثبت‌نام شرکت شما ثبت شده و در انتظار تأیید ادمین کل است.")
        elif owner_company.status == CompanyStatus.REJECTED:
            await message.answer("❌ متأسفانه درخواست ثبت‌نام شرکت شما تأیید نشد.")
        elif owner_company.status in (CompanyStatus.EXPIRED, CompanyStatus.SUSPENDED):
            await message.answer(
                f"🔒 اشتراک شرکت «{owner_company.name}» در حال حاضر فعال نیست. برای تمدید با ادمین سامانه تماس بگیرید."
            )
        else:
            await apply_role_commands(message.bot, user_id, OWNER_COMMANDS)
            await message.answer(
                f"👋 خوش آمدید، مدیر «{owner_company.name}»!", reply_markup=owner_main_kb()
            )
        return

    # ۳ب) مدیر کمکی (دسترسی پنل مدیریت را از مالک اصلی شرکتی دیگر گرفته)
    manager_company = await find_managed_company(session, user_id)
    if manager_company is not None:
        await apply_role_commands(message.bot, user_id, OWNER_COMMANDS)
        await message.answer(
            f"👋 خوش آمدید! شما دسترسی مدیریتی به شرکت «{manager_company.name}» دارید.",
            reply_markup=owner_main_kb(),
        )
        return

    # ۴) کارمند فعال
    employee = (
        await session.execute(select(Employee).where(Employee.telegram_id == user_id))
    ).scalar_one_or_none()

    if employee is not None and employee.status == EmployeeStatus.ACTIVE:
        await apply_role_commands(message.bot, user_id, EMPLOYEE_COMMANDS)
        await message.answer("👋 خوش آمدید! از دکمه‌های زیر برای ثبت ورود/خروج استفاده کنید.", reply_markup=employee_main_kb())
        return

    # ۵) کاربر جدید و ناشناس
    await apply_role_commands(message.bot, user_id, DEFAULT_COMMANDS)
    await message.answer(
        "👋 به *مبصر* خوش آمدید!\n"
        "سامانه‌ی هوشمند مدیریت ورود و خروج پرسنل شرکت‌ها، با ثبت خودکار موقعیت مکانی.\n\n"
        "🏢 اگر مدیر یک شرکت هستید، برای ثبت‌نام روی دکمه‌ی زیر بزنید.\n"
        "👤 اگر کارمند هستید، از لینک دعوتی که مدیر شرکتتان در اختیارتان گذاشته استفاده کنید.",
        reply_markup=welcome_kb(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "register_company")
async def start_company_registration(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(CompanyRegistration.waiting_name)
    await callback.message.answer("نام شرکت خود را وارد کنید:")
    await callback.answer()


@router.message(EmployeeRegistration.waiting_contact, F.contact)
async def receive_employee_contact(message: Message, state: FSMContext, session: AsyncSession) -> None:
    # امنیت: تلگرام اجازه می‌دهد کاربر کارتِ مخاطبِ شخص دیگری را هم بفرستد. بدون این بررسی،
    # هر کسی می‌توانست با فرستادن کارت مخاطب یک همکار، حساب او را تصاحب کند و به‌جای او
    # ورود/خروج بزند. contact.user_id فقط وقتی پر می‌شود که مخاطب یک کاربر تلگرام باشد و
    # باید دقیقاً با فرستنده‌ی پیام یکی باشد.
    if message.contact.user_id != message.from_user.id:
        await message.answer(
            "❌ لطفاً فقط شماره‌ی خودتان را با دکمه‌ی «ارسال شماره تماس من» بفرستید.\n"
            "ارسال کارت مخاطبِ شخص دیگر پذیرفته نمی‌شود.",
            reply_markup=contact_request_kb(),
        )
        return

    data = await state.get_data()
    company_id = data.get("company_id")
    phone = normalize_phone(message.contact.phone_number)

    employee = (
        await session.execute(
            select(Employee).where(Employee.company_id == company_id, Employee.phone_number == phone)
        )
    ).scalar_one_or_none()

    if employee is None:
        await message.answer(
            "❌ شماره‌ی شما در فهرست کارمندان این شرکت یافت نشد.\n"
            "لطفاً با مدیر شرکت خود تماس بگیرید تا شما را به سامانه اضافه کند.",
            reply_markup=remove_kb(),
        )
        await state.clear()
        return

    employee.telegram_id = message.from_user.id
    employee.status = EmployeeStatus.ACTIVE
    employee.joined_at = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    await session.commit()
    await state.clear()
    await apply_role_commands(message.bot, message.from_user.id, EMPLOYEE_COMMANDS)

    await message.answer(
        f"✅ خوش آمدید {employee.full_name}!\n"
        "ثبت‌نام شما با موفقیت تکمیل شد. از دکمه‌های زیر برای ثبت ورود/خروج استفاده کنید.",
        reply_markup=employee_main_kb(),
    )


@router.message(Command("cancel"))
async def cancel_any_flow(message: Message, state: FSMContext) -> None:
    """هر فرآیند چندمرحله‌ای نیمه‌کاره (ثبت‌نام، افزودن کارمند، تعیین لوکیشن و ...) را لغو می‌کند."""
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("چیزی برای لغو کردن وجود ندارد.")
        return
    await state.clear()
    await message.answer("عملیات لغو شد.")


@router.message(Command("help"))
@router.message(F.text == "📚 آموزش")
async def show_guide(message: Message, session: AsyncSession) -> None:
    """راهنمای متناسب با نقش کاربر را نمایش می‌دهد (مدیر شرکت یا کارمند)."""
    user_id = message.from_user.id

    owner_company = await find_managed_company(session, user_id)
    if owner_company is not None:
        await message.answer(OWNER_GUIDE)
        return

    employee = (
        await session.execute(
            select(Employee).where(
                Employee.telegram_id == user_id, Employee.status == EmployeeStatus.ACTIVE
            )
        )
    ).scalar_one_or_none()
    if employee is not None:
        await message.answer(EMPLOYEE_GUIDE)
        return

    await message.answer(
        "📚 <b>راهنمای مبصر</b>\n\n"
        "اگر مدیر شرکت هستید، با /start ثبت‌نام کنید تا راهنمای کامل مدیریت را ببینید.\n"
        "اگر کارمند هستید، از لینک دعوت شرکت خود استفاده کنید تا راهنمای کارمندان را ببینید."
    )
