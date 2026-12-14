"""Easing and timing helpers. All animation is a pure function of time t."""
from __future__ import annotations

import math


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def ease_out(u: float) -> float:
    u = clamp(u)
    return 1 - (1 - u) ** 3


def ease_in_out(u: float) -> float:
    u = clamp(u)
    return 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2


def ease_out_back(u: float, s: float = 1.6) -> float:
    u = clamp(u)
    return 1 + (s + 1) * (u - 1) ** 3 + s * (u - 1) ** 2


def ease_out_expo(u: float) -> float:
    u = clamp(u)
    return 1.0 if u >= 1 else 1 - 2 ** (-10 * u)


def prog(t: float, start: float, dur: float, ease=ease_out) -> float:
    if dur <= 0:
        return 1.0 if t >= start else 0.0
    return ease((t - start) / dur)


def pulse(t: float, period: float = 1.6) -> float:
    """0..1 repeating pulse."""
    return (t % period) / period


def wobble(t: float, period: float = 3.0) -> float:
    return math.sin(2 * math.pi * t / period)
