"""Currency reference rates from the European Central Bank via Frankfurter
(api.frankfurter.dev, free, no key). Rates update once per working day ~16:00 CET."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from .http import Http

BASE_URL = "https://api.frankfurter.dev/v1"


class FX:
    def __init__(self, http: Http):
        self.http = http

    def latest(self, base: str = "USD", symbols: list[str] | None = None) -> dict:
        p = {"base": base}
        if symbols:
            p["symbols"] = ",".join(s for s in symbols if s != base)
        return self.http.get_json(f"{BASE_URL}/latest", p, ttl=3 * 3600)

    def series(self, base: str, symbols: list[str], days: int = 400) -> dict:
        """{'dates': [date], 'rates': {SYM: np.array}} — business days only."""
        start = (date.today() - timedelta(days=days)).isoformat()
        d = self.http.get_json(f"{BASE_URL}/{start}..", {"base": base, "symbols": ",".join(symbols)},
                               ttl=6 * 3600)
        items = sorted(d["rates"].items())
        dates = [date.fromisoformat(k) for k, _ in items]
        rates = {s: np.array([v.get(s, np.nan) for _, v in items], float) for s in symbols}
        return {"base": base, "dates": dates, "rates": rates}

    def currencies(self) -> dict[str, str]:
        return self.http.get_json(f"{BASE_URL}/currencies", ttl=30 * 86400)
