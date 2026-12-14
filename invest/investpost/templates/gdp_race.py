"""Bar-chart race of the world's largest economies (or any World Bank level
indicator) from a start year to the latest data, coloured by region."""
from __future__ import annotations

import numpy as np

from ..data.macro import INDICATORS
from ..render.anim import clamp, ease_in_out, prog
from ..render.fin import BarRace
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, legend
from ..util import compact, money_words, num, ordinal, tag, usd_compact
from .base import Caption, Ctx, Param, Template
from .common import SRC_WB, cta, takeaway_rows

REGIONS = [("East Asia", "East Asia & Pacific"), ("Europe", "Europe & Central Asia"),
           ("Latin America", "Latin America"), ("Middle East", "Middle East & N. Africa"),
           ("North America", "North America"), ("South Asia", "South Asia"), ("Sub-Saharan", "Sub-Saharan Africa")]
LEVEL_INDICATORS = ["gdp", "gdp-ppp", "gdp-pc", "exports", "fdi", "population"]


def region_slot(region: str) -> int:
    for i, (key, _) in enumerate(REGIONS):
        if key.lower() in region.lower():
            return i
    return 7


def value_fmt(ind: str):
    unit = INDICATORS[ind].unit
    if unit in ("usd", "usd_pc"):
        return lambda v: usd_compact(v, 1 if abs(v) < 1e13 else 1) if unit == "usd" else f"${num(v)}"
    return lambda v: compact(v, 1)


