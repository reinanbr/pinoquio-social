"""Formatting, unit conversion and small helpers shared by templates."""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

MINUS = "−"


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "post"


def fold(s: str) -> str:
    """Accent/case-insensitive key for matching names."""
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def num(v: float | None, decimals: int = 0, sign: bool = False) -> str:
    """Número no formato brasileiro: 1.234,5 (ponto nos milhares, vírgula decimal)."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "–"
    s = f"{abs(v):,.{decimals}f}"
    zero = float(s.replace(",", "")) == 0
    s = s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    if v < 0 and not zero:
        s = MINUS + s
    elif sign and v > 0:
        s = "+" + s
    return s


DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
DIAS_LONGOS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
                "outubro", "novembro", "dezembro"]


def strf(d, fmt: str) -> str:
    """strftime com dias e meses em português (%a, %A, %b, %B), sem depender do locale."""
    fmt = (fmt.replace("%A", DIAS_LONGOS[d.weekday()]).replace("%a", DIAS[d.weekday()])
           .replace("%B", MESES_LONGOS[d.month - 1]).replace("%b", MESES[d.month - 1]))
    return d.strftime(fmt)


# -- units -------------------------------------------------------------------
def c_to_f(c: float) -> float:
    return c * 9 / 5 + 32


def ms_to_kmh(v: float) -> float:
    return v * 3.6


def ms_to_mph(v: float) -> float:
    return v * 2.236936


class Units:
    """Display units. Raw data is always requested in metric and converted here."""

    def __init__(self, system: str = "metric"):
        self.system = system
        self.imperial = system == "imperial"

    def temp(self, c: float) -> float:
        return c_to_f(c) if self.imperial else c

    def temp_delta(self, c: float) -> float:
        return c * 9 / 5 if self.imperial else c

    @property
    def t(self) -> str:
        return "°F" if self.imperial else "°C"

    def wind(self, ms: float) -> float:
        return ms_to_mph(ms) if self.imperial else ms_to_kmh(ms)

    @property
    def w(self) -> str:
        return "mph" if self.imperial else "km/h"

    def precip(self, mm: float) -> float:
        return mm / 25.4 if self.imperial else mm

    @property
    def p(self) -> str:
        return "in" if self.imperial else "mm"

    @property
    def p_decimals(self) -> int:
        return 2 if self.imperial else 1


# -- time ----------------------------------------------------------------------
def to_tz(dt: datetime, tz: str | None) -> datetime:
    if tz:
        try:
            return dt.astimezone(ZoneInfo(tz))
        except Exception:
            pass
    return dt.astimezone(timezone.utc)


def hour_label(dt: datetime, tz: str | None) -> str:
    d = to_tz(dt, tz)
    return strf(d, "%a %H:%M") + ("" if tz else " UTC")


def tz_suffix(tz: str | None) -> str:
    return "hora local" if tz else "UTC"


# -- coordinates ---------------------------------------------------------------
def dms(lat: float, lon: float) -> str:
    def one(v, pos, neg):
        h = pos if v >= 0 else neg
        v = abs(v)
        d = int(v)
        m = int(round((v - d) * 60))
        if m == 60:
            d, m = d + 1, 0
        return f"{d}°{m:02d}′{h}"
    return f"{one(lat, 'N', 'S')} {one(lon, 'L', 'O')}"


def latlon_short(lat: float, lon: float) -> str:
    return f"{abs(lat):.0f}°{'N' if lat >= 0 else 'S'}, {abs(lon):.0f}°{'L' if lon >= 0 else 'O'}"


def bbox_area_km2(b) -> float:
    w, s, e, n = b
    r = 6371.0088
    return abs((math.radians(e) - math.radians(w)) * (math.sin(math.radians(n)) - math.sin(math.radians(s)))) * r * r


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
