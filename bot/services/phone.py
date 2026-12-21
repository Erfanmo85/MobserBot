"""نرمال‌سازی شماره تماس برای مطابقت یکنواخت (فرمت 0912xxxxxxx)."""

from __future__ import annotations


def normalize_phone(raw_phone: str) -> str:
    digits = "".join(ch for ch in raw_phone if ch.isdigit())
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98"):
        digits = "0" + digits[2:]
    return digits
