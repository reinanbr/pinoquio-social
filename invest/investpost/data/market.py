"""Price history for stocks, indices, commodities, FX and crypto.

Primary source: Yahoo Finance chart endpoint (no key). Fallbacks: CoinGecko for
crypto, Frankfurter (ECB) for currency pairs. Every series is normalised to a
PriceSeries with daily closes so templates never care where it came from."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import numpy as np

from .http import FetchError, Http
from .universe import Asset, asset

YAHOO_HOSTS = ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com")
PERIOD_DAYS = {"1d": 1, "1w": 7, "1m": 30, "3m": 91, "6m": 182, "1y": 365, "3y": 1095, "5y": 1826, "10y": 3652}
PERIOD_LABEL = {"1d": "today", "1w": "this week", "1m": "past month", "3m": "past 3 months",
                "6m": "past 6 months", "ytd": "year to date", "1y": "past 12 months", "3y": "past 3 years",
                "5y": "past 5 years", "10y": "past decade"}
PERIOD_SHORT = {"1d": "1D", "1w": "1W", "1m": "1M", "3m": "3M", "6m": "6M", "ytd": "YTD", "1y": "1Y",
                "3y": "3Y", "5y": "5Y", "10y": "10Y"}


@dataclass
class PriceSeries:
    asset: Asset
    dates: list[date]
    close: np.ndarray
    open: np.ndarray | None = None
    high: np.ndarray | None = None
    low: np.ndarray | None = None
    volume: np.ndarray | None = None
    currency: str = "USD"
    source: str = "Yahoo Finance"
    as_of: datetime | None = None
    meta: dict = field(default_factory=dict)

    # -- basic numbers --------------------------------------------------------
    @property
    def last(self) -> float:
        return float(self.close[-1])

    @property
    def symbol(self) -> str:
        return self.asset.symbol

    @property
    def name(self) -> str:
        return self.asset.name

    def value_at(self, d: date) -> float:
        """Close on the last trading day at or before d (first close if d precedes the data)."""
        i = int(np.searchsorted(np.array([x.toordinal() for x in self.dates]), d.toordinal(), side="right")) - 1
        return float(self.close[max(0, i)])

    def change(self, period: str) -> float:
        """Percent change over a period ending at the last close."""
        if period == "1d":
            if len(self.close) < 2:
                return 0.0
            return (self.close[-1] / self.close[-2] - 1) * 100
        end = self.dates[-1]
        if period == "ytd":
            start_v = self.value_at(date(end.year - 1, 12, 31))
        else:
            start_v = self.value_at(end - timedelta(days=PERIOD_DAYS[period]))
        return (self.last / start_v - 1) * 100 if start_v else 0.0

    def window(self, period: str) -> "PriceSeries":
        """Sub-series covering the period (plus the reference close before it)."""
        end = self.dates[-1]
        if period == "ytd":
            start = date(end.year - 1, 12, 31)
        elif period == "max":
            return self
        else:
            start = end - timedelta(days=PERIOD_DAYS[period])
        ords = np.array([x.toordinal() for x in self.dates])
        i0 = max(0, int(np.searchsorted(ords, start.toordinal(), side="right")) - 1)
        sl = slice(i0, None)
        pick = lambda a: a[sl] if a is not None else None
        return PriceSeries(self.asset, self.dates[sl], self.close[sl], pick(self.open), pick(self.high),
                           pick(self.low), pick(self.volume), self.currency, self.source, self.as_of, self.meta)

    def high_52w(self) -> tuple[float, date]:
        w = self.window("1y")
        i = int(np.nanargmax(w.high if w.high is not None else w.close))
        return float((w.high if w.high is not None else w.close)[i]), w.dates[i]

    def low_52w(self) -> tuple[float, date]:
        w = self.window("1y")
        i = int(np.nanargmin(w.low if w.low is not None else w.close))
        return float((w.low if w.low is not None else w.close)[i]), w.dates[i]

    def volatility(self, period: str = "1y") -> float:
        """Annualised volatility of daily log returns, in percent."""
        c = self.window(period).close
        r = np.diff(np.log(c))
        r = r[np.isfinite(r)]
        days = 365 if self.asset.kind == "crypto" else 252
        return float(np.std(r) * math.sqrt(days) * 100) if len(r) > 2 else 0.0

    def drawdown(self) -> float:
        """Percent below the all-time high of the loaded history."""
        return (self.last / float(np.nanmax(self.close)) - 1) * 100

    def indexed(self, base: float = 100.0) -> np.ndarray:
        return self.close / self.close[0] * base


def _clean(dates, *cols):
    """Drop rows whose close is missing; forward-fill other gaps."""
    close = np.asarray(cols[0], dtype=float)
    keep = np.isfinite(close)
    out = [list(np.asarray(dates, dtype=object)[keep])]
    for c in cols:
        if c is None:
            out.append(None)
            continue
        a = np.asarray(c, dtype=float)[keep]
        for i in range(1, len(a)):
            if not np.isfinite(a[i]):
                a[i] = a[i - 1]
        out.append(a)
    return out


class Market:
    def __init__(self, http: Http, log=print):
        self.http, self.log = http, log

    # -- Yahoo ------------------------------------------------------------------
    def _yahoo(self, a: Asset, rng: str, interval: str = "1d", ttl: float = 1800) -> PriceSeries:
        err = None
        for host in YAHOO_HOSTS:
            try:
                d = self.http.get_json(f"{host}/v8/finance/chart/{a.symbol}",
                                       {"range": rng, "interval": interval, "includePrePost": "false",
                                        "events": "div,splits"}, ttl=ttl)
                break
            except FetchError as e:
                err = e
        else:
            raise err
        ch = d.get("chart") or {}
        if ch.get("error") or not ch.get("result"):
            raise FetchError(f"Yahoo: no data for {a.symbol}: {ch.get('error')}")
        r = ch["result"][0]
        m = r["meta"]
        ts = r.get("timestamp") or []
        q = r["indicators"]["quote"][0]
        adj = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose")
        tz = timezone(timedelta(seconds=m.get("gmtoffset", 0)))
        dates = [datetime.fromtimestamp(t, tz).date() for t in ts]
        none2nan = lambda xs: [np.nan if v is None else v for v in (xs or [np.nan] * len(ts))]
        dates, c, o, h, l, v = _clean(dates, none2nan(q.get("close")), none2nan(q.get("open")),
                                      none2nan(q.get("high")), none2nan(q.get("low")), none2nan(q.get("volume")))
        if len(c) < 2:
            raise FetchError(f"Yahoo: too few points for {a.symbol}")
        # Collapse duplicate trailing dates (live bar + same-day close)
        if len(dates) > 1 and dates[-1] == dates[-2]:
            dates, c, o, h, l, v = dates[:-2] + dates[-1:], np.delete(c, -2), np.delete(o, -2), \
                np.delete(h, -2), np.delete(l, -2), np.delete(v, -2)
        if m.get("regularMarketPrice") and interval == "1d":
            c[-1] = m["regularMarketPrice"]
        name = a.name
        if name == a.symbol.upper() and (m.get("shortName") or m.get("longName")):
            name = m.get("shortName") or m.get("longName")
            a = Asset(a.symbol, name, a.short if a.short != a.symbol.upper()[:10] else name[:10], a.kind,
                      a.region, a.unit, a.coingecko)
        as_of = datetime.fromtimestamp(m.get("regularMarketTime", ts[-1]), timezone.utc)
        return PriceSeries(a, dates, c, o, h, l, v, m.get("currency") or "USD", "Yahoo Finance", as_of,
                           {"exchange": m.get("fullExchangeName", ""), "tz": m.get("exchangeTimezoneName", "")})

    # -- fallbacks ----------------------------------------------------------------
    def _coingecko(self, a: Asset, days: int) -> PriceSeries:
        cid = a.coingecko or a.name.lower()
        d = self.http.get_json(f"https://api.coingecko.com/api/v3/coins/{cid}/market_chart",
                               {"vs_currency": "usd", "days": str(min(days, 365)), "interval": "daily"}, ttl=3600)
        pts = d["prices"]
        dates = [datetime.fromtimestamp(p[0] / 1000, timezone.utc).date() for p in pts]
        c = np.array([p[1] for p in pts], float)
        dd, cc = [], []
        for x, y in zip(dates, c):          # CoinGecko repeats today's date with the live price
            if dd and dd[-1] == x:
                cc[-1] = y
            else:
                dd.append(x)
                cc.append(y)
        return PriceSeries(a, dd, np.array(cc), currency="USD", source="CoinGecko",
                           as_of=datetime.now(timezone.utc))

    def _frankfurter_pair(self, a: Asset, days: int) -> PriceSeries:
        s = a.symbol.replace("=X", "")
        base, quote = (s[:3], s[3:]) if len(s) == 6 else ("USD", s)
        end = date.today()
        d = self.http.get_json(f"https://api.frankfurter.dev/v1/{(end - timedelta(days=days)).isoformat()}..",
                               {"base": base, "symbols": quote}, ttl=6 * 3600)
        items = sorted(d["rates"].items())
        dates = [date.fromisoformat(k) for k, _ in items]
        c = np.array([v[quote] for _, v in items], float)
        return PriceSeries(a, dates, c, currency=quote, source="ECB via Frankfurter",
                           as_of=datetime.now(timezone.utc))

    # -- public -----------------------------------------------------------------------
    def history(self, symbol: str | Asset, period: str = "1y") -> PriceSeries:
        """Daily history covering at least `period` (1m..10y, ytd, max)."""
        a = symbol if isinstance(symbol, Asset) else asset(symbol)
        # Yahoo silently coarsens range=max to quarterly bars, so daily history tops out at 10y;
        # use monthly() for longer spans.
        rng = {"1d": "1mo", "1w": "1mo", "1m": "3mo", "3m": "6mo", "6m": "1y", "ytd": "2y", "1y": "2y",
               "3y": "5y", "5y": "10y", "10y": "10y", "max": "10y"}[period]
        try:
            return self._yahoo(a, rng)
        except FetchError as e:
            days = PERIOD_DAYS.get(period, 730) + 40
            if a.kind == "crypto":
                self.log(f"  ! {e}; falling back to CoinGecko for {a.symbol}")
                return self._coingecko(a, days)
            if a.kind == "fx":
                self.log(f"  ! {e}; falling back to ECB/Frankfurter for {a.symbol}")
                return self._frankfurter_pair(a, days)
            raise

    def monthly(self, symbol: str | Asset) -> PriceSeries:
        """Full history in monthly bars (dates = first day of each month)."""
        a = symbol if isinstance(symbol, Asset) else asset(symbol)
        return self._yahoo(a, "max", "1mo", ttl=86400)

    def intraday(self, symbol: str | Asset) -> PriceSeries:
        """Today's 5-minute bars (dates are bar datetimes)."""
        a = symbol if isinstance(symbol, Asset) else asset(symbol)
        return self._yahoo(a, "1d", "5m", ttl=600)

    def many(self, symbols, period: str = "1y", skip_errors: bool = True) -> list[PriceSeries]:
        out = []
        for s in symbols:
            try:
                out.append(self.history(s, period))
            except FetchError as e:
                if not skip_errors:
                    raise
                self.log(f"  ! skipping {getattr(s, 'symbol', s)}: {e}")
        return out
