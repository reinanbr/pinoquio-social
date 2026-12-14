"""Who's up, who's down: rank a curated universe (big tech, commodities,
Brazil, Europe, Asia, indices, yields…) over a period, with cards and takeaway."""
from __future__ import annotations

from ..data.market import PERIOD_LABEL
from ..data.universe import UNIVERSES
from ..render.fin import delta_key
from ..render.story import Chrome, Layout, Scene, Story
from ..render.widgets import headline
from ..util import tag
from .base import Caption, Ctx, Param, Template
from .common import (SRC_YAHOO, asset_card, card_grid, change_of, change_text, cta, delta_bars, price_fmt,
                     takeaway_rows)

PERIODS = ["1d", "1w", "1m", "3m", "ytd", "1y"]
SPARK = {"1d": "1m", "1w": "1m", "1m": "1m", "3m": "3m", "ytd": "ytd", "1y": "1y"}


class Movers(Template):
    def __init__(self):
        super().__init__(
            id="movers", name="Movers", category="Markets",
            description="Rank a group of assets (big tech, commodities, Brazil, Europe, Asia, indices, yields) "
                        "over a period.",
            params={"universe": Param("big-tech", "Asset group", choices=list(UNIVERSES)),
                    "period": Param("1w", "Period", choices=PERIODS)})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        u = UNIVERSES[p["universe"]]
        hist = "1y" if p["period"] in ("ytd", "1y", "3m") else "1m"
        ss = ctx.apis.market.many(u["assets"], hist)
        if len(ss) < 3:
            raise RuntimeError("too few assets loaded")
        return {"universe": p["universe"], "period": p["period"], "series": ss}

    def slug(self, data: dict, p: dict) -> str:
        return f"movers-{p['universe']}-{p['period']}"

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u = lay.u
        uv = UNIVERSES[data["universe"]]
        per = data["period"]
        ss = sorted(data["series"], key=lambda s: change_of(s, per), reverse=True)
        best, worst = ss[0], ss[-1]
        ups = sum(1 for s in ss if change_of(s, per) > 0)
        sp = SPARK[per]

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"{uv['kicker']} · {PERIOD_LABEL[per]}", f"{uv['title']}: who's up, who's down?",
                          f"{ups} of {len(ss)} rose {PERIOD_LABEL[per]}", size=(90 if lay.tall else 66) * u, max_lines=3)
            top = yb + (60 if lay.tall else 30) * u
            if lay.tall:
                boxes = card_grid(2, (x, top, w, y + h - top), 1, 22 * u)
            else:
                boxes = card_grid(2, (x, top, w, y + h - top), 2, 22 * u)
            for k, (s, b) in enumerate(zip((best, worst), boxes)):
                asset_card(cv, *b, s, per, t, a, start=0.4 + k * 0.15, spark_period=sp,
                           label=f"{'Top' if k == 0 else 'Bottom'}: {s.asset.name}")

        def ranking(cv, lay, t, a):
            x, y, w, h = lay.body
            title = (f"{best.asset.short} on top at {change_text(best, per)}" if change_of(best, per) > 0
                     else f"Nothing rose {PERIOD_LABEL[per]}")
            yb = headline(cv, lay, t, a, f"Ranking · {PERIOD_LABEL[per]}", title, size=(62 if lay.tall else 48) * u,
                          max_lines=2)
            tp = yb + 36 * u
            items = [dict(label=s.asset.short, sub=s.asset.region if s.asset.region != "USA" else "",
                          value=change_of(s, per), text=change_text(s, per)) for s in ss]
            delta_bars(cv, (x, tp, w, y + h - tp), items, t, a, start=0.3, decimals=2)

        def cards(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Prices · line: {PERIOD_LABEL[sp]}", "The full board",
                          size=(62 if lay.tall else 48) * u, max_lines=1)
            tp = yb + 36 * u
            show = data["series"][:8] if lay.tall else data["series"][:6]
            boxes = card_grid(len(show), (x, tp, w, y + h - tp), 2 if lay.tall else 3, 16 * u)
            for k, (s, b) in enumerate(zip(show, boxes)):
                asset_card(cv, *b, s, per, t, a, start=0.2 + k * 0.07, spark_period=sp)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The takeaway", f"{uv['title']} {PERIOD_LABEL[per]}",
                          size=(74 if lay.tall else 56) * u, max_lines=2)
            cb, cw = change_of(best, per), change_of(worst, per)
            rr = [(best.asset.name, f"Best performer · {price_fmt(best)(best.last)}", change_text(best, per),
                   delta_key(cb), cb),
                  (worst.asset.name, f"Worst performer · {price_fmt(worst)(worst.last)}", change_text(worst, per),
                   delta_key(cw), cw),
                  (f"{ups} up · {len(ss) - ups} down", f"Breadth across {len(ss)} assets", f"{100 * ups / len(ss):.0f}%",
                   "ink2", None)]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(150 if lay.tall else 108) * u)
            cta(cv, lay, t, a, ctx.brand.cta)

        return Story([Scene(3.4, hook, "hook"), Scene(5.6, ranking, "ranking"), Scene(5.8, cards, "cards"),
                      Scene(4.2, outro, "outro")],
                     Chrome(ctx.brand.label, "Markets", SRC_YAHOO), cover_time=1.9)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        uv = UNIVERSES[data["universe"]]
        per = data["period"]
        ss = sorted(data["series"], key=lambda s: change_of(s, per), reverse=True)
        hook = (f"{uv['title']} {PERIOD_LABEL[per]}: {ss[0].asset.name} leads ({change_text(ss[0], per)}), "
                f"{ss[-1].asset.name} trails ({change_text(ss[-1], per)}).")
        facts = [f"{i + 1}. {s.asset.name}: {price_fmt(s)(s.last)} ({change_text(s, per)})" for i, s in enumerate(ss)]
        kind_tags = {"big-tech": ["tech", "nasdaq"], "commodities": ["commodities", "gold"], "crypto": ["crypto", "bitcoin"],
                     "brazil-stocks": ["ibovespa", "b3"], "europe-stocks": ["europe", "stoxx"], "asia-stocks": ["asia", "nikkei"],
                     "us-rates": ["bonds", "treasuries"], "world-indices": ["globalmarkets", "indices"],
                     "us-indices": ["wallstreet", "sp500"]}.get(data["universe"], [])
        return Caption(title=f"{uv['title']} {PERIOD_LABEL[per]}: who's up, who's down", hook=hook, facts=facts,
                       hashtags=["stocks", *kind_tags, tag(ss[0].asset.short), "investing", "markets", "finance"],
                       source=SRC_YAHOO, emoji="📊")
