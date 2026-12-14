"""Animated chart primitives drawn in pixel space.

Mark specs follow the dataviz guidance scaled for 1080-px video (a phone shows
1080 px at ~390 pt, so the 2 px UI line becomes ~6 px): thin round lines,
rounded data-ends, surface gaps between adjacent fills, recessive grid,
text in text inks (never the series colour)."""
from __future__ import annotations

import math
from typing import Callable, Sequence

import cairo
import numpy as np

from .anim import ease_out, prog
from .canvas import Canvas


# -- scales ----------------------------------------------------------------------
def nice_ticks(vmin: float, vmax: float, n: int = 4, min_step: float = 0.0) -> list[float]:
    if not math.isfinite(vmin) or not math.isfinite(vmax):
        return [0.0]
    if vmax - vmin < 1e-9:
        vmax = vmin + 1
    raw = (vmax - vmin) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    step = max(min_step, next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw))
    lo = math.floor(vmin / step) * step
    hi = math.ceil(vmax / step) * step
    k = int(round((hi - lo) / step))
    return [lo + i * step for i in range(k + 1)]


def monotone(xs: np.ndarray, ys: np.ndarray, per: int = 10) -> tuple[np.ndarray, np.ndarray]:
    """Fritsch–Carlson monotone cubic: smooth curve without overshooting peaks."""
    n = len(xs)
    if n < 3:
        return xs, ys
    dx = np.diff(xs)
    d = np.diff(ys) / dx
    m = np.empty(n)
    m[0], m[-1] = d[0], d[-1]
    m[1:-1] = (d[:-1] + d[1:]) / 2
    for k in range(n - 1):
        if d[k] == 0:
            m[k] = m[k + 1] = 0
        else:
            a, b = m[k] / d[k], m[k + 1] / d[k]
            s = a * a + b * b
            if s > 9:
                tau = 3 / math.sqrt(s)
                m[k], m[k + 1] = tau * a * d[k], tau * b * d[k]
    t = np.linspace(0, 1, per, endpoint=False)
    h00, h10 = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t
    h01, h11 = -2 * t**3 + 3 * t**2, t**3 - t**2
    ox, oy = [], []
    for k in range(n - 1):
        ox.append(xs[k] + t * dx[k])
        oy.append(h00 * ys[k] + h10 * dx[k] * m[k] + h01 * ys[k + 1] + h11 * dx[k] * m[k + 1])
    ox.append([xs[-1]])
    oy.append([ys[-1]])
    return np.concatenate(ox), np.concatenate(oy)


