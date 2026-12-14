"""Text rendering: Pillow/FreeType rasterises glyphs (variable-font weights,
OpenType features like tabular numbers), cairo composites them as A8 masks so
colour and opacity can animate without re-rasterising."""
from __future__ import annotations

import glob
import math
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cairo
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

ASSET_FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
HAS_RAQM = features.check("raqm")


def _first(paths):
    for p in paths:
        for m in sorted(glob.glob(str(p))):
            if os.path.isfile(m):
                return m
    return None


def find_sans() -> str | None:
    return _first([
        ASSET_FONTS / "Inter*Variable*.ttf", ASSET_FONTS / "*.ttf",
        "/usr/share/fonts/**/InterVariable.ttf", "/usr/share/fonts/**/Inter*.ttf",
        "/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf",
        "/usr/share/fonts/**/DejaVuSans.ttf", "/usr/share/fonts/**/LiberationSans-Regular.ttf",
        "/Library/Fonts/Arial.ttf", "C:/Windows/Fonts/segoeui.ttf",
    ])


def find_mono() -> str | None:
    return _first([
        ASSET_FONTS / "mono" / "*.ttf",
        "/usr/share/fonts/Adwaita/AdwaitaMono-Regular.ttf",
        "/usr/share/fonts/**/DejaVuSansMono.ttf", "/usr/share/fonts/**/LiberationMono-Regular.ttf",
    ])


def _bold_sibling(path: str) -> str | None:
    p = Path(path)
    stem = p.stem
    for a, b in (("-Regular", "-Bold"), ("Regular", "Bold"), ("", "-Bold"), ("", "Bold")):
        cand = p.with_name((stem.replace(a, b) if a else stem + b) + p.suffix)
        if cand.exists() and cand != p:
            return str(cand)
    return None


class FontBook:
    """Resolves (size, weight) to a FreeType font. Variable fonts get their
    weight axis set; static families fall back to a Bold sibling file."""

    def __init__(self, sans: str | None = None, mono: str | None = None):
        self.sans = sans or find_sans()
        self.mono = mono or find_mono() or self.sans
        self.sans_bold = _bold_sibling(self.sans) if self.sans else None
        self.mono_bold = _bold_sibling(self.mono) if self.mono else None
        self._cache: dict = {}

    def font(self, size: int, weight: int = 400, mono: bool = False):
        key = (size, weight, mono)
        f = self._cache.get(key)
        if f is not None:
            return f
        path = self.mono if mono else self.sans
        if path is None:
            f = ImageFont.load_default(size)
        else:
            f = ImageFont.truetype(path, size)
            try:
                axes = f.get_variation_axes()
            except Exception:
                axes = None
            if axes:
                vals = []
                for ax in axes:
                    name = ax["name"].decode() if isinstance(ax["name"], bytes) else str(ax["name"])
                    lo, hi = ax["minimum"], ax["maximum"]
                    if name.lower().startswith("weight"):
                        vals.append(max(lo, min(hi, weight)))
                    elif name.lower().startswith("optical"):
                        vals.append(max(lo, min(hi, size * 0.75)))
                    else:
                        vals.append(ax["default"])
                f.set_variation_by_axes(vals)
            elif weight >= 600:
                bold = self.mono_bold if mono else self.sans_bold
                if bold:
                    f = ImageFont.truetype(bold, size)
        self._cache[key] = f
        return f


@dataclass
class Sprite:
    surface: cairo.ImageSurface
    buf: bytearray
    width: int        # bitmap width
    height: int
    origin_x: float   # pen origin inside the bitmap
    origin_y: float   # baseline inside the bitmap
    advance: float    # logical width
    ascent: int
    descent: int
    cap: float        # cap height


