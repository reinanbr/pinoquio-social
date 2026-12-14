"""Compare a group of countries on one World Bank indicator: latest ranking,
the trend for the extremes, and the takeaway."""
from __future__ import annotations

import numpy as np

from ..data.macro import INDICATORS
from ..data.universe import COUNTRY_SET_NAMES, COUNTRY_SETS
from ..render.anim import ease_in_out, prog
from ..render.charts import LineChart, end_labels
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, legend
from ..util import compact, num, pct, tag, usd_compact
from .base import Caption, Ctx, Param, Template
from .common import SRC_WB, cta, delta_bars, takeaway_rows

QUESTIONS = {
    "growth": "Which economy is growing fastest?",
    "inflation": "Where are prices rising fastest?",
    "unemployment": "Where is unemployment highest?",
    "gdp": "Which economy is the biggest?",
    "gdp-ppp": "Which economy is biggest at PPP?",
    "gdp-pc": "Who is richest per person?",
    "fdi": "Who attracts the most foreign investment?",
    "fdi-gdp": "Who relies most on foreign investment?",
    "exports": "Who exports the most?",
    "debt": "Which government owes the most?",
    "population": "Which country is the most populous?",
    "real-rate": "Where is money most expensive?",
}


def fmt_for(ind: str):
    unit = INDICATORS[ind].unit
    if unit == "pct":
        return lambda v: f"{num(v, 1)}%", lambda v: f"{num(v, 0)}%"
    if unit == "usd":
        return lambda v: usd_compact(v), lambda v: usd_compact(v, 0)
    if unit == "usd_pc":
        return lambda v: f"${num(v)}", lambda v: compact(v, 0, "$")
    return lambda v: compact(v), lambda v: compact(v, 0)


