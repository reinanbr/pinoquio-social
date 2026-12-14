"""Colour scales for gridded weather fields.

Rules from the dataviz guidance: magnitude -> one hue (dark surface: low values
recede into the surface, high values get lighter); polarity -> two hues around
a neutral grey midpoint (temperature diverges at 0 °C, pressure at 1013 hPa).
No rainbows."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from .theme import rgb

OCEAN = "#0f1a2c"
LAND = "#273246"


@dataclass
class FieldPalette:
    key: str
    label: str                       # e.g. "Temperature"
    stops: list[tuple[float, str, float]]
    base: bool = False               # composite over an ocean/land base map
    disp: Callable[[float], float] = lambda v: v
    disp_unit: str = ""
    decimals: int = 0
    ticks: list[float] | None = None
    coast: tuple[str, float] = ("#ffffff", 0.55)
    _lut: dict = field(default_factory=dict, repr=False)

    @property
    def vmin(self) -> float:
        return self.stops[0][0]

    @property
    def vmax(self) -> float:
        return self.stops[-1][0]

    def rgba(self, values: np.ndarray) -> np.ndarray:
        """values (any shape) -> uint8 (..., 4) straight alpha."""
        v = np.asarray(values, dtype=np.float32)
        xs = np.array([s[0] for s in self.stops], np.float32)
        cols = np.array([rgb(s[1]) + (s[2],) for s in self.stops], np.float32)
        out = np.empty(v.shape + (4,), np.float32)
        vv = np.nan_to_num(v, nan=xs[0])
        for k in range(4):
            out[..., k] = np.interp(vv, xs, cols[:, k])
        return (out * 255 + 0.5).astype(np.uint8)

    def fmt(self, v: float) -> str:
        from ..util import num
        return num(self.disp(v), self.decimals)


def _f(c):  # °C -> °F helper for imperial temperature palettes
    return c * 9 / 5 + 32


def temperature(key="temp", label="Temperatura", imperial=False) -> FieldPalette:
    return FieldPalette(key, label, [
        (-50, "#e0edff", 1), (-35, "#9cc6f6", 1), (-22, "#4f9bf0", 1), (-10, "#1f5fb0", 1),
        (0, "#3a3f4c", 1),
        (8, "#563a3d", 1), (16, "#7a3532", 1), (24, "#a5372f", 1), (30, "#d4453b", 1), (36, "#f37a6c", 1),
        (46, "#ffc4b8", 1),
    ], disp=_f if imperial else (lambda v: v), disp_unit="°F" if imperial else "°C",
        ticks=[-40, -20, 0, 20, 40])


def wind(key="wind", label="Velocidade do vento", hi=40.0, imperial=False) -> FieldPalette:
    k = 2.236936 if imperial else 3.6
    return FieldPalette(key, label, [
        (0, "#141c2e", 1), (hi * 0.12, "#17396a", 1), (hi * 0.25, "#1b64be", 1), (hi * 0.4, "#338ced", 1),
        (hi * 0.6, "#7db6f3", 1), (hi * 0.8, "#c3dcf9", 1), (hi, "#ffffff", 1),
    ], disp=lambda v: v * k, disp_unit="mph" if imperial else "km/h",
        ticks=[0, hi * 0.25, hi * 0.5, hi * 0.75, hi])


PALETTES: dict[str, Callable[..., FieldPalette]] = {
    "temp": lambda imperial=False: temperature("temp", "Temperatura", imperial),
    "feels": lambda imperial=False: temperature("feels", "Sensação térmica", imperial),
    "dewpoint": lambda imperial=False: temperature("dewpoint", "Ponto de orvalho", imperial),
    "wind": lambda imperial=False: wind("wind", "Velocidade do vento", 35.0, imperial),
    "gust": lambda imperial=False: wind("gust", "Rajadas de vento", 45.0, imperial),
    "jet": lambda imperial=False: wind("jet", "Corrente de jato (vento a 250 hPa)", 100.0, imperial),
    "precip": lambda imperial=False: FieldPalette("precip", "Chuva", [
        (0.0, "#1b64be", 0), (0.1, "#1b64be", 0.35), (0.5, "#2a74d0", 0.75), (2, "#338ced", 0.95),
        (5, "#6aabf1", 1), (12, "#b6d5f8", 1), (30, "#ffffff", 1)],
        base=True, disp=(lambda v: v / 25.4) if imperial else (lambda v: v),
        disp_unit="in/h" if imperial else "mm/h", decimals=2 if imperial else 1, ticks=[0, 5, 10, 20, 30]),
    "cloud": lambda imperial=False: FieldPalette("cloud", "Nuvens", [
        (0, "#e9eef6", 0), (15, "#e9eef6", 0.08), (50, "#e9eef6", 0.45), (100, "#f4f7fb", 0.9)],
        base=True, disp_unit="%", ticks=[0, 25, 50, 75, 100], coast=("#7fb3ff", 0.6)),
    "storm": lambda imperial=False: FieldPalette("storm", "Energia para tempestades (CAPE)", [
        (0, "#c24f14", 0), (150, "#6b2808", 0.35), (700, "#a8410f", 0.8), (1500, "#e76624", 1),
        (2800, "#f6a36c", 1), (4500, "#fde0cc", 1)],
        base=True, disp_unit="J/kg", ticks=[0, 1000, 2000, 3000, 4000]),
    "snow": lambda imperial=False: FieldPalette("snow", "Neve acumulada", [
        (0, "#cce3fd", 0), (0.5, "#cce3fd", 0.35), (10, "#e3efff", 0.8), (60, "#ffffff", 1)],
        base=True, disp=(lambda v: v / 2.54) if imperial else (lambda v: v),
        disp_unit="in" if imperial else "cm", ticks=[0, 20, 40, 60]),
    "humidity": lambda imperial=False: FieldPalette("humidity", "Umidade relativa", [
        (0, "#141c2e", 1), (30, "#17396a", 1), (60, "#1b64be", 1), (80, "#338ced", 1), (100, "#9dc8f7", 1)],
        disp_unit="%", ticks=[0, 25, 50, 75, 100]),
    "pwat": lambda imperial=False: FieldPalette("pwat", "Vapor d'água (água precipitável)", [
        (0, "#141c2e", 1), (10, "#17396a", 1), (25, "#1b64be", 1), (40, "#338ced", 1),
        (55, "#84b9f3", 1), (70, "#e6f1ff", 1)],
        disp=(lambda v: v / 25.4) if imperial else (lambda v: v), disp_unit="in" if imperial else "mm",
        decimals=1 if imperial else 0, ticks=[0, 20, 40, 60]),
    "pressure": lambda imperial=False: FieldPalette("pressure", "Pressão ao nível do mar", [
        (960, "#9cc6f6", 1), (985, "#2f7ad6", 1), (1000, "#1f4a8a", 1), (1013, "#3a3f4c", 1),
        (1026, "#8a302c", 1), (1040, "#e0483f", 1), (1055, "#ffc4b8", 1)],
        disp_unit="hPa", ticks=[970, 990, 1010, 1030, 1050]),
}


def palette_for(var: str, imperial: bool = False) -> FieldPalette:
    return PALETTES[var](imperial=imperial)
