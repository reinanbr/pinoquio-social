"""Template registry."""
from __future__ import annotations

from importlib import import_module

from .base import Template

_REGISTRY = {
    "city-forecast": ("city_forecast", "CityForecast"),
    "city-compare": ("city_compare", "CityCompare"),
    "hot-vs-cold": ("hot_vs_cold", "HotVsCold"),
    "world-weather": ("world_weather", "WorldWeather"),
    "gw-catalog": ("gw_catalog", "GWCatalog"),
    "satellite-view": ("satellite_view", "SatelliteView"),
    "river-basin": ("river_basin", "RiverBasin"),
}


def get(template_id: str) -> Template:
    if template_id not in _REGISTRY:
        raise KeyError(f"unknown template {template_id!r}; available: {', '.join(_REGISTRY)}")
    mod, cls = _REGISTRY[template_id]
    return getattr(import_module(f".{mod}", __name__), cls)()


def all_templates() -> list[Template]:
    return [get(k) for k in _REGISTRY]
