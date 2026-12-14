"""Pixel-space drawing surface (cairo ARGB32) with text, shapes and images.
Frames come out as BGRA bytes that ffmpeg consumes directly."""
from __future__ import annotations

import io
import math

import cairo
import numpy as np
from PIL import Image

from .text import TextRenderer
from .theme import Theme, rgb

Color = tuple  # (r, g, b) floats


def _col(theme: Theme, c) -> Color:
    if c is None:
        return theme.c("ink")
    if isinstance(c, str):
        return rgb(c) if c.startswith("#") else theme.c(c)
    return c


def pil_to_surface(im: Image.Image) -> cairo.ImageSurface:
    im = im.convert("RGBA")
    a = np.asarray(im).astype(np.uint16)
    alpha = a[..., 3:4]
    prem = (a[..., :3] * alpha + 127) // 255
    bgra = np.empty((im.height, im.width, 4), np.uint8)
    bgra[..., 0] = prem[..., 2]
    bgra[..., 1] = prem[..., 1]
    bgra[..., 2] = prem[..., 0]
    bgra[..., 3] = alpha[..., 0]
    buf = bytearray(bgra.tobytes())
    s = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4)
    return s


def bytes_to_surface(data: bytes) -> cairo.ImageSurface:
    return pil_to_surface(Image.open(io.BytesIO(data)))


def rgba_array_to_surface(rgba: np.ndarray) -> cairo.ImageSurface:
    """(H, W, 4) uint8 straight-alpha RGBA -> premultiplied cairo surface."""
    return pil_to_surface(Image.fromarray(rgba, "RGBA"))


def _pattern(c: cairo.Context, th: Theme, W: int, H: int) -> None:
    """Desenho fixo do fundo de cada estilo (fica sob tudo; forte só nas bordas e no rodapé,
    que a interface dos apps cobre)."""
    u = min(W, H) / 1080.0
    p = th.pattern

    def stroke(cor, alpha, lw):
        c.set_source_rgba(*rgb(cor), alpha)
        c.set_line_width(lw * u)
        c.stroke()

    if p == "caderno":  # pauta azul + margem vermelha dupla
        y = 40 * u
        while y < H:
            c.move_to(0, y)
            c.line_to(W, y)
            y += 68 * u
        stroke(th.grid, 1.0, 2.2)
        for x in (52, 64):
            c.move_to(x * u, 0)
            c.line_to(x * u, H)
        stroke(th.hot, 0.35, 2)
    elif p == "giz":  # manchas de giz apagado + moldura de madeira
        rng = np.random.default_rng(7)
        for _ in range(10):
            cx, cy = rng.uniform(0, W), rng.uniform(0, H)
            for k in range(3):
                c.save()
                c.translate(cx, cy)
                c.rotate(rng.uniform(-0.4, 0.4))
                c.scale(rng.uniform(220, 420) * u * (1 - 0.25 * k), rng.uniform(60, 140) * u * (1 - 0.25 * k))
                c.arc(0, 0, 1, 0, 2 * math.pi)
                c.restore()
                c.set_source_rgba(*rgb(th.ink), 0.022)
                c.fill()
        c.rectangle(0, 0, W, H)
        stroke("#6b4a2b", 0.95, 28)
    elif p == "milimetrado":  # papel milimetrado: fina a cada 30 px, forte a cada 120 px
        for passo, alpha, lw in ((30, 0.30, 1.0), (120, 0.55, 2.0)):
            x = 0.0
            while x <= W:
                c.move_to(x, 0)
                c.line_to(x, H)
                x += passo * u
            y = 0.0
            while y <= H:
                c.move_to(0, y)
                c.line_to(W, y)
                y += passo * u
            stroke(th.grid, alpha, lw)
        c.rectangle(24 * u, 24 * u, W - 48 * u, H - 48 * u)
        stroke(th.ink2, 0.5, 2.2)
    elif p == "colunas":  # jornal: fio duplo no topo, fios de coluna laterais, texto fingido no rodapé
        c.move_to(36 * u, 30 * u)
        c.line_to(W - 36 * u, 30 * u)
        stroke(th.ink, 1, 5)
        c.move_to(36 * u, 44 * u)
        c.line_to(W - 36 * u, 44 * u)
        stroke(th.ink, 1, 1.4)
        for x in (36 * u, W - 36 * u):
            c.move_to(x, 60 * u)
            c.line_to(x, H - 60 * u)
        stroke(th.axis, 0.8, 1.4)
        if H / W > 1.4:
            larg = (W - 72 * u - 2 * 30 * u) / 3
            rng = np.random.default_rng(3)
            for col in range(3):
                x0 = 36 * u + col * (larg + 30 * u)
                y = H - 330 * u
                while y < H - 70 * u:
                    c.move_to(x0, y)
                    c.line_to(x0 + larg * rng.uniform(0.6, 1.0), y)
                    y += 30 * u
            stroke(th.grid, 0.9, 6)
    elif p == "topografia":  # curvas de nível de dois morros fora do quadro
        rng = np.random.default_rng(11)
        for cx, cy, n in ((0.05 * W, 1.02 * H, 13), (1.0 * W, -0.02 * H, 10)):
            f = rng.uniform(0, 2 * math.pi, 3)
            for k in range(1, n + 1):
                r0 = 62 * u * k
                for i in range(0, 361, 3):
                    a = math.radians(i)
                    r = r0 * (1 + 0.13 * math.sin(3 * a + f[0]) + 0.07 * math.sin(5 * a + f[1])
                              + 0.05 * math.sin(2 * a + f[2]))
                    (c.move_to if i == 0 else c.line_to)(cx + r * math.cos(a), cy + r * math.sin(a))
                c.close_path()
        stroke(th.grid, 1.0, 2.4)


