"""Orthographic globe: gridded fields sampled per pixel (numpy), shaded, with
crisp vector coastlines and graticule on top (cairo)."""
from __future__ import annotations

import math

import cairo
import numpy as np

from ..world import brasil_polygons, coast_segments, land_mask_for
from .canvas import Canvas
from .palettes import LAND, OCEAN, FieldPalette
from .theme import rgb

D2R = math.pi / 180


HI_W = 960            # pre-baked lookup texture: 960 x 481 (0.375°), finer than a globe pixel
HI_H = HI_W // 2 + 1


class FieldTexture:
    """A field colourised on its own lat/lon grid (opaque RGB, float32)."""

    def __init__(self, lat: np.ndarray, lon: np.ndarray, rgb_grid: np.ndarray):
        self.lat, self.lon, self.rgb = lat, lon, rgb_grid
        self.dlat = float(lat[1] - lat[0])
        self.dlon = float(lon[1] - lon[0])
        self._hi: np.ndarray | None = None

    def hires(self) -> np.ndarray:
        """(HI_H * HI_W, 3) uint8: the field bilinearly resampled once, so each frame
        needs a single nearest-neighbour gather instead of four float gathers."""
        if self._hi is None:
            la = np.linspace(-90, 90, HI_H)
            lo = np.linspace(-180, 180, HI_W, endpoint=False)
            LA, LO = np.meshgrid(la, lo, indexing="ij")
            col = self.sample(LA.ravel(), LO.ravel())
            self._hi = (np.clip(col, 0, 1) * 255 + 0.5).astype(np.uint8)
        return self._hi

    @classmethod
    def from_values(cls, lat, lon, values: np.ndarray, pal: FieldPalette) -> "FieldTexture":
        rgba = pal.rgba(values).astype(np.float32) / 255.0
        col, al = rgba[..., :3], rgba[..., 3:4]
        if pal.base:
            land = land_mask_for(lat, lon)[..., None]
            base = np.where(land, np.array(rgb(LAND), np.float32), np.array(rgb(OCEAN), np.float32))
            col = base * (1 - al) + col * al
        else:
            col = col * al + np.array(rgb(OCEAN), np.float32) * (1 - al)
        tex = cls(lat, lon, col.astype(np.float32))
        tex.hires()  # bake now, before render workers fork, so each worker doesn't redo it
        return tex

    def sample(self, la: np.ndarray, lo: np.ndarray) -> np.ndarray:
        nlat, nlon = self.rgb.shape[:2]
        fi = np.clip((la - self.lat[0]) / self.dlat, 0, nlat - 1.000001)
        i0 = fi.astype(np.int32)
        wi = (fi - i0)[:, None]
        i1 = np.minimum(i0 + 1, nlat - 1)
        fj = ((lo - self.lon[0]) % 360.0) / self.dlon
        j0f = np.floor(fj)
        wj = (fj - j0f)[:, None]
        j0 = j0f.astype(np.int32) % nlon
        j1 = (j0 + 1) % nlon
        g = self.rgb
        top = g[i0, j0] * (1 - wj) + g[i0, j1] * wj
        bot = g[i1, j0] * (1 - wj) + g[i1, j1] * wj
        return top * (1 - wi) + bot * wi


