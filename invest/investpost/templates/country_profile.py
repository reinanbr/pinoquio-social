"""Economic snapshot of one country: size, growth history, prices and jobs,
foreign investment, plus its main stock index and currency over the past year."""
from __future__ import annotations

import math

import numpy as np

from ..data.http import FetchError
from ..data.universe import COUNTRY_MARKET, asset
from ..render.anim import ease_out, prog
from ..render.canvas import Canvas
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline
from ..util import compact, num, ordinal, pct, tag, usd_compact
from .base import Caption, Ctx, Param, Template
from .common import SRC_WB, SRC_YAHOO, asset_card, card_grid, cta, hero_card, metric_tile, takeaway_rows

TILES = [("growth", "GDP growth"), ("inflation", "Inflation"), ("unemployment", "Unemployment"),
         ("gdp-pc", "GDP per person"), ("fdi", "FDI inflows"), ("population", "Population")]


def signed_columns(cv: Canvas, box, labels: list[str], values: list[float], t: float, a: float,
                   fmt, start: float = 0.2, stagger: float = 0.05, highlight_last: bool = True) -> None:
    """Columns up/down from a zero line, gain/loss coloured, value on the extremes and the last bar."""
    u = cv.u
    x, y, w, h = box
    n = len(values)
    lo, hi = min(0.0, min(values)), max(0.0, max(values))
    span = (hi - lo) or 1
    ph = h - 104 * u      # room for the value label under the deepest bar and the year labels
    top = y + 34 * u
    Y = lambda v: top + ph * (1 - (v - lo) / span)
    zero = Y(0)
    gap = max(3 * u, w * 0.012)
    cw = (w - gap * (n - 1)) / n
    imax, imin = int(np.argmax(values)), int(np.argmin(values))
    for i, v in enumerate(values):
        p = prog(t, start + i * stagger, 0.7, ease_out)
        ea = a * min(1.0, p * 2.5)
        cx = x + i * (cw + gap)
        yv = zero + (Y(v) - zero) * p
        y0, y1 = sorted((zero, yv))
        if y1 - y0 > 0.5:
            cv.rrect(cx, y0, cw, y1 - y0, min(5 * u, cw / 3), fill="up" if v >= 0 else "down", alpha=ea)
        if i in (imax, imin) or (highlight_last and i == n - 1):
            ty = yv - 12 * u if v >= 0 else yv + 12 * u
            cv.text(cx + cw / 2, ty, fmt(v), 22 * u, 760, "ink", ea, anchor="mb" if v >= 0 else "mt", tnum=True)
    cv.line([(x, zero), (x + w, zero)], "axis", 2 * u, a)
    step = max(1, math.ceil(n / 6))
    for i in range(0, n, step):
        cv.text(x + i * (cw + gap) + cw / 2, y + h - 4 * u, labels[i], 21 * u, 600, "ink2", a, anchor="mb")