class GdpRace(Template):
    def __init__(self):
        super().__init__(
            id="gdp-race", name="Economy race", category="Economy",
            description="Animated ranking of the world's top economies over time (World Bank data).",
            params={"indicator": Param("gdp", "Indicator", choices=LEVEL_INDICATORS),
                    "start": Param(2000, "First year", int),
                    "n": Param(10, "How many countries to show", int)})
        self.audio_mood = "bright"

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        mac = ctx.apis.macro
        data = mac.series(p["indicator"], "all", p["start"])
        world = mac.series(p["indicator"], ["WLD"], p["start"]).get("WLD", {})
        cs = mac.countries()
        years = sorted({y for v in data.values() for y in v})
        counts = {y: sum(1 for v in data.values() if y in v) for y in years}
        best = max(counts.values())
        years = [y for y in years if counts[y] >= best * 0.8]
        n = p["n"]
        keep = set()
        for y in years:
            row = sorted(((v[y], k) for k, v in data.items() if y in v), reverse=True)[: n + 3]
            keep |= {k for _, k in row}
        data = {k: data[k] for k in keep}
        meta = {k: {"name": cs[k]["name"], "region": cs[k]["region"]} for k in keep}
        return {"indicator": p["indicator"], "n": n, "years": years, "data": data, "meta": meta, "world": world}

    def slug(self, data: dict, p: dict) -> str:
        return f"race-{p['indicator']}-{data['years'][0]}-{data['years'][-1]}"

    def _numbers(self, data):
        yrs = data["years"]
        y0, y1 = yrs[0], yrs[-1]
        d = data["data"]
        rank = lambda y: [k for _, k in sorted(((v[y], k) for k, v in d.items() if y in v), reverse=True)]
        r0, r1 = rank(y0), rank(y1)
        climbs = []
        for k in r1[: data["n"]]:
            if k in r0:
                climbs.append((r0.index(k) - r1.index(k), k))
        climbs.sort(reverse=True)
        growth = sorted(((d[k][y1] / d[k][y0], k) for k in r1[: data["n"]] if y0 in d[k] and d[k][y0] > 0),
                        reverse=True)
        return y0, y1, r0, r1, climbs, growth

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u, th = lay.u, ctx.theme
        ind = INDICATORS[data["indicator"]]
        fmt = value_fmt(data["indicator"])
        y0, y1, r0, r1, climbs, growth = self._numbers(data)
        n = data["n"]
        meta, d = data["meta"], data["data"]
        colors = {k: th.series[region_slot(m["region"])] if region_slot(m["region"]) < 8 else th.ink3
                  for k, m in meta.items()}
        labels = {k: m["name"] for k, m in meta.items()}
        race = BarRace(d, data["years"], n)
        used = sorted({region_slot(meta[k]["region"]) for k in meta if region_slot(meta[k]["region"]) < 7})
        leg = [(REGIONS[i][1], th.series[i]) for i in used]
        race_dur = float(np.clip((y1 - y0) * 0.5, 8.0, 14.0))

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            what = {"gdp": "biggest economies", "gdp-ppp": "biggest economies (PPP)", "gdp-pc": "richest countries per person",
                    "exports": "biggest exporters", "fdi": "top destinations for foreign investment",
                    "population": "most populous countries"}[data["indicator"]]
            yb = headline(cv, lay, t, a, f"{ind.short} · {y0}–{y1}", f"The world's {n} {what}",
                          f"{ind.label}. Watch how the ranking changed.", size=(92 if lay.tall else 68) * u, max_lines=3)
            ya, ydy = enter(t, 0.5, a, 0.6, 40 * u)
            cy = (yb + y + h) / 2
            big = (170 if lay.tall else 120) * u
            cv.text(x + w / 2, cy + ydy, f"{y0} → {y1}", big, 880, "ink", ya * 0.95, anchor="mm", tnum=True, max_w=w)
            sa, _ = enter(t, 0.9, a)
            cv.text(x + w / 2, cy + big * 0.75 + ydy, f"#1 in {y0}: {labels[r0[0]]}", 32 * u, 650, "ink2", sa,
                    anchor="mt")

        def race_scene(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, ind.label, f"Top {n} economies" if "gdp" in data["indicator"] else f"Top {n}",
                          size=(60 if lay.tall else 46) * u, max_lines=1)
            la, _ = enter(t, 0.2, a)
            lh = legend(cv, x, yb + 28 * u, leg, 23 * u, la, w, line=False)
            top = yb + 28 * u + lh + 18 * u
            yf = y0 + (y1 - y0) * clamp((t - 0.4) / (race_dur - 1.4))
            year_size = (150 if lay.tall else 110) * u
            race.draw(cv, (x, top, w, y + h - top), yf, a, colors, labels, fmt)
            cv.text(x + w, y + h - 6 * u, f"{int(round(yf))}", year_size, 880, "ink", a * 0.28, anchor="rb", tnum=True)

        def final(cv, lay, t, a):
            x, y, w, h = lay.body
            top_k = r1[0]
            wv = data["world"].get(y1)
            sub = f"{fmt(d[top_k][y1])}" + (f" · {d[top_k][y1] / wv * 100:.0f}% of the world total" if wv else "")
            yb = headline(cv, lay, t, a, f"The takeaway · {y1}", f"{labels[top_k]} is #1", sub,
                          size=(78 if lay.tall else 58) * u, max_lines=2)
            rows = []
            if climbs and climbs[0][0] > 0:
                c, k = climbs[0]
                rows.append((labels[k], f"Biggest climber: {ordinal(r0.index(k) + 1)} → {ordinal(r1.index(k) + 1)}",
                             f"+{c} places", colors[k], None))
            if growth:
                g, k = growth[0]
                rows.append((labels[k], f"Fastest growth since {y0}: {fmt(d[k][y0])} → {fmt(d[k][y1])}",
                             f"×{g:.1f}", colors[k], None))
            fell = [k for k in r0[:n] if k not in r1[:n]]
            if fell:
                k = fell[0]
                rows.append((labels[k], f"Dropped out of the top {n} (was {ordinal(r0.index(k) + 1)} in {y0})",
                             ordinal(r1.index(k) + 1) if k in r1 else "–", colors[k], None))
            rows.append((f"{n} countries", f"Combined {ind.short} in {y1}",
                         fmt(sum(d[k][y1] for k in r1[:n])), "ink2", None))
            takeaway_rows(cv, lay, t, a, yb + 46 * u, rows[:4], row_h=(140 if lay.tall else 92) * u)
            cta(cv, lay, t, a, ctx.brand.cta)

        return Story([Scene(3.2, hook, "hook"), Scene(race_dur, race_scene, "race"), Scene(5.0, final, "final")],
                     Chrome(ctx.brand.label, self.category, SRC_WB), cover_time=1.8)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        ind = INDICATORS[data["indicator"]]
        fmt = value_fmt(data["indicator"])
        y0, y1, r0, r1, climbs, growth = self._numbers(data)
        d, meta, n = data["data"], data["meta"], data["n"]
        nm = lambda k: meta[k]["name"]
        hook = f"The world's top {n} by {ind.label.lower()}, {y0} → {y1}. #1 today: {nm(r1[0])} at {fmt(d[r1[0]][y1])}."
        facts = [" · ".join(f"{i + 1}. {nm(k)} {fmt(d[k][y1])}" for i, k in enumerate(r1[:5]))]
        if climbs and climbs[0][0] > 0:
            facts.append(f"Biggest climber: {nm(climbs[0][1])} (+{climbs[0][0]} places since {y0})")
        if growth:
            facts.append(f"Fastest growth: {nm(growth[0][1])}, ×{growth[0][0]:.1f} since {y0}")
        return Caption(title=f"Top {n} economies {y0}–{y1}: {ind.short} race", hook=hook, facts=facts,
                       hashtags=["economy", "gdp", "dataviz", "worldeconomy", tag(nm(r1[0])), "barchartrace", "finance"],
                       source=SRC_WB, emoji="🌍")
