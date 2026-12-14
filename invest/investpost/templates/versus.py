"""Head-to-head: 2-5 assets indexed to 100 over a period, the final ranking and
what a hypothetical $1,000 would be worth (price return, no fees/dividends)."""
from __future__ import annotations

from datetime import date

import numpy as np

from ..data.universe import asset as find_asset
from ..render.anim import ease_in_out, prog
from ..render.charts import LineChart, end_labels
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, legend
from ..util import num, pct, price, slugify, tag
from .base import Caption, Ctx, Param, Template
from .common import PERIOD_LABEL, SRC_YAHOO, cta, delta_bars, takeaway_rows

PERIODS = ["1m", "3m", "6m", "ytd", "1y", "3y", "5y", "10y"]


def align(series: list, period: str) -> tuple[list[date], list[np.ndarray]]:
    """Put every window on the union calendar (forward-filled) and index to 100."""
    wins = [s.window(period) for s in series]
    start = max(w.dates[0] for w in wins)
    grid = sorted({d for w in wins for d in w.dates if d >= start})
    out = []
    for w in wins:
        ords = np.array([d.toordinal() for d in w.dates])
        idx = np.searchsorted(ords, [d.toordinal() for d in grid], side="right") - 1
        v = w.close[np.clip(idx, 0, len(w.close) - 1)]
        out.append(v / v[0] * 100)
    return grid, out


