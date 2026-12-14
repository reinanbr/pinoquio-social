"""OpenDataset geography tools API — https://reinanbr.com/labs/geo"""
from __future__ import annotations

import math

from .client import ApiError, Client

BASE = "/api/labs/geo"


def bbox_str(b) -> str:
    return ",".join(f"{v:.5f}" for v in b)


def square_bbox(lat: float, lon: float, size_deg: float) -> list[float]:
    """A bbox that is ~square on the ground, `size_deg` tall, centred on lat/lon."""
    half_lat = size_deg / 2
    half_lon = half_lat / max(0.2, math.cos(math.radians(lat)))
    return [lon - half_lon, lat - half_lat, lon + half_lon, lat + half_lat]


def clamp_bbox(b, max_deg: float) -> list[float]:
    """Shrink a bbox around its centre so neither side exceeds max_deg (API limits)."""
    w, s, e, n = b
    if e - w <= max_deg and n - s <= max_deg:
        return list(b)
    cx, cy = (w + e) / 2, (s + n) / 2
    hw, hh = min(e - w, max_deg) / 2, min(n - s, max_deg) / 2
    return [cx - hw, cy - hh, cx + hw, cy + hh]


# -- Sentinel-2 tile edges -------------------------------------------------------
# The composite endpoint renders a single Sentinel-2 granule. Granules are 109.8 km MGRS tiles whose
# corners sit on the 100 km UTM grid, so neighbours overlap by 9.8 km. A box that contains a tile
# edge is only partly covered by some granules; when the server picks one of those it answers 502
# (checked on 21 boxes: every failure contained an edge). Boxes with no edge inside always worked.
S2_TILE, S2_GRID = 109_800.0, 100_000.0


def utm(lat: float, lon: float, zone: int | None = None) -> tuple[float, float, int]:
    """WGS84 lat/lon -> UTM (easting, northing, zone); southern northings carry the 10 000 km offset."""
    a, f = 6378137.0, 1 / 298.257223563
    zone = zone or int((lon + 180) // 6) + 1
    lon0 = math.radians((zone - 1) * 6 - 177)
    e2 = f * (2 - f)
    ep2, k0 = e2 / (1 - e2), 0.9996
    p, lam = math.radians(lat), math.radians(lon)
    sp, cp = math.sin(p), math.cos(p)
    n = a / math.sqrt(1 - e2 * sp * sp)
    t, c = math.tan(p) ** 2, ep2 * cp * cp
    A = cp * (lam - lon0)
    m = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * p
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * p)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * p)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * p))
    east = k0 * n * (A + (1 - t + c) * A ** 3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * ep2) * A ** 5 / 120) + 500_000
    north = k0 * (m + n * math.tan(p) * (A * A / 2 + (5 - t + 9 * c + 4 * c * c) * A ** 4 / 24
                                         + (61 - 58 * t + t * t + 600 * c - 330 * ep2) * A ** 6 / 720))
    return east, north + (10_000_000 if lat < 0 else 0), zone


