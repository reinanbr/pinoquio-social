"""World geometry (Natural Earth 1:110m land via world-atlas TopoJSON), a land
mask raster, and human-readable names for arbitrary coordinates."""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .places import COUNTRY_PT

ASSETS = Path(__file__).parent / "assets"


@lru_cache(maxsize=1)
def land_rings() -> list[np.ndarray]:
    """Every land polygon ring as an (N, 2) array of (lon, lat) degrees.
    Returned as (exteriors+holes) flat list; first ring of each polygon is exterior."""
    return [r for poly in land_polygons() for r in poly]


@lru_cache(maxsize=1)
def land_polygons() -> list[list[np.ndarray]]:
    topo = json.loads((ASSETS / "land-110m.json").read_text())
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        a = np.cumsum(np.asarray(arc, dtype=np.float64), axis=0)
        arcs.append(np.column_stack([a[:, 0] * sx + tx, a[:, 1] * sy + ty]))

    def ring(idx):
        parts = []
        for i in idx:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            parts.append(a if not parts else a[1:])
        return np.vstack(parts)

    polys = []
    for g in topo["objects"]["land"]["geometries"]:
        groups = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        for poly in groups:
            polys.append([ring(r) for r in poly])
    return polys


def coast_segments() -> list[np.ndarray]:
    """Rings split wherever they run along the artificial antimeridian / pole cut
    (Antarctica, Chukotka), so drawing them never shows fake straight edges."""
    out = []
    for r in land_rings():
        bad = ((np.abs(r[:-1, 0]) > 179.9) & (np.abs(r[1:, 0]) > 179.9)) | \
              ((r[:-1, 1] < -84.5) & (r[1:, 1] < -84.5))
        start = 0
        for k in np.flatnonzero(bad):
            if k + 1 - start >= 2:
                out.append(r[start:k + 1])
            start = k + 1
        if len(r) - start >= 2:
            out.append(r[start:])
    return out


@lru_cache(maxsize=4)
def land_mask(width: int = 1440) -> np.ndarray:
    """Equirectangular bool mask, rows from lat +90 (top) to -90, cols lon -180..180."""
    h = width // 2
    img = Image.new("L", (width, h), 0)
    d = ImageDraw.Draw(img)

    def px(r, shift=0.0):
        return [((lo + shift + 180) / 360 * width, (90 - la) / 180 * h) for lo, la in r]

    def draw(r, fill):
        jumps = np.flatnonzero(np.abs(np.diff(r[:, 0])) > 180)
        if len(jumps) == 0 or len(jumps) % 2 == 1:
            # ordinary ring, or one that encircles a pole (Antarctica) and closes along the map edge
            d.polygon(px(r), fill=fill)
            return
        # ring crossing the antimeridian (Chukotka, Fiji, Wrangel): unwrap so it is continuous,
        # then draw on both sides of the map instead of filling a band around the globe
        lon = r[:, 0].copy()
        lon[1:] += np.cumsum(np.where(np.diff(lon) > 180, -360.0, np.where(np.diff(lon) < -180, 360.0, 0.0)))
        ur = np.column_stack([lon, r[:, 1]])
        for shift in (-360.0, 0.0, 360.0):
            d.polygon(px(ur, shift), fill=fill)

    for poly in land_polygons():
        draw(poly[0], 255)
        for hole in poly[1:]:
            draw(hole, 0)
    m = np.asarray(img) > 127
    m[int(h * (90 + 84.5) / 180):, :] = True  # Antarctic interior below the data's cut
    return m


def is_land(lat: float, lon: float) -> bool:
    m = land_mask()
    h, w = m.shape
    i = min(h - 1, max(0, int((90 - lat) / 180 * h)))
    j = int(((lon + 180) % 360) / 360 * w) % w
    return bool(m[i, j])


