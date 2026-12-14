"""Helpers shared by templates."""
from __future__ import annotations

import re
from datetime import datetime

from ..places import City, find_city
from ..util import fold, slugify

WEATHER_SOURCE = "Dados: modelo NOAA GFS via OpenDataset (reinanbr.com/labs/opendataset)"
WEATHER_SOURCE_SHORT = "Dados: NOAA GFS via OpenDataset"

# códigos de condição da API → texto em português (a API descreve em inglês)
CONDICOES = {"clear": "Céu limpo", "partly_cloudy": "Parcialmente nublado", "cloudy": "Nublado",
             "overcast": "Encoberto", "light_rain": "Chuva fraca", "rain": "Chuva", "heavy_rain": "Chuva forte",
             "thunderstorm": "Tempestade", "snow": "Neve", "freezing_rain": "Chuva congelante",
             "ice_pellets": "Granizo fino", "fog": "Neblina", "drizzle": "Garoa"}


def cond_pt(cond: dict) -> str:
    """Descrição da condição em português (cai no texto da API se o código for novo)."""
    return CONDICOES.get(cond.get("code", ""), cond.get("description", ""))


def resolve_city(ctx, name: str) -> City:
    """Curated city, 'lat,lon', or a free-text place geocoded by the weather API."""
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", name)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        return City(f"{lat:.2f}, {lon:.2f}", "", lat, lon, None)
    c = find_city(name)
    if c:
        return c
    hits = ctx.apis.weather.geocode(name, 1)
    if not hits:
        raise ValueError(f"lugar não encontrado: {name}")
    h = hits[0]
    parts = [s.strip() for s in h["display_name"].split(",")]
    return City(parts[0], parts[-1] if len(parts) > 1 else "", float(h["lat"]), float(h["lon"]), None)


def city_dict(c: City) -> dict:
    return {"name": c.name, "country": c.country, "lat": c.lat, "lon": c.lon, "tz": c.tz}


def city_from(d: dict) -> City:
    return City(d["name"], d["country"], d["lat"], d["lon"], d.get("tz"))


def tag(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", fold(s).title())


def parse_t(s: str) -> datetime:
    from ..api.weather import parse_time
    return parse_time(s)


__all__ = ["WEATHER_SOURCE", "WEATHER_SOURCE_SHORT", "CONDICOES", "cond_pt", "resolve_city", "city_dict",
           "city_from", "tag", "parse_t", "slugify"]
