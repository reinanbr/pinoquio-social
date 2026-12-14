"""Single-asset deep dive: price, period chart with high/low, recent candles,
key statistics and a plain-English takeaway."""
from __future__ import annotations

import numpy as np

from ..data.universe import asset as find_asset
from ..render.anim import ease_in_out, prog
from ..render.fin import PriceChart, candles, delta_key
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline
from ..util import pct, short_date, tag
from .base import Caption, Ctx, Param, Template
from .common import (KIND_LABEL, PERIOD_LABEL, SRC_YAHOO, axis_fmt, card_grid, change_of, change_text, cta,
                     hero_quote, metric_tile, price_fmt, takeaway_rows)

PERIODS = ["1m", "3m", "6m", "ytd", "1y", "3y", "5y"]


class AssetFocus(Template):
    def __init__(self):
        super().__init__(
            id="asset", name="Asset deep dive", category="Spotlight",
            description="One stock, index, commodity, currency pair or crypto: chart, candles and key stats.",
            params={"symbol": Param("^GSPC", "Yahoo ticker or known name, e.g. AAPL, Gold, BTC-USD, PETR4.SA"),
                    "period": Param("1y", "Chart period", choices=PERIODS)})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        a = find_asset(p["symbol"])
        s = ctx.apis.market.history(a, "5y" if p["period"] in ("3y", "5y") else "1y")
        return {"s": s, "period": p["period"]}

    def slug(self, data: dict, p: dict) -> str:
        from ..util import slugify
        return f"asset-{slugify(data['s'].asset.short)}-{p['period']}"

    def _stats(self, s):
        hi, hi_d = s.high_52w()
        lo, lo_d = s.low_52w()
        return dict(hi=hi, hi_d=hi_d, lo=lo, lo_d=lo_d, vol=s.volatility("1y"), off_hi=(s.last / hi - 1) * 100,
                    off_lo=(s.last / lo - 1) * 100)

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u = lay.u
        s, per = data["s"], data["period"]
        win = s.window(per)
        pf, af = price_fmt(s), axis_fmt(s)
        st = self._stats(s)
        chg = change_of(s, per)
        kind = KIND_LABEL.get(s.asset.kind, "Asset")
        has_ohlc = s.open is not None and s.high is not None and np.isfinite(s.open[-30:]).all()

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            meta = " · ".join(v for v in (kind, s.asset.region or s.meta.get("exchange", ""), s.currency
                                          if s.asset.kind not in ("rate", "index") else "") if v)
            yb = headline(cv, lay, t, a, meta, s.asset.name, None, size=(104 if lay.tall else 76) * u, max_lines=2)
            top = yb + (80 if lay.tall else 40) * u
            hero_quote(cv, x, top, w, s, per, t, a, start=0.35, size=(140 if lay.tall else 100) * u,
                       spark_h=y + h - top - (330 if lay.tall else 235) * u, spark_period=per)

        def chart(cv, lay, t, a):
            x, y, w, h = lay.body
            verb = "Up" if chg > 0 else "Down" if chg < 0 else "Flat"
            title = f"{verb} {pct(abs(chg), 1, sign=False)} {PERIOD_LABEL[per]}" if s.asset.kind != "rate" else \
                f"{change_text(s, per)} {PERIOD_LABEL[per]}"
            yb = headline(cv, lay, t, a, f"{s.asset.short} · price chart", title, size=(70 if lay.tall else 54) * u,
                          max_lines=2)
            top = yb + 40 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, top, w, y + h - top, ca)
            pad = 28 * u
            ch = PriceChart(cv, (x + pad, top + pad, w - 2 * pad, y + h - top - 2 * pad), win.dates, win.close, af,
                            delta_key(chg))
            ch.draw_frame(ca)
            p = prog(t, 0.4, 3.6, ease_in_out)
            head = ch.draw_line(a, p)
            if head and p < 1:
                lab = pf(head[2])
                left = head[0] - 18 * u - cv.measure(lab, 26 * u, 760, tnum=True) >= ch.px
                cv.text(head[0] + (-18 if left else 18) * u, head[1] - 26 * u, lab, 26 * u, 760, "ink", a,
                        anchor="rb" if left else "lb", tnum=True)
            ma = a * prog(t, 4.1, 0.5)
            if ma > 0:
                ih, il = int(np.argmax(win.close)), int(np.argmin(win.close))
                ch.marker(ih, f"High {pf(win.close[ih])}", ma, above=True)
                ch.marker(il, f"Low {pf(win.close[il])}", ma, above=False)

        def candle_scene(cv, lay, t, a):
            x, y, w, h = lay.body
            last = s.window("1m")
            n = min(30, len(last.close))
            o, hh, ll, c = (z[-n:] for z in (s.open, s.high, s.low, s.close))
            ups = int(np.sum(c >= o))
            yb = headline(cv, lay, t, a, f"Last {n} sessions", f"{ups} green days, {n - ups} red",
                          size=(70 if lay.tall else 54) * u, max_lines=2)
            top = yb + 40 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, top, w, y + h - top, ca)
            pad = 28 * u
            candles(cv, (x + pad, top + pad, w - 2 * pad, y + h - top - 2 * pad), o, hh, ll, c, af, ca,
                    prog(t, 0.3, 2.6), dates=s.dates[-n:])

        def stats(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"{s.asset.short} · key numbers", "By the numbers",
                          size=(70 if lay.tall else 54) * u, max_lines=1)
            top = yb + 40 * u
            tiles = [("1 day", change_text(s, "1d"), "", change_of(s, "1d")),
                     ("1 month", change_text(s, "1m"), "", change_of(s, "1m")),
                     ("Year to date", change_text(s, "ytd"), "", change_of(s, "ytd")),
                     ("12 months", change_text(s, "1y"), "", change_of(s, "1y")),
                     ("52-week high", pf(st["hi"]), short_date(st["hi_d"]), None),
                     ("52-week low", pf(st["lo"]), short_date(st["lo_d"]), None)]
            if s.asset.kind != "rate":
                tiles += [("From 52w high", pct(st["off_hi"]), "Distance below the peak", st["off_hi"]),
                          ("Volatility", f"{st['vol']:.0f}%", "Annualised, past year", None)]
            cols = 2
            boxes = card_grid(len(tiles), (x, top, w, y + h - top), cols, 18 * u)
            for k, ((lab, val, sub, d), b) in enumerate(zip(tiles, boxes)):
                ta, tdy = enter(t, 0.25 + k * 0.08, a, 0.45, 24 * u)
                metric_tile(cv, b[0], b[1] + tdy, b[2], b[3], lab, val, sub, ta, d)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The takeaway", f"{s.asset.short} at {pf(s.last)}",
                          size=(78 if lay.tall else 58) * u, max_lines=2)
            rows = [(PERIOD_LABEL[per].capitalize(), f"Change since {short_date(win.dates[0])}", change_text(s, per),
                     delta_key(chg), chg)]
            if s.asset.kind != "rate":
                rows += [("vs 52-week high", f"Peak {pf(st['hi'])} on {short_date(st['hi_d'])}", pct(st["off_hi"]),
                          "down", st["off_hi"]),
                         ("vs 52-week low", f"Bottom {pf(st['lo'])} on {short_date(st['lo_d'])}", pct(st["off_lo"]),
                          "up", st["off_lo"])]
            rows.append(("Last session", f"Close {short_date(s.dates[-1])}", change_text(s, "1d"),
                         delta_key(change_of(s, "1d")), change_of(s, "1d")))
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rows, row_h=(150 if lay.tall else 112) * u)
            cta(cv, lay, t, a, "Past performance does not guarantee future results", start=0.8)

        scenes = [Scene(3.4, hook, "hook"), Scene(6.4, chart, "chart")]
        if has_ohlc:
            scenes.append(Scene(4.6, candle_scene, "candles"))
        scenes += [Scene(5.2, stats, "stats"), Scene(4.4, outro, "outro")]
        src = SRC_YAHOO if s.source == "Yahoo Finance" else f"Data: {s.source}"
        return Story(scenes, Chrome(ctx.brand.label, self.category, src), cover_time=1.9)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        s, per = data["s"], data["period"]
        pf = price_fmt(s)
        st = self._stats(s)
        hook = f"{s.asset.name} ({s.symbol}) at {pf(s.last)}: {change_text(s, per)} {PERIOD_LABEL[per]}."
        facts = [f"Today {change_text(s, '1d')} · 1M {change_text(s, '1m')} · YTD {change_text(s, 'ytd')}",
                 f"52-week range: {pf(st['lo'])} – {pf(st['hi'])}"]
        if s.asset.kind != "rate":
            facts += [f"{pct(abs(st['off_hi']), 1, sign=False)} below its 52-week high",
                      f"Annualised volatility (1Y): {st['vol']:.0f}%"]
        kinds = {"stock": ["stocks", "stockmarket"], "index": ["stockmarket", "indexfunds"], "crypto": ["crypto", "bitcoin"],
                 "commodity": ["commodities", "trading"], "fx": ["forex", "currency"], "rate": ["bonds", "interestrates"]}
        return Caption(
            title=f"{s.asset.name}: {change_text(s, per)} {PERIOD_LABEL[per]}",
            hook=hook, facts=facts,
            hashtags=[tag(s.asset.short), *kinds.get(s.asset.kind, ["markets"]), "investing", "finance", "markets"],
            source=SRC_YAHOO if s.source == "Yahoo Finance" else f"Data: {s.source}",
            emoji="📈" if change_of(s, per) >= 0 else "📉")
