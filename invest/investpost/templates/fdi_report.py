"""International investment report: global foreign direct investment flows over
time and the top destinations in the latest year (World Bank, BoP net inflows)."""
from __future__ import annotations

import numpy as np

from ..render.anim import ease_in_out, prog
from ..render.charts import LineChart
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline
from ..util import money_words, num, pct, tag, usd_compact
from .base import Caption, Ctx, Param, Template
from .common import SRC_WB, cta, delta_bars, hero_card, takeaway_rows


class FdiReport(Template):
    def __init__(self):
        super().__init__(
            id="fdi-report", name="Foreign investment report", category="Investment",
            description="Where international investment goes: global FDI trend and the top destinations.",
            params={"since": Param(2000, "First year of the global trend", int),
                    "n": Param(10, "How many destinations to rank", int)})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        mac = ctx.apis.macro
        world = mac.series("fdi", ["WLD"], p["since"]).get("WLD", {})
        year, rows = mac.ranking("fdi", n=p["n"])
        prev = mac.series("fdi", [k for k, _ in rows], year - 1, year)
        names = {k: mac.name(k) for k, _ in rows}
        return {"world": world, "year": year, "rows": rows, "prev": prev, "names": names}

    def slug(self, data: dict, p: dict) -> str:
        return f"fdi-report-{data['year']}"

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u, th = lay.u, ctx.theme
        world, year, rows, names = data["world"], data["year"], data["rows"], data["names"]
        wy = sorted(world)
        wv = [world[y] for y in wy]
        w_last = world.get(year)
        w_prev = world.get(year - 1)
        peak_y = wy[int(np.argmax(wv))]

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Investment report · {year}", "Where the world's money goes",
                          "Foreign direct investment: companies building or buying businesses abroad",
                          size=(96 if lay.tall else 70) * u, max_lines=3)
            top = yb + (70 if lay.tall else 34) * u
            if w_last:
                hero_card(cv, lay, t, a, top, f"Global FDI inflows · {year}", usd_compact(w_last, 2),
                          (w_last / w_prev - 1) * 100 if w_prev else None, f"vs {year - 1}",
                          spark=wv, spark_label=f"{wy[0]}–{wy[-1]}")

        def trend(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Global FDI · {wy[0]}–{wy[-1]}", f"Peak: {usd_compact(max(wv))} in {peak_y}",
                          size=(66 if lay.tall else 52) * u, max_lines=2)
            top = yb + 40 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, top, w, y + h - top, ca)
            pad = 28 * u
            step = max(1, len(wy) // 5)
            ch = LineChart(cv, (x + pad, top + pad, w - 2 * pad, y + h - top - 2 * pad),
                           [{"values": wv, "color": th.series[0], "area": True}],
                           [(i, str(yy)) for i, yy in enumerate(wy)][::step],
                           y_fmt=lambda v: usd_compact(v, 0) if v else "$0", ymin=0.0, min_step=0.0)
            ch.draw_frame(ca)
            p = prog(t, 0.4, 3.6, ease_in_out)
            ch.draw_series(a, p)
            if p >= 1:
                ma = a * prog(t, 4.1, 0.4)
                ch.callout(wy.index(peak_y), max(wv), f"{peak_y}: {usd_compact(max(wv))}", ma)

        def top_scene(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Top destinations · {year}", f"{names[rows[0][0]]} attracts the most",
                          size=(64 if lay.tall else 50) * u, max_lines=2)
            tp = yb + 36 * u
            items = [dict(label=names[k], value=v, text=usd_compact(v)) for k, v in rows]
            delta_bars(cv, (x, tp, w, y + h - tp), items, t, a, start=0.3, stagger=0.06, color=th.series[0])

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The takeaway", "Investment follows opportunity",
                          size=(74 if lay.tall else 56) * u, max_lines=2)
            k0, v0 = rows[0]
            rr = [(names[k0], f"#1 destination in {year}" + (f" · {v0 / w_last * 100:.0f}% of global FDI" if w_last else ""),
                   usd_compact(v0), th.series[0], None)]
            changes = []
            for k, v in rows:
                pv = data["prev"].get(k, {}).get(year - 1)
                if pv and pv > 0:
                    changes.append(((v / pv - 1) * 100, k, pv, v))
            if changes:
                c, k, pv, v = max(changes)
                rr.append((names[k], f"Biggest jump in the top {len(rows)}: {usd_compact(pv)} → {usd_compact(v)}",
                           pct(c, 0), "up" if c >= 0 else "down", c))
            top_share = sum(v for _, v in rows) / w_last * 100 if w_last else None
            if top_share:
                rr.append((f"Top {len(rows)}", f"Share of all FDI inflows in {year}", f"{top_share:.0f}%", "ink2", None))
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(150 if lay.tall else 108) * u)
            na, _ = enter(t, 0.9, a)
            cv.text_block(x, y + h - (70 if lay.tall else 50) * u, "Net inflows of foreign direct investment "
                          "(new investment minus disinvestment), balance-of-payments basis.", 23 * u, 560, w, "ink3", na,
                          max_lines=2)

        return Story([Scene(3.4, hook, "hook"), Scene(6.0, trend, "trend"), Scene(6.0, top_scene, "top"),
                      Scene(4.8, outro, "outro")],
                     Chrome(ctx.brand.label, self.category, SRC_WB), cover_time=1.9)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        world, year, rows, names = data["world"], data["year"], data["rows"], data["names"]
        w_last = world.get(year)
        hook = (f"Foreign direct investment in {year}: {names[rows[0][0]]} was the top destination with "
                f"{money_words(rows[0][1])}" + (f", out of {money_words(w_last)} worldwide." if w_last else "."))
        facts = [" · ".join(f"{i + 1}. {names[k]} {usd_compact(v)}" for i, (k, v) in enumerate(rows[:5]))]
        if w_last and world.get(year - 1):
            facts.append(f"Global FDI {pct((w_last / world[year - 1] - 1) * 100, 1)} vs {year - 1}")
        return Caption(title=f"Where foreign investment went in {year}", hook=hook, facts=facts,
                       hashtags=["investment", "FDI", "economy", "globaleconomy", tag(names[rows[0][0]]), "finance"],
                       source=SRC_WB, emoji="💼")