class Canvas:
    def __init__(self, width: int, height: int, theme: Theme, text: TextRenderer):
        self.W, self.H = width, height
        self.theme = theme
        self.tr = text
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        self.ctx = cairo.Context(self.surface)
        self.u = min(width, height) / 1080.0
        self.bg = self._make_background()

    # -- frame lifecycle -------------------------------------------------------
    def _make_background(self) -> cairo.ImageSurface:
        th = self.theme
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W, self.H)
        c = cairo.Context(s)
        g = cairo.LinearGradient(0, 0, 0, self.H)
        g.add_color_stop_rgb(0, *th.c("bg_top"))
        g.add_color_stop_rgb(1, *th.c("bg_bottom"))
        c.set_source(g)
        c.paint()
        r = max(self.W, self.H) * 0.75
        rg = cairo.RadialGradient(self.W * 0.1, self.H * 0.05, 0, self.W * 0.1, self.H * 0.05, r)
        gr = th.c("glow")
        halo = th.glow_alpha if th.dark else min(th.glow_alpha, 0.07)
        if halo > 0:
            rg.add_color_stop_rgba(0, *gr, halo)
            rg.add_color_stop_rgba(1, *gr, 0)
            c.set_source(rg)
            c.paint()
        _pattern(c, th, self.W, self.H)
        # faint static grain to avoid gradient banding after H.264
        s.flush()
        arr = np.ndarray((self.H, self.W, 4), np.uint8, buffer=s.get_data())
        noise = np.random.default_rng(7).integers(-3, 4, (self.H, self.W, 1), dtype=np.int16)
        arr[..., :3] = np.clip(arr[..., :3].astype(np.int16) + noise, 0, 255).astype(np.uint8)
        s.mark_dirty()
        return s

    def begin(self) -> None:
        c = self.ctx
        c.identity_matrix()
        c.reset_clip()
        c.new_path()
        c.set_operator(cairo.OPERATOR_SOURCE)
        c.set_source_surface(self.bg, 0, 0)
        c.paint()
        c.set_operator(cairo.OPERATOR_OVER)

    def frame_bytes(self) -> bytes:
        self.surface.flush()
        return bytes(self.surface.get_data())

    def to_pil(self) -> Image.Image:
        self.surface.flush()
        a = np.ndarray((self.H, self.W, 4), np.uint8, buffer=self.surface.get_data())
        return Image.fromarray(a[..., [2, 1, 0]].copy(), "RGB")

    # -- colour helpers ----------------------------------------------------------
    def col(self, c) -> Color:
        return _col(self.theme, c)

    def set(self, c, alpha: float = 1.0) -> None:
        self.ctx.set_source_rgba(*self.col(c), alpha)

    # -- text ----------------------------------------------------------------------
    def text(self, x: float, y: float, s: str, size: float, weight: int = 600, color=None,
             alpha: float = 1.0, anchor: str = "ls", mono: bool = False, tnum: bool = False,
             shadow: float = 0.0, max_w: float | None = None) -> tuple[float, float, float, float]:
        """Anchor: horizontal l|m|r + vertical t (cap top) | m (cap middle) | s (baseline) | b (descender).
        Returns the logical box (x, cap_top, width, cap_height)."""
        if not s or alpha <= 0.003:
            return (x, y, 0, 0)
        size = int(round(size))
        if max_w:
            size = self.tr.fit_size(s, size, weight, max_w, mono=mono, tnum=tnum)
        sp = self.tr.sprite(s, size, weight, mono, tnum)
        h, v = anchor[0], anchor[1]
        ox = x - (sp.advance / 2 if h == "m" else sp.advance if h == "r" else 0)
        base = {"t": y + sp.cap, "m": y + sp.cap / 2, "s": y, "b": y - sp.descent}[v]
        sx, sy = ox - sp.origin_x, base - sp.origin_y
        c = self.ctx
        if shadow > 0:
            sh = self.tr.sprite(s, size, weight, mono, tnum, blur=max(2.0, size * 0.06))
            c.set_source_rgba(0, 0, 0, alpha * shadow)
            c.mask_surface(sh.surface, ox - sh.origin_x, base - sh.origin_y + size * 0.04)
        c.set_source_rgba(*self.col(color), alpha)
        c.mask_surface(sp.surface, sx, sy)
        return (ox, base - sp.cap, sp.advance, sp.cap)

    def text_block(self, x: float, y: float, s: str, size: float, weight: int = 600, max_w: float = 800,
                   color=None, alpha: float = 1.0, line_h: float = 1.18, align: str = "l",
                   max_lines: int | None = None, shadow: float = 0.0, stagger=None) -> float:
        """Wrapped text with its first cap-top at y. Returns total height used.
        `stagger(i) -> (alpha_mult, dy)` animates line by line."""
        size = int(round(size))
        lines = self.tr.wrap(s, size, weight, max_w)
        if max_lines and len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(" .,;:") + "…"
        step = size * line_h
        for i, ln in enumerate(lines):
            am, dy = stagger(i) if stagger else (1.0, 0.0)
            ax = {"l": x, "m": x, "r": x}[align]
            self.text(ax, y + i * step + dy, ln, size, weight, color, alpha * am, anchor=align + "t", shadow=shadow)
        cap = self.tr.cap_height(size, weight)
        return (len(lines) - 1) * step + cap

    def block_height(self, s: str, size: float, weight: int, max_w: float, line_h: float = 1.18,
                     max_lines: int | None = None) -> float:
        size = int(round(size))
        n = len(self.tr.wrap(s, size, weight, max_w))
        if max_lines:
            n = min(n, max_lines)
        return (n - 1) * size * line_h + self.tr.cap_height(size, weight)

    def measure(self, s: str, size: float, weight: int = 600, mono: bool = False, tnum: bool = False) -> float:
        return self.tr.measure(s, int(round(size)), weight, mono, tnum)

    # -- shapes ----------------------------------------------------------------------
    def rrect_path(self, x, y, w, h, r) -> None:
        c = self.ctx
        r = max(0.0, min(r, w / 2, h / 2))
        c.new_sub_path()
        c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
        c.close_path()

    def rrect(self, x, y, w, h, r, fill=None, alpha: float = 1.0, stroke=None, lw: float = 2.0,
              stroke_alpha: float | None = None) -> None:
        if w <= 0 or h <= 0 or alpha <= 0:
            return
        c = self.ctx
        self.rrect_path(x, y, w, h, r)
        if fill is not None:
            self.set(fill, alpha)
            c.fill_preserve() if stroke is not None else c.fill()
        if stroke is not None:
            self.set(stroke, alpha * (stroke_alpha if stroke_alpha is not None else 1))
            c.set_line_width(lw)
            c.stroke()
        c.new_path()

    def card(self, x, y, w, h, alpha: float = 1.0, r: float | None = None) -> None:
        th = self.theme
        self.rrect(x, y, w, h, r if r is not None else 28 * self.u, fill="surface", alpha=0.92 * alpha,
                   stroke=th.stroke, lw=2 * self.u, stroke_alpha=th.stroke_alpha)

    def circle(self, x, y, r, fill=None, alpha: float = 1.0, stroke=None, lw: float = 2.0) -> None:
        if r <= 0 or alpha <= 0:
            return
        c = self.ctx
        c.new_sub_path()
        c.arc(x, y, r, 0, 2 * math.pi)
        if fill is not None:
            self.set(fill, alpha)
            c.fill_preserve() if stroke is not None else c.fill()
        if stroke is not None:
            self.set(stroke, alpha)
            c.set_line_width(lw)
            c.stroke()
        c.new_path()

    def line(self, pts, color=None, width: float = 3.0, alpha: float = 1.0, dash=None,
             cap=cairo.LINE_CAP_ROUND, join=cairo.LINE_JOIN_ROUND) -> None:
        if len(pts) < 2 or alpha <= 0:
            return
        c = self.ctx
        c.move_to(*pts[0])
        for p in pts[1:]:
            c.line_to(*p)
        self.set(color, alpha)
        c.set_line_width(width)
        c.set_line_cap(cap)
        c.set_line_join(join)
        c.set_dash(dash or [])
        c.stroke()
        c.set_dash([])

    def pill(self, x, y, s, size, fg="ink", bg="accent", alpha: float = 1.0, bg_alpha: float = 1.0,
             weight: int = 700, pad: float | None = None, anchor: str = "l") -> tuple[float, float]:
        """Small rounded label. Returns (width, height)."""
        pad = pad if pad is not None else size * 0.6
        w = self.measure(s, size, weight) + 2 * pad
        h = size * 1.55
        if anchor == "r":
            x -= w
        elif anchor == "m":
            x -= w / 2
        self.rrect(x, y, w, h, h / 2, fill=bg, alpha=alpha * bg_alpha)
        self.text(x + pad, y + h / 2, s, size, weight, fg, alpha, anchor="lm")
        return w, h

    # -- images ------------------------------------------------------------------------
    def image(self, surf: cairo.ImageSurface, x, y, w, h, alpha: float = 1.0, zoom: float = 1.0,
              focus=(0.5, 0.5), radius: float = 0.0, fit: str = "cover", filt=cairo.FILTER_GOOD) -> None:
        """Draw `surf` into the box with object-fit cover/contain, optional Ken Burns zoom."""
        if alpha <= 0:
            return
        iw, ih = surf.get_width(), surf.get_height()
        sc = (max if fit == "cover" else min)(w / iw, h / ih) * zoom
        dw, dh = iw * sc, ih * sc
        dx = x + (w - dw) * focus[0]
        dy = y + (h - dh) * focus[1]
        c = self.ctx
        c.save()
        if radius:
            self.rrect_path(x, y, w, h, radius)
        else:
            c.rectangle(x, y, w, h)
        c.clip()
        c.translate(dx, dy)
        c.scale(sc, sc)
        c.set_source_surface(surf, 0, 0)
        c.get_source().set_filter(filt)
        c.paint_with_alpha(alpha)
        c.restore()


