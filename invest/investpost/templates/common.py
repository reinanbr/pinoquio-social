"""Helpers and scene pieces shared by templates."""
from __future__ import annotations

from typing import Callable

import numpy as np

from ..data.market import PERIOD_LABEL, PERIOD_SHORT, PriceSeries
from ..render.anim import ease_out, prog
from ..render.canvas import Canvas
from ..render.fin import change_pill, delta_key, sparkline, triangle
from ..render.story import Layout, enter
from ..util import num, pct, price, tag

SRC_YAHOO = "Data: Yahoo Finance"
SRC_ECB = "Data: European Central Bank (via Frankfurter)"
SRC_WB = "Data: World Bank (CC BY 4.0)"
SRC_CG = "Data: CoinGecko"


def price_fmt(s: PriceSeries) -> Callable[[float], str]:
    """Formatter that suits the asset: index points, yields in %, FX with 4 dp, money otherwise."""
    k = s.asset.kind
    if s.asset.unit == "%" or k == "rate":
        return lambda v: f"{v:.2f}%"
    if k == "index":
        return lambda v: num(v, 2 if abs(v) < 10000 else 0)
    if k == "fx":
        return lambda v: num(v, 4 if abs(v) < 20 else 2)
    return lambda v: price(v, s.currency)


def axis_fmt(s: PriceSeries) -> Callable[[float], str]:
    """Shorter tick labels for chart axes."""
    k = s.asset.kind
    if s.asset.unit == "%" or k == "rate":
        return lambda v: f"{v:.1f}%"
    if k == "fx":
        return lambda v: num(v, 3 if abs(v) < 20 else 1)
    if k == "index" or abs(s.last) >= 1000:
        return lambda v: num(v, 0)
    return lambda v: price(v, s.currency, 2 if abs(s.last) < 100 else 0)


def change_of(s: PriceSeries, period: str) -> float:
    """Yields move in points, not percent of the yield: a 4.00% → 4.10% move is '+0.10 pt'."""
    if s.asset.kind == "rate":
        w = s.window(period) if period != "1d" else None
        ref = float(s.close[-2]) if period == "1d" else float(w.close[0])
        return s.last - ref
    return s.change(period)


def change_text(s: PriceSeries, period: str, decimals: int = 2) -> str:
    v = change_of(s, period)
    if s.asset.kind == "rate":
        return f"{num(v, 2, sign=True)} pt"
    return pct(v, decimals)


def delta_bars(cv: Canvas, box, items: list[dict], t: float, a: float, start: float = 0.0,
               stagger: float = 0.07, dur: float = 0.8, decimals: int = 1, color=None) -> None:
    """One row per item: label | bar from a zero line (gains right, losses left) | signed value.
    items: [{label, sub?, value, text?}] already sorted. Bars take gain/loss colours unless
    `color` is given (use that when the sign is not good/bad news, e.g. inflation)."""
    u = cv.u
    x, y, w, h = box
    n = len(items)
    row = h / max(1, n)
    size = min(31 * u, row * 0.40)
    sub_size = size * 0.72
    bar_h = min(44 * u, row * 0.52)
    texts = [it.get("text") or pct(it["value"], decimals) for it in items]
    label_w = min(w * 0.40, max(cv.measure(it["label"], size, 720) for it in items) + 24 * u)
    val_w = max(cv.measure(s, size, 760, tnum=True) for s in texts) + 20 * u
    vals = [it["value"] for it in items]
    lo, hi = min(0.0, min(vals)), max(0.0, max(vals))
    span = (hi - lo) or 1.0
    x0 = x + label_w + (val_w if lo < 0 else 0)
    bw_total = w - label_w - val_w * (2 if lo < 0 and hi > 0 else 1)
    zero = x0 + bw_total * (0 - lo) / span
    for i, it in enumerate(items):
        p = prog(t, start + i * stagger, dur, ease_out)
        ea = a * min(1.0, p * 2.5)
        cy = y + i * row + row / 2
        has_sub = bool(it.get("sub")) and row > 70 * u
        ly = cy - (sub_size * 0.62 if has_sub else 0)
        cv.text(x, ly, it["label"], size, 720, "ink", ea, anchor="lm", max_w=label_w - 16 * u)
        if has_sub:
            cv.text(x, cy + size * 0.62, it["sub"], sub_size, 560, "ink3", ea, anchor="lm", max_w=label_w - 16 * u)
        v = it["value"] * p
        xe = x0 + bw_total * (v - lo) / span
        key = color or delta_key(it["value"])
        bx, bw = (zero, xe - zero) if v >= 0 else (xe, zero - xe)
        if bw > 1:
            cv.rrect(bx, cy - bar_h / 2, bw, bar_h, min(6 * u, bw / 2), fill=key, alpha=ea)
        tx = xe + 14 * u if it["value"] >= 0 else xe - 14 * u
        cv.text(tx, cy, texts[i], size, 760, "ink", ea, anchor="lm" if it["value"] >= 0 else "rm", tnum=True)
    cv.line([(zero, y + 4 * u), (zero, y + h - 4 * u)], "axis", 2 * u, a)