# -- line chart ------------------------------------------------------------------------
class LineChart:
    """Progressive-draw line chart. series: [{values, color, label, width?, area?}]."""

    def __init__(self, cv: Canvas, box, series: list[dict], x_labels: Sequence[tuple[int, str]] = (),
                 y_fmt: Callable[[float], str] = lambda v: f"{v:.0f}", ymin=None, ymax=None,
                 gutter: float | None = None, ticks: int = 4, min_step: float = 1.0):
        self.cv, self.series = cv, series
        u = cv.u
        x, y, w, h = box
        allv = np.concatenate([np.asarray(s["values"], float) for s in series])
        allv = allv[np.isfinite(allv)]
        lo = float(allv.min()) if ymin is None else ymin
        hi = float(allv.max()) if ymax is None else ymax
        pad = (hi - lo) * 0.12 or 1
        self.ticks = nice_ticks(lo - pad * 0.5 if ymin is None else lo,
                                hi + pad * 0.5 if ymax is None else hi, ticks, min_step)
        self.lo, self.hi = self.ticks[0], self.ticks[-1]
        self.y_fmt = y_fmt
        gw = gutter if gutter is not None else max(cv.measure(y_fmt(v), 24 * u, 600) for v in self.ticks) + 22 * u
        self.px, self.py = x + gw, y + 12 * u
        self.pw, self.ph = w - gw - 8 * u, h - 12 * u - 56 * u
        self.n = max(len(s["values"]) for s in series)
        self.x_labels = x_labels

    def X(self, i: float) -> float:
        return self.px + self.pw * (i / max(1, self.n - 1))

    def Y(self, v: float) -> float:
        return self.py + self.ph * (1 - (v - self.lo) / (self.hi - self.lo))

    def draw_frame(self, a: float) -> None:
        cv, u = self.cv, self.cv.u
        for v in self.ticks:
            yy = self.Y(v)
            cv.line([(self.px, yy), (self.px + self.pw, yy)], "grid", 2 * u, a, cap=cairo.LINE_CAP_BUTT)
            cv.text(self.px - 18 * u, yy, self.y_fmt(v), 24 * u, 600, "ink2", a, anchor="rm", tnum=True)
        for i, lab in self.x_labels:
            xx = self.X(i)
            cv.line([(xx, self.py + self.ph), (xx, self.py + self.ph + 10 * u)], "axis", 2 * u, a)
            cv.text(xx, self.py + self.ph + 26 * u, lab, 23 * u, 600, "ink2", a, anchor="mt")

    def draw_series(self, a: float, progress: float, head: bool = True) -> list[tuple[float, float]]:
        """Draw every series up to `progress` (0..1). Returns head positions."""
        cv, u = self.cv, self.cv.u
        heads = []
        for k, s in enumerate(self.series):
            vals = np.asarray(s["values"], float)
            idx = np.arange(len(vals), dtype=float)
            ok = np.isfinite(vals)
            xs, ys = monotone(idx[ok], vals[ok])
            last = progress * (self.n - 1)
            keep = xs <= last
            if not keep.any() or progress <= 0.002:
                heads.append(None)
                continue
            px = [self.X(i) for i in xs[keep]]
            py = [self.Y(v) for v in ys[keep]]
            if xs[keep][-1] < last < xs[-1]:
                yi = float(np.interp(last, xs, ys))
                px.append(self.X(last))
                py.append(self.Y(yi))
            pts = list(zip(px, py))
            col = cv.col(s["color"])
            if s.get("area") and len(pts) > 1:
                c = cv.ctx
                c.move_to(pts[0][0], self.py + self.ph)
                for p in pts:
                    c.line_to(*p)
                c.line_to(pts[-1][0], self.py + self.ph)
                c.close_path()
                g = cairo.LinearGradient(0, self.py, 0, self.py + self.ph)
                g.add_color_stop_rgba(0, *col, 0.30 * a)
                g.add_color_stop_rgba(1, *col, 0.0)
                c.set_source(g)
                c.fill()
            cv.line(pts, col, s.get("width", 6 * u), a)
            heads.append(pts[-1])
            if head:
                hx, hy = pts[-1]
                cv.circle(hx, hy, 12 * u, fill="surface", alpha=a)
                cv.circle(hx, hy, 8.5 * u, fill=col, alpha=a)
        return heads

    def callout(self, i: int, v: float, text: str, a: float, color="ink", above: bool = True) -> None:
        cv, u = self.cv, self.cv.u
        x, y = self.X(i), self.Y(v)
        w = cv.measure(text, 26 * u, 750) + 32 * u
        h = 50 * u
        bx = min(max(x - w / 2, self.px), self.px + self.pw - w)
        by = y - h - 24 * u if above else y + 24 * u
        by = max(by, self.py - 8 * u)
        cv.line([(x, y + (-14 if above else 14) * u), (x, by + (h if above else 0))], "ink2", 2 * u, a * 0.8)
        cv.rrect(bx, by, w, h, h / 2, fill="surface", alpha=a, stroke="ink", lw=2 * u, stroke_alpha=0.25)
        cv.text(bx + w / 2, by + h / 2, text, 26 * u, 750, color, a, anchor="mm", tnum=True)


def end_labels(cv: Canvas, heads: list, labels: list[str], x: float, a: float, size: float,
               min_gap: float, top: float, bottom: float) -> None:
    """Direct labels at line ends, pushed apart so they never collide."""
    items = sorted([(h[1], lab) for h, lab in zip(heads, labels) if h], key=lambda p: p[0])
    ys = [p[0] for p in items]
    for _ in range(50):
        moved = False
        for i in range(1, len(ys)):
            if ys[i] - ys[i - 1] < min_gap:
                d = (min_gap - (ys[i] - ys[i - 1])) / 2
                ys[i - 1] -= d
                ys[i] += d
                moved = True
        ys = [min(max(v, top), bottom) for v in ys]
        if not moved:
            break
    for (y0, lab), y in zip(items, ys):
        cv.text(x, y, lab, size, 700, "ink", a, anchor="lm", tnum=True)


# -- horizontal bars -----------------------------------------------------------------
def hbar_chart(cv: Canvas, box, items: list[dict], t: float, a: float, start: float = 0.0,
               stagger: float = 0.1, dur: float = 0.9, vmin: float | None = None,
               vmax: float | None = None) -> None:
    """items: [{label, sub?, value, text, color, emph?}] drawn top to bottom.
    Bars grow from a zero baseline; negative values extend left of it."""
    u = cv.u
    x, y, w, h = box
    n = len(items)
    vals = [it["value"] for it in items]
    lo = min(0.0, min(vals)) if vmin is None else vmin
    hi = max(0.0, max(vals)) if vmax is None else vmax
    label_w = 0.0
    row = h / n
    bar_h = min(46 * u, row * 0.42)
    value_room = max(cv.measure(it["text"], 30 * u, 760, tnum=True) for it in items) + 24 * u
    span_w = w - value_room * (2 if lo < 0 else 1)
    x_left = x + (value_room if lo < 0 else 0)
    zero = x_left + span_w * (0 - lo) / (hi - lo or 1)
    for i, it in enumerate(items):
        p = prog(t, start + i * stagger, dur, ease_out)
        ea = a * min(1.0, p * 3)
        ry = y + i * row
        lab_y = ry + row * 0.08
        cv.text(x + label_w, lab_y, it["label"], 30 * u, 700, "ink", ea, anchor="lt")
        if it.get("sub"):
            lw = cv.measure(it["label"], 30 * u, 700)
            cv.text(x + lw + 14 * u, lab_y, it["sub"], 24 * u, 550, "ink2", ea, anchor="lt")
        by = lab_y + 40 * u
        v = it["value"] * p
        x_end = x_left + span_w * (v - lo) / (hi - lo or 1)
        bx, bw = (zero, x_end - zero) if v >= 0 else (x_end, zero - x_end)
        cv.rrect(x_left, by, span_w, bar_h, 8 * u, fill="ink", alpha=ea * 0.06)
        if bw > 1:
            cv.rrect(bx, by, bw, bar_h, min(8 * u, bw / 2), fill=it["color"], alpha=ea)
        tx = (x_end + 16 * u) if v >= 0 else (x_end - 16 * u)
        cv.text(tx, by + bar_h / 2, it["text"], 30 * u, 760, "ink", ea, anchor="lm" if v >= 0 else "rm", tnum=True)
    if lo < 0:
        cv.line([(zero, y), (zero, y + h)], "axis", 2 * u, a)