def auto_levels(im: Image.Image, lo: float = 1.0, hi: float = 99.2, target: float = 0.32) -> Image.Image:
    """Percentile stretch + adaptive gamma for dim satellite reflectance composites (keeps alpha).
    The gamma lifts the median brightness to `target`, so snow or clouds don't keep the land dark."""
    im = im.convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    rgb_, alpha = a[..., :3], a[..., 3]
    valid = alpha > 0
    if valid.sum() < 100:
        return im
    px = rgb_[valid]
    l = np.percentile(px, lo)
    h = np.percentile(px, hi)
    if h - l < 8:
        return im
    out = np.clip((rgb_ - l) / (h - l), 0, 1)
    med = float(np.median(out[valid].mean(axis=1)))
    gamma = min(1.0, max(0.35, math.log(target) / math.log(max(med, 1e-3))))
    out = out ** gamma
    res = np.concatenate([out * 255, alpha[..., None]], axis=-1)
    return Image.fromarray((res + 0.5).astype(np.uint8), "RGBA")


def crop_frac(im: Image.Image, f: float) -> Image.Image:
    """Trim a fraction f of the width/height from every side (removes burned-in map furniture)."""
    dx, dy = int(im.width * f), int(im.height * f)
    return im.crop((dx, dy, im.width - dx, im.height - dy))


def fit_rect(iw: float, ih: float, x: float, y: float, w: float, h: float, mode: str = "contain"):
    """Rectangle (x, y, w, h) an iw x ih image occupies inside a box (contain or cover, centred)."""
    sc = (min if mode == "contain" else max)(w / iw, h / ih)
    dw, dh = iw * sc, ih * sc
    return x + (w - dw) / 2, y + (h - dh) / 2, dw, dh


class MercatorFrame:
    """Maps lon/lat to pixels for a Web Mercator image of `bbox` drawn at rect (x, y, w, h)."""

    def __init__(self, bbox, rect):
        self.w_, self.s_, self.e_, self.n_ = bbox
        self.x, self.y, self.w, self.h = rect
        self.ys, self.yn = self._my(self.s_), self._my(self.n_)

    @staticmethod
    def _my(lat):
        lat = max(-85.0, min(85.0, lat))
        return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        fx = (lon - self.w_) / (self.e_ - self.w_)
        fy = (self.yn - self._my(lat)) / (self.yn - self.ys)
        return self.x + fx * self.w, self.y + fy * self.h
