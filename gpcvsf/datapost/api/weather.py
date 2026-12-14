"""OpenDataset Weather API (GFS / ICON) — https://reinanbr.com/labs/opendataset/wheater/map/docs.html"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np

from .client import Client

BASE = "/labs/opendataset/wheater"

# -- 2 m temperature repair ----------------------------------------------------
# The API's global cache (used by /grid and by default /forecast calls) serves a
# `temp` field that behaves like land-surface skin temperature: up to +26 °C too
# hot on sunny ground (Lima 55.8 °C, NE Brazil 60.9 °C) and ~1 °C too cold on
# snow, while its on-demand NOMADS path and its own dew point / relative
# humidity are correct. When `temp` disagrees with dew point + RH, datapost
# rebuilds 2 m temperature from them (Magnus; matches the on-demand values to
# ~0.5 °C) and recomputes feels-like. If upstream is fixed, the check stops
# triggering and the API's values are used untouched.
TEMP_TOLERANCE = 2.5      # °C; p95 (grids) or max (point series) disagreement that triggers the repair
_B, _C = 17.625, 243.04   # Magnus coefficients (Alduchov & Eskridge 1996)
_warned: set[str] = set()


def _note(key: str, msg: str) -> None:
    if key not in _warned:
        _warned.add(key)
        print(f"  [weather] {msg}", file=sys.stderr)


def temp_from_dewpoint(td, rh):
    """2 m air temperature (°C) from dew point (°C) and relative humidity (%)."""
    td = np.asarray(td, dtype=np.float64)
    rh = np.clip(np.asarray(rh, dtype=np.float64), 0.5, 100.0)
    al = _B * td / (_C + td) - np.log(rh / 100.0)
    return _C * al / (_B - al)


def apparent_temp(t, rh, wind_ms):
    """Feels-like (°C): NWS heat index when hot, wind chill when cold and windy, else air temperature."""
    t = np.asarray(t, dtype=np.float64)
    rh = np.clip(np.asarray(rh, dtype=np.float64), 0, 100)
    v = np.asarray(wind_ms, dtype=np.float64) * 3.6
    out = t.copy()
    # heat index (Rothfusz regression with NWS adjustments), in °F
    tf = t * 9 / 5 + 32
    simple = 0.5 * (tf + 61.0 + (tf - 68.0) * 1.2 + rh * 0.094)
    hi = (-42.379 + 2.04901523 * tf + 10.14333127 * rh - 0.22475541 * tf * rh - 0.00683783 * tf ** 2
          - 0.05481717 * rh ** 2 + 0.00122874 * tf ** 2 * rh + 0.00085282 * tf * rh ** 2
          - 0.00000199 * tf ** 2 * rh ** 2)
    with np.errstate(invalid="ignore"):
        adj_dry = ((13 - rh) / 4) * np.sqrt(np.clip((17 - np.abs(tf - 95)) / 17, 0, None))
    hi = np.where((rh < 13) & (tf >= 80) & (tf <= 112), hi - adj_dry, hi)
    hi = np.where((rh > 85) & (tf >= 80) & (tf <= 87), hi + ((rh - 85) / 10) * ((87 - tf) / 5), hi)
    hi = np.where((simple + tf) / 2 >= 80, hi, simple)
    hot = tf >= 80
    out = np.where(hot, (hi - 32) * 5 / 9, out)
    # wind chill (Environment Canada / NWS), km/h
    with np.errstate(invalid="ignore"):
        vp = np.power(np.clip(v, 0, None), 0.16)
    wc = 13.12 + 0.6215 * t - 11.37 * vp + 0.3965 * t * vp
    cold = (t <= 10) & (v > 4.8)
    return np.where(cold, np.minimum(wc, t), out)


def _repair_point(e: dict) -> None:
    if e.get("dewpoint") is None or e.get("humidity") is None:
        return
    t = float(temp_from_dewpoint(e["dewpoint"], e["humidity"]))
    e["temp_api"] = e.get("temp")
    e["temp"] = round(t, 2)
    e["feels_like"] = round(float(apparent_temp(t, e["humidity"], e.get("wind_speed") or 0.0)), 2)


def repair_forecast(fc: dict) -> dict:
    """Fix a /forecast payload in place if its temperatures contradict its own dew point + RH."""
    rows = [fc["current"]] + list(fc.get("hourly", []))
    diffs = [abs(e["temp"] - float(temp_from_dewpoint(e["dewpoint"], e["humidity"])))
             for e in rows if None not in (e.get("temp"), e.get("dewpoint"), e.get("humidity"))]
    if not diffs or max(diffs) <= TEMP_TOLERANCE or fc.get("_temp_repaired"):
        return fc
    _note("forecast", "upstream 2 m temperature contradicts its dew point/humidity; "
                      "deriving temperature and feels-like from them (see api/weather.py)")
    for e in rows:
        _repair_point(e)
    by_day: dict[str, list[float]] = {}
    for e in fc.get("hourly", []):
        by_day.setdefault(e["time"][:10], []).append(e["temp"])
    for d in fc.get("daily", []):
        ts = by_day.get(d.get("date"))
        if ts:
            d["temp_min"], d["temp_max"] = round(min(ts), 2), round(max(ts), 2)
    fc["_temp_repaired"] = True
    return fc


def parse_time(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


@dataclass
class Grid:
    """A lat x lon field, normalized to ascending lat and lon in [-180, 180)."""
    var: str
    long_name: str
    units: str
    time: datetime
    forecast_hour: int
    lat: np.ndarray
    lon: np.ndarray
    values: np.ndarray
    u: np.ndarray | None = None
    v: np.ndarray | None = None

    @classmethod
    def from_json(cls, j: dict) -> "Grid":
        lat = np.asarray(j["lat"], dtype=np.float64)
        lon = np.asarray(j["lon"], dtype=np.float64)
        vals = np.asarray(j["values"], dtype=np.float64)  # None -> nan

        def arr(k):
            return None if j.get(k) is None else np.asarray(j[k], dtype=np.float64)

        u, v = arr("u"), arr("v")
        if lat[0] > lat[-1]:  # API docs say ascending; live data comes descending
            lat, vals = lat[::-1], vals[::-1]
            u = None if u is None else u[::-1]
            v = None if v is None else v[::-1]
        # drop a duplicated closing meridian so the grid wraps cleanly
        if len(lon) > 1 and abs((lon[-1] - lon[0]) - 360) < 1e-6:
            lon, vals = lon[:-1], vals[:, :-1]
            u = None if u is None else u[:, :-1]
            v = None if v is None else v[:, :-1]
        return cls(j["var"], j.get("long_name", j["var"]), j.get("units", ""),
                   parse_time(j["time"]), int(j.get("forecast_hour", 0)),
                   lat, lon, vals.astype(np.float32),
                   None if u is None else u.astype(np.float32),
                   None if v is None else v.astype(np.float32))

    @property
    def wraps(self) -> bool:
        d = self.lon[1] - self.lon[0]
        return abs(len(self.lon) * d - 360) < d * 0.5

    def weights(self) -> np.ndarray:
        """Area weights (cos lat) broadcast to the grid shape."""
        w = np.cos(np.radians(self.lat))[:, None]
        return np.broadcast_to(w, self.values.shape)

    def area_mean(self) -> float:
        m = np.isfinite(self.values)
        w = self.weights()
        return float((self.values[m] * w[m]).sum() / w[m].sum())

    def area_fraction(self, mask: np.ndarray, within: np.ndarray | None = None) -> float:
        w = self.weights()
        base = np.isfinite(self.values) if within is None else (within & np.isfinite(self.values))
        return float((w * (mask & base)).sum() / (w * base).sum())

    def extreme(self, kind: str = "max", mask: np.ndarray | None = None) -> tuple[float, float, float]:
        vals = np.where(np.isfinite(self.values), self.values, np.nan)
        if mask is not None:
            vals = np.where(mask, vals, np.nan)
        idx = np.nanargmax(vals) if kind == "max" else np.nanargmin(vals)
        i, j = np.unravel_index(idx, vals.shape)
        return float(self.lat[i]), float(self.lon[j]), float(vals[i, j])

    def sample(self, lat: float, lon: float) -> float:
        i = int(np.abs(self.lat - lat).argmin())
        j = int(np.abs(((self.lon - lon + 180) % 360) - 180).argmin())
        return float(self.values[i, j])


class Weather:
    def __init__(self, client: Client):
        self.c = client

    def health(self) -> dict:
        return self.c.get(f"{BASE}/health", ttl=60, retries=1)

    def catalog(self) -> dict:
        return self.c.get(f"{BASE}/api/v1/catalog", ttl=86400)

    def map_meta(self, model: str = "gfs") -> dict:
        return self.c.get(f"{BASE}/api/v1/map/meta", {"model": model}, ttl=600)

    def forecast(self, lat: float, lon: float, units: str = "metric", model: str = "gfs") -> dict:
        # Only default vars/resolution/days hit the instant global cache; anything
        # else triggers a slow on-demand NOMADS build, so we never pass them.
        params = {"lat": round(lat, 4), "lon": round(lon, 4)}
        if units != "metric":
            params["units"] = units
        if model != "gfs":
            params["model"] = model
        return repair_forecast(self.c.get(f"{BASE}/api/v1/forecast", params, ttl=1800))

    def forecast_place(self, place: str, units: str = "metric") -> dict:
        params = {"place": place}
        if units != "metric":
            params["units"] = units
        fc = self.c.get(f"{BASE}/api/v1/forecast/place", params, ttl=1800)
        return repair_forecast(fc) if units == "metric" else fc

    def geocode(self, q: str, limit: int = 5) -> list[dict]:
        return self.c.get(f"{BASE}/api/v1/geocode", {"q": q, "limit": limit}, ttl=30 * 86400)

    def reverse(self, lat: float, lon: float) -> dict:
        return self.c.get(f"{BASE}/api/v1/geocode/reverse",
                          {"lat": round(lat, 3), "lon": round(lon, 3)}, ttl=30 * 86400, retries=1)

    def raw_grid(self, var: str, hour: int, step: int = 4, bbox: str | None = None, model: str = "gfs") -> Grid:
        params = {"var": var, "hour": hour, "step": step, "bbox": bbox}
        if model != "gfs":
            params["model"] = model
        return Grid.from_json(self.c.get(f"{BASE}/api/v1/grid", params, ttl=3600))

    def grid(self, var: str, hour: int, step: int = 4, bbox: str | None = None, model: str = "gfs") -> Grid:
        """A map field; `temp` and `feels` are checked against dew point + RH and repaired if needed."""
        g = self.raw_grid(var, hour, step, bbox, model)
        if var not in ("temp", "feels"):
            return g
        td = self.raw_grid("dewpoint", hour, step, bbox, model).values
        rh = self.raw_grid("humidity", hour, step, bbox, model).values
        t_fix = temp_from_dewpoint(td, rh)
        base = g if var == "temp" else self.raw_grid("temp", hour, step, bbox, model)
        d = np.abs(base.values - t_fix)
        if not np.isfinite(d).any() or np.nanpercentile(d, 95) <= TEMP_TOLERANCE:
            return g
        _note("grid", "upstream 2 m temperature grid contradicts its dew point/humidity "
                      f"(p95 gap {np.nanpercentile(d, 95):.1f} °C); deriving it from them (see api/weather.py)")
        if var == "temp":
            g.values = t_fix.astype(np.float32)
        else:
            wind = self.raw_grid("wind", hour, step, bbox, model).values
            g.values = apparent_temp(t_fix, rh, wind).astype(np.float32)
        g.long_name += " (derived from dew point and humidity)"
        return g

    def current_hour(self, meta: dict | None = None) -> int:
        """Forecast hour in the global cache closest to 'now'."""
        meta = meta or self.map_meta()
        hours = meta["hours"]
        run = meta["run"]
        d, m, y = (int(x) for x in run["date"].split("/"))
        base = datetime(y, m, d, int(run["cycle"]), tzinfo=timezone.utc)
        now_h = (datetime.now(timezone.utc) - base).total_seconds() / 3600
        return min(hours, key=lambda h: abs(h - now_h))

    @staticmethod
    def run_base(meta: dict) -> datetime:
        d, m, y = (int(x) for x in meta["run"]["date"].split("/"))
        return datetime(y, m, d, int(meta["run"]["cycle"]), tzinfo=timezone.utc)