class Globe:
    def __init__(self, diameter: float, scale: float = 0.62):
        self.n = max(64, int(diameter * scale))
        n = self.n
        c = (np.arange(n) + 0.5) / n * 2 - 1
        X, Y = np.meshgrid(c, -c)
        rho = np.sqrt(X * X + Y * Y)
        edge = 1.5 / (n / 2)
        self.inside = rho < 1 + edge
        self.x = X[self.inside]
        self.y = Y[self.inside]
        r = np.minimum(rho[self.inside], 1.0)
        self.rho = r
        self.c = np.arcsin(r)
        self.alpha = np.clip((1 - rho[self.inside]) / edge + 0.5, 0, 1).astype(np.float32)
        self.sin_c = np.sin(self.c)
        self.cos_c = np.cos(self.c)
        self.rr = np.where(self.rho == 0, 1, self.rho)
        z = np.sqrt(np.clip(1 - r * r, 0, 1))
        L = np.array([-0.45, 0.55, 0.70])
        L /= np.linalg.norm(L)
        lam = np.clip(self.x * L[0] + self.y * L[1] + z * L[2], 0, 1)
        self.shade = (0.62 + 0.45 * lam * (0.55 + 0.45 * z)).astype(np.float32)[:, None]
        segs = coast_segments()
        self.coast = [(s[:, 0] * D2R, s[:, 1] * D2R) for s in segs]
        grat = []
        for lo in range(-180, 180, 30):
            la = np.arange(-80, 81, 2.0)
            grat.append((np.full_like(la, lo) * D2R, la * D2R))
        for la in (-60, -30, 0, 30, 60):
            lo = np.arange(-180, 181, 2.0)
            grat.append((lo * D2R, np.full_like(lo, la) * D2R))
        self.grat = grat
        self._buf = np.zeros((n, n, 4), np.uint8)

    # -- projection --------------------------------------------------------------
    def inverse(self, lon0: float, lat0: float) -> tuple[np.ndarray, np.ndarray]:
        p0 = lat0 * D2R
        sc, cc, rr = self.sin_c, self.cos_c, self.rr
        with np.errstate(invalid="ignore", divide="ignore"):
            lat = np.arcsin(np.clip(cc * math.sin(p0) + self.y * sc * math.cos(p0) / rr, -1, 1))
            lon = lon0 * D2R + np.arctan2(self.x * sc, rr * math.cos(p0) * cc - self.y * math.sin(p0) * sc)
        return lat / D2R, ((lon / D2R + 180) % 360) - 180

    @staticmethod
    def forward(lon_r, lat_r, lon0: float, lat0: float):
        l0, p0 = lon0 * D2R, lat0 * D2R
        dl = lon_r - l0
        cosc = math.sin(p0) * np.sin(lat_r) + math.cos(p0) * np.cos(lat_r) * np.cos(dl)
        x = np.cos(lat_r) * np.sin(dl)
        y = math.cos(p0) * np.sin(lat_r) - math.sin(p0) * np.cos(lat_r) * np.cos(dl)
        return x, y, cosc

    def screen(self, lat: float, lon: float, lon0: float, lat0: float, cx: float, cy: float, R: float):
        x, y, cosc = self.forward(np.array(lon * D2R), np.array(lat * D2R), lon0, lat0)
        return cx + R * float(x), cy - R * float(y), float(cosc) > 0

    # -- rendering ---------------------------------------------------------------
    def texture_surface(self, tex: FieldTexture, lon0: float, lat0: float, tex2: FieldTexture | None = None,
                        mix: float = 0.0) -> cairo.ImageSurface:
        la, lo = self.inverse(lon0, lat0)
        i = np.rint((la + 90) * ((HI_H - 1) / 180)).astype(np.int32)
        j = np.rint((lo + 180) * (HI_W / 360)).astype(np.int32) % HI_W
        idx = i * HI_W + j
        col = tex.hires()[idx].astype(np.float32)
        if tex2 is not None and mix > 0:
            col = col * (1 - mix) + tex2.hires()[idx].astype(np.float32) * mix
        a = self.alpha[:, None]
        prem = np.clip(col * (self.shade * a), 0, 255).astype(np.uint8)
        buf = self._buf
        buf[:] = 0
        sub = np.empty((len(a), 4), np.uint8)
        sub[:, 0] = prem[:, 2]
        sub[:, 1] = prem[:, 1]
        sub[:, 2] = prem[:, 0]
        sub[:, 3] = (a[:, 0] * 255 + 0.5).astype(np.uint8)
        buf[self.inside] = sub
        data = bytearray(buf.tobytes())
        s = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, self.n, self.n, self.n * 4)
        return s

    def _lines(self, cv: Canvas, lines, lon0, lat0, cx, cy, R, color, alpha, width):
        c = cv.ctx
        for lo, la in lines:
            x, y, cosc = self.forward(lo, la, lon0, lat0)
            vis = cosc > 0.0
            if not vis.any():
                continue
            X = (cx + R * x).tolist()
            Y = (cy - R * y).tolist()
            line_to, move_to = c.line_to, c.move_to
            pen = False
            for xx, yy, v in zip(X, Y, vis.tolist()):
                if v:
                    if pen:
                        line_to(xx, yy)
                    else:
                        move_to(xx, yy)
                        pen = True
                else:
                    pen = False
        cv.set(color, alpha)
        c.set_line_width(width)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.stroke()

    def draw(self, cv: Canvas, cx: float, cy: float, R: float, tex: FieldTexture, lon0: float, lat0: float,
             a: float = 1.0, tex2: FieldTexture | None = None, mix: float = 0.0,
             coast=("#ffffff", 0.55), grat_alpha: float = 0.07, outline=None) -> None:
        """outline: (linhas, cor, alpha) — contorno extra por cima da costa (ex.: o Brasil)."""
        u = cv.u
        c = cv.ctx
        glow = rgb(cv.theme.glow)
        g = cairo.RadialGradient(cx, cy, R * 0.96, cx, cy, R * 1.16)
        g.add_color_stop_rgba(0, *glow, (0.38 if cv.theme.glow_alpha > 0 else 0.12) * a)
        g.add_color_stop_rgba(1, *glow, 0)
        c.arc(cx, cy, R * 1.16, 0, 2 * math.pi)
        c.set_source(g)
        c.fill()
        surf = self.texture_surface(tex, lon0, lat0, tex2, mix)
        c.save()
        c.translate(cx - R, cy - R)
        c.scale(2 * R / self.n, 2 * R / self.n)
        c.set_source_surface(surf, 0, 0)
        c.get_source().set_filter(cairo.FILTER_GOOD)
        c.paint_with_alpha(a)
        c.restore()
        c.save()
        c.arc(cx, cy, R, 0, 2 * math.pi)
        c.clip()
        if grat_alpha > 0:
            self._lines(cv, self.grat, lon0, lat0, cx, cy, R, "#ffffff", grat_alpha * a, 1.4 * u)
        if coast:
            self._lines(cv, self.coast, lon0, lat0, cx, cy, R, coast[0], coast[1] * a, 1.8 * u)
        if outline:
            lines, color, oa = outline
            self._lines(cv, lines, lon0, lat0, cx, cy, R, color, oa * a, 3.2 * u)
        c.restore()
        cv.circle(cx, cy, R, stroke="#ffffff", lw=1.5 * u, alpha=0.18 * a)

    def marker(self, cv: Canvas, x: float, y: float, color, t: float, a: float = 1.0) -> None:
        u = cv.u
        ph = (t % 1.4) / 1.4
        cv.circle(x, y, (14 + 46 * ph) * u, stroke=color, lw=4 * u, alpha=a * (1 - ph) * 0.9)
        cv.circle(x, y, 13 * u, fill="#0b0f1a", alpha=a)
        cv.circle(x, y, 9 * u, fill=color, alpha=a)


