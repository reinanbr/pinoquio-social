"""Evergreen money lessons with charts: compound interest, inflation, the rule of
72, and monthly investing (DCA) on real index history. Educational framing only:
no recommendations, every projection labelled as an illustration."""
from __future__ import annotations

import math
from datetime import date

import numpy as np

from ..data.universe import COUNTRY_MARKET, asset
from ..render.anim import ease_in_out, ease_out, prog
from ..render.charts import LineChart, column_chart, end_labels
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, legend
from ..util import num, pct, price, tag
from .base import Caption, Ctx, Param, Template
from .common import SRC_WB, SRC_YAHOO, card_grid, cta, metric_tile, takeaway_rows

LESSONS = ["compound", "inflation", "rule72", "dca"]
NOTE = "Illustration, not a forecast. Returns vary from year to year and can be negative."


def money(v: float) -> str:
    return price(v, "USD", 0)


def compound_path(monthly: float, rate: float, years: int):
    i = (1 + rate / 100) ** (1 / 12) - 1
    bal, out, paid = 0.0, [0.0], [0.0]
    for m in range(1, years * 12 + 1):
        bal = bal * (1 + i) + monthly
        if m % 12 == 0:
            out.append(bal)
            paid.append(monthly * m)
    return np.array(out), np.array(paid)