def asset_card(cv: Canvas, x: float, y: float, w: float, h: float, s: PriceSeries, period: str,
               t: float, a: float, start: float = 0.0, spark_period: str = "1m", label: str | None = None) -> None:
    """Card: name + kind, price, change pill, sparkline of the recent window."""
    u = cv.u
    ca, dy = enter(t, start, a, 0.45, 26 * u)
    if ca <= 0.003:
        return
    y += dy
    cv.card(x, y, w, h, ca, r=24 * u)
    pad = 24 * u
    small = h < 190 * u
    name_size = (28 if not small else 25) * u
    cv.text(x + pad, y + pad, label or s.asset.short, name_size, 760, "ink", ca, anchor="lt", max_w=w - 2 * pad)
    ch = change_of(s, period)
    pill = change_text(s, period, 2 if abs(ch) < 100 else 0)
    pf = price_fmt(s)
    vs = min(h * 0.24, 58 * u)
    base = y + pad + name_size + 18 * u + vs * 0.72
    pill_size = 21 * u
    pw = cv.measure(pill, pill_size, 760, tnum=True) + pill_size * 2.5
    price_room = w - 2 * pad - pw - 12 * u
    if cv.measure(pf(s.last), vs, 820, tnum=True) <= price_room or w > 330 * u:
        cv.text(x + pad, base, pf(s.last), vs, 820, "ink", ca, anchor="ls", tnum=True, max_w=price_room)
        change_pill(cv, x + w - pad, base - vs * 0.36, ch, pill_size, ca, anchor="r", text=pill)
        sp_gap = 0
    else:   # narrow card: pill on its own line under the price
        cv.text(x + pad, base, pf(s.last), vs, 820, "ink", ca, anchor="ls", tnum=True, max_w=w - 2 * pad)
        change_pill(cv, x + pad, base + 16 * u + pill_size * 0.8, ch, pill_size, ca, anchor="l", text=pill)
        sp_gap = pill_size * 1.6 + 12 * u
    win = s.window(spark_period)
    sp_top = y + pad + name_size + 18 * u + vs + 16 * u + sp_gap
    sp_h = y + h - pad - sp_top
    if sp_h > 24 * u:
        p = prog(t, start + 0.25, 1.3, ease_out)
        sparkline(cv, (x + pad, sp_top, w - 2 * pad, sp_h), win.close, delta_key(win.close[-1] - win.close[0]),
                  ca, p, ref=float(win.close[0]), width=4 * u)


