"""هندلرهای پنل مدیر شرکت: ثبت‌نام، تنظیمات، مدیریت کارمندان، گزارش و پیام همگانی."""

from __future__ import annotations

import datetime as dt
import secrets

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database.models import (
    Company,
    CompanyManager,
    CompanyStatus,
    Employee,
    EmployeeStatus,
)
from ..filters import IsCompanyOwner, NotMenuButton
from ..keyboards.inline import approve_reject_kb, confirm_remove_employee_kb
from ..keyboards.reply import (
    contact_request_kb,
    owner_main_kb,
    remove_kb,
)
from ..services.command_menus import (
    DEFAULT_COMMANDS,
    EMPLOYEE_COMMANDS,
    OWNER_COMMANDS,
    apply_role_commands,
)
from ..services.excel_report import build_weekly_report
from ..services.links import build_invite_link
from ..services.phone import normalize_phone
from ..services.timeutil import company_today
from ..services.weekdays import format_weekday_numbers, parse_weekday_names
from ..states.forms import (
    AddEmployee,
    BroadcastMessage,
    CompanyRegistration,
    CompanySettings,
    EmployeeLocation,
    ManagerAccess,
    RemoveEmployee,
)

router = Router(name="owner")

STATUS_LABELS_FA = {"invited": "در انتظار فعال‌سازی", "active": "فعال", "inactive": "غیرفعال"}


# ---------------------------------------------------------------------------
# ثبت‌نام شرکت جدید (ادامه‌ی روند شروع‌شده در common.py)
# ---------------------------------------------------------------------------


@router.message(CompanyRegistration.waiting_name, NotMenuButton())
async def set_company_name(message: Message, state: FSMContext) -> None:
    await state.update_data(company_name=message.text.strip())
    await state.set_state(CompanyRegistration.waiting_phone)
    await message.answer("شماره تماس خود را برای ثبت درخواست ارسال کنید:", reply_markup=contact_request_kb())


@router.message(CompanyRegistration.waiting_phone, F.contact)
async def set_company_phone(message: Message, state: FSMContext, session: AsyncSession) -> None:
    # امنیت: مثل ثبت‌نام کارمند، اینجا هم باید مطمئن شویم شماره‌ی ارسالی متعلق به خودِ
    # فرستنده است و کارت مخاطب شخص دیگری نیست.
    if message.contact.user_id != message.from_user.id:
        await message.answer(
            "❌ لطفاً فقط شماره‌ی خودتان را با دکمه‌ی زیر بفرستید.",
            reply_markup=contact_request_kb(),
        )
        return

    # اگر کاربر از قبل شرکتی ثبت کرده باشد، ثبت دوباره باعث خطای یکتایی دیتابیس می‌شد.
    existing_company = (
        await session.execute(select(Company).where(Company.owner_telegram_id == message.from_user.id))
    ).scalar_one_or_none()
    if existing_company is not None:
        await state.clear()
        await message.answer(
            f"⚠️ شما قبلاً شرکت «{existing_company.name}» را ثبت کرده‌اید و امکان ثبت شرکت دوم وجود ندارد.",
            reply_markup=remove_kb(),
        )
        return

    data = await state.get_data()

    company = Company(
        name=data["company_name"],
        owner_telegram_id=message.from_user.id,
        owner_phone=message.contact.phone_number,
        status=CompanyStatus.PENDING,
        invite_token=secrets.token_urlsafe(8),
        geofence_radius_m=settings.default_geofence_radius_m,
        grace_minutes=settings.default_grace_minutes,
        work_start=settings.default_work_start,
        work_end=settings.default_work_end,
        timezone=settings.default_timezone,
    )
    session.add(company)
    await session.commit()
    await state.clear()

    await message.answer(
        "✅ درخواست ثبت‌نام شرکت شما ثبت شد.\n\n"
        f"برای فعال‌سازی، لطفاً هزینه‌ی اشتراک را طبق توافق با ادمین به آیدی {settings.admin_contact_username} "
        "پرداخت کرده و رسید را برایش ارسال کنید.\n"
        "پس از بررسی و تأیید پرداخت توسط ادمین، شرکت شما فعال می‌شود و پیامی برای تکمیل راه‌اندازی "
        "(موقعیت دفتر و ساعات کاری) دریافت خواهید کرد.",
        reply_markup=remove_kb(),
    )

    for admin_id in settings.super_admin_ids:
        try:
            await message.bot.send_message(
                admin_id,
                "📥 درخواست جدید ثبت‌نام شرکت:\n"
                f"🏢 نام: {company.name}\n"
                f"👤 مدیر: {message.from_user.full_name} (@{message.from_user.username or '-'})\n"
                f"☎️ تلفن: {company.owner_phone}",
                reply_markup=approve_reject_kb(company.id),
            )
        except Exception:
            continue