def s2_crosses_edge(b) -> bool:
    """True if bbox [w, s, e, n] contains a Sentinel-2 tile edge (in the UTM zone of its centre)."""
    w, s, e, n = b
    zone = int(((w + e) / 2 + 180) // 6) + 1
    pts = [utm(la, lo, zone) for la in (s, n) for lo in (w, e)]
    e0, e1 = min(q[0] for q in pts), max(q[0] for q in pts)
    n0, n1 = min(q[1] for q in pts), max(q[1] for q in pts)
    over = S2_TILE - S2_GRID
    for k in range(int(e0 // S2_GRID), int(e1 // S2_GRID) + 2):  # tile k spans [k, k + 109.8 km] east
        if any(e0 < x < e1 for x in (k * S2_GRID, k * S2_GRID + over)):
            return True
    for m in range(int(n0 // S2_GRID), int(n1 // S2_GRID) + 2):  # tile tops on the grid, 109.8 km tall
        if any(n0 < y < n1 for y in (m * S2_GRID, m * S2_GRID - over)):
            return True
    return False


def s2_safe_bbox(lat: float, lon: float, size_deg: float, max_shift: float = 0.4,
                 max_deg: float | None = None) -> tuple[list[float], float] | None:
    """The square box of `size_deg` around lat/lon slid the least (as a fraction of its size) so
    that it holds no Sentinel-2 tile edge. Returns (bbox, shift) or None within max_shift."""
    steps = [i * 0.05 for i in range(int(round(max_shift / 0.05)) + 1)]
    offs = sorted({(dy, dx) for a in steps for b in steps for dy in (a, -a) for dx in (b, -b)
                   if math.hypot(a, b) <= max_shift + 1e-9}, key=lambda o: (math.hypot(*o), abs(o[0])))
    sx = 1 / max(0.2, math.cos(math.radians(lat)))
    for dy, dx in offs:
        b = square_bbox(lat + dy * size_deg, lon + dx * size_deg * sx, size_deg)
        if max_deg:
            b = clamp_bbox(b, max_deg)
        if not s2_crosses_edge(b):
            return b, math.hypot(dx, dy)
    return None


class Geo:
    def __init__(self, client: Client):
        self.c = client

    def catalog(self) -> dict:
        return self.c.get(f"{BASE}/api/v1/catalog", ttl=86400)

    def geocode(self, place: str) -> dict:
        """-> {name, lat, lon, bbox:[w,s,e,n]}"""
        r = self.c.get(f"{BASE}/api/v1/map/geocode", {"place": place}, ttl=30 * 86400)
        return r["resolved"]

    def reverse(self, lat: float, lon: float) -> dict:
        return self.c.get(f"{BASE}/api/v1/map/reverse-geocode",
                          {"lon": round(lon, 3), "lat": round(lat, 3)}, ttl=30 * 86400, retries=1)

    def image(self, rel_url: str, ttl: float = 30 * 86400) -> bytes:
        return self.c.get(f"{BASE}{rel_url}", ttl=ttl, binary=True, timeout=180)

    # -- satellite (Sentinel-2 via Earth Search / NASA GIBS) -------------------
    def satellite(self, bbox, mode: str = "true-color", provider: str = "earthsearch",
                  max_cloud_cover: int = 20) -> dict:
        """mode: true-color | false-color | urban | agriculture"""
        return self.c.get(f"{BASE}/api/v1/satellite/composite", {
            "bbox": bbox_str(bbox), "mode": mode, "provider": provider,
            "max_cloud_cover": max_cloud_cover}, ttl=7 * 86400, timeout=180, retries=1)

    # -- terrain ----------------------------------------------------------------
    def terrain(self, bbox, provider: str = "terrarium", style: str = "physical",
                stream_threshold: int = 200) -> dict:
        """style: grayscale | hypsometric | physical"""
        return self.c.get(f"{BASE}/api/v1/terrain/analysis", {
            "bbox": bbox_str(bbox), "provider": provider,
            "stream_threshold": stream_threshold, "style": style}, ttl=30 * 86400, timeout=180)

    def basin(self, river: str, style: str = "hypsometric", refresh: bool = False) -> dict:
        """Bacia do rio. O mapa (image_url) expira no servidor antes da busca sair do cache local
        ("basin_expired"): basin_image() busca o rio de novo nesse caso."""
        ttl = 0 if refresh else 30 * 86400
        r = self.c.get(f"{BASE}/api/v1/terrain/basin", {"river": river}, ttl=ttl, timeout=240)
        if style and "image_url" in r:
            r["image_url"] = r["image_url"].replace("style=hypsometric", f"style={style}")
        return r

    def basin_image(self, river: str, r: dict, style: str = "hypsometric") -> tuple[dict, bytes]:
        """(bacia, imagem do mapa); se o mapa expirou no servidor, busca o rio de novo e tenta outra vez."""
        try:
            return r, self.image(r["image_url"])
        except ApiError as e:
            if e.code != "basin_expired":
                raise
        r = self.basin(river, style=style, refresh=True)
        return r, self.image(r["image_url"])

    # -- OSM map render (slow upstream; may 504) --------------------------------
    def render_map(self, bbox, style: str = "figure-ground", size: int = 1024) -> bytes:
        return self.c.get(f"{BASE}/api/v1/map/render", {
            "bbox": bbox_str(bbox), "style": style, "width": size, "height": size,
            "north_arrow": "false", "scale_bar": "false"},
            ttl=30 * 86400, binary=True, timeout=120, retries=1)