# -- helpers shared by the globe templates --------------------------------------
def glide(a: tuple[float, float], b: tuple[float, float], p: float) -> tuple[float, float]:
    """Interpolate a globe centre (lon, lat) from a to b along the shortest longitude path."""
    dl = ((b[0] - a[0] + 180) % 360) - 180
    lon = ((a[0] + dl * p + 180) % 360) - 180
    return lon, a[1] + (b[1] - a[1]) * p


def view_lat(lat: float, limit: float = 50.0) -> float:
    """Globe tilt that keeps a point in view without staring straight at a pole."""
    return max(-limit, min(limit, lat))


def base_texture(step: float = 1.0) -> FieldTexture:
    """Plain land/ocean globe (no data field)."""
    lat = np.arange(-90, 90 + 1e-9, step)
    lon = np.arange(-180, 180, step)
    pal = FieldPalette("base", "", [(0, "#000000", 0), (1, "#000000", 0)], base=True)
    return FieldTexture.from_values(lat, lon, np.zeros((len(lat), len(lon)), np.float32), pal)


def brasil_outline() -> list[tuple[np.ndarray, np.ndarray]]:
    """Contorno do Brasil em radianos, no formato das linhas do globo."""
    return [(poly[0][:, 0] * D2R, poly[0][:, 1] * D2R) for poly in brasil_polygons()]


BRASIL_CENTRO = (-53.0, -13.0)   # lon, lat para enquadrar o país no globo