# ---------------------------------------------------------------------------
# تنظیمات شرکت (پس از تأیید ادمین کل)
# ---------------------------------------------------------------------------


@router.message(F.text == "⚙️ تنظیمات شرکت", IsCompanyOwner())
async def settings_menu(
    message: Message, company: Company, state: FSMContext, session: AsyncSession
) -> None:
    await state.clear()
    link = await build_invite_link(message.bot, company.invite_token)

    if company.require_location:
        location_line = f"📍 موقعیت دفتر: {'ثبت شده ✅' if company.office_lat is not None else 'ثبت نشده ❌'}"
    else:
        location_line = "📍 الزام موقعیت: غیرفعال (کارمندان بدون بررسی فاصله ثبت می‌کنند)"

    managers = (
        await session.execute(select(CompanyManager).where(CompanyManager.company_id == company.id))
    ).scalars().all()
    managers_line = (
        "👤 مدیران کمکی: " + "، ".join(m.full_name or str(m.telegram_id) for m in managers)
        if managers
        else "👤 مدیران کمکی: ندارد"
    )

    await message.answer(
        f"⚙️ تنظیمات شرکت «{company.name}»:\n"
        f"{location_line}\n"
        f"📏 شعاع مجاز: {company.geofence_radius_m} متر\n"
        f"🕗 ساعت کاری: {company.work_start} تا {company.work_end}\n"
        f"⏳ مهلت تأخیر مجاز: {company.grace_minutes} دقیقه\n"
        f"🗓 روزهای تعطیل هفتگی: {format_weekday_numbers(company.weekly_off_set())}\n"
        f"{managers_line}\n\n"
        f"🔗 لینک دعوت کارمندان:\n{link}\n\n"
        "برای تغییر تنظیمات:\n"
        "/set_location — تنظیم مجدد موقعیت دفتر\n"
        "/toggle_location — روشن/خاموش کردن الزام موقعیت\n"
        "/set_hours 08:30 17:00 — تغییر ساعت کاری\n"
        "/set_radius 150 — تغییر شعاع مجاز (متر)\n"
        "/set_offdays جمعه — تغییر روزهای تعطیل هفتگی (چند روز با فاصله)\n"
        "/add_manager — دادن دسترسی پنل مدیریت به یک کارمند\n"
        "/remove_manager — گرفتن دسترسی مدیریت از یک مدیر کمکی"
    )


