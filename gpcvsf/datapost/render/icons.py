"""Vector weather-condition icons (no emoji font needed in the video)."""
from __future__ import annotations

import math

from .canvas import Canvas

SUN = "#ffc24b"
CLOUD = "#dfe5ef"
CLOUD_DARK = "#8d97a8"
RAIN = "#6aabf1"
BOLT = "#ffc24b"


def _sun(cv: Canvas, cx, cy, s, a, rot=0.0):
    c = cv.ctx
    r = s * 0.22
    for k in range(8):
        ang = rot + k * math.pi / 4
        cv.line([(cx + math.cos(ang) * r * 1.45, cy + math.sin(ang) * r * 1.45),
                 (cx + math.cos(ang) * r * 2.0, cy + math.sin(ang) * r * 2.0)], SUN, s * 0.06, a)
    cv.circle(cx, cy, r, fill=SUN, alpha=a)
    c.new_path()


def _cloud(cv: Canvas, cx, cy, s, a, color=CLOUD):
    c = cv.ctx
    w, h = s * 0.78, s * 0.30
    x0, y0 = cx - w / 2, cy - h / 2 + s * 0.08
    c.new_path()
    cv.rrect_path(x0, y0, w, h, h / 2)
    c.new_sub_path()
    c.arc(cx - s * 0.12, y0 + s * 0.02, s * 0.17, 0, 2 * math.pi)
    c.new_sub_path()
    c.arc(cx + s * 0.11, y0 - s * 0.02, s * 0.21, 0, 2 * math.pi)
    c.set_fill_rule(0)  # winding: union of the shapes
    cv.set(color, a)
    c.fill()


def _drops(cv: Canvas, cx, cy, s, a, n):
    for k in range(n):
        x = cx + (k - (n - 1) / 2) * s * 0.2
        y = cy + s * 0.34
        cv.line([(x + s * 0.04, y), (x - s * 0.04, y + s * 0.16)], RAIN, s * 0.06, a)


def _flakes(cv: Canvas, cx, cy, s, a):
    for k in range(3):
        x = cx + (k - 1) * s * 0.22
        y = cy + s * 0.40
        for j in range(3):
            ang = j * math.pi / 3
            dx, dy = math.cos(ang) * s * 0.07, math.sin(ang) * s * 0.07
            cv.line([(x - dx, y - dy), (x + dx, y + dy)], "#ffffff", s * 0.035, a)


def _bolt(cv: Canvas, cx, cy, s, a):
    c = cv.ctx
    pts = [(0.04, 0.18), (-0.10, 0.44), (0.0, 0.44), (-0.06, 0.66), (0.14, 0.36), (0.03, 0.36), (0.10, 0.18)]
    c.new_path()
    c.move_to(cx + pts[0][0] * s, cy + pts[0][1] * s)
    for px, py in pts[1:]:
        c.line_to(cx + px * s, cy + py * s)
    c.close_path()
    cv.set(BOLT, a)
    c.fill()


MOON = "#e8e3c9"


def _moon(cv: Canvas, cx, cy, s, a):
    c = cv.ctx
    r = s * 0.27
    c.save()
    c.new_path()
    c.arc(cx, cy, r, 0, 2 * math.pi)
    c.clip()
    c.new_path()
    c.arc(cx, cy, r, 0, 2 * math.pi)
    c.new_sub_path()
    c.arc(cx + r * 0.62, cy - r * 0.38, r * 0.86, 0, 2 * math.pi)
    c.set_fill_rule(1)  # even-odd: disc minus the offset disc = crescent
    cv.set(MOON, a)
    c.fill()
    c.restore()


def is_night(time_utc, lon: float) -> bool:
    """Rough day/night from local solar time (good enough to pick an icon)."""
    solar = (time_utc.hour + time_utc.minute / 60 + lon / 15) % 24
    return solar < 6 or solar >= 18.5


def weather_icon(cv: Canvas, code: str, cx: float, cy: float, s: float, a: float = 1.0, t: float = 0.0,
                 night: bool = False) -> None:
    rot = t * 0.4
    if code == "clear":
        _moon(cv, cx, cy, s * 1.1, a) if night else _sun(cv, cx, cy, s * 1.1, a, rot)
    elif code == "partly_cloudy":
        if night:
            _moon(cv, cx - s * 0.14, cy - s * 0.14, s * 0.9, a)
        else:
            _sun(cv, cx - s * 0.14, cy - s * 0.14, s * 0.85, a, rot)
        _cloud(cv, cx + s * 0.06, cy + s * 0.06, s * 0.9, a)
    elif code in ("cloudy",):
        _cloud(cv, cx, cy, s, a)
    elif code == "overcast":
        _cloud(cv, cx + s * 0.12, cy - s * 0.12, s * 0.8, a, CLOUD_DARK)
        _cloud(cv, cx - s * 0.04, cy + s * 0.04, s, a)
    elif code in ("light_rain", "rain", "heavy_rain"):
        _cloud(cv, cx, cy - s * 0.08, s, a)
        _drops(cv, cx, cy - s * 0.08, s, a, {"light_rain": 1, "rain": 2, "heavy_rain": 3}[code])
    elif code == "thunderstorm":
        _cloud(cv, cx, cy - s * 0.1, s, a, CLOUD_DARK)
        _bolt(cv, cx, cy - s * 0.1, s, a)
    elif code == "snow":
        _cloud(cv, cx, cy - s * 0.1, s, a)
        _flakes(cv, cx, cy - s * 0.1, s, a)
    elif code in ("freezing_rain", "ice_pellets"):
        _cloud(cv, cx, cy - s * 0.1, s, a)
        _drops(cv, cx - s * 0.1, cy - s * 0.1, s, a, 1)
        _flakes(cv, cx + s * 0.1, cy - s * 0.1, s * 0.8, a)
    else:
        _cloud(cv, cx, cy, s, a)
