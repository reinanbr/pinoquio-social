"""Reusable layout pieces: headline block, stat tiles, hero numbers, legends."""
from __future__ import annotations

from .anim import prog
from .canvas import Canvas
from .story import Layout, enter


def headline(cv: Canvas, lay: Layout, t: float, a: float, kicker: str, title: str,
             sub: str | None = None, y: float | None = None, size: float | None = None,
             max_lines: int = 3, start: float = 0.0, width: float | None = None) -> float:
    """Kicker + big title + optional subtitle. Returns the y below the block."""
    u = lay.u
    x = lay.x0
    y = lay.body[1] + 6 * u if y is None else y
    width = width or lay.w
    size = size or (84 * u if lay.tall else 64 * u)
    ka, kdy = enter(t, start, a, 0.35, 20 * u)
    if kicker:
        cv.rrect(x, y + kdy + 2 * u, 34 * u, 7 * u, 3.5 * u, fill="accent", alpha=ka)
        cv.text(x + 48 * u, y + kdy, kicker.upper(), 25 * u, 760, "accent", ka, anchor="lt")
        y += 56 * u
    fs, lines = cv.tr.wrap_fit(title, int(size), 820, width, max_lines)
    size = float(fs)
    step = size * 1.08
    for i, ln in enumerate(lines):
        la, ldy = enter(t, start + 0.08 + i * 0.07, a, 0.45, 34 * u)
        cv.text(x, y + i * step + ldy, ln, size, 820, "ink", la, anchor="lt")
    y += (len(lines) - 1) * step + cv.tr.cap_height(int(size), 820)
    if sub:
        sa, sdy = enter(t, start + 0.25, a, 0.45, 24 * u)
        y += 30 * u
        ssize = 34 * u if lay.tall else 30 * u
        h = cv.text_block(x, y + sdy, sub, ssize, 500, width, "ink2", sa, max_lines=3)
        y += h
    return y


def hero_value(cv: Canvas, x: float, y: float, value: str, unit: str, size: float, a: float,
               color="ink", unit_color="ink2", anchor: str = "l", weight: int = 850, sup: bool | None = None) -> float:
    """Big number with a smaller unit; y is the baseline. Units starting with '°'
    are set superscript (cap-top aligned), others sit on the baseline. Returns width."""
    sup = unit.startswith("°") if sup is None else sup
    usize = size * (0.38 if sup else 0.42)
    vw = cv.measure(value, size, weight, tnum=True)
    uw = cv.measure(unit, usize, 700) if unit else 0
    gap = size * (0.02 if sup else 0.06) if unit else 0
    total = vw + gap + uw
    x0 = x - total / 2 if anchor == "m" else x - total if anchor == "r" else x
    cv.text(x0, y, value, size, weight, color, a, anchor="ls", tnum=True)
    if unit:
        if sup:
            cap = cv.tr.cap_height(int(round(size)), weight)
            cv.text(x0 + vw + gap, y - cap, unit, usize, 700, unit_color, a, anchor="lt")
        else:
            cv.text(x0 + vw + gap, y, unit, usize, 650, unit_color, a, anchor="ls")
    return total


def stat_tile(cv: Canvas, x: float, y: float, w: float, h: float, label: str, value: str,
              unit: str = "", sub: str = "", a: float = 1.0, icon=None, value_size: float | None = None) -> None:
    u = cv.u
    cv.card(x, y, w, h, a)
    pad = 30 * u
    cv.text(x + pad, y + pad, label.upper(), 22 * u, 720, "ink2", a, anchor="lt", max_w=w - 2 * pad)
    vs = value_size or min(h * 0.40, 112 * u)
    vy = y + h * 0.68
    hero_value(cv, x + pad, vy, value, unit, vs, a)
    if sub:
        cv.text(x + pad, y + h - pad * 0.8, sub, 22 * u, 520, "ink3", a, anchor="lb", max_w=w - 2 * pad)
    if icon:
        icon(cv, x + w - pad - 26 * u, y + pad + 18 * u, 46 * u, a)


def legend(cv: Canvas, x: float, y: float, items: list[tuple[str, tuple]], size: float, a: float,
           max_w: float, line: bool = True) -> float:
    """Flowing legend row(s): swatch + label in secondary ink. Returns height."""
    u = cv.u
    cx, cy = x, y
    row_h = size * 1.7
    for label, color in items:
        w = 34 * u + 12 * u + cv.measure(label, size, 600) + 30 * u
        if cx + w > x + max_w and cx > x:
            cx, cy = x, cy + row_h
        if line:
            cv.line([(cx, cy + size * 0.55), (cx + 34 * u, cy + size * 0.55)], color, 7 * u, a)
        else:
            cv.rrect(cx + 6 * u, cy + size * 0.1, 22 * u, 22 * u, 5 * u, fill=color, alpha=a)
        cv.text(cx + 46 * u, cy + size * 0.55, label, size, 600, "ink2", a, anchor="lm")
        cx += w
    return cy - y + row_h


def count_text(value: float, t: float, start: float, dur: float, fmt) -> str:
    """Formatted count-up from 0 to value."""
    return fmt(value * prog(t, start, dur))
