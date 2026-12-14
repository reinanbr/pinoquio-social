"""Finance chart primitives: change pills, sparklines, candlesticks, a price
chart with a period-reference baseline, and a pure-function bar-chart race.

Gain/loss colour is never the only cue: every change carries a ▲/▼ glyph (drawn
as a vector, no font dependency) and a +/− sign; values stay in text inks."""
from __future__ import annotations

import math
from typing import Callable, Sequence

import cairo
import numpy as np

from .anim import ease_in_out, ease_out, prog
from .canvas import Canvas
from .charts import monotone, nice_ticks
from ..util import pct


def delta_key(v: float, eps: float = 0.005) -> str:
    return "up" if v > eps else "down" if v < -eps else "flat"


def triangle(cv: Canvas, x: float, y: float, s: float, direction: str, color, a: float) -> None:
    """Filled ▲ / ▼ centred on (x, y) with side ~s; 'flat' draws a short bar."""
    c = cv.ctx
    if direction == "flat":
        cv.rrect(x - s * 0.45, y - s * 0.12, s * 0.9, s * 0.24, s * 0.12, fill=color, alpha=a)
        return
    h = s * 0.82
    k = -1 if direction == "up" else 1
    c.new_path()
    c.move_to(x, y + k * h / 2)
    c.line_to(x - s / 2, y - k * h / 2)
    c.line_to(x + s / 2, y - k * h / 2)
    c.close_path()
    cv.set(color, a)
    c.fill()


def change_pill(cv: Canvas, x: float, y: float, value: float, size: float, a: float = 1.0,
                anchor: str = "l", decimals: int = 2, suffix: str = "", solid: bool = False,
                text: str | None = None) -> tuple[float, float]:
    """[▲ +1.23%] pill; (x, y) is the left/centre/right edge at the vertical middle. Returns (w, h)."""
    u = cv.u
    k = delta_key(value)
    label = text if text is not None else pct(value, decimals) + suffix
    tri = size * 0.62
    pad = size * 0.55
    tw = cv.measure(label, size, 760, tnum=True)
    w = pad + tri + size * 0.38 + tw + pad
    h = size * 1.6
    x0 = x - w / 2 if anchor == "m" else x - w if anchor == "r" else x
    cv.rrect(x0, y - h / 2, w, h, h / 2, fill=k, alpha=a * (1.0 if solid else 0.20))
    triangle(cv, x0 + pad + tri / 2, y, tri, k, "ink" if solid else k, a)
    cv.text(x0 + pad + tri + size * 0.38, y, label, size, 760, "ink", a, anchor="lm", tnum=True)
    return w, h


def sparkline(cv: Canvas, box, values, color, a: float, progress: float = 1.0, area: bool = True,
              width: float | None = None, ref: float | None = None, dot: bool = True,
              lo: float | None = None, hi: float | None = None) -> tuple[float, float] | None:
    """Minimal line in `box`; `ref` draws a dotted reference level (e.g. the period's open)."""
    u = cv.u
    x, y, w, h = box
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if len(v) < 2 or progress <= 0.002:
        return None
    lo = float(v.min()) if lo is None else lo
    hi = float(v.max()) if hi is None else hi
    if ref is not None:
        lo, hi = min(lo, ref), max(hi, ref)
    span = (hi - lo) or 1.0
    n = len(v)
    X = lambda i: x + w * i / (n - 1)
    Y = lambda val: y + h * (1 - (val - lo) / span)
    m = max(1, int(round(progress * (n - 1))))
    frac = progress * (n - 1) - (m - 1)
    pts = [(X(i), Y(v[i])) for i in range(m)]
    if m < n:
        j = min(n - 1, m)
        f = min(1.0, max(0.0, frac))
        pts.append((X(m - 1 + f), Y(v[m - 1] + (v[j] - v[m - 1]) * f)))
    col = cv.col(color)
    if ref is not None:
        cv.line([(x, Y(ref)), (x + w, Y(ref))], "ink2", 2 * u, a * 0.45, dash=[3 * u, 7 * u])
    if area:
        c = cv.ctx
        c.move_to(pts[0][0], y + h)
        for p in pts:
            c.line_to(*p)
        c.line_to(pts[-1][0], y + h)
        c.close_path()
        g = cairo.LinearGradient(0, y, 0, y + h)
        g.add_color_stop_rgba(0, *col, 0.26 * a)
        g.add_color_stop_rgba(1, *col, 0.0)
        c.set_source(g)
        c.fill()
    cv.line(pts, col, width or 4.5 * u, a)
    if dot:
        cv.circle(*pts[-1], (width or 4.5 * u) * 1.9, fill="surface", alpha=a)
        cv.circle(*pts[-1], (width or 4.5 * u) * 1.25, fill=col, alpha=a)
    return pts[-1]