class TextRenderer:
    def __init__(self, fonts: FontBook):
        self.fonts = fonts
        self._sprites: dict = {}
        self._wrapfit: dict = {}
        self._caps: dict = {}

    def _features(self, tnum: bool):
        return ["tnum"] if (tnum and HAS_RAQM) else None

    def cap_height(self, size: int, weight: int, mono: bool = False) -> float:
        k = (size, weight, mono)
        if k not in self._caps:
            f = self.fonts.font(size, weight, mono)
            self._caps[k] = -f.getbbox("H", anchor="ls")[1]
        return self._caps[k]

    def measure(self, text: str, size: int, weight: int = 400, mono: bool = False, tnum: bool = False) -> float:
        f = self.fonts.font(size, weight, mono)
        return f.getlength(text, features=self._features(tnum))

    def sprite(self, text: str, size: int, weight: int = 400, mono: bool = False,
               tnum: bool = False, blur: float = 0) -> Sprite:
        key = (text, size, weight, mono, tnum, blur)
        sp = self._sprites.get(key)
        if sp is not None:
            return sp
        if len(self._sprites) > 4000:
            self._sprites.clear()
        f = self.fonts.font(size, weight, mono)
        feats = self._features(tnum)
        ascent, descent = f.getmetrics()
        x0, y0, x1, y1 = f.getbbox(text or " ", anchor="ls", features=feats)
        adv = f.getlength(text, features=feats)
        pad = 2 + int(math.ceil(blur * 3))
        left = min(0, x0)
        top = min(-ascent, y0)
        bottom = max(descent, y1)
        w = int(math.ceil(max(x1, adv) - left)) + 2 * pad
        h = int(math.ceil(bottom - top)) + 2 * pad
        ox, oy = pad - left, pad - top
        img = Image.new("L", (max(1, w), max(1, h)), 0)
        ImageDraw.Draw(img).text((ox, oy), text, font=f, fill=255, anchor="ls", features=feats)
        if blur:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_A8, img.width)
        buf = bytearray(stride * img.height)
        arr = np.frombuffer(buf, np.uint8).reshape(img.height, stride)
        arr[:, :img.width] = np.asarray(img)
        surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_A8, img.width, img.height, stride)
        sp = Sprite(surf, buf, img.width, img.height, ox, oy, adv, ascent, descent,
                    self.cap_height(size, weight, mono))
        self._sprites[key] = sp
        return sp

    def wrap(self, text: str, size: int, weight: int, max_w: float, mono: bool = False) -> list[str]:
        lines: list[str] = []
        for para in text.split("\n"):
            cur = ""
            for word in para.split():
                trial = f"{cur} {word}".strip()
                if cur and self.measure(trial, size, weight, mono) > max_w:
                    lines.append(cur)
                    cur = word
                else:
                    cur = trial
            lines.append(cur)
        return lines

    def wrap_fit(self, text: str, size: int, weight: int, max_w: float, max_lines: int,
                 min_scale: float = 0.7) -> tuple[int, list[str]]:
        """Shrink `size` (down to min_scale) until `text` wraps into max_lines; if it still does not,
        end the last kept line with an ellipsis instead of silently dropping words."""
        key = (text, size, weight, round(max_w, 1), max_lines, min_scale)
        hit = self._wrapfit.get(key)
        if hit:
            return hit
        size0, floor = size, max(12, int(size * min_scale))
        lines = self.wrap(text, size, weight, max_w)
        while len(lines) > max_lines and size > floor:
            size = max(floor, int(size * 0.94))
            lines = self.wrap(text, size, weight, max_w)
        if len(lines) > max_lines:  # shrinking does not save it: keep the full size and elide
            size = size0
            lines = self.wrap(text, size, weight, max_w)[:max_lines]
            lines[-1] = lines[-1].rstrip(" .,;:–-") + "…"
        self._wrapfit[key] = (size, lines)
        return size, lines

    def fit_size(self, text: str, size: int, weight: int, max_w: float, min_size: int = 12,
                 mono: bool = False, tnum: bool = False) -> int:
        """Largest size <= `size` at which a single line fits max_w."""
        while size > min_size and self.measure(text, size, weight, mono, tnum) > max_w:
            size = int(size * 0.94)
        return size


@lru_cache(maxsize=1)
def default_renderer() -> TextRenderer:
    return TextRenderer(FontBook())