class CountryProfile(Template):
    def __init__(self):
        super().__init__(
            id="country-profile", name="Country profile", category="Economy",
            description="One country's economy in 25 seconds: GDP, growth history, inflation, jobs, FDI, "
                        "stock market and currency.",
            params={"country": Param("USA", "Country (ISO3, ISO2 or name)")})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        mac = ctx.apis.macro
        iso = mac.resolve(p["country"])
        info = mac.countries()[iso]
        latest = {}
        for k in ["gdp"] + [t[0] for t in TILES]:
            s = mac.series(k, [iso], 2000).get(iso, {})
            if s:
                latest[k] = s
        if "gdp" not in latest:
            raise RuntimeError(f"no GDP data for {iso}")
        gy, rows = mac.ranking("gdp", n=250)
        rank = next((i + 1 for i, (k, _) in enumerate(rows) if k == iso), None)
        market = None
        if iso in COUNTRY_MARKET:
            sym, cur = COUNTRY_MARKET[iso]
            idx = fxs = None
            try:
                idx = ctx.apis.market.history(asset(sym), "1y")
            except FetchError as e:
                ctx.log(f"  ! index: {e}")
            if cur != "USD":
                try:
                    fxs = ctx.apis.market.history(asset(f"{cur}=X"), "1y")
                except FetchError as e:
                    ctx.log(f"  ! currency: {e}")
            market = {"index": idx, "fx": fxs, "currency": cur}
        return {"iso": iso, "info": info, "series": latest, "rank": rank, "rank_year": gy, "market": market}

    def slug(self, data: dict, p: dict) -> str:
        return f"country-{data['iso'].lower()}"

    def _last(self, data, k):
        s = data["series"].get(k)
        if not s:
            return None, None
        y = max(s)
        return y, s[y]

    @staticmethod
    def _fmt(k, v):
        if v is None:
            return "–"
        if k in ("growth", "inflation", "unemployment"):
            return f"{num(v, 1)}%"
        if k == "gdp-pc":
            return f"${num(v)}"
        if k in ("fdi", "gdp"):
            return usd_compact(v)
        return compact(v)

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u = lay.u
        info, name = data["info"], data["info"]["name"]
        gy, gdp = self._last(data, "gdp")
        growth = data["series"].get("growth", {})
        gyears = sorted(growth)[-15:]
        mk = data["market"]
        has_mk = bool(mk and (mk["index"] or mk["fx"]))

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Country profile · {info['region']}", f"The economy of {name}",
                          f"Capital: {info['capital']} · {info['income']}" if info["capital"] else info["income"],
                          size=(96 if lay.tall else 70) * u, max_lines=3)
            top = yb + (70 if lay.tall else 34) * u
            gs = data["series"]["gdp"]
            yrs = sorted(gs)
            note = f"{ordinal(data['rank'])} largest economy in the world" if data["rank"] else ""
            hero_card(cv, lay, t, a, top, f"GDP {gy}", usd_compact(gdp, 2), note=note,
                      spark=[gs[k] for k in yrs], spark_label=f"GDP {yrs[0]}–{yrs[-1]}, current US$")

        def tiles(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"{name} · key indicators", "By the numbers",
                          size=(70 if lay.tall else 54) * u, max_lines=1)
            top = yb + 40 * u
            cols = 2 if lay.tall else 3
            boxes = card_grid(len(TILES), (x, top, w, y + h - top), cols, 18 * u)
            for k, ((key, lab), b) in enumerate(zip(TILES, boxes)):
                yr, v = self._last(data, key)
                ta, tdy = enter(t, 0.25 + k * 0.08, a, 0.45, 24 * u)
                metric_tile(cv, b[0], b[1] + tdy, b[2], b[3], lab, self._fmt(key, v), str(yr or ""), ta,
                            v if key == "growth" and v is not None else None)

        def growth_scene(cv, lay, t, a):
            x, y, w, h = lay.body
            vals = [growth[yy] for yy in gyears]
            avg = float(np.mean(vals))
            neg = sum(1 for v in vals if v < 0)
            sub = f"Average {num(avg, 1)}% a year" + (f" · {neg} recession year{'s' if neg != 1 else ''}" if neg else "")
            yb = headline(cv, lay, t, a, f"Real GDP growth · {gyears[0]}–{gyears[-1]}", "Boom and bust years", sub,
                          size=(70 if lay.tall else 54) * u, max_lines=2)
            top = yb + 40 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, top, w, y + h - top, ca)
            pad = 30 * u
            signed_columns(cv, (x + pad, top + pad, w - 2 * pad, y + h - top - 2 * pad), [str(yy) for yy in gyears],
                           vals, t, a, lambda v: f"{num(v, 1, sign=True)}%")

        def markets(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Markets · past 12 months", f"{name}'s stocks and currency",
                          size=(66 if lay.tall else 52) * u, max_lines=2)
            top = yb + 40 * u
            items = [(s, lab) for s, lab in ((mk["index"], None),
                                             (mk["fx"], f"US dollar in {mk['currency']}")) if s]
            if lay.tall:
                boxes = card_grid(len(items), (x, top, w, y + h - top), 1, 22 * u)
            else:
                boxes = card_grid(len(items), (x, top, w, y + h - top), len(items), 22 * u)
            for k, ((s, lab), b) in enumerate(zip(items, boxes)):
                asset_card(cv, *b, s, "1y", t, a, start=0.25 + k * 0.15, spark_period="1y", label=lab)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The takeaway", f"{name} in three numbers",
                          size=(78 if lay.tall else 58) * u, max_lines=2)
            rows = []
            yr, v = self._last(data, "growth")
            if v is not None:
                rows.append(("Growth", f"Real GDP, {yr}", f"{num(v, 1, sign=True)}%", "up" if v >= 0 else "down", None))
            yr, v = self._last(data, "inflation")
            if v is not None:
                rows.append(("Inflation", f"Consumer prices, {yr}", f"{num(v, 1)}%", "accent", None))
            yr, v = self._last(data, "gdp-pc")
            if v is not None:
                rows.append(("Income", f"GDP per person, {yr}", f"${num(v)}", "ink2", None))
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rows, row_h=(150 if lay.tall else 108) * u)
            cta(cv, lay, t, a, ctx.brand.cta)

        scenes = [Scene(3.4, hook, "hook"), Scene(5.4, tiles, "tiles")]
        if len(gyears) >= 5:
            scenes.append(Scene(5.4, growth_scene, "growth"))
        if has_mk:
            scenes.append(Scene(5.2, markets, "markets"))
        scenes.append(Scene(4.2, outro, "outro"))
        src = SRC_WB + (" · Yahoo Finance" if has_mk else "")
        return Story(scenes, Chrome(ctx.brand.label, self.category, src), cover_time=1.9)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        name = data["info"]["name"]
        gy, gdp = self._last(data, "gdp")
        facts = []
        for k, lab in TILES:
            yr, v = self._last(data, k)
            if v is not None:
                facts.append(f"{lab}: {self._fmt(k, v)} ({yr})")
        mk = data["market"]
        if mk and mk["index"]:
            s = mk["index"]
            facts.append(f"{s.asset.name}: {pct(s.change('1y'))} over 12 months")
        rank = f", the world's {ordinal(data['rank'])} largest economy" if data["rank"] else ""
        hook = f"{name}'s economy: GDP of {usd_compact(gdp, 2)} in {gy}{rank}."
        return Caption(title=f"The economy of {name} in numbers", hook=hook, facts=facts,
                       hashtags=[tag(name), "economy", "gdp", "investing", "worldeconomy", "finance"],
                       source=SRC_WB + (" & Yahoo Finance" if mk else ""), emoji="🏛️")