class Versus(Template):
    def __init__(self):
        super().__init__(
            id="versus", name="Head to head", category="Compare",
            description="Race 2-5 assets indexed to 100 over a period, then show what $1,000 would have become.",
            params={"symbols": Param("GC=F;BTC-USD;^GSPC", "Tickers separated by ';' (2-5)"),
                    "period": Param("1y", "Period", choices=PERIODS),
                    "amount": Param(1000, "Hypothetical amount invested (USD)", int)})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        syms = [x for x in p["symbols"].split(";") if x.strip()]
        if not 2 <= len(syms) <= 5:
            raise ValueError("versus needs 2-5 symbols")
        hist = "10y" if p["period"] in ("3y", "5y", "10y") else "1y"
        ss = ctx.apis.market.many([find_asset(x) for x in syms], hist, skip_errors=False)
        return {"series": ss, "period": p["period"], "amount": p["amount"]}

    def slug(self, data: dict, p: dict) -> str:
        return "vs-" + "-".join(slugify(s.asset.short) for s in data["series"])[:50] + f"-{p['period']}"

    def _numbers(self, data):
        grid, idx = align(data["series"], data["period"])
        rets = [float(v[-1] - 100) for v in idx]
        return grid, idx, rets

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u, th = lay.u, ctx.theme
        ss, per, amount = data["series"], data["period"], data["amount"]
        grid, idx, rets = self._numbers(data)
        colors = [th.series[i] for i in range(len(ss))]
        order = sorted(range(len(ss)), key=lambda i: rets[i], reverse=True)
        names = [s.asset.short for s in ss]
        title_vs = " vs ".join(names)

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            big = {2: 100, 3: 92}.get(len(ss), 76) if lay.tall else {2: 70, 3: 64}.get(len(ss), 54)
            yb = headline(cv, lay, t, a, f"Head to head · {PERIOD_LABEL[per]}", title_vs,
                          "Which one made more money?", size=big * u, max_lines=4)
            top = yb + (90 if lay.tall else 50) * u
            rh = min((190 if lay.tall else 100) * u, (y + h - top - 16 * u * (len(ss) - 1)) / len(ss))
            for k, s in enumerate(ss):
                ra, rdy = enter(t, 0.45 + k * 0.12, a, 0.45, 26 * u)
                ry = top + k * (rh + 16 * u) + rdy
                if ry + rh > y + h:
                    break
                cv.card(x, ry, w, rh, ra)
                cv.rrect(x, ry, 12 * u, rh, 6 * u, fill=colors[k], alpha=ra)
                cv.text(x + 40 * u, ry + rh / 2, s.asset.name, (40 if lay.tall else 32) * u, 760, "ink", ra,
                        anchor="lm", max_w=w * 0.62)
                cv.text(x + w - 34 * u, ry + rh / 2, "?", (52 if lay.tall else 40) * u, 850, "accent", ra, anchor="rm")

        def race(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Growth of 100", f"Every asset starts at 100 on {grid[0].strftime('%d %b %Y')}",
                          size=(58 if lay.tall else 46) * u, max_lines=2)
            la, _ = enter(t, 0.25, a)
            lh = legend(cv, x, yb + 30 * u, list(zip(names, colors)), 26 * u, la, w)
            top = yb + 30 * u + lh + 12 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, top, w, y + h - top, ca)
            pad = 26 * u
            label_w = (230 if lay.tall else 250) * u
            box = (x + pad, top + pad, w - 2 * pad - label_w, y + h - top - 2 * pad)
            n = len(grid)
            span = (grid[-1] - grid[0]).days
            fmt = "%b %d" if span <= 75 else "%b" if span <= 400 else "%Y"
            labels, last = [], None
            for i, d in enumerate(grid):
                key = d.strftime(fmt)
                if key != last and (not labels or i - labels[-1][0] > n / 6):
                    labels.append((i, key))
                last = key
            lo = min(float(np.nanmin(v)) for v in idx)
            ch = LineChart(cv, box, [{"values": v, "color": c} for v, c in zip(idx, colors)], labels[1:],
                           y_fmt=lambda v: num(v), min_step=1.0, ymin=max(0.0, lo - (100 - lo) * 0.15 if lo < 100 else 90))
            ch.draw_frame(ca)
            cv.line([(ch.px, ch.Y(100)), (ch.px + ch.pw, ch.Y(100))], "ink2", 2 * u, ca * 0.5, dash=[4 * u, 8 * u])
            p = prog(t, 0.5, 4.2, ease_in_out)
            heads = ch.draw_series(a, p)
            k = p * (n - 1)
            labs = [f"{nm} {pct(float(np.interp(k, range(n), v)) - 100, 0)}" for nm, v in zip(names, idx)]
            end_labels(cv, heads, labs, box[0] + box[2] + 22 * u, a, 25 * u, 36 * u, box[1], box[1] + box[3])

        def ranking(cv, lay, t, a):
            x, y, w, h = lay.body
            win = ss[order[0]]
            yb = headline(cv, lay, t, a, f"Total return · {PERIOD_LABEL[per]}",
                          f"{win.asset.short} wins with {pct(rets[order[0]], 1)}", size=(64 if lay.tall else 50) * u,
                          max_lines=2)
            top = yb + 50 * u
            items = [dict(label=ss[i].asset.short, sub=ss[i].asset.name if ss[i].asset.name != ss[i].asset.short else "",
                          value=rets[i]) for i in order]
            hh = min(y + h - top, len(items) * (230 if lay.tall else 130) * u)
            delta_bars(cv, (x, top, w, hh), items, t, a, start=0.3, stagger=0.12, decimals=1)

        def money(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Hypothetical", f"{price(amount, 'USD', 0)} invested {grid[0].strftime('%b %Y')}",
                          size=(64 if lay.tall else 50) * u, max_lines=2)
            rows = []
            for i in order:
                end = amount * (1 + rets[i] / 100)
                rows.append((ss[i].asset.short, f"{price(amount, 'USD', 0)} → {price(end, 'USD', 0)}",
                             price(end, "USD", 0), colors[i], None))
            top = yb + 46 * u
            room = y + h - top - (110 if lay.tall else 70) * u - 16 * u * len(rows)
            takeaway_rows(cv, lay, t, a, top, rows, row_h=min((180 if lay.tall else 110) * u, room / len(rows)))
            na, _ = enter(t, 0.9, a)
            cv.text_block(x, y + h - (70 if lay.tall else 52) * u, "Price return in each asset's quoted currency, before fees, taxes and "
                          "dividends. Past performance does not guarantee future results.", 23 * u, 560, w, "ink3", na,
                          max_lines=2)

        return Story([Scene(3.2, hook, "hook"), Scene(7.0, race, "race"), Scene(4.8, ranking, "ranking"),
                      Scene(5.0, money, "money")],
                     Chrome(ctx.brand.label, self.category, SRC_YAHOO), cover_time=1.9)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        ss, per, amount = data["series"], data["period"], data["amount"]
        grid, idx, rets = self._numbers(data)
        order = sorted(range(len(ss)), key=lambda i: rets[i], reverse=True)
        names = " vs ".join(s.asset.short for s in ss)
        w = ss[order[0]]
        hook = f"{names} — {PERIOD_LABEL[per]}: {w.asset.short} came out on top at {pct(rets[order[0]], 1)}."
        facts = [f"{k + 1}. {ss[i].asset.short}: {pct(rets[i], 1)} ({price(amount, 'USD', 0)} → "
                 f"{price(amount * (1 + rets[i] / 100), 'USD', 0)})" for k, i in enumerate(order)]
        facts.append(f"Period: {grid[0].strftime('%d %b %Y')} – {grid[-1].strftime('%d %b %Y')}, price return in quoted currency")
        return Caption(title=f"{names}: who won {PERIOD_LABEL[per]}?", hook=hook, facts=facts,
                       hashtags=["investing", *[tag(s.asset.short) for s in ss], "stockmarket", "finance"],
                       source=SRC_YAHOO, emoji="🏁")