def land_mask_for(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Land mask sampled on an arbitrary regular grid (lat, lon 1-D)."""
    m = land_mask()
    h, w = m.shape
    ii = np.clip(((90 - lat) / 180 * h).astype(int), 0, h - 1)
    jj = (((lon + 180) % 360) / 360 * w).astype(int) % w
    return m[ii][:, jj]


# -- Brasil: contorno do país (Natural Earth 1:50m) para restringir buscas e médias ----------
BRASIL_BBOX = (-74.5, -34.0, -34.5, 5.5)   # lon0, lat0, lon1, lat1
_BR_RES = 0.05                              # graus por pixel da máscara


@lru_cache(maxsize=1)
def brasil_polygons() -> list[list[np.ndarray]]:
    d = json.loads((ASSETS / "brasil-50m.json").read_text())
    return [[np.asarray(r, dtype=np.float64) for r in poly] for poly in d["poligonos"]]


@lru_cache(maxsize=1)
def _brasil_raster() -> np.ndarray:
    lon0, lat0, lon1, lat1 = BRASIL_BBOX
    w, h = int(round((lon1 - lon0) / _BR_RES)), int(round((lat1 - lat0) / _BR_RES))
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)

    def px(r):
        return [((lo - lon0) / _BR_RES, (lat1 - la) / _BR_RES) for lo, la in r]

    for poly in brasil_polygons():
        d.polygon(px(poly[0]), fill=255)
        for hole in poly[1:]:
            d.polygon(px(hole), fill=0)
    return np.asarray(img) > 127


def brasil_mask_for(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Máscara do território brasileiro numa grade regular (lat, lon 1-D)."""
    lon0, lat0, lon1, lat1 = BRASIL_BBOX
    m = _brasil_raster()
    h, w = m.shape
    lat = np.asarray(lat, dtype=np.float64)
    lon = (np.asarray(lon, dtype=np.float64) + 180) % 360 - 180
    ii = ((lat1 - lat) / _BR_RES).astype(int)
    jj = ((lon - lon0) / _BR_RES).astype(int)
    oki = (ii >= 0) & (ii < h)
    okj = (jj >= 0) & (jj < w)
    out = m[np.clip(ii, 0, h - 1)][:, np.clip(jj, 0, w - 1)]
    return out & oki[:, None] & okj[None, :]


def is_brasil(lat: float, lon: float) -> bool:
    return bool(brasil_mask_for(np.array([lat]), np.array([lon]))[0, 0])


def region_name(lat: float, lon: float) -> str:
    """Offline fallback name for places reverse-geocoding can't resolve (oceans, ice)."""
    land = is_land(lat, lon)
    if land:
        if lat < -60:
            return "a Antártida"
        if lat > 59 and -75 < lon < -10:
            return "a Groenlândia"
        if lat > 50 and 60 < lon < 180:
            return "a Sibéria"
        if 15 < lat < 33 and -17 < lon < 35:
            return "o Saara"
        if -30 < lat < -18 and 115 < lon < 145:
            return "o interior da Austrália"
        return ""
    if lat < -55:
        return "o Oceano Antártico"
    if lat > 66:
        return "o Oceano Ártico"
    if 30 < lat < 46 and -6 < lon < 36:
        return "o Mar Mediterrâneo"
    if 20 <= lon < 120 and lat < 30:
        return "o Oceano Índico"
    atlantic_w = -100 if lat > 8 else (-82 if lat > 0 else -70)
    if atlantic_w <= lon < 20 and not (lat > 0 and lon > 0 and lat < 30):
        return "o Atlântico " + ("Norte" if lat > 0 else "Sul")
    return "o Pacífico " + ("Norte" if lat > 0 else "Sul")


def sem_artigo(s: str) -> str:
    """'o Saara' → 'Saara' (para títulos)."""
    return re.sub(r"^(?:o|a|os|as) ", "", s)


def com_em(s: str) -> str:
    """'o Saara' → 'no Saara'; 'a Sibéria' → 'na Sibéria'; sem artigo → 'em X'."""
    m = re.match(r"^(o|a|os|as) (.*)$", s)
    return f"n{m.group(1)} {m.group(2)}" if m else f"em {s}"


# administrative wrappers that reverse geocoders put around place names
_ADMIN = re.compile(r"^(?:Municipio|Município|Partido|Departamento|Distrito|Provincia|Província|Comuna|Cantón|"
                    r"Municipality|Regional District|Gemeinde|Landkreis|Kreis|Commune|Rural Municipality)"
                    r"(?: de| do| da| of| del| d')?\s+", re.I)


def _is_latin(s: str) -> bool:
    return all(not ch.isalpha() or unicodedata.name(ch, "").startswith("LATIN") for ch in s)


# Cyrillic -> Latin (simplified BGN/PCGN), for names the geocoders only know in the local script
_CYR = dict(zip("абвгдезийклмнопрстуфыэіґ", "abvgdeziyklmnoprstufyeig"))
_CYR.update({"ё": "yo", "ж": "zh", "ч": "ch", "ш": "sh", "щ": "shch", "ю": "yu", "я": "ya", "х": "kh",
             "ц": "ts", "ї": "yi", "є": "ye", "ъ": "", "ь": ""})
_CYR_ADMIN = re.compile(r"\s*(?:муниципальный|городской|сельское|сельский|национальный)?\s*"
                        r"(?:округ|район|поселение|улус|область|край|аймак|сомон|ауданы|облысы)\b", re.I)


def _translit(s: str) -> str:
    s = _CYR_ADMIN.sub("", s).strip()
    s = re.sub(r"(?:ий|ый)\b", "y", s)
    out = "".join((_CYR.get(ch.lower(), ch).capitalize() if ch.isupper() else _CYR.get(ch, ch)) for ch in s)
    return out if _is_latin(out) else ""


def describe_location(apis, lat: float, lon: float) -> dict:
    """{'name': 'Port Hedland, Australia', 'short': 'Port Hedland', 'country': 'Australia'}"""
    out = {"lat": lat, "lon": lon, "name": "", "short": "", "country": "", "state": ""}
    try:
        r = apis.geo.reverse(lat, lon)
        a = r.get("address", {})
        cc = (a.get("country_code") or "").upper()
        country = COUNTRY_PT.get(cc, a.get("country", ""))
        if not _is_latin(country):
            country = ""
        names = [a[k] for k in ("city", "town", "village", "municipality", "hamlet",
                                "county", "state_district", "state", "region") if a.get(k)]
        # os geocodificadores respondem só no idioma local; os posts são em português
        local = next((n for n in names if _is_latin(n)), "")
        if names and not local:
            local = sem_artigo(region_name(lat, lon)) or _translit(names[0])
            local = local[0].upper() + local[1:] if local else ""
        local = _ADMIN.sub("", local).strip() or local
        state = a.get("state") or ""
        out.update(short=local or country, country=country, state=state if _is_latin(state) else "",
                   name=", ".join(x for x in (local, country) if x))
    except Exception:
        pass
    if not out["name"]:
        fallback = region_name(lat, lon)
        if fallback:
            nome = sem_artigo(fallback)
            out.update(name=nome[0].upper() + nome[1:], short=fallback)
        else:
            from .util import latlon_short
            out.update(name=latlon_short(lat, lon), short=latlon_short(lat, lon))
    return out


def place_phrase(loc: dict, prep: str = "perto de") -> str:
    """'perto de Port Hedland, Austrália' em terra; 'no Oceano Índico' para regiões sem país."""
    if loc.get("country"):
        return f"{prep} {loc['name']}"
    short = loc.get("short") or loc.get("name") or "um ponto remoto"
    return com_em(short) if re.match(r"^(?:o|a|os|as) ", short) else f"{prep} {short}"


def nome_br(loc: dict) -> str:
    """'Cuiabá, Mato Grosso' para lugares no Brasil (o país fica implícito); senão o nome completo."""
    if loc.get("country") == "Brasil" and loc.get("short"):
        st = loc.get("state") or ""
        return loc["short"] + (f", {st}" if st and st != loc["short"] else "")
    return loc.get("name") or ""
