"""Currency board: what one unit of a base currency buys, which currencies gained
or lost against it, and the year chart of the biggest mover (ECB reference rates)."""
from __future__ import annotations

from datetime import timedelta

import numpy as np

from ..data.market import PERIOD_DAYS, PERIOD_LABEL
from ..data.universe import CURRENCY_NAMES, CURRENCY_SETS
from ..render.anim import ease_in_out, prog
from ..render.fin import PriceChart
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline
from ..util import num, pct, tag
from .base import Caption, Ctx, Param, Template
from .common import SRC_ECB, cta, delta_bars, takeaway_rows

PERIODS = ["1w", "1m", "3m", "ytd", "1y"]


def rate_fmt(v: float) -> str:
    return num(v, 4 if v < 10 else 2 if v < 1000 else 0)


class FxBoard(Template):
    def __init__(self):
        super().__init__(
            id="fx-board", name="Currency board", category="Forex",
            description="What one dollar (or euro, pound…) buys today and which currencies gained or lost against it.",
            params={"base": Param("USD", "Base currency (ISO code)"),
                    "set": Param("majors", "Currency set", choices=list(CURRENCY_SETS)),
                    "symbols": Param(None, "Custom list separated by ';' (overrides set), e.g. 'BRL;MXN;ARS'"),
                    "period": Param("1m", "Change period", choices=PERIODS)})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        base = p["base"].upper()
        syms = [s.strip().upper() for s in p["symbols"].split(";")] if p["symbols"] else CURRENCY_SETS[p["set"]]
        if base != "USD" and "USD" not in syms:
            syms = ["USD"] + syms
        syms = [s for s in syms if s != base]
        d = ctx.apis.fx.series(base, syms, 400)
        rates = {k: v for k, v in d["rates"].items() if np.isfinite(v).sum() > 10}
        return {"base": base, "dates": d["dates"], "rates": rates, "period": p["period"],
                "set": "Custom" if p["symbols"] else p["set"]}

    def slug(self, data: dict, p: dict) -> str:
        return f"fx-{data['base'].lower()}-{data['set']}-{p['period']}"

    def _numbers(self, data):
        dates, per = data["dates"], data["period"]
        end = dates[-1]
        start = end.replace(month=1, day=1) - timedelta(days=1) if per == "ytd" else end - timedelta(days=PERIOD_DAYS[per])
        ords = np.array([d.toordinal() for d in dates])
        i0 = max(0, int(np.searchsorted(ords, start.toordinal(), side="right")) - 1)
        out = []
        for k, r in data["rates"].items():
            now, then = float(r[-1]), float(r[i0])
            # currency vs base: if 1 base buys MORE of it now, the currency weakened
            out.append(dict(code=k, now=now, then=then, chg=(then / now - 1) * 100))
        out.sort(key=lambda o: o["chg"], reverse=True)
        return end, i0, out

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u = lay.u
        base, per = data["base"], data["period"]
        bname = CURRENCY_NAMES.get(base, base)
        if not bname.split()[0].isupper():
            bname = bname[0].lower() + bname[1:]
        end, i0, rows = self._numbers(data)
        mover = max(rows, key=lambda o: abs(o["chg"]))
        best, worst = rows[0], rows[-1]

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Currency board · {end.strftime('%d %b %Y')}", f"What 1 {bname} buys",
                          size=(92 if lay.tall else 66) * u, max_lines=2)
            top = yb + (50 if lay.tall else 30) * u
            n = len(rows)
            rh = min((150 if lay.tall else 86) * u, (y + h - top - 12 * u * (n - 1)) / n)
            for k, o in enumerate(sorted(rows, key=lambda o: list(data["rates"]).index(o["code"]))):
                ra, rdy = enter(t, 0.35 + k * 0.07, a, 0.4, 24 * u)
                ry = top + k * (rh + 12 * u) + rdy
                cv.card(x, ry, w, rh, ra)
                cs = min(30 * u, rh * 0.34)
                cv.pill(x + 26 * u, ry + rh / 2 - cs * 0.78, o["code"], cs, fg="ink", bg="accent", alpha=ra,
                        bg_alpha=0.22)
                cv.text(x + 26 * u + cs * 4.6, ry + rh / 2, CURRENCY_NAMES.get(o["code"], o["code"]), cs * 0.9, 600,
                        "ink2", ra, anchor="lm", max_w=w * 0.42)
                cv.text(x + w - 30 * u, ry + rh / 2, rate_fmt(o["now"]), min(48 * u, rh * 0.5), 820, "ink", ra,
                        anchor="rm", tnum=True)

        def ranking(cv, lay, t, a):
            x, y, w, h = lay.body
            title = (f"{best['code']} gained most vs the {base}" if best["chg"] > 0
                     else f"Every currency lost ground to the {base}")
            yb = headline(cv, lay, t, a, f"Against the {base} · {PERIOD_LABEL[per]}", title,
                          "Positive = the currency got stronger", size=(62 if lay.tall else 48) * u, max_lines=2)
            tp = yb + 36 * u
            items = [dict(label=o["code"], sub=CURRENCY_NAMES.get(o["code"], ""), value=o["chg"]) for o in rows]
            delta_bars(cv, (x, tp, w, y + h - tp), items, t, a, start=0.3, decimals=2)

        def chart(cv, lay, t, a):
            x, y, w, h = lay.body
            code = mover["code"]
            r = data["rates"][code]
            dates = data["dates"]
            j0 = max(0, len(dates) - 260)
            chg_rate = (r[-1] / r[j0] - 1) * 100
            verb = "more" if chg_rate > 0 else "less"
            yb = headline(cv, lay, t, a, f"{base}/{code} · past 12 months",
                          f"1 {base} buys {pct(abs(chg_rate), 1, sign=False)} {verb} {code} than a year ago",
                          size=(58 if lay.tall else 46) * u, max_lines=3)
            tp = yb + 40 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, tp, w, y + h - tp, ca)
            pad = 28 * u
            ch = PriceChart(cv, (x + pad, tp + pad, w - 2 * pad, y + h - tp - 2 * pad), dates[j0:], r[j0:],
                            lambda v: num(v, 3 if v < 10 else 1), "accent")
            ch.draw_frame(ca)
            head = ch.draw_line(a, prog(t, 0.4, 3.4, ease_in_out))
            if head:
                cv.text(min(head[0], ch.px + ch.pw - 10 * u), head[1] - 26 * u, rate_fmt(head[2]), 26 * u, 760, "ink",
                        a, anchor="rb", tnum=True)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The takeaway", f"The {base} {PERIOD_LABEL[per]}", size=(78 if lay.tall else 58) * u,
                          max_lines=2)
            rr = [(f"{best['code']} · {CURRENCY_NAMES.get(best['code'], '')}", f"Strongest vs the {base}",
                   pct(best["chg"], 2), "up" if best["chg"] >= 0 else "down", best["chg"]),
                  (f"{worst['code']} · {CURRENCY_NAMES.get(worst['code'], '')}", f"Weakest vs the {base}",
                   pct(worst["chg"], 2), "up" if worst["chg"] >= 0 else "down", worst["chg"]),
                  (f"1 {base} = {rate_fmt(mover['now'])} {mover['code']}", f"Was {rate_fmt(mover['then'])} at the start",
                   "", "accent", None)]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(150 if lay.tall else 108) * u)
            cta(cv, lay, t, a, ctx.brand.cta)

        return Story([Scene(3.6, hook, "hook"), Scene(5.6, ranking, "ranking"), Scene(6.0, chart, "chart"),
                      Scene(4.4, outro, "outro")],
                     Chrome(ctx.brand.label, self.category, SRC_ECB), cover_time=2.2)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        base, per = data["base"], data["period"]
        end, i0, rows = self._numbers(data)
        best, worst = rows[0], rows[-1]
        hook = (f"1 {base} today ({end.strftime('%d %b')}): " +
                ", ".join(f"{rate_fmt(o['now'])} {o['code']}" for o in rows[:4]) + ".")
        facts = [f"Strongest vs {base} {PERIOD_LABEL[per]}: {best['code']} {pct(best['chg'], 2)}",
                 f"Weakest: {worst['code']} {pct(worst['chg'], 2)}"]
        facts += [f"{o['code']}: {rate_fmt(o['then'])} → {rate_fmt(o['now'])}" for o in rows]
        return Caption(title=f"What 1 {base} buys today: {data['set']} currencies", hook=hook, facts=facts,
                       hashtags=["forex", "currency", "dollar" if base == "USD" else tag(base), "exchangerate",
                                 tag(best["code"]), "finance", "economy"],
                       source="Data: ECB reference rates", emoji="💱")