class MacroCompare(Template):
    def __init__(self):
        super().__init__(
            id="macro-compare", name="Country comparison", category="Economy",
            description="Rank a group of countries on GDP, growth, inflation, unemployment, FDI, debt and more.",
            params={"indicator": Param("growth", "Indicator", choices=list(INDICATORS)),
                    "group": Param("g20", "Country group", choices=list(COUNTRY_SETS)),
                    "countries": Param(None, "Custom ISO3 list separated by ';' (overrides group), e.g. 'BRA;MEX;ARG'"),
                    "since": Param(2010, "First year of the trend chart", int)})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        mac = ctx.apis.macro
        cs = [mac.resolve(c) for c in p["countries"].split(";")] if p["countries"] else COUNTRY_SETS[p["group"]]
        s = mac.series(p["indicator"], cs, p["since"])
        s = {k: v for k, v in s.items() if v}
        if len(s) < 2:
            raise RuntimeError("not enough data for this group/indicator")
        names = {k: mac.name(k) for k in s}
        return {"indicator": p["indicator"], "group": "Custom" if p["countries"] else COUNTRY_SET_NAMES[p["group"]],
                "series": s, "names": names}

    def slug(self, data: dict, p: dict) -> str:
        return f"compare-{p['indicator']}-{'custom' if p['countries'] else p['group']}"

    def _latest(self, data):
        s = data["series"]
        year = max(y for v in s.values() for y in v)
        cover = {k: v for k, v in s.items() if year in v}
        if len(cover) < len(s) * 0.7:
            year -= 1
        rows = [(k, v[year] if year in v else v[max(v)], year if year in v else max(v)) for k, v in s.items()]
        rows.sort(key=lambda r: r[1], reverse=True)
        return year, rows

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u, th = lay.u, ctx.theme
        ind = INDICATORS[data["indicator"]]
        f, fa = fmt_for(data["indicator"])
        names = data["names"]
        year, rows = self._latest(data)
        n = len(rows)
        top, bot = rows[0], rows[-1]
        vals = np.array([r[1] for r in rows])

        # trend: up to 4 lines (top 2 + bottom 2 of the ranking), colour by country in ranking order
        # An outlier (e.g. 200% inflation next to 5%) would flatten every other line: chart the
        # next country instead and name the outlier in a note.
        outlier = None
        if n >= 5 and abs(rows[0][1]) > 4 * max(abs(rows[1][1]), 1e-9) and abs(rows[0][1]) > 20:
            outlier = rows[0]
        ranked = rows[1:] if outlier else rows
        pick = [ranked[0][0], ranked[1][0], ranked[-2][0], ranked[-1][0]] if len(ranked) >= 4 else [r[0] for r in ranked]
        pick = list(dict.fromkeys(pick))
        colors = {k: th.series[i] for i, k in enumerate(pick)}
        yrs = sorted({y for k in pick for y in data["series"][k]})

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"{data['group']} · {ind.short}", QUESTIONS.get(data["indicator"], ind.label),
                          f"{ind.label}, {year}", size=(96 if lay.tall else 70) * u, max_lines=3)
            cx, cy = x, yb + (70 if lay.tall else 36) * u
            size = (36 if lay.tall else 28) * u
            ph = size * 1.55
            for k, (iso, _, _) in enumerate(sorted(rows, key=lambda r: names[r[0]])):
                label = names[iso]
                wch = cv.measure(label, size, 700) + size * 1.2
                if cx + wch > x + w:
                    cx, cy = x, cy + ph + 14 * u
                if cy + ph > y + h:
                    break
                ca, cdy = enter(t, 0.45 + k * 0.05, a, 0.4, 20 * u)
                cv.rrect(cx, cy + cdy, wch, ph, ph / 2, fill="surface", alpha=ca, stroke="ink", lw=2 * u,
                         stroke_alpha=0.22)
                cv.text(cx + wch / 2, cy + cdy + ph / 2, label, size, 700, "ink", ca, anchor="mm")
                cx += wch + 12 * u
            qa, _ = enter(t, 1.0, a, 0.6)
            qy = (cy + ph + y + h) / 2
            cv.text(x + w / 2, qy, "?", (420 if lay.tall else 200) * u, 900, "accent", qa * 0.22, anchor="mm")

        def ranking(cv, lay, t, a):
            x, y, w, h = lay.body
            lead = f"{names[top[0]]} leads with {f(top[1])}" + (f" ({top[2]})" if top[2] != year else "")
            yb = headline(cv, lay, t, a, f"Ranking · {year}", lead,
                          size=(60 if lay.tall else 48) * u, max_lines=2)
            tp = yb + 36 * u
            items = [dict(label=names[k], sub=(f"{yr} data" if yr != year else ""), value=v, text=f(v))
                     for k, v, yr in rows[:12]]
            # Gain/loss colours only where the sign is the story (growth); otherwise one hue.
            col = None if data["indicator"] == "growth" else th.series[0]
            if (vals < 0).any() or ind.unit == "pct":
                delta_bars(cv, (x, tp, w, y + h - tp), items, t, a, start=0.3, stagger=0.06, color=col)
            else:
                for it in items:
                    it["color"] = th.series[0]
                delta_bars_mag(cv, (x, tp, w, y + h - tp), items, t, a)

        def trend(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"{ind.short} since {yrs[0]}", "Top two vs bottom two",
                          f"{names[outlier[0]]} left out of scale ({f(outlier[1])} in {outlier[2]})" if outlier else None,
                          size=(60 if lay.tall else 48) * u, max_lines=2)
            la, _ = enter(t, 0.2, a)
            lh = legend(cv, x, yb + 28 * u, [(names[k], colors[k]) for k in pick], 25 * u, la, w)
            tp = yb + 28 * u + lh + 12 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, tp, w, y + h - tp, ca)
            pad = 26 * u
            label_w = (240 if lay.tall else 260) * u
            box = (x + pad, tp + pad, w - 2 * pad - label_w, y + h - tp - 2 * pad)
            series = []
            for k in pick:
                v = data["series"][k]
                series.append({"values": [v.get(yy, np.nan) for yy in yrs], "color": colors[k]})
            step = max(1, len(yrs) // 4)
            ch = LineChart(cv, box, series, [(i, str(yy)) for i, yy in enumerate(yrs)][::step], y_fmt=fa,
                           min_step=0.5 if ind.unit == "pct" else 0.0)
            ch.draw_frame(ca)
            if ind.unit == "pct" and ch.lo < 0 < ch.hi:
                cv.line([(ch.px, ch.Y(0)), (ch.px + ch.pw, ch.Y(0))], "axis", 2.5 * u, ca)
            p = prog(t, 0.5, 3.6, ease_in_out)
            heads = ch.draw_series(a, p)
            k_ = p * (len(yrs) - 1)
            labs = []
            for k, sr in zip(pick, series):
                vv = np.array(sr["values"], float)
                ok = np.isfinite(vv)
                cur = float(np.interp(k_, np.arange(len(yrs))[ok], vv[ok])) if ok.any() else np.nan
                labs.append(f"{names[k]} {fa(cur)}")
            end_labels(cv, heads, labs, box[0] + box[2] + 22 * u, a, 24 * u, 34 * u, box[1], box[1] + box[3])

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The takeaway", f"{names[top[0]]} vs {names[bot[0]]}",
                          size=(78 if lay.tall else 58) * u, max_lines=2)
            med = float(np.median(vals))
            rr = [(names[top[0]], f"Highest {ind.short.lower()} in the group · {top[2]}", f(top[1]), colors.get(top[0], "accent"), None),
                  (names[bot[0]], f"Lowest {ind.short.lower()} in the group · {bot[2]}", f(bot[1]), colors.get(bot[0], "ink2"), None),
                  (f"{data['group']} median", f"Middle of {n} countries", f(med), "ink2", None)]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(150 if lay.tall else 108) * u)
            cta(cv, lay, t, a, ctx.brand.cta)

        return Story([Scene(3.2, hook, "hook"), Scene(6.0, ranking, "ranking"), Scene(6.4, trend, "trend"),
                      Scene(4.4, outro, "outro")],
                     Chrome(ctx.brand.label, self.category, SRC_WB), cover_time=1.8)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        ind = INDICATORS[data["indicator"]]
        f, _ = fmt_for(data["indicator"])
        year, rows = self._latest(data)
        names = data["names"]
        hook = (f"{ind.label} in the {data['group']} ({year}): {names[rows[0][0]]} is highest at {f(rows[0][1])}, "
                f"{names[rows[-1][0]]} lowest at {f(rows[-1][1])}.")
        facts = [" · ".join(f"{i + 1}. {names[k]} {f(v)}" for i, (k, v, _) in enumerate(rows[:5]))]
        facts.append(f"Median across {len(rows)} countries: {f(float(np.median([r[1] for r in rows])))}")
        return Caption(title=f"{QUESTIONS.get(data['indicator'], ind.label)} {data['group']} compared",
                       hook=hook, facts=facts,
                       hashtags=["economy", tag(ind.short), tag(data["group"]), "worldeconomy", "finance", "dataviz"],
                       source=SRC_WB, emoji="🌐")


