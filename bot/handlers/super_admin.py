"""هندلرهای پنل ادمین کل: تأیید/رد شرکت‌ها، تمدید اشتراک، پیام همگانی."""

from __future__ import annotations

import datetime as dt

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.models import (
    Company,
    CompanyManager,
    CompanyStatus,
    Employee,
    EmployeeStatus,
)
from ..filters import IsSuperAdmin, NotMenuButton
from ..keyboards.inline import approve_reject_kb
from ..services.command_menus import OWNER_COMMANDS, apply_role_commands
from ..services.excel_report import build_weekly_report
from ..services.timeutil import company_today
from ..states.forms import AdminBroadcast, SubscriptionApproval

router = Router(name="super_admin")
# این دو خط باعث می‌شود همه‌ی هندلرهای این روتر (پیام و کالبک) فقط برای ادمین کل اجرا شوند.
router.message.filter(IsSuperAdmin())
router.callback_query.filter(IsSuperAdmin())

STATUS_LABELS_FA = {
    "pending": "در انتظار تأیید",
    "active": "فعال",
    "rejected": "رد شده",
    "expired": "منقضی",
    "suspended": "معلق",
}


@router.message(Command("pending"))
async def list_pending(message: Message, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    companies = (
        await session.execute(select(Company).where(Company.status == CompanyStatus.PENDING))
    ).scalars().all()

    if not companies:
        await message.answer("در حال حاضر درخواست در انتظاری وجود ندارد.")
        return

    for company in companies:
        await message.answer(
            f"🏢 {company.name}\n☎️ {company.owner_phone}\n👤 شناسه‌ی تلگرام مدیر: {company.owner_telegram_id}",
            reply_markup=approve_reject_kb(company.id),
        )


@router.message(Command("companies"))
async def list_companies(message: Message, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    companies = (await session.execute(select(Company))).scalars().all()
    if not companies:
        await message.answer("هیچ شرکتی ثبت نشده است.")
        return

    lines = []
    for company in companies:
        employee_count = len(
            (await session.execute(select(Employee).where(Employee.company_id == company.id))).scalars().all()
        )
        expiry = company.subscription_expiry.strftime("%Y-%m-%d") if company.subscription_expiry else "—"
        lines.append(
            f"#{company.id} 🏢 {company.name} | {STATUS_LABELS_FA.get(company.status.value, company.status.value)} "
            f"| {employee_count} کارمند | انقضا: {expiry}"
        )
    lines.append("\nبرای دیدن کارمندان یک شرکت: /company_employees <شناسه>")
    lines.append("برای دریافت گزارش هفتگی همه‌ی شرکت‌های فعال: /all_reports")
    await message.answer("\n".join(lines))


@router.message(Command("company_employees"))
async def company_employees(
    message: Message, command: CommandObject, session: AsyncSession, state: FSMContext
) -> None:
    await state.clear()
    if not command.args or not command.args.strip().isdigit():
        await message.answer("فرمت صحیح: /company_employees <شناسه شرکت>\nشناسه‌ها را از /companies بگیرید.")
        return

    company_id = int(command.args.strip())
    company = (await session.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()
    if company is None:
        await message.answer("شرکتی با این شناسه یافت نشد.")
        return

    employees = (
        await session.execute(select(Employee).where(Employee.company_id == company.id))
    ).scalars().all()

    if not employees:
        await message.answer(f"شرکت «{company.name}» هنوز کارمندی ندارد.")
        return

    emp_status_fa = {"invited": "در انتظار فعال‌سازی", "active": "فعال", "inactive": "حذف‌شده"}
    lines = [f"👥 کارمندان «{company.name}»:\n"]
    for e in employees:
        lines.append(f"• {e.full_name} — {e.phone_number} — {emp_status_fa.get(e.status.value, e.status.value)}")
    await message.answer("\n".join(lines))


@router.message(Command("all_reports"))
async def all_companies_reports(message: Message, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    companies = (
        await session.execute(select(Company).where(Company.status == CompanyStatus.ACTIVE))
    ).scalars().all()

    if not companies:
        await message.answer("هیچ شرکت فعالی وجود ندارد.")
        return

    await message.answer(f"⏳ در حال آماده‌سازی گزارش هفتگی {len(companies)} شرکت فعال...")

    sent = 0
    for company in companies:
        today = company_today(company)
        week_start = today - dt.timedelta(days=6)
        buffer = await build_weekly_report(session, company, week_start, today)
        file = BufferedInputFile(buffer.read(), filename=f"report-{company.id}-{today}.xlsx")
        try:
            await message.answer_document(file, caption=f"📊 «{company.name}» — بازه: {week_start} تا {today}")
            sent += 1
        except Exception:
            continue

    await message.answer(f"✅ گزارش {sent} از {len(companies)} شرکت ارسال شد.")


@router.message(Command("extend"))
async def extend_subscription(
    message: Message, command: CommandObject, session: AsyncSession, state: FSMContext
) -> None:
    await state.clear()
    if not command.args:
        await message.answer("فرمت صحیح: /extend <شناسه شرکت> <تعداد روز>\nشناسه‌ها را از /companies بگیرید.")
        return

    try:
        company_id_str, days_str = command.args.split()
        company_id, days = int(company_id_str), int(days_str)
    except ValueError:
        await message.answer("فرمت صحیح: /extend <شناسه شرکت> <تعداد روز>")
        return

    if days <= 0:
        await message.answer("تعداد روز باید یک عدد مثبت باشد.")
        return

    company = (
        await session.execute(select(Company).where(Company.id == company_id))
    ).scalar_one_or_none()
    if company is None:
        await message.answer("شرکتی با این شناسه یافت نشد.")
        return

    base = (
        company.subscription_expiry
        if company.subscription_expiry and company.subscription_expiry > dt.date.today()
        else dt.date.today()
    )
    company.subscription_expiry = base + dt.timedelta(days=days)
    if company.status == CompanyStatus.EXPIRED:
        company.status = CompanyStatus.ACTIVE
    await session.commit()

    await message.answer(f"✅ اشتراک «{company.name}» تا تاریخ {company.subscription_expiry} تمدید شد.")
    try:
        await message.bot.send_message(
            company.owner_telegram_id, f"✅ اشتراک شرکت شما تا تاریخ {company.subscription_expiry} تمدید شد."
        )
    except Exception:
        pass


@router.message(Command("broadcast"))
async def ask_global_broadcast(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AdminBroadcast.waiting_text)
    await message.answer(
        "پیام همگانی (برای مدیران و کارمندان همه‌ی شرکت‌های فعال) را بفرستید — متن، عکس یا فایل، هرکدام.\n"
        "(برای انصراف: /cancel)"
    )


@router.message(AdminBroadcast.waiting_text, NotMenuButton())
async def send_global_broadcast(message: Message, state: FSMContext, session: AsyncSession) -> None:
    companies = (
        await session.execute(select(Company).where(Company.status == CompanyStatus.ACTIVE))
    ).scalars().all()

    sent = 0
    for company in companies:
        recipient_ids = [company.owner_telegram_id]
        recipient_ids += (
            await session.execute(
                select(CompanyManager.telegram_id).where(CompanyManager.company_id == company.id)
            )
        ).scalars().all()

        employees = (
            await session.execute(
                select(Employee).where(Employee.company_id == company.id, Employee.status == EmployeeStatus.ACTIVE)
            )
        ).scalars().all()
        recipient_ids += [e.telegram_id for e in employees]

        for chat_id in recipient_ids:
            try:
                await message.copy_to(chat_id=chat_id)
                sent += 1
            except Exception:
                continue

    await state.clear()
    await message.answer(f"✅ پیام همگانی برای {sent} کاربر ارسال شد.")


@router.callback_query(F.data.startswith("approve_company:"))
async def start_company_approval(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    company_id = int(callback.data.split(":")[1])
    company = (await session.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()

    if company is None:
        await callback.answer("شرکت یافت نشد.", show_alert=True)
        return

    await state.clear()
    await state.update_data(
        approving_company_id=company_id,
        approval_chat_id=callback.message.chat.id,
        approval_message_id=callback.message.message_id,
        approval_message_text=callback.message.text,
    )
    await state.set_state(SubscriptionApproval.waiting_days)
    await callback.message.answer(
        f"چند روز اشتراک برای «{company.name}» فعال شود؟ فقط عدد روز را ارسال کنید (مثلاً 30):"
    )
    await callback.answer()


@router.message(SubscriptionApproval.waiting_days, NotMenuButton())
async def finalize_company_approval(message: Message, state: FSMContext, session: AsyncSession) -> None:
    days_text = message.text.strip()
    if not days_text.isdigit() or int(days_text) <= 0:
        await message.answer("لطفاً فقط یک عدد صحیح مثبت برای تعداد روز ارسال کنید (مثلاً 30):")
        return

    data = await state.get_data()
    company_id = data.get("approving_company_id")
    company = (await session.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()

    if company is None:
        await state.clear()
        await message.answer("این شرکت دیگر یافت نشد؛ عملیات لغو شد.")
        return

    company.status = CompanyStatus.ACTIVE
    company.subscription_expiry = dt.date.today() + dt.timedelta(days=int(days_text))
    await session.commit()
    await state.clear()
    await apply_role_commands(message.bot, company.owner_telegram_id, OWNER_COMMANDS)

    await message.answer(f"✅ شرکت «{company.name}» تأیید شد؛ اشتراک تا تاریخ {company.subscription_expiry} فعال است.")

    approval_chat_id = data.get("approval_chat_id")
    approval_message_id = data.get("approval_message_id")
    approval_message_text = data.get("approval_message_text")
    if approval_chat_id and approval_message_id and approval_message_text:
        try:
            await message.bot.edit_message_text(
                chat_id=approval_chat_id,
                message_id=approval_message_id,
                text=approval_message_text + f"\n\n✅ تأیید شد ({int(days_text)} روز).",
            )
        except Exception:
            pass

    try:
        await message.bot.send_message(
            company.owner_telegram_id,
            f"🎉 شرکت «{company.name}» تأیید و فعال شد!\n"
            f"اشتراک تا تاریخ {company.subscription_expiry} معتبر است.\n\n"
            "برای تکمیل راه‌اندازی، دستور /set_location را بزنید تا موقعیت دفتر را تنظیم کنید.\n"
            "اگر اصلاً نمی‌خواهید موقعیت مکانی بررسی شود، دستور /toggle_location را بزنید.",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("reject_company:"))
async def reject_company(callback: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    company_id = int(callback.data.split(":")[1])
    company = (await session.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()

    if company is None:
        await callback.answer("شرکت یافت نشد.", show_alert=True)
        return

    company.status = CompanyStatus.REJECTED
    await session.commit()

    await callback.message.edit_text(callback.message.text + "\n\n❌ رد شد.")
    await callback.answer("رد شد.")

    try:
        await callback.bot.send_message(
            company.owner_telegram_id, f"متأسفانه درخواست ثبت‌نام شرکت «{company.name}» تأیید نشد."
        )
    except Exception:
        pass
