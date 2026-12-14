"""Template registry."""
from __future__ import annotations

from importlib import import_module

from .base import Template

_REGISTRY = {
    "market-wrap": ("market_wrap", "MarketWrap"),
    "asset": ("asset", "AssetFocus"),
    "versus": ("versus", "Versus"),
    "gdp-race": ("gdp_race", "GdpRace"),
    "macro-compare": ("macro_compare", "MacroCompare"),
    "country-profile": ("country_profile", "CountryProfile"),
    "fdi-report": ("fdi_report", "FdiReport"),
    "fx-board": ("fx_board", "FxBoard"),
    "crypto-board": ("crypto_board", "CryptoBoard"),
    "movers": ("movers", "Movers"),
    "money-lesson": ("money_lesson", "MoneyLesson"),
}


def get(template_id: str) -> Template:
    if template_id not in _REGISTRY:
        raise KeyError(f"unknown template {template_id!r}; available: {', '.join(_REGISTRY)}")
    mod, cls = _REGISTRY[template_id]
    return getattr(import_module(f".{mod}", __name__), cls)()


def all_templates() -> list[Template]:
    return [get(k) for k in _REGISTRY]


def ids() -> list[str]:
    return list(_REGISTRY)