class PriceChart:
    """Close-price line (area to the period's starting level) with nice y ticks,
    month/year x labels and an animated draw. Colour = sign of the period change."""

    def __init__(self, cv: Canvas, box, dates, values, fmt: Callable[[float], str], color,
                 ref: float | None = None, x_label_fmt: str | None = None, ticks: int = 4):
        self.cv, self.dates = cv, list(dates)
        self.v = np.asarray(values, float)
        self.fmt, self.color = fmt, color
        self.ref = float(self.v[0]) if ref is None else ref
        u = cv.u
        x, y, w, h = box
        lo, hi = float(np.nanmin(self.v)), float(np.nanmax(self.v))
        lo, hi = min(lo, self.ref), max(hi, self.ref)
        pad = (hi - lo) * 0.08 or abs(hi) * 0.01 or 1
        self.ticks = nice_ticks(lo - pad, hi + pad, ticks)
        self.lo, self.hi = self.ticks[0], self.ticks[-1]
        gw = max(cv.measure(fmt(t), 24 * u, 600, tnum=True) for t in self.ticks) + 20 * u
        self.px, self.py = x, y + 10 * u
        self.pw, self.ph = w - gw, h - 10 * u - 50 * u
        self.gx = x + w - gw + 16 * u   # y labels on the right (finance convention)
        self.n = len(self.v)
        span = (self.dates[-1] - self.dates[0]).days
        self.xfmt = x_label_fmt or ("%b %d" if span <= 75 else "%b" if span <= 400 else "%Y")

    def X(self, i: float) -> float:
        return self.px + self.pw * i / max(1, self.n - 1)

    def Y(self, v: float) -> float:
        return self.py + self.ph * (1 - (v - self.lo) / ((self.hi - self.lo) or 1))

    def x_ticks(self, k: int = 4) -> list[int]:
        idx, last = [], None
        key = {"%Y": lambda d: d.year, "%b": lambda d: (d.year, d.month)}.get(self.xfmt)
        if key:
            for i, d in enumerate(self.dates):
                kk = key(d)
                if kk != last:
                    if last is not None:
                        idx.append(i)
                    last = kk
            step = max(1, math.ceil(len(idx) / k))
            return idx[::step]
        return [int(round(j * (self.n - 1) / k)) for j in range(1, k)]

    def draw_frame(self, a: float) -> None:
        cv, u = self.cv, self.cv.u
        for t in self.ticks:
            yy = self.Y(t)
            cv.line([(self.px, yy), (self.px + self.pw, yy)], "grid", 2 * u, a, cap=cairo.LINE_CAP_BUTT)
            cv.text(self.gx, yy, self.fmt(t), 24 * u, 600, "ink2", a, anchor="lm", tnum=True)
        for i in self.x_ticks():
            xx = self.X(i)
            cv.line([(xx, self.py + self.ph), (xx, self.py + self.ph + 10 * u)], "axis", 2 * u, a)
            cv.text(xx, self.py + self.ph + 24 * u, self.dates[i].strftime(self.xfmt), 23 * u, 600, "ink2", a,
                    anchor="mt")

    def draw_line(self, a: float, progress: float) -> tuple[float, float, float] | None:
        """Returns (x, y, value) of the moving head."""
        cv, u = self.cv, self.cv.u
        if progress <= 0.002:
            return None
        last = progress * (self.n - 1)
        m = int(math.floor(last))
        idx = list(range(m + 1))
        pts = [(self.X(i), self.Y(self.v[i])) for i in idx]
        hv = float(self.v[m])
        if m < self.n - 1:
            f = last - m
            hv = float(self.v[m] + (self.v[m + 1] - self.v[m]) * f)
            pts.append((self.X(last), self.Y(hv)))
        if len(pts) < 2:
            return None
        col = cv.col(self.color)
        yr = self.Y(self.ref)
        cv.line([(self.px, yr), (self.px + self.pw, yr)], "ink2", 2 * u, a * 0.5, dash=[4 * u, 8 * u])
        c = cv.ctx
        c.move_to(pts[0][0], yr)
        for p in pts:
            c.line_to(*p)
        c.line_to(pts[-1][0], yr)
        c.close_path()
        top, bot = self.py, self.py + self.ph
        g = cairo.LinearGradient(0, top, 0, bot)
        up = self.v[-1] >= self.ref
        g.add_color_stop_rgba(0, *col, (0.30 if up else 0.0) * a)
        g.add_color_stop_rgba((yr - top) / ((bot - top) or 1), *col, 0.04 * a)
        g.add_color_stop_rgba(1, *col, (0.0 if up else 0.30) * a)
        c.set_source(g)
        c.fill()
        cv.line(pts, col, 5 * u, a)
        hx, hy = pts[-1]
        cv.circle(hx, hy, 13 * u, fill="surface", alpha=a)
        cv.circle(hx, hy, 9 * u, fill=col, alpha=a)
        return hx, hy, hv

    def marker(self, i: int, label: str, a: float, above: bool = True) -> None:
        cv, u = self.cv, self.cv.u
        x, y = self.X(i), self.Y(self.v[i])
        size = 24 * u
        w = cv.measure(label, size, 720, tnum=True) + 28 * u
        h = 44 * u
        bx = min(max(x - w / 2, self.px), self.px + self.pw - w)
        by = y - h - 22 * u if above else y + 22 * u
        by = min(max(by, self.py - 6 * u), self.py + self.ph - h)
        cv.circle(x, y, 8 * u, fill="surface", alpha=a, stroke="ink", lw=3 * u)
        cv.rrect(bx, by, w, h, h / 2, fill="surface", alpha=a, stroke="ink", lw=2 * u, stroke_alpha=0.28)
        cv.text(bx + w / 2, by + h / 2, label, size, 720, "ink", a, anchor="mm", tnum=True)


