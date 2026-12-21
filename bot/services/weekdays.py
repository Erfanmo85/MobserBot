"""نگاشت نام روزهای هفته به فارسی و اعداد weekday پایتون (دوشنبه=0 ... یکشنبه=6)."""

from __future__ import annotations

PERSIAN_WEEKDAY_TO_NUMBER: dict[str, int] = {
    "شنبه": 5,
    "یکشنبه": 6,
    "یک‌شنبه": 6,
    "دوشنبه": 0,
    "دوشنبه‌": 0,
    "سه شنبه": 1,
    "سه‌شنبه": 1,
    "چهارشنبه": 2,
    "چهار شنبه": 2,
    "چهار‌شنبه": 2,
    "پنجشنبه": 3,
    "پنج شنبه": 3,
    "پنج‌شنبه": 3,
    "جمعه": 4,
}

NUMBER_TO_PERSIAN_WEEKDAY: dict[int, str] = {
    5: "شنبه",
    6: "یکشنبه",
    0: "دوشنبه",
    1: "سه‌شنبه",
    2: "چهارشنبه",
    3: "پنجشنبه",
    4: "جمعه",
}


def parse_weekday_names(text: str) -> tuple[set[int], list[str]]:
    """نام روزهای هفته (جدا شده با فاصله/کاما) را می‌گیرد و اعداد weekday معتبر و توکن‌های
    ناشناخته را برمی‌گرداند: (اعداد شناسایی‌شده، توکن‌های ناشناخته)."""
    tokens = [t.strip() for t in text.replace(",", " ").split() if t.strip()]
    numbers: set[int] = set()
    unknown: list[str] = []
    for token in tokens:
        number = PERSIAN_WEEKDAY_TO_NUMBER.get(token)
        if number is None:
            unknown.append(token)
        else:
            numbers.add(number)
    return numbers, unknown


def format_weekday_numbers(numbers: set[int]) -> str:
    if not numbers:
        return "هیچ‌کدام (شرکت هیچ روز تعطیل هفتگی ندارد)"
    return "، ".join(NUMBER_TO_PERSIAN_WEEKDAY[n] for n in sorted(numbers))
