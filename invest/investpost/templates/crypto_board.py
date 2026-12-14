"""Crypto market board from CoinGecko: total market cap, the 24h ranking of the
largest coins (stablecoins and wrapped tokens excluded) and their 7-day lines."""
from __future__ import annotations

import numpy as np

from ..render.anim import ease_out, prog
from ..render.fin import change_pill, delta_key, sparkline
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline
from ..util import pct, price, tag, usd_compact
from .base import Caption, Ctx, Param, Template
from .common import SRC_CG, card_grid, cta, delta_bars, hero_card, takeaway_rows

NOT_COINS = {"usdt", "usdc", "dai", "fdusd", "tusd", "usde", "usds", "pyusd", "busd", "usdd", "steth", "wsteth",
             "wbtc", "weth", "weeth", "cbbtc", "bsc-usd", "susde", "usd1", "usdtb", "buidl", "jitosol", "lbtc",
             "wbeth", "rseth", "ezeth", "susds", "usdc.e", "bnsol", "meth", "reth", "solvbtc", "rlusd", "fdusd"}


def is_coin(c: dict) -> bool:
    """Skip stablecoins, wrapped/staked copies and pegged tokenised assets (flat 7-day line)."""
    s = (c.get("symbol") or "").lower()
    if s in NOT_COINS or "_" in s:
        return False
    if "usd" in s and c.get("current_price") and abs(c["current_price"] - 1) < 0.05:
        return False
    spark = [v for v in ((c.get("sparkline_in_7d") or {}).get("price") or []) if v]
    if len(spark) > 10 and (max(spark) - min(spark)) / (sum(spark) / len(spark)) < 0.03:
        return False
    return True


