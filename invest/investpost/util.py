"""Number formatting and small helpers shared by templates."""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, datetime, timezone

MINUS = "−"

CURRENCY_SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "CNY": "¥", "BRL": "R$", "INR": "₹",
                   "KRW": "₩", "CHF": "CHF ", "CAD": "C$", "AUD": "A$", "HKD": "HK$", "MXN": "MX$",
                   "ZAR": "R", "TRY": "₺", "SEK": "kr ", "DKK": "kr ", "NOK": "kr ", "TWD": "NT$",
                   "IDR": "Rp ", "PLN": "zł ", "ILS": "₪", "SGD": "S$", "GBp": "", "ARS": "AR$"}


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "post"


def fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def tag(s: str) -> str:
    """'S&P 500' -> 'SP500' for hashtags."""
    return re.sub(r"[^A-Za-z0-9]", "", fold(s).title())


def finite(v) -> bool:
    return v is not None and isinstance(v, (int, float)) and math.isfinite(v)


def num(v: float | None, decimals: int = 0, sign: bool = False) -> str:
    if not finite(v):
        return "–"
    s = f"{abs(v):,.{decimals}f}"
    if v < 0 and float(s.replace(",", "")) != 0:
        s = MINUS + s
    elif sign and v > 0 and float(s.replace(",", "")) != 0:
        s = "+" + s
    return s


def pct(v: float | None, decimals: int = 1, sign: bool = True) -> str:
    """+1.2% / −3.4% (typographic minus)."""
    if not finite(v):
        return "–"
    if abs(v) >= 1000:
        decimals = 0
    return num(v, decimals, sign) + "%"


def smart_decimals(v: float) -> int:
    a = abs(v)
    return 0 if a >= 10000 else 2 if a >= 1 else 4 if a >= 0.01 else 6


def price(v: float, currency: str = "", decimals: int | None = None) -> str:
    """7,297.07 / $345.87 / R$41.78; pence-quoted London stocks keep 'p'."""
    if not finite(v):
        return "–"
    d = smart_decimals(v) if decimals is None else decimals
    if currency == "GBp":
        return f"{num(v, d)}p"
    sym = CURRENCY_SYMBOL.get(currency, "")
    if currency and not sym and currency not in ("", "%"):
        return f"{num(v, d)} {currency}"
    return f"{sym}{num(v, d)}"


def compact(v: float | None, decimals: int = 1, prefix: str = "") -> str:
    """30.8T / 2.28T / 345B / 12.4M."""
    if not finite(v):
        return "–"
    a = abs(v)
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            s = f"{prefix}{a / div:,.{decimals}f}{suf}"
            break
    else:
        s = f"{prefix}{a:,.0f}"
    return (MINUS if v < 0 else "") + s


def usd_compact(v: float | None, decimals: int = 1) -> str:
    return compact(v, decimals, "$")


def money_words(v: float) -> str:
    """$30.8 trillion (for captions)."""
    a = abs(v)
    for div, w in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if a >= div:
            return f"${a / div:,.1f} {w}" if v >= 0 else f"−${a / div:,.1f} {w}"
    return f"${v:,.0f}"


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def day_label(d: date) -> str:
    return d.strftime("%a %d %b %Y")


def short_date(d: date) -> str:
    return d.strftime("%d %b %Y")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def trading_day_phrase(d: date, today: date | None = None) -> str:
    today = today or date.today()
    if d == today:
        return "today"
    if (today - d).days <= 3 and d.weekday() == 4 and today.weekday() >= 5:
        return "on Friday"
    if (today - d).days == 1:
        return "yesterday"
    return f"on {d.strftime('%a %d %b')}"