class MoneyLesson(Template):
    def __init__(self):
        super().__init__(
            id="money-lesson", name="Money lesson", category="Learn",
            description="Educational explainers: compound interest, inflation, rule of 72, monthly investing (DCA).",
            params={"lesson": Param("compound", "Lesson", choices=LESSONS),
                    "monthly": Param(200, "Monthly amount (compound, dca)", int),
                    "rate": Param(7.0, "Assumed yearly return % (compound)", float),
                    "years": Param(30, "Years (compound) / years of history (dca)", int),
                    "country": Param("USA", "Country for the inflation lesson (ISO3)"),
                    "symbol": Param("^GSPC", "Index or fund for the DCA lesson")})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        d = {"lesson": p["lesson"], "p": p}
        if p["lesson"] == "inflation":
            mac = ctx.apis.macro
            iso = mac.resolve(p["country"])
            s = mac.series("inflation", [iso], 1995).get(iso, {})
            # keep the unbroken run of years ending at the latest one: compounding across gaps would
            # understate cumulative inflation
            yrs = sorted(s)
            k = len(yrs) - 1
            while k > 0 and yrs[k - 1] == yrs[k] - 1:
                k -= 1
            s = {y: s[y] for y in yrs[k:][-20:]}      # last 20 years: relatable, avoids 1990s hyperinflation
            if len(s) < 8:
                raise RuntimeError(f"not enough consecutive inflation data for {iso} ({len(s)} years)")
            d.update(iso=iso, name=mac.name(iso), infl=s, currency=COUNTRY_MARKET.get(iso, (None, None))[1])
        elif p["lesson"] == "dca":
            yrs = max(3, min(20, p["years"] if p["years"] != 30 else 10))
            m = ctx.apis.market
            s = m.history(asset(p["symbol"]), "10y") if yrs <= 10 else m.monthly(asset(p["symbol"]))
            d.update(s=s, yrs=yrs)
        return d

    def slug(self, data: dict, p: dict) -> str:
        return f"lesson-{p['lesson']}"

    # ------------------------------------------------------------------------------------------
    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        fn = {"compound": self._compound, "inflation": self._inflation, "rule72": self._rule72, "dca": self._dca}
        scenes, src = fn[data["lesson"]](data, ctx, lay)
        ch = Chrome(ctx.brand.label, self.category, src, disclaimer="Educational, not financial advice")
        return Story(scenes, ch, cover_time=1.9)

    # -- compound interest ----------------------------------------------------------------------
    def _compound(self, data, ctx, lay):
        u, th = lay.u, ctx.theme
        p = data["p"]
        m, r, yrs = p["monthly"], p["rate"], p["years"]
        val, paid = compound_path(m, r, yrs)
        late, _ = compound_path(m, r, max(1, yrs - 10))
        final, put = val[-1], paid[-1]

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Money lesson · compound interest",
                          f"How {money(m)} a month can grow to {money(final)}",
                          f"Investing {money(m)} monthly for {yrs} years at an assumed {num(r, 1)}% a year",
                          size=(88 if lay.tall else 64) * u, max_lines=3)
            ca, cdy = enter(t, 0.6, a, 0.6, 40 * u)
            cy = (yb + y + h) / 2
            cv.text(x + w / 2, cy + cdy, "×" + num(final / put, 1), (260 if lay.tall else 170) * u, 900, "accent",
                    ca * 0.9, anchor="mm", tnum=True)
            cv.text(x + w / 2, cy + (150 if lay.tall else 100) * u + cdy, "what you put in", 32 * u, 650, "ink2", ca,
                    anchor="mt")

        def chart(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"{yrs} years, year by year", "Your money vs the growth on top",
                          size=(60 if lay.tall else 48) * u, max_lines=2)
            la, _ = enter(t, 0.2, a)
            names = ["Total value", "Money you put in"]
            cols = [th.series[0], th.series[1]]
            lh = legend(cv, x, yb + 28 * u, list(zip(names, cols)), 25 * u, la, w)
            tp = yb + 28 * u + lh + 12 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, tp, w, y + h - tp, ca)
            pad = 26 * u
            lw = (230 if lay.tall else 250) * u
            box = (x + pad, tp + pad, w - 2 * pad - lw, y + h - tp - 2 * pad)
            step = max(1, yrs // 5)
            lc = LineChart(cv, box, [{"values": val, "color": cols[0], "area": True}, {"values": paid, "color": cols[1]}],
                           [(i, f"Yr {i}") for i in range(0, yrs + 1, step)][1:],
                           y_fmt=lambda v: f"${num(v / 1000)}k" if v else "$0", ymin=0.0, min_step=1.0)
            lc.draw_frame(ca)
            pr = prog(t, 0.5, 4.0, ease_in_out)
            heads = lc.draw_series(a, pr)
            k = pr * yrs
            labs = [f"{money(float(np.interp(k, range(yrs + 1), v)))}" for v in (val, paid)]
            end_labels(cv, heads, labs, box[0] + box[2] + 22 * u, a, 26 * u, 36 * u, box[1], box[1] + box[3])

        def split(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The breakdown", f"{pct((final - put) / final * 100, 0, sign=False)} of it is growth",
                          size=(66 if lay.tall else 52) * u, max_lines=2)
            tp = yb + 40 * u
            tiles = [("You put in", money(put), f"{money(m)} × {yrs * 12} months"),
                     ("Growth earned", money(final - put), f"at {num(r, 1)}% a year, compounded"),
                     ("Final value", money(final), f"after {yrs} years"),
                     (f"Start 10 years later", money(late[-1]), f"{money(final - late[-1])} less")]
            boxes = card_grid(4, (x, tp, w, y + h - tp), 2, 18 * u)
            for kk, ((lab, v, sub), b) in enumerate(zip(tiles, boxes)):
                ta, tdy = enter(t, 0.25 + kk * 0.1, a, 0.45, 24 * u)
                metric_tile(cv, b[0], b[1] + tdy, b[2], b[3], lab, v, sub, ta)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The lesson", "Time does the heavy lifting", size=(76 if lay.tall else 58) * u,
                          max_lines=2)
            rr = [("Start early", "The last 10 years add the most", "1", th.series[0], None),
                  ("Stay consistent", "Small monthly amounts add up", "2", th.series[1], None),
                  ("Keep costs low", "Fees compound against you too", "3", th.series[2], None)]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(175 if lay.tall else 100) * u)
            na, _ = enter(t, 0.9, a)
            cv.text_block(x, y + h - (60 if lay.tall else 44) * u, NOTE, 23 * u, 560, w, "ink3", na, max_lines=2)

        return [Scene(3.4, hook), Scene(6.4, chart), Scene(5.2, split), Scene(4.6, outro)], "Calculation: monthly compounding"

    # -- inflation ------------------------------------------------------------------------------
    @staticmethod
    def _infl_numbers(data):
        s, cur = data["infl"], data["currency"]
        yrs = sorted(s)
        level = np.cumprod([1 + s[y] / 100 for y in yrs])
        power = np.concatenate([[100.0], 100 / level])
        unit = cur if cur and cur != "USD" else "$"
        dec = lambda v: 1 if abs(v) < 10 else 0
        fmt = (lambda v: f"${num(v, dec(v))}") if unit == "$" else (lambda v: f"{num(v, dec(v))} {unit}")
        return s, yrs, level, power, fmt

    def _inflation(self, data, ctx, lay):
        u, th = lay.u, ctx.theme
        name = data["name"]
        s, yrs, level, power, fmt = self._infl_numbers(data)
        y0, y1 = yrs[0], yrs[-1]
        cum = (level[-1] - 1) * 100
        worst = max(yrs, key=lambda yy: s[yy])
        avg = (level[-1] ** (1 / len(yrs)) - 1) * 100

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Money lesson · inflation · {name}",
                          f"What {fmt(100)} from {y0 - 1} is worth today",
                          "Inflation quietly shrinks what cash can buy", size=(88 if lay.tall else 64) * u, max_lines=3)
            ca, cdy = enter(t, 0.6, a, 0.6, 40 * u)
            cy = (yb + y + h) / 2
            cv.text(x + w / 2, cy + cdy, fmt(power[-1]), (230 if lay.tall else 150) * u, 900, "down", ca, anchor="mm",
                    tnum=True, max_w=w)
            cv.text(x + w / 2, cy + (140 if lay.tall else 95) * u + cdy,
                    f"is what {fmt(100)} buys in {y1}, in {y0 - 1} money", 32 * u, 650, "ink2", ca, anchor="mt")

        def chart(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Buying power of {fmt(100)} · {y0 - 1}–{y1}",
                          f"Prices up {pct(cum, 0, sign=False)} since {y0 - 1}", size=(60 if lay.tall else 48) * u,
                          max_lines=2)
            tp = yb + 40 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, tp, w, y + h - tp, ca)
            pad = 26 * u
            box = (x + pad, tp + pad, w - 2 * pad - 150 * u, y + h - tp - 2 * pad)
            allyrs = [y0 - 1] + yrs
            step = max(1, len(allyrs) // 5)
            lc = LineChart(cv, box, [{"values": power, "color": th.down, "area": True}],
                           [(i, str(yy)) for i, yy in enumerate(allyrs)][::step], y_fmt=lambda v: fmt(v), ymin=0.0,
                           ymax=100.0, min_step=1.0)
            lc.draw_frame(ca)
            pr = prog(t, 0.5, 3.8, ease_in_out)
            heads = lc.draw_series(a, pr)
            cur_v = float(np.interp(pr * (len(power) - 1), range(len(power)), power))
            end_labels(cv, heads, [fmt(cur_v)], box[0] + box[2] + 22 * u, a, 30 * u, 36 * u, box[1], box[1] + box[3])

        def stats(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"{name} · consumer prices", "The numbers", size=(66 if lay.tall else 52) * u,
                          max_lines=1)
            tp = yb + 40 * u
            tiles = [("Prices since " + str(y0 - 1), pct(cum, 0), "Cumulative inflation"),
                     ("Average per year", f"{num(avg, 1)}%", f"{y0}–{y1}"),
                     ("Worst year", f"{num(s[worst], 1)}%", str(worst)),
                     (f"Latest ({y1})", f"{num(s[y1], 1)}%", "Consumer price inflation")]
            boxes = card_grid(4, (x, tp, w, y + h - tp), 2, 18 * u)
            for kk, ((lab, v, sub), b) in enumerate(zip(tiles, boxes)):
                ta, tdy = enter(t, 0.25 + kk * 0.1, a, 0.45, 24 * u)
                metric_tile(cv, b[0], b[1] + tdy, b[2], b[3], lab, v, sub, ta)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The lesson", "Cash under the mattress loses value",
                          size=(70 if lay.tall else 54) * u, max_lines=2)
            need = (100 / power[-1] - 1) * 100
            rr = [("Real return", "What you earn minus inflation", "r − i", th.series[0], None),
                  (f"Needed to keep up", f"Growth required since {y0 - 1} to stand still", pct(need, 0), "down", None),
                  ("Rule of thumb", f"At {num(avg, 1)}% inflation prices double in ~{72 / max(avg, 0.1):.0f} years",
                   f"{72 / max(avg, 0.1):.0f} yrs", th.series[2], None)]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(175 if lay.tall else 100) * u)
            cta(cv, lay, t, a, ctx.brand.cta)

        return [Scene(3.4, hook), Scene(6.0, chart), Scene(5.0, stats), Scene(4.6, outro)], SRC_WB

    # -- rule of 72 -------------------------------------------------------------------------------
    def _rule72(self, data, ctx, lay):
        u, th = lay.u, ctx.theme
        rates = [2, 4, 6, 8, 10, 12]

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Money lesson · rule of 72", "How long until your money doubles?",
                          "A 5-second mental shortcut", size=(92 if lay.tall else 66) * u, max_lines=3)
            ca, cdy = enter(t, 0.6, a, 0.6, 40 * u)
            cy = (yb + y + h) / 2
            cv.text(x + w / 2, cy + cdy, "72 ÷ r", (230 if lay.tall else 150) * u, 900, "accent", ca, anchor="mm")
            cv.text(x + w / 2, cy + (140 if lay.tall else 95) * u + cdy, "= years to double", 40 * u, 700, "ink2", ca,
                    anchor="mt")

        def cols(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Years to double", "Higher return, faster doubling",
                          "Yearly return →", size=(62 if lay.tall else 48) * u, max_lines=2)
            tp = yb + 40 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, tp, w, y + h - tp, ca)
            pad = 30 * u
            items = [dict(label=f"{r}%", value=72 / r, text=f"{72 / r:.0f} yrs", color=th.series[0]) for r in rates]
            column_chart(cv, (x + pad, tp + pad, w - 2 * pad, y + h - tp - 2 * pad), items, t, a, start=0.3, stagger=0.12)

        def example(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Example at 8% a year", "$10,000 doubles every ~9 years",
                          size=(62 if lay.tall else 48) * u, max_lines=2)
            rr = []
            for k in range(4):
                exact = 10000 * 1.08 ** (9 * k)
                rr.append((f"Year {9 * k}", "Starting amount" if k == 0 else f"Exact at 8%: {money(exact)}",
                           money(10000 * 2 ** k), th.series[0], None))
            takeaway_rows(cv, lay, t, a, yb + 46 * u, rr, row_h=(140 if lay.tall else 96) * u)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The lesson", "It works both ways", size=(76 if lay.tall else 58) * u,
                          max_lines=2)
            rr = [("Investments", "At 6% a year money doubles in ~12 years", "12 yrs", th.series[0], None),
                  ("Inflation", "At 4% a year prices double in ~18 years", "18 yrs", "down", None),
                  ("Credit card debt", "At 24% a year a balance doubles in ~3 years", "3 yrs", "down", None)]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(175 if lay.tall else 100) * u)
            na, _ = enter(t, 0.9, a)
            cv.text_block(x, y + h - (60 if lay.tall else 44) * u, "An approximation, most accurate between 6% and 10%. "
                          + NOTE, 23 * u, 560, w, "ink3", na, max_lines=2)

        return [Scene(3.4, hook), Scene(5.4, cols), Scene(5.0, example), Scene(4.6, outro)], "Math: ln 2 ≈ 0.69 → 72 rule"

    # -- dollar-cost averaging on real history -----------------------------------------------------
    def _dca(self, data, ctx, lay):
        u, th = lay.u, ctx.theme
        s, yrs, m = data["s"], data["yrs"], data["p"]["monthly"]
        end = s.dates[-1]
        start = date(end.year - yrs, end.month, 1)
        units, invested, months, vals, inv, lab_i = 0.0, 0.0, [], [], [], []
        last_month = None
        for d, c in zip(s.dates, s.close):
            if d < start:
                continue
            if (d.year, d.month) != last_month:
                units += m / c
                invested += m
                last_month = (d.year, d.month)
                months.append(d)
                vals.append(units * c)
                inv.append(invested)
        vals[-1] = units * s.last
        vals, inv = np.array(vals), np.array(inv)
        final, put = float(vals[-1]), float(inv[-1])
        # Worst fall of the index itself over the window (portfolio value hides it behind new deposits)
        win = np.array([c for d, c in zip(s.dates, s.close) if d >= start], float)
        worst_dd = float(np.min(win / np.maximum.accumulate(win) - 1) * 100)

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Money lesson · investing monthly",
                          f"{money(m)} a month in the {s.asset.name} for {yrs} years",
                          "What really happened, using actual prices", size=(84 if lay.tall else 62) * u, max_lines=3)
            ca, cdy = enter(t, 0.6, a, 0.6, 40 * u)
            cy = (yb + y + h) / 2
            cv.text(x + w / 2, cy + cdy, money(final), (200 if lay.tall else 140) * u, 900, "up" if final >= put else "down",
                    ca, anchor="mm", tnum=True, max_w=w)
            cv.text(x + w / 2, cy + (130 if lay.tall else 90) * u + cdy, f"from {money(put)} invested", 34 * u, 650,
                    "ink2", ca, anchor="mt")

        def chart(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"{months[0].strftime('%b %Y')} – {end.strftime('%b %Y')}",
                          "Value vs money invested", size=(60 if lay.tall else 48) * u, max_lines=2)
            la, _ = enter(t, 0.2, a)
            names = ["Portfolio value", "Money invested"]
            cols = [th.series[0], th.series[1]]
            lh = legend(cv, x, yb + 28 * u, list(zip(names, cols)), 25 * u, la, w)
            tp = yb + 28 * u + lh + 12 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, tp, w, y + h - tp, ca)
            pad = 26 * u
            lw = (230 if lay.tall else 250) * u
            box = (x + pad, tp + pad, w - 2 * pad - lw, y + h - tp - 2 * pad)
            n = len(months)
            labels = [(i, str(d.year)) for i, d in enumerate(months) if d.month == 1][:: max(1, yrs // 5)]
            lc = LineChart(cv, box, [{"values": vals, "color": cols[0], "area": True}, {"values": inv, "color": cols[1]}],
                           labels, y_fmt=lambda v: f"${num(v / 1000)}k" if v else "$0", ymin=0.0, min_step=1.0)
            lc.draw_frame(ca)
            pr = prog(t, 0.5, 4.0, ease_in_out)
            heads = lc.draw_series(a, pr)
            k = pr * (n - 1)
            labs = [money(float(np.interp(k, range(n), v))) for v in (vals, inv)]
            end_labels(cv, heads, labs, box[0] + box[2] + 22 * u, a, 26 * u, 36 * u, box[1], box[1] + box[3])

        def stats(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The result", f"{pct((final / put - 1) * 100, 0)} on the money put in",
                          size=(66 if lay.tall else 52) * u, max_lines=2)
            tp = yb + 40 * u
            tiles = [("Invested", money(put), f"{len(months)} monthly buys"),
                     ("Worth today", money(final), end.strftime("%d %b %Y")),
                     ("Gain", money(final - put), "price return, no dividends"),
                     ("Index's worst drop", pct(worst_dd, 0), "peak to trough on the way")]
            boxes = card_grid(4, (x, tp, w, y + h - tp), 2, 18 * u)
            for kk, (tile, b) in enumerate(zip(tiles, boxes)):
                ta, tdy = enter(t, 0.25 + kk * 0.1, a, 0.45, 24 * u)
                metric_tile(cv, b[0], b[1] + tdy, b[2], b[3], tile[0], tile[1], tile[2], ta,
                            worst_dd if kk == 3 else None)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The lesson", "Consistency beats timing", size=(76 if lay.tall else 58) * u,
                          max_lines=2)
            rr = [("Automate it", "Same amount, same day, every month", "1", th.series[0], None),
                  ("Dips buy more", "Falling prices = more shares per dollar", "2", th.series[1], None),
                  ("Think in years", f"The index fell {pct(worst_dd, 0)} at one point on the way", "3", th.series[2], None)]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(175 if lay.tall else 100) * u)
            na, _ = enter(t, 0.9, a)
            cv.text_block(x, y + h - (60 if lay.tall else 44) * u, "Past performance does not guarantee future results. "
                          "Excludes dividends, fees and taxes.", 23 * u, 560, w, "ink3", na, max_lines=2)

        return [Scene(3.4, hook), Scene(6.4, chart), Scene(5.0, stats), Scene(4.6, outro)], SRC_YAHOO

    # ------------------------------------------------------------------------------------------
    def caption(self, data: dict, ctx: Ctx) -> Caption:
        p, L = data["p"], data["lesson"]
        if L == "compound":
            val, paid = compound_path(p["monthly"], p["rate"], p["years"])
            hook = (f"{money(p['monthly'])} a month for {p['years']} years at {num(p['rate'], 1)}% a year grows to "
                    f"{money(val[-1])}, from {money(paid[-1])} put in.")
            facts = ["Most of the final value is growth, and most growth arrives in the last decade",
                     "Starting 10 years later costs a large share of the result", NOTE]
            return Caption(f"How {money(p['monthly'])}/month becomes {money(val[-1])}", hook, facts,
                           ["compoundinterest", "personalfinance", "investing", "moneytips", "financialliteracy",
                            "wealth"], "Calculation: monthly compounding", "💡")
        if L == "inflation":
            s, yrs, level, power, fmt = self._infl_numbers(data)
            hook = (f"{data['name']}: {fmt(100)} today buys what {fmt(power[-1])} bought in {yrs[0] - 1}. "
                    f"Prices are up {pct((level[-1] - 1) * 100, 0, sign=False)} since then.")
            facts = [f"Latest inflation ({yrs[-1]}): {num(s[yrs[-1]], 1)}%",
                     "Cash that earns less than inflation loses buying power every year"]
            return Caption(f"How inflation eats your money ({data['name']})", hook, facts,
                           ["inflation", "personalfinance", "economy", tag(data["name"]), "moneytips", "financialliteracy"],
                           SRC_WB, "🔥")
        if L == "rule72":
            hook = "The rule of 72: divide 72 by the yearly return to see how many years it takes to double."
            facts = ["8% a year → doubles in ~9 years", "4% inflation → prices double in ~18 years",
                     "24% card interest → debt doubles in ~3 years"]
            return Caption("The rule of 72 in 20 seconds", hook, facts,
                           ["ruleof72", "investing", "personalfinance", "compoundinterest", "moneytips",
                            "financialliteracy"], "Math: rule of 72", "🧮")
        s = data["s"]
        hook = (f"What if you had invested {money(p['monthly'])} every month in the {s.asset.name} for "
                f"{data['yrs']} years? Real prices, no hindsight.")
        return Caption(f"{money(p['monthly'])}/month in the {s.asset.name} for {data['yrs']} years", hook,
                       ["Price return only: excludes dividends, fees and taxes",
                        "Past performance does not guarantee future results"],
                       ["investing", "dca", tag(s.asset.short), "personalfinance", "stockmarket", "indexfunds"],
                       SRC_YAHOO, "📆")