@router.message(Command("set_location"), IsCompanyOwner())
async def ask_office_location(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(CompanySettings.waiting_office_location)
    # برخلاف ثبت ورود/خروج کارمندان، اینجا نیازی به موقعیت لحظه‌ای GPS نیست — مدیر می‌تواند
    # روی آیکون 📎 بزند و نقطه‌ی دفتر را مستقیماً روی نقشه انتخاب کند یا موقعیت فعلی را بفرستد.
    await message.answer(
        "📍 لطفاً موقعیت دفتر شرکت را ارسال کنید.\n\n"
        "روی آیکون 📎 (پیوست) کنار جعبه‌ی پیام بزنید و گزینه‌ی Location را انتخاب کنید. "
        "می‌توانید موقعیت فعلی خود را بفرستید یا مستقیماً روی نقشه نقطه‌ی دقیق دفتر را انتخاب کنید "
        "(حتی اگر همین الان آنجا نیستید)."
    )


@router.message(CompanySettings.waiting_office_location, F.location, IsCompanyOwner())
async def save_office_location(
    message: Message, state: FSMContext, company: Company, session: AsyncSession
) -> None:
    # این هندلر عمداً به یک State مشخص (نه صرفاً «بدون State») گره خورده است: اگر همین فردی که
    # این پیام را می‌فرستد هم‌زمان کارمندِ فعال همین شرکت هم باشد (مثلاً یک مدیر کمکی که خودش
    # هم ورود/خروج می‌زند)، نباید موقعیت روزمره‌ی ورود/خروجش با تنظیم موقعیت دفتر قاطی شود.
    company.office_lat = message.location.latitude
    company.office_lng = message.location.longitude
    await session.commit()
    await state.clear()
    await message.answer(
        f"✅ موقعیت دفتر شرکت «{company.name}» با موفقیت ثبت/به‌روزرسانی شد.",
        reply_markup=owner_main_kb(),
    )


@router.message(Command("set_hours"), IsCompanyOwner())
async def set_work_hours(
    message: Message, command: CommandObject, company: Company, session: AsyncSession, state: FSMContext
) -> None:
    await state.clear()
    if not command.args:
        await message.answer("فرمت صحیح: /set_hours 08:30 17:00")
        return
    try:
        start, end = command.args.split()
        dt.datetime.strptime(start, "%H:%M")
        dt.datetime.strptime(end, "%H:%M")
    except ValueError:
        await message.answer("فرمت صحیح: /set_hours 08:30 17:00")
        return

    if dt.datetime.strptime(start, "%H:%M") >= dt.datetime.strptime(end, "%H:%M"):
        await message.answer("ساعت شروع باید قبل از ساعت پایان باشد. مثال: /set_hours 08:30 17:00")
        return

    company.work_start, company.work_end = start, end
    await session.commit()
    await message.answer(f"✅ ساعت کاری شرکت به {start} تا {end} تغییر یافت.")


@router.message(Command("set_radius"), IsCompanyOwner())
async def set_radius(
    message: Message, command: CommandObject, company: Company, session: AsyncSession, state: FSMContext
) -> None:
    await state.clear()
    if not command.args or not command.args.strip().isdigit():
        await message.answer("فرمت صحیح: /set_radius 150")
        return

    radius = int(command.args.strip())
    if not 20 <= radius <= 20000:
        await message.answer("شعاع باید بین ۲۰ تا ۲۰۰۰۰ متر باشد.")
        return

    company.geofence_radius_m = radius
    await session.commit()
    await message.answer(f"✅ شعاع مجاز به {company.geofence_radius_m} متر تغییر یافت.")


@router.message(Command("toggle_location"), IsCompanyOwner())
async def toggle_location_requirement(
    message: Message, company: Company, session: AsyncSession, state: FSMContext
) -> None:
    await state.clear()
    company.require_location = not company.require_location
    await session.commit()

    if company.require_location:
        await message.answer(
            "✅ الزام ارسال و اعتبارسنجی موقعیت فعال شد.\n"
            "اگر هنوز موقعیت دفتر را تنظیم نکرده‌اید، با /set_location این کار را انجام دهید."
        )
    else:
        await message.answer(
            "✅ الزام اعتبارسنجی موقعیت غیرفعال شد.\n"
            "از این پس کارمندان همچنان هنگام ثبت ورود/خروج موقعیت می‌فرستند (برای درج در گزارش)، "
            "اما فاصله‌ی آن از دفتر بررسی نمی‌شود و ثبت رد نمی‌شود."
        )



@router.message(Command("set_offdays"), IsCompanyOwner())
async def set_offdays(
    message: Message, command: CommandObject, company: Company, session: AsyncSession, state: FSMContext
) -> None:
    await state.clear()
    if not command.args:
        await message.answer(
            "فرمت صحیح: /set_offdays جمعه\n"
            "یا چند روز با فاصله: /set_offdays جمعه پنجشنبه\n"
            "برای حذف کامل تعطیلات هفتگی: /set_offdays هیچکدام"
        )
        return

    if command.args.strip() in ("هیچکدام", "هیچ‌کدام", "هیچ"):
        company.weekly_off_days = ""
        await session.commit()
        await message.answer("✅ تعطیلات هفتگی شرکت حذف شد؛ همه‌ی روزهای هفته روز کاری محسوب می‌شوند.")
        return

    numbers, unknown = parse_weekday_names(command.args)
    if unknown:
        await message.answer(
            "این نام(ها) شناسایی نشد: " + "، ".join(unknown) + "\n"
            "از نام‌های فارسی مثل «جمعه»، «پنجشنبه» استفاده کنید."
        )
        return
    if not numbers:
        await message.answer("حداقل یک روز معتبر وارد کنید، مثلاً: /set_offdays جمعه")
        return

    company.weekly_off_days = ",".join(str(n) for n in sorted(numbers))
    await session.commit()
    await message.answer(f"✅ روزهای تعطیل هفتگی شرکت: {format_weekday_numbers(numbers)}")


# ---------------------------------------------------------------------------
# افزودن و مشاهده‌ی کارمندان
# ---------------------------------------------------------------------------


@router.message(F.text == "👥 افزودن کارمند", IsCompanyOwner())
async def ask_employee_name(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddEmployee.waiting_name)
    await message.answer("نام و نام خانوادگی کارمند را وارد کنید:\n(برای انصراف: /cancel)")


@router.message(AddEmployee.waiting_name, IsCompanyOwner(), NotMenuButton())
async def ask_employee_phone(message: Message, state: FSMContext) -> None:
    await state.update_data(employee_name=message.text.strip())
    await state.set_state(AddEmployee.waiting_phone)
    await message.answer("شماره تماس کارمند را به فرمت 09xxxxxxxxx وارد کنید:")


@router.message(AddEmployee.waiting_phone, IsCompanyOwner(), NotMenuButton())
async def save_employee(
    message: Message, state: FSMContext, company: Company, session: AsyncSession
) -> None:
    data = await state.get_data()
    phone = normalize_phone(message.text)

    if not phone or len(phone) < 10:
        await message.answer("شماره وارد شده معتبر نیست. لطفاً دوباره به فرمت 09xxxxxxxxx ارسال کنید:")
        return

    existing = (
        await session.execute(
            select(Employee).where(Employee.company_id == company.id, Employee.phone_number == phone)
        )
    ).scalar_one_or_none()

    if existing is not None and existing.status != EmployeeStatus.INACTIVE:
        await message.answer("⚠️ کارمندی با این شماره قبلاً در این شرکت ثبت شده است.")
        await state.clear()
        return

    if existing is not None and existing.status == EmployeeStatus.INACTIVE:
        # این شماره قبلاً حذف (غیرفعال) شده بود — به‌جای رکورد تکراری، همان را احیا می‌کنیم.
        existing.full_name = data["employee_name"]
        existing.status = EmployeeStatus.ACTIVE if existing.telegram_id is not None else EmployeeStatus.INVITED
        await session.commit()
        await state.clear()
        link = await build_invite_link(message.bot, company.invite_token)
        await message.answer(
            f"✅ کارمند «{existing.full_name}» (که قبلاً حذف شده بود) دوباره فعال شد.\n"
            + (
                "چون قبلاً حساب تلگرامش تأیید شده بود، همین الان می‌تواند ورود/خروج بزند."
                if existing.status == EmployeeStatus.ACTIVE
                else f"برای فعال‌سازی، لینک زیر را برای او ارسال کنید:\n{link}"
            ),
            reply_markup=owner_main_kb(),
        )
        return

    employee = Employee(
        company_id=company.id,
        full_name=data["employee_name"],
        phone_number=phone,
        status=EmployeeStatus.INVITED,
    )
    session.add(employee)
    await session.commit()
    await state.clear()

    link = await build_invite_link(message.bot, company.invite_token)
    await message.answer(
        f"✅ کارمند «{employee.full_name}» اضافه شد.\n"
        f"برای فعال‌سازی، لینک زیر را برای او ارسال کنید تا شماره‌ی تماسش را تأیید کند:\n{link}",
        reply_markup=owner_main_kb(),
    )


@router.message(F.text == "📄 لیست کارمندان", IsCompanyOwner())
async def list_employees(message: Message, company: Company, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    employees = (
        await session.execute(select(Employee).where(Employee.company_id == company.id))
    ).scalars().all()

    if not employees:
        await message.answer("هنوز کارمندی ثبت نشده است. از دکمه‌ی «افزودن کارمند» استفاده کنید.")
        return

    lines = ["📄 فهرست کارمندان:\n"]
    for e in employees:
        location_note = ""
        if e.has_custom_work_location:
            label = f" ({e.work_location_label})" if e.work_location_label else ""
            location_note = f" — 📍 محل کار اختصاصی{label}"
        lines.append(
            f"• {e.full_name} — {e.phone_number} — "
            f"{STATUS_LABELS_FA.get(e.status.value, e.status.value)}{location_note}"
        )
    await message.answer("\n".join(lines))


# ---------------------------------------------------------------------------
# حذف (غیرفعال‌سازی) کارمند
# ---------------------------------------------------------------------------


@router.message(F.text == "🗑 حذف کارمند", IsCompanyOwner())
async def ask_employee_phone_for_removal(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(RemoveEmployee.waiting_phone)
    await message.answer(
        "شماره تماس کارمندی که می‌خواهید حذف کنید را ارسال کنید:\n(برای انصراف: /cancel)"
    )


@router.message(RemoveEmployee.waiting_phone, IsCompanyOwner(), NotMenuButton())
async def confirm_employee_removal(
    message: Message, state: FSMContext, company: Company, session: AsyncSession
) -> None:
    phone = normalize_phone(message.text)
    employee = (
        await session.execute(
            select(Employee).where(
                Employee.company_id == company.id,
                Employee.phone_number == phone,
                Employee.status != EmployeeStatus.INACTIVE,
            )
        )
    ).scalar_one_or_none()

    if employee is None:
        await message.answer("کارمند فعالی با این شماره یافت نشد. دوباره شماره را ارسال کنید یا /cancel بزنید.")
        return

    await state.clear()
    await message.answer(
        f"⚠️ آیا از حذف «{employee.full_name}» ({employee.phone_number}) مطمئن هستید؟\n"
        "این کارمند دیگر نمی‌تواند ورود/خروج ثبت کند. سابقه‌ی حضور و غیاب او برای گزارش‌ها حفظ می‌شود.",
        reply_markup=confirm_remove_employee_kb(employee.id),
    )


@router.callback_query(F.data.startswith("confirm_remove_employee:"), IsCompanyOwner())
async def remove_employee_confirmed(
    callback: CallbackQuery, company: Company, session: AsyncSession
) -> None:
    employee_id = int(callback.data.split(":")[1])
    employee = (
        await session.execute(
            select(Employee).where(Employee.id == employee_id, Employee.company_id == company.id)
        )
    ).scalar_one_or_none()

    if employee is None:
        await callback.answer("این کارمند دیگر یافت نشد.", show_alert=True)
        return

    employee.status = EmployeeStatus.INACTIVE

    # اگر این کارمند هم‌زمان مدیر کمکی هم بود، با حذف شدن از فهرست کارمندان باید
    # دسترسی پنل مدیریت را هم از دست بدهد — وگرنه با اینکه دیگر "کارمند" نیست، همچنان
    # می‌تواند کل پنل مدیریت شرکت را اداره کند.
    manager = (
        await session.execute(
            select(CompanyManager).where(
                CompanyManager.company_id == company.id, CompanyManager.telegram_id == employee.telegram_id
            )
        )
    ).scalar_one_or_none()
    if manager is not None:
        await session.delete(manager)

    await session.commit()

    if employee.telegram_id is not None:
        await apply_role_commands(callback.bot, employee.telegram_id, DEFAULT_COMMANDS)

    await callback.message.edit_text(f"🗑 «{employee.full_name}» از فهرست کارمندان فعال حذف شد.")
    await callback.answer("حذف شد.")


@router.callback_query(F.data == "cancel_remove_employee", IsCompanyOwner())
async def remove_employee_cancelled(callback: CallbackQuery) -> None:
    await callback.message.edit_text("انصراف داده شد؛ کارمند حذف نشد.")
    await callback.answer()


# ---------------------------------------------------------------------------
# محل کار اختصاصی کارمند (برای شرکت‌های چندشعبه‌ای)
# ---------------------------------------------------------------------------


@router.message(F.text == "📍 لوکیشن اختصاصی کارمند", IsCompanyOwner())
async def ask_employee_phone_for_location(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(EmployeeLocation.waiting_phone)
    await message.answer(
        "شماره تماس کارمندی که می‌خواهید برایش محل کار جداگانه تعیین کنید را ارسال کنید:\n"
        "(برای انصراف: /cancel)"
    )


@router.message(EmployeeLocation.waiting_phone, IsCompanyOwner(), NotMenuButton())
async def receive_employee_phone_for_location(
    message: Message, state: FSMContext, company: Company, session: AsyncSession
) -> None:
    phone = normalize_phone(message.text)
    employee = (
        await session.execute(
            select(Employee).where(Employee.company_id == company.id, Employee.phone_number == phone)
        )
    ).scalar_one_or_none()

    if employee is None:
        await message.answer("کارمندی با این شماره در شرکت شما یافت نشد. دوباره شماره را ارسال کنید یا /cancel بزنید.")
        return

    data = await state.get_data()
    if data.get("reset_mode"):
        employee.work_lat = None
        employee.work_lng = None
        employee.work_radius_m = None
        employee.work_location_label = None
        await session.commit()
        await state.clear()
        await message.answer(
            f"✅ محل کار اختصاصی «{employee.full_name}» حذف شد. از این پس نسبت به دفتر مرکزی سنجیده می‌شود.",
            reply_markup=owner_main_kb(),
        )
        return

    await state.update_data(target_employee_id=employee.id)
    await state.set_state(EmployeeLocation.waiting_location)
    await message.answer(
        f"موقعیت محل کار «{employee.full_name}» را ارسال کنید.\n\n"
        "مثل تنظیم موقعیت دفتر، اینجا هم می‌توانید از روی نقشه انتخاب کنید یا موقعیت فعلی خود را بفرستید "
        "(روی آیکون 📎 بزنید و Location را انتخاب کنید)."
    )


@router.message(EmployeeLocation.waiting_location, F.location, IsCompanyOwner())
async def save_employee_location(
    message: Message, state: FSMContext, company: Company, session: AsyncSession
) -> None:
    data = await state.get_data()
    employee_id = data.get("target_employee_id")
    # شناسه از داخل State می‌آید؛ باز هم تعلقش به همین شرکت را دوباره بررسی می‌کنیم تا
    # هیچ مسیری نتواند لوکیشن کارمندِ شرکت دیگری را تغییر دهد.
    employee = (
        await session.execute(
            select(Employee).where(Employee.id == employee_id, Employee.company_id == company.id)
        )
    ).scalar_one_or_none()

    if employee is None:
        await state.clear()
        await message.answer("این کارمند دیگر یافت نشد.", reply_markup=owner_main_kb())
        return

    employee.work_lat = message.location.latitude
    employee.work_lng = message.location.longitude
    await session.commit()
    await state.clear()

    await message.answer(
        f"✅ محل کار اختصاصی «{employee.full_name}» ثبت شد.\n"
        "از این پس ورود/خروج این کارمند نسبت به همین نقطه بررسی می‌شود، نه دفتر مرکزی.\n"
        "برای بازگرداندن به دفتر مرکزی: /reset_employee_location",
        reply_markup=owner_main_kb(),
    )


@router.message(Command("reset_employee_location"), IsCompanyOwner())
async def ask_employee_phone_for_reset(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.update_data(reset_mode=True)
    await state.set_state(EmployeeLocation.waiting_phone)
    await message.answer("شماره تماس کارمندی که می‌خواهید محل کار اختصاصی‌اش حذف شود را ارسال کنید:")


# ---------------------------------------------------------------------------
# دسترسی مدیر کمکی (اشتراک‌گذاری پنل مدیریت با عضو دیگری از شرکت)
# ---------------------------------------------------------------------------


@router.message(Command("add_manager"), IsCompanyOwner())
async def ask_manager_phone_to_add(
    message: Message, state: FSMContext, is_primary_owner: bool
) -> None:
    await state.clear()
    if not is_primary_owner:
        await message.answer("فقط مالک اصلی شرکت می‌تواند دسترسی پنل مدیریت را به فرد دیگری بدهد.")
        return
    await state.set_state(ManagerAccess.waiting_phone_add)
    await message.answer(
        "شماره تماس کارمندی که می‌خواهید دسترسی پنل مدیریت را به او بدهید را ارسال کنید.\n"
        "(این فرد باید از قبل از طریق لینک دعوت به ربات متصل شده باشد.)"
    )


@router.message(ManagerAccess.waiting_phone_add, IsCompanyOwner(), NotMenuButton())
async def add_manager(
    message: Message, state: FSMContext, company: Company, session: AsyncSession
) -> None:
    phone = normalize_phone(message.text)
    employee = (
        await session.execute(
            select(Employee).where(
                Employee.company_id == company.id,
                Employee.phone_number == phone,
                Employee.status == EmployeeStatus.ACTIVE,
            )
        )
    ).scalar_one_or_none()

    if employee is None or employee.telegram_id is None:
        await message.answer(
            "کارمند فعالی با این شماره یافت نشد. ابتدا باید از طریق لینک دعوت وارد ربات شده باشد."
        )
        return

    existing_manager = (
        await session.execute(
            select(CompanyManager).where(
                CompanyManager.company_id == company.id, CompanyManager.telegram_id == employee.telegram_id
            )
        )
    ).scalar_one_or_none()
    await state.clear()

    if existing_manager is not None:
        await message.answer("این فرد از قبل دسترسی پنل مدیریت را دارد.", reply_markup=owner_main_kb())
        return

    session.add(CompanyManager(company_id=company.id, telegram_id=employee.telegram_id, full_name=employee.full_name))
    await session.commit()
    await apply_role_commands(message.bot, employee.telegram_id, OWNER_COMMANDS)

    await message.answer(
        f"✅ «{employee.full_name}» اکنون دسترسی پنل مدیریت شرکت «{company.name}» را دارد.",
        reply_markup=owner_main_kb(),
    )
    try:
        await message.bot.send_message(
            employee.telegram_id,
            f"🎉 شما اکنون دسترسی پنل مدیریت شرکت «{company.name}» را دارید.\nبا /start پنل مدیریت را ببینید.",
        )
    except Exception:
        pass


@router.message(Command("remove_manager"), IsCompanyOwner())
async def ask_manager_phone_to_remove(
    message: Message, state: FSMContext, is_primary_owner: bool
) -> None:
    await state.clear()
    if not is_primary_owner:
        await message.answer("فقط مالک اصلی شرکت می‌تواند دسترسی مدیران کمکی را بگیرد.")
        return
    await state.set_state(ManagerAccess.waiting_phone_remove)
    await message.answer("شماره تماس مدیر کمکی‌ای که می‌خواهید دسترسی‌اش گرفته شود را ارسال کنید:")


@router.message(ManagerAccess.waiting_phone_remove, IsCompanyOwner(), NotMenuButton())
async def remove_manager(
    message: Message, state: FSMContext, company: Company, session: AsyncSession
) -> None:
    phone = normalize_phone(message.text)
    await state.clear()

    employee = (
        await session.execute(
            select(Employee).where(Employee.company_id == company.id, Employee.phone_number == phone)
        )
    ).scalar_one_or_none()

    if employee is None or employee.telegram_id is None:
        await message.answer("کارمندی با این شماره یافت نشد.", reply_markup=owner_main_kb())
        return

    manager = (
        await session.execute(
            select(CompanyManager).where(
                CompanyManager.company_id == company.id, CompanyManager.telegram_id == employee.telegram_id
            )
        )
    ).scalar_one_or_none()

    if manager is None:
        await message.answer("این فرد دسترسی مدیریت نداشت.", reply_markup=owner_main_kb())
        return

    await session.delete(manager)
    await session.commit()
    await apply_role_commands(message.bot, employee.telegram_id, EMPLOYEE_COMMANDS)
    await message.answer(f"✅ دسترسی پنل مدیریت از «{employee.full_name}» گرفته شد.", reply_markup=owner_main_kb())


# ---------------------------------------------------------------------------
# گزارش فوری و پیام همگانی
# ---------------------------------------------------------------------------


@router.message(F.text == "📊 گزارش این هفته", IsCompanyOwner())
async def send_report_now(message: Message, company: Company, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    today = company_today(company)
    week_start = today - dt.timedelta(days=6)

    buffer = await build_weekly_report(session, company, week_start, today)
    file = BufferedInputFile(buffer.read(), filename=f"report-{company.id}-{today}.xlsx")
    await message.answer_document(file, caption="📊 گزارش هفت روز اخیر")


@router.message(F.text == "📢 پیام به کارمندان", IsCompanyOwner())
async def ask_broadcast_text(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(BroadcastMessage.waiting_text)
    await message.answer(
        "پیامی که می‌خواهید برای همه‌ی کارمندان ارسال شود را بفرستید — متن، عکس یا فایل، هرکدام.\n"
        "(برای انصراف: /cancel)"
    )


@router.message(BroadcastMessage.waiting_text, IsCompanyOwner(), NotMenuButton())
async def send_owner_broadcast(
    message: Message, state: FSMContext, company: Company, session: AsyncSession
) -> None:
    employees = (
        await session.execute(
            select(Employee).where(Employee.company_id == company.id, Employee.status == EmployeeStatus.ACTIVE)
        )
    ).scalars().all()

    sent = 0
    for e in employees:
        try:
            await message.copy_to(chat_id=e.telegram_id)
            sent += 1
        except Exception:
            continue

    await state.clear()
    await message.answer(f"✅ پیام برای {sent} نفر از کارمندان ارسال شد.", reply_markup=owner_main_kb())