class CryptoBoard(Template):
    def __init__(self):
        super().__init__(
            id="crypto-board", name="Crypto board", category="Crypto",
            description="Total crypto market cap, bitcoin dominance and the 24h/7d moves of the biggest coins.",
            params={"n": Param(8, "Coins to show", int),
                    "period": Param("24h", "Ranking period", choices=["24h", "7d", "30d"])})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        coins = [c for c in ctx.apis.crypto.markets(40) if is_coin(c)][: p["n"]]
        return {"coins": coins, "global": ctx.apis.crypto.global_stats(), "period": p["period"]}

    def slug(self, data: dict, p: dict) -> str:
        return f"crypto-board-{p['period']}"

    @staticmethod
    def chg(c: dict, per: str) -> float:
        v = c.get(f"price_change_percentage_{per}_in_currency")
        if v is None and per == "24h":
            v = c.get("price_change_percentage_24h")
        return float(v or 0.0)

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        u = lay.u
        coins, g, per = data["coins"], data["global"], data["period"]
        ranked = sorted(coins, key=lambda c: self.chg(c, per), reverse=True)
        cap = g["total_market_cap"]["usd"]
        cap_chg = g.get("market_cap_change_percentage_24h_usd", 0.0)
        dom = g["market_cap_percentage"].get("btc", 0.0)
        btc = next((c for c in coins if c["symbol"] == "btc"), coins[0])
        plabel = {"24h": "last 24 hours", "7d": "last 7 days", "30d": "last 30 days"}[per]

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            ups = sum(1 for c in coins if self.chg(c, per) > 0)
            yb = headline(cv, lay, t, a, "Crypto market", "Crypto today: who's pumping?",
                          f"{ups} of the top {len(coins)} coins are up over the {plabel}",
                          size=(92 if lay.tall else 66) * u, max_lines=2)
            top = yb + (60 if lay.tall else 30) * u
            spark = btc.get("sparkline_in_7d", {}).get("price") or None
            hero_card(cv, lay, t, a, top, "Total crypto market cap", usd_compact(cap, 2), cap_chg, "24h",
                      note=f"Bitcoin dominance: {dom:.1f}%", spark=spark, spark_label="Bitcoin, last 7 days")

        def ranking(cv, lay, t, a):
            x, y, w, h = lay.body
            b = ranked[0]
            yb = headline(cv, lay, t, a, f"Top {len(coins)} coins · {plabel}",
                          f"{b['name']} leads at {pct(self.chg(b, per), 1)}", size=(62 if lay.tall else 48) * u,
                          max_lines=2)
            tp = yb + 36 * u
            items = [dict(label=c["symbol"].upper(), sub=c["name"], value=self.chg(c, per)) for c in ranked]
            delta_bars(cv, (x, tp, w, y + h - tp), items, t, a, start=0.3, decimals=2)

        def board(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Prices · last 7 days", "The 7-day picture", size=(62 if lay.tall else 48) * u,
                          max_lines=1)
            tp = yb + 36 * u
            show = coins[:6] if lay.tall else coins[:6]
            boxes = card_grid(len(show), (x, tp, w, y + h - tp), 2 if lay.tall else 3, 18 * u)
            for k, (c, bx) in enumerate(zip(show, boxes)):
                coin_card(cv, *bx, c, t, a, 0.25 + k * 0.08)

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "The takeaway", "Crypto in three numbers", size=(78 if lay.tall else 58) * u,
                          max_lines=2)
            b, wst = ranked[0], ranked[-1]
            cb, cw = self.chg(b, per), self.chg(wst, per)
            rr = [(b["name"], f"Best of the top {len(coins)} · {plabel}", pct(cb, 2), delta_key(cb), cb),
                  (wst["name"], f"{'Worst' if cw < 0 else 'Weakest'} of the top {len(coins)} · {plabel}", pct(cw, 2),
                   delta_key(cw), cw),
                  ("Bitcoin dominance", "BTC share of total crypto market cap", f"{dom:.1f}%", "accent", None)]
            takeaway_rows(cv, lay, t, a, yb + 50 * u, rr, row_h=(150 if lay.tall else 108) * u)
            cta(cv, lay, t, a, "Crypto is highly volatile. Never invest more than you can lose.", start=0.8)

        return Story([Scene(3.4, hook, "hook"), Scene(5.6, ranking, "ranking"), Scene(5.6, board, "board"),
                      Scene(4.4, outro, "outro")],
                     Chrome(ctx.brand.label, self.category, SRC_CG), cover_time=2.0)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        coins, g, per = data["coins"], data["global"], data["period"]
        ranked = sorted(coins, key=lambda c: self.chg(c, per), reverse=True)
        cap = g["total_market_cap"]["usd"]
        dom = g["market_cap_percentage"].get("btc", 0.0)
        btc = next((c for c in coins if c["symbol"] == "btc"), coins[0])
        hook = (f"Crypto market cap {usd_compact(cap, 2)} ({pct(g.get('market_cap_change_percentage_24h_usd', 0), 1)} 24h). "
                f"Bitcoin {price(btc['current_price'], 'USD')} ({pct(self.chg(btc, per), 1)} {per}).")
        facts = [f"{c['name']} ({c['symbol'].upper()}): {price(c['current_price'], 'USD')} · {pct(self.chg(c, per), 1)}"
                 for c in ranked]
        facts.insert(0, f"Bitcoin dominance: {dom:.1f}%")
        return Caption(title=f"Crypto today: {ranked[0]['name']} leads, {ranked[-1]['name']} lags", hook=hook,
                       facts=facts, hashtags=["crypto", "bitcoin", "cryptocurrency", tag(ranked[0]["name"]), "btc",
                                              "ethereum", "investing"],
                       source=SRC_CG, emoji="🪙",
                       disclaimer="Educational content, not financial advice. Crypto is highly volatile.")


def coin_card(cv, x, y, w, h, c: dict, t: float, a: float, start: float) -> None:
    u = cv.u
    ca, dy = enter(t, start, a, 0.45, 26 * u)
    if ca <= 0.003:
        return
    y += dy
    cv.card(x, y, w, h, ca, r=24 * u)
    pad = 24 * u
    cv.text(x + pad, y + pad, c["name"], 27 * u, 760, "ink", ca, anchor="lt", max_w=w - 2 * pad)
    p7 = float(c.get("price_change_percentage_7d_in_currency") or 0.0)
    vs = min(h * 0.22, 54 * u)
    base = y + pad + 27 * u + 18 * u + vs * 0.72
    cv.text(x + pad, base, price(c["current_price"], "USD"), vs, 820, "ink", ca, anchor="ls", tnum=True,
            max_w=w - 2 * pad)
    change_pill(cv, x + pad, base + 16 * u + 21 * u * 0.8, p7, 21 * u, ca, suffix=" 7d")
    spark = (c.get("sparkline_in_7d") or {}).get("price") or []
    sp_top = base + 16 * u + 21 * u * 1.6 + 24 * u
    sp_h = y + h - pad - sp_top
    if len(spark) > 2 and sp_h > 24 * u:
        sparkline(cv, (x + pad, sp_top, w - 2 * pad, sp_h), spark, delta_key(p7), ca,
                  prog(t, start + 0.25, 1.3, ease_out), ref=float(spark[0]), width=4 * u)