def delta_bars_mag(cv, box, items, t, a):
    """Positive magnitudes in a single hue (series slot 1)."""
    from ..render.anim import ease_out, prog as _prog
    u = cv.u
    x, y, w, h = box
    n = len(items)
    row = h / max(1, n)
    size = min(31 * u, row * 0.40)
    bar_h = min(44 * u, row * 0.52)
    label_w = min(w * 0.40, max(cv.measure(it["label"], size, 720) for it in items) + 24 * u)
    val_w = max(cv.measure(it["text"], size, 760, tnum=True) for it in items) + 20 * u
    hi = max(it["value"] for it in items) or 1
    span_w = w - label_w - val_w
    for i, it in enumerate(items):
        p = _prog(t, 0.3 + i * 0.06, 0.8, ease_out)
        ea = a * min(1.0, p * 2.5)
        cy = y + i * row + row / 2
        cv.text(x, cy, it["label"], size, 720, "ink", ea, anchor="lm", max_w=label_w - 16 * u)
        bw = span_w * max(0.0, it["value"]) / hi * p
        if bw > 1:
            cv.rrect(x + label_w, cy - bar_h / 2, bw, bar_h, min(6 * u, bw / 2), fill=it["color"], alpha=ea)
        cv.text(x + label_w + bw + 14 * u, cy, it["text"], size, 760, "ink", ea, anchor="lm", tnum=True)
