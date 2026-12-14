"""Daily (or weekly) market wrap: world indices, then gold / oil / bitcoin /
the dollar / yields, then the takeaway."""
from __future__ import annotations

from ..data.universe import UNIVERSES, asset
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline
from ..util import day_label, pct, tag
from .base import Caption, Ctx, Param, Template
from .common import (PERIOD_LABEL, SRC_YAHOO, asset_card, card_grid, change_of, change_text, cta, delta_bars,
                     hero_quote, price_fmt, takeaway_rows)

KEY_ASSETS = ["GC=F", "CL=F", "BTC-USD", "EURUSD=X", "^TNX", "DX-Y.NYB"]
KEY_LABELS = {"GC=F": "Gold", "CL=F": "Oil (WTI)", "BTC-USD": "Bitcoin", "EURUSD=X": "EUR/USD",
              "^TNX": "US 10Y yield", "DX-Y.NYB": "Dollar index"}


class MarketWrap(Template):
    def __init__(self):
        super().__init__(
            id="market-wrap", name="Market wrap", category="Markets",
            description="How world stock indices closed, plus gold, oil, bitcoin, EUR/USD, the 10-year yield "
                        "and the dollar index.",
            params={"period": Param("1d", "1d = daily wrap, 1w = weekly recap", choices=["1d", "1w"])})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        m = ctx.apis.market
        idx = m.many(UNIVERSES["world-indices"]["assets"], "1m")
        keys = m.many([asset(s) for s in KEY_ASSETS], "3m")
        if len(idx) < 4:
            raise RuntimeError("too few indices loaded")
        return {"period": p["period"], "indices": idx, "assets": keys}

    def slug(self, data: dict, p: dict) -> str:
        return "market-wrap" if p["period"] == "1d" else "weekly-recap"

    def _numbers(self, data):
        per = data["period"]
        idx = sorted(data["indices"], key=lambda s: change_of(s, per), reverse=True)
        spx = next((s for s in data["indices"] if s.symbol == "^GSPC"), idx[0])
        movers = sorted(data["assets"], key=lambda s: abs(change_of(s, per) if s.asset.kind != "rate" else
                                                           change_of(s, per) * 20), reverse=True)
        return per, idx, spx, movers

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u = lay.u
        per, idx, spx, movers = self._numbers(data)
        ups = sum(1 for s in idx if change_of(s, per) > 0)
        best, worst = idx[0], idx[-1]
        when = day_label(spx.dates[-1]) if per == "1d" else f"Week to {spx.dates[-1].strftime('%d %b %Y')}"

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            title = "How world markets closed" if per == "1d" else "The week in markets"
            yb = headline(cv, lay, t, a, f"Market wrap · {when}", title,
                          f"{ups} of {len(idx)} major stock indices rose {PERIOD_LABEL[per]}",
                          size=(96 if lay.tall else 70) * u, max_lines=2)
            top = yb + (70 if lay.tall else 34) * u
            ca, cdy = enter(t, 0.35, a, 0.5, 30 * u)
            ch = y + h - top - (10 if lay.tall else 0) * u
            cv.card(x, top + cdy, w, ch, ca)
            pad = 36 * u
            cv.text(x + pad, top + pad + cdy, spx.asset.name.upper(), 26 * u, 760, "ink2", ca, anchor="lt")
            hero_quote(cv, x + pad, top + pad + 46 * u, w - 2 * pad, spx, per, t, a, start=0.45,
                       size=(118 if lay.tall else 88) * u,
                       spark_h=max(60 * u, ch - (330 if lay.tall else 250) * u), spark_period="1m")

        def indices(cv, lay, t, a):
            x, y, w, h = lay.body
            bc = change_of(best, per)
            if bc <= 0:
                title = "A red day for stocks worldwide" if per == "1d" else "A red week for stocks worldwide"
            elif change_of(worst, per) >= 0:
                title = "Green across the board"
            else:
                title = f"{best.asset.short} led, {worst.asset.short} lagged"
            yb = headline(cv, lay, t, a, f"Stock indices · {PERIOD_LABEL[per]}", title,
                          size=(64 if lay.tall else 50) * u, max_lines=2)
            top = yb + 40 * u
            items = [dict(label=s.asset.short, sub=s.asset.region, value=change_of(s, per)) for s in idx]
            delta_bars(cv, (x, top, w, y + h - top), items, t, a, start=0.3, decimals=2)

        def assets_scene(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Beyond stocks · {PERIOD_LABEL[per]}",
                          "Gold, oil, bitcoin and the dollar", size=(64 if lay.tall else 50) * u, max_lines=2)
            top = yb + 40 * u
            ass = data["assets"]
            cols = 2 if lay.tall else 3
            boxes = card_grid(len(ass), (x, top, w, y + h - top), cols, 18 * u)
            for k, (s, b) in enumerate(zip(ass, boxes)):
                asset_card(cv, *b, s, per, t, a, start=0.25 + k * 0.1, label=KEY_LABELS.get(s.symbol))
            cv.text(x + w, top - 12 * u, "Line: past month", 21 * u, 600, "ink3", a, anchor="rb")

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The takeaway", "Winners and losers", size=(78 if lay.tall else 58) * u,
                          max_lines=2)
            mv = movers[0]
            rows = [
                (best.asset.short, f"Best index · {best.asset.region}", change_text(best, per), "up",
                 change_of(best, per)),
                (worst.asset.short, f"Worst index · {worst.asset.region}", change_text(worst, per), "down",
                 change_of(worst, per)),
                (KEY_LABELS.get(mv.symbol, mv.asset.short), f"Biggest mover outside stocks · {price_fmt(mv)(mv.last)}",
                 change_text(mv, per), "accent", change_of(mv, per)),
                (f"{ups} up · {len(idx) - ups} down", f"Market breadth · {len(idx)} major indices",
                 f"{100 * ups / len(idx):.0f}%", "ink2", None),
            ]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rows, row_h=(150 if lay.tall else 100) * u)
            cta(cv, lay, t, a, ctx.brand.cta)

        return Story([Scene(3.4, hook, "hook"), Scene(6.0, indices, "indices"), Scene(6.2, assets_scene, "assets"),
                      Scene(4.6, outro, "outro")],
                     Chrome(ctx.brand.label, self.category, SRC_YAHOO), cover_time=1.8)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        per, idx, spx, movers = self._numbers(data)
        best, worst = idx[0], idx[-1]
        when = spx.dates[-1].strftime("%a %d %b")
        lead = "Markets" if per == "1d" else "Markets this week"
        hook = (f"{lead} ({when}): {spx.asset.name} {change_text(spx, per)}. "
                f"Best: {best.asset.short} {change_text(best, per)} · Worst: {worst.asset.short} {change_text(worst, per)}.")
        facts = [" · ".join(f"{s.asset.short} {change_text(s, per)}" for s in idx[:5])]
        facts += [f"{KEY_LABELS.get(s.symbol, s.asset.short)}: {price_fmt(s)(s.last)} ({change_text(s, per)})"
                  for s in data["assets"]]
        return Caption(
            title=f"Market wrap {when}: {spx.asset.name} {change_text(spx, per)}",
            hook=hook, facts=facts,
            hashtags=["stockmarket", "investing", "markets", tag(spx.asset.name), "finance", tag(best.asset.short),
                      "wallstreet", "economy"],
            source=SRC_YAHOO, emoji="📈" if change_of(spx, per) >= 0 else "📉")