# -- vertical columns ------------------------------------------------------------------
def column_chart(cv: Canvas, box, items: list[dict], t: float, a: float, start: float = 0.0,
                 stagger: float = 0.08, dur: float = 0.8, vmax: float | None = None) -> None:
    """items: [{label, value, text, color}] — value labels above, category labels below."""
    u = cv.u
    x, y, w, h = box
    n = len(items)
    hi = vmax or max(it["value"] for it in items) or 1
    gap = 2 * u + w * 0.03
    cw = (w - gap * (n - 1)) / n
    base = y + h - 46 * u
    top = y + 50 * u
    for i, it in enumerate(items):
        p = prog(t, start + i * stagger, dur, ease_out)
        ea = a * min(1.0, p * 3)
        cx = x + i * (cw + gap)
        bh = (base - top) * (it["value"] / hi) * p
        if bh > 0.5:
            r = min(8 * u, cw / 2, bh)
            c = cv.ctx
            c.new_path()
            c.move_to(cx, base)
            c.line_to(cx, base - bh + r)
            c.arc(cx + r, base - bh + r, r, math.pi, 1.5 * math.pi)
            c.arc(cx + cw - r, base - bh + r, r, 1.5 * math.pi, 2 * math.pi)
            c.line_to(cx + cw, base)
            c.close_path()
            cv.set(it["color"], ea)
            c.fill()
        cv.text(cx + cw / 2, base - bh - 14 * u, it["text"], 26 * u, 760, "ink", ea, anchor="mb", tnum=True)
        cv.text(cx + cw / 2, base + 16 * u, it["label"], 23 * u, 650, "ink2", a, anchor="mt", max_w=cw + gap)
    cv.line([(x, base), (x + w, base)], "axis", 2 * u, a)


# -- donut ---------------------------------------------------------------------------------
def donut(cv: Canvas, cx: float, cy: float, r: float, thick: float, parts: list[tuple[float, object]],
          progress: float, a: float, gap_px: float = 4.0) -> None:
    total = sum(v for v, _ in parts) or 1
    c = cv.ctx
    ang = -math.pi / 2
    sweep_total = 2 * math.pi * progress
    drawn = 0.0
    gap = gap_px / r
    for v, col in parts:
        sw = 2 * math.pi * v / total
        s = min(sw, max(0.0, sweep_total - drawn))
        if s > gap:
            c.new_path()
            c.arc(cx, cy, r, ang + gap / 2, ang + s - gap / 2)
            c.set_line_width(thick)
            c.set_line_cap(cairo.LINE_CAP_BUTT)
            cv.set(col, a)
            c.stroke()
        ang += sw
        drawn += sw
    c.new_path()


# -- colour bar --------------------------------------------------------------------------------
def colorbar(cv: Canvas, x: float, y: float, w: float, h: float, palette, a: float,
             ticks: list[float] | None = None, fmt=lambda v: f"{v:g}", unit: str = "") -> None:
    u = cv.u
    lo, hi = palette.vmin, palette.vmax
    xs = np.linspace(lo, hi, 256)
    rgba = palette.rgba(xs)
    c = cv.ctx
    g = cairo.LinearGradient(x, 0, x + w, 0)
    for k in range(0, 256, 8):
        r, gg, b, al = rgba[k] / 255.0
        g.add_color_stop_rgba(k / 255, r, gg, b, max(al, 0.15) * a)
    cv.rrect_path(x, y, w, h, h / 2)
    c.set_source(g)
    c.fill()
    cv.rrect(x, y, w, h, h / 2, stroke="ink", lw=1.5 * u, stroke_alpha=0.18, alpha=a)
    for v in ticks or nice_ticks(lo, hi, 4):
        if lo <= v <= hi:
            tx = x + w * (v - lo) / (hi - lo)
            cv.text(tx, y + h + 12 * u, fmt(v), 22 * u, 600, "ink2", a, anchor="mt", tnum=True)
    if unit:
        cv.text(x + w, y - 10 * u, unit, 22 * u, 650, "ink2", a, anchor="rb")