def candles(cv: Canvas, box, o, h, l, c, fmt: Callable[[float], str], a: float, progress: float,
            dates=None, ticks: int = 4) -> None:
    """OHLC candlesticks that pop in left to right. Body colour = close vs open."""
    u = cv.u
    x, y, w, hh = box
    o, h, l, c = (np.asarray(z, float) for z in (o, h, l, c))
    n = len(c)
    lo, hi = float(np.nanmin(l)), float(np.nanmax(h))
    pad = (hi - lo) * 0.06 or 1
    tk = nice_ticks(lo - pad, hi + pad, ticks)
    lo, hi = tk[0], tk[-1]
    gw = max(cv.measure(fmt(t), 23 * u, 600, tnum=True) for t in tk) + 18 * u
    pw = w - gw
    ph = hh - 44 * u
    Y = lambda v: y + ph * (1 - (v - lo) / ((hi - lo) or 1))
    for t in tk:
        yy = Y(t)
        cv.line([(x, yy), (x + pw, yy)], "grid", 2 * u, a, cap=cairo.LINE_CAP_BUTT)
        cv.text(x + pw + 14 * u, yy, fmt(t), 23 * u, 600, "ink2", a, anchor="lm", tnum=True)
    slot = pw / n
    bw = max(3 * u, slot * 0.62)
    for i in range(n):
        p = prog(progress * (n + 6), i, 6, ease_out)
        if p <= 0:
            continue
        cx = x + slot * (i + 0.5)
        key = "up" if c[i] >= o[i] else "down"
        mid = (o[i] + c[i]) / 2
        sc = lambda v: mid + (v - mid) * p
        cv.line([(cx, Y(sc(h[i]))), (cx, Y(sc(l[i])))], key, max(2 * u, bw * 0.16), a * min(1, p * 2),
                cap=cairo.LINE_CAP_BUTT)
        top, bot = Y(sc(max(o[i], c[i]))), Y(sc(min(o[i], c[i])))
        cv.rrect(cx - bw / 2, top, bw, max(2 * u, bot - top), min(3 * u, bw / 4), fill=key, alpha=a * min(1, p * 2))
    if dates is not None:
        for j in range(0, n, max(1, n // 4)):
            cv.text(x + slot * (j + 0.5), y + ph + 18 * u, dates[j].strftime("%b %d"), 22 * u, 600, "ink2", a,
                    anchor="mt")


# -- bar chart race ------------------------------------------------------------------
class BarRace:
    """Pure-function bar race. data: {key: {year: value}}; frame(t_year) draws the
    top-n at a fractional year with smoothly sliding ranks."""

    def __init__(self, data: dict[str, dict[int, float]], years: Sequence[int], n: int = 10):
        self.keys = list(data)
        self.years = list(years)
        Y = np.array(self.years, float)
        M = np.full((len(self.keys), len(Y)), np.nan)
        for i, k in enumerate(self.keys):
            for j, yr in enumerate(self.years):
                v = data[k].get(yr)
                if v is not None:
                    M[i, j] = v
        # fill gaps inside a country's record linearly, leave leading gaps as NaN (not yet reported)
        for i in range(len(self.keys)):
            ok = np.isfinite(M[i])
            if ok.sum() >= 2:
                first = np.argmax(ok)
                M[i, first:] = np.interp(Y[first:], Y[ok], M[i, ok])
        self.M, self.Y, self.n = M, Y, n

    def values_at(self, yf: float) -> np.ndarray:
        j = np.clip(np.searchsorted(self.Y, yf) - 1, 0, len(self.Y) - 2)
        f = np.clip((yf - self.Y[j]) / (self.Y[j + 1] - self.Y[j]), 0, 1)
        a, b = self.M[:, j], self.M[:, j + 1]
        v = a + (b - a) * f
        v = np.where(np.isfinite(a) & ~np.isfinite(b), a, v)
        return np.where(np.isfinite(v), v, -np.inf)

    def ranks_at(self, yf: float) -> np.ndarray:
        v = self.values_at(yf)
        order = np.argsort(-v, kind="stable")
        r = np.empty(len(v))
        r[order] = np.arange(len(v))
        return r

    def smooth_ranks(self, yf: float, window: float = 0.35, k: int = 7) -> np.ndarray:
        acc = np.zeros(len(self.keys))
        for s in np.linspace(yf - window, yf, k):
            acc += np.minimum(self.ranks_at(max(self.Y[0], s)), self.n + 1)
        return acc / k

    def draw(self, cv: Canvas, box, yf: float, a: float, colors: dict, labels: dict, fmt,
             max_override: float | None = None) -> list[str]:
        u = cv.u
        x, y, w, h = box
        v = self.values_at(yf)
        rk = self.smooth_ranks(yf)
        vis = [i for i in range(len(self.keys)) if rk[i] < self.n + 0.5 and np.isfinite(v[i]) and v[i] > -np.inf]
        vmax = max_override or max(v[i] for i in vis) if vis else 1
        row = h / self.n
        bar_h = row * 0.72
        label_w = 0
        top_keys = []
        cv.ctx.save()
        cv.ctx.rectangle(x - 4 * u, y - 4 * u, w + 8 * u, h + 4 * u)
        cv.ctx.clip()
        for i in sorted(vis, key=lambda i: rk[i]):
            r = rk[i]
            alpha = a * float(np.clip(self.n + 0.5 - r, 0, 1))
            if alpha <= 0.01:
                continue
            by = y + r * row + (row - bar_h) / 2
            bw = max(4 * u, (w * 0.80) * v[i] / vmax)
            cv.rrect(x + label_w, by, bw, bar_h, min(8 * u, bar_h / 2), fill=colors[self.keys[i]], alpha=alpha)
            name = labels[self.keys[i]]
            size = min(30 * u, bar_h * 0.46)
            nw = cv.measure(name, size, 760)
            if nw + 28 * u < bw:
                cv.text(x + label_w + bw - 16 * u, by + bar_h / 2, name, size, 760, "#ffffff", alpha, anchor="rm",
                        shadow=0.35)
                cv.text(x + label_w + bw + 14 * u, by + bar_h / 2, fmt(v[i]), size, 700, "ink", alpha,
                        anchor="lm", tnum=True)
            else:
                cv.text(x + label_w + bw + 14 * u, by + bar_h / 2, f"{name}  {fmt(v[i])}", size, 700, "ink", alpha,
                        anchor="lm", tnum=True)
            top_keys.append(self.keys[i])
        cv.ctx.restore()
        return top_keys