def card_grid(n: int, box, cols: int, gap: float):
    x, y, w, h = box
    rows = (n + cols - 1) // cols
    cw = (w - gap * (cols - 1)) / cols
    rh = (h - gap * (rows - 1)) / rows
    return [(x + (i % cols) * (cw + gap), y + (i // cols) * (rh + gap), cw, rh) for i in range(n)]


def takeaway_rows(cv: Canvas, lay: Layout, t: float, a: float, top: float, rows: list[tuple], start: float = 0.3,
                  row_h: float | None = None) -> float:
    """rows: (title, subtitle, value_text, key_or_color, change_value_or_None). Returns bottom y."""
    u = lay.u
    x, w = lay.x0, lay.w
    rh = row_h or (138 if lay.tall else 108) * u
    gap = 16 * u
    for k, (name, sub, val, col, chg) in enumerate(rows):
        ra, rdy = enter(t, start + k * 0.14, a, 0.5, 30 * u)
        ry = top + k * (rh + gap) + rdy
        cv.card(x, ry, w, rh, ra)
        cv.rrect(x, ry, 12 * u, rh, 6 * u, fill=col, alpha=ra)
        ns = (38 if lay.tall else 32) * u
        cv.text(x + 40 * u, ry + rh * 0.37, name, ns, 780, "ink", ra, anchor="lm", max_w=w * 0.55)
        cv.text(x + 40 * u, ry + rh * 0.71, sub, 24 * u, 600, "ink2", ra, anchor="lm", max_w=w * 0.55)
        if chg is not None:
            change_pill(cv, x + w - 30 * u, ry + rh / 2, chg, (30 if lay.tall else 26) * u, ra, anchor="r", text=val)
        else:
            cv.text(x + w - 34 * u, ry + rh / 2, val, (46 if lay.tall else 40) * u, 820, "ink", ra, anchor="rm",
                    tnum=True)
    return top + len(rows) * (rh + gap)


def cta(cv: Canvas, lay: Layout, t: float, a: float, text: str, start: float = 0.9) -> None:
    ca, cdy = enter(t, start, a)
    cv.text(lay.x0, lay.body[1] + lay.body[3] - 8 * lay.u + cdy, text, 34 * lay.u, 700, "accent", ca, anchor="ls",
            max_w=lay.w)


def hero_quote(cv: Canvas, x: float, y: float, w: float, s: PriceSeries, period: str, t: float, a: float,
               start: float = 0.3, size: float = 120.0, spark_h: float = 170.0, spark_period: str = "1m") -> float:
    """Big price + change pill + sparkline block. Returns bottom y."""
    u = cv.u
    va, vdy = enter(t, start, a, 0.5, 30 * u)
    pf = price_fmt(s)
    cv.text(x, y + size * 0.74 + vdy, pf(s.last), size, 850, "ink", va, anchor="ls", tnum=True, max_w=w)
    py = y + size * 0.74 + 44 * u
    ch = change_of(s, period)
    pw, ph = change_pill(cv, x, py + 24 * u + vdy, ch, 32 * u, va, text=change_text(s, period))
    cv.text(x + pw + 18 * u, py + 24 * u + vdy, PERIOD_LABEL[period], 28 * u, 600, "ink2", va, anchor="lm")
    sy = py + ph + 36 * u
    win = s.window(spark_period)
    p = prog(t, start + 0.3, 1.6, ease_out)
    cv.text(x + w, sy - 10 * u, f"Line: {PERIOD_LABEL[spark_period]}", 21 * u, 600, "ink3", va, anchor="rb")
    sparkline(cv, (x, sy, w, spark_h), win.close, delta_key(win.close[-1] - win.close[0]), va, p,
              ref=float(win.close[0]), width=5 * u)
    return sy + spark_h


__all__ = ["SRC_YAHOO", "SRC_ECB", "SRC_WB", "SRC_CG", "price_fmt", "axis_fmt", "change_of", "change_text",
           "delta_bars", "asset_card", "card_grid", "takeaway_rows", "cta", "hero_quote", "tag", "PERIOD_LABEL",
           "PERIOD_SHORT"]


def metric_tile(cv: Canvas, x: float, y: float, w: float, h: float, label: str, value: str, sub: str = "",
                a: float = 1.0, delta: float | None = None) -> None:
    """Stat card: label, big value (with ▲/▼ when `delta` is given), optional footnote."""
    u = cv.u
    if a <= 0.003:
        return
    cv.card(x, y, w, h, a, r=24 * u)
    pad = 26 * u
    cv.text(x + pad, y + pad, label.upper(), 21 * u, 740, "ink2", a, anchor="lt", max_w=w - 2 * pad)
    vs = min(h * 0.34, 64 * u)
    vy = y + pad + 21 * u + (h - 2 * pad - 21 * u - (26 * u if sub else 0)) / 2 + vs * 0.36
    vx = x + pad
    if delta is not None:
        k = delta_key(delta)
        triangle(cv, vx + vs * 0.3, vy - vs * 0.36, vs * 0.5, k, k, a)
        vx += vs * 0.72
    cv.text(vx, vy, value, vs, 820, "ink", a, anchor="ls", tnum=True, max_w=x + w - pad - vx)
    if sub:
        cv.text(x + pad, y + h - pad, sub, 21 * u, 560, "ink3", a, anchor="lb", max_w=w - 2 * pad)


KIND_LABEL = {"index": "Stock index", "stock": "Stock", "commodity": "Commodity", "crypto": "Crypto",
              "fx": "Currency", "rate": "Bond yield", "etf": "ETF"}


def hero_card(cv: Canvas, lay: Layout, t: float, a: float, top: float, label: str, value: str,
              change: float | None = None, change_label: str = "", note: str = "", spark=None,
              spark_label: str = "", start: float = 0.4) -> None:
    """Card from `top` to the bottom of the body: label, big value, optional change pill,
    accent note and a history sparkline filling the rest (neutral hue: it is context, not polarity)."""
    u = lay.u
    x, y, w, h = lay.body
    ca, cdy = enter(t, start, a, 0.5, 30 * u)
    if ca <= 0.003:
        return
    ch = y + h - top
    cv.card(x, top + cdy, w, ch, ca)
    pad = 40 * u
    yy = top + pad + cdy
    cv.text(x + pad, yy, label.upper(), 26 * u, 760, "ink2", ca, anchor="lt", max_w=w - 2 * pad)
    big = (150 if lay.tall else 104) * u
    yy += 46 * u + big * 0.74
    cv.text(x + pad, yy, value, big, 860, "ink", ca, anchor="ls", tnum=True, max_w=w - 2 * pad)
    yy += 30 * u
    if change is not None:
        pw, ph = change_pill(cv, x + pad, yy + 24 * u, change, 30 * u, ca)
        cv.text(x + pad + pw + 16 * u, yy + 24 * u, change_label, 28 * u, 600, "ink2", ca, anchor="lm")
        yy += ph + 20 * u
    if note:
        cv.text(x + pad, yy + 8 * u, note, (34 if lay.tall else 28) * u, 700, "accent", ca, anchor="lt",
                max_w=w - 2 * pad)
        yy += 60 * u
    if spark is not None and len(spark) > 2:
        sy = yy + 40 * u
        sh = top + cdy + ch - pad - sy
        if sh > 60 * u:
            cv.text(x + w - pad, sy - 12 * u, spark_label, 21 * u, 600, "ink3", ca, anchor="rb")
            sparkline(cv, (x + pad, sy, w - 2 * pad, sh), spark, "accent", ca, prog(t, start + 0.4, 1.6, ease_out),
                      width=5 * u)
