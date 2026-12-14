"""OpenDataset gravitational-wave catalog API (GWOSC mirror) — /labs/opendataset/gravitational-waves/api"""
from __future__ import annotations

from .client import Client

BASE = "/api/labs/gw"


class GravWaves:
    def __init__(self, client: Client):
        self.c = client

    def stats(self, **filters) -> dict:
        return self.c.get(f"{BASE}/stats", filters or None, ttl=86400)

    def events(self, **filters) -> dict:
        """filters: type, run, confidence, catalog, q, min_snr, distance, mass, sort, limit, format"""
        return self.c.get(f"{BASE}/events", filters or None, ttl=86400)

    def all_events(self, page: int = 1000, **filters) -> dict:
        """Every event matching `filters`, following offset pagination (the API caps limit at 1000)."""
        out, offset = None, 0
        while True:
            r = self.events(limit=page, offset=offset, **filters)
            if out is None:
                out = r
            else:
                out["data"].extend(r["data"])
            got = len(r["data"])
            offset += got
            if got < page or offset >= r.get("total", offset):
                break
        out["count"] = len(out["data"])
        return out

    def event(self, name: str) -> dict:
        return self.c.get(f"{BASE}/events/{name}", ttl=7 * 86400)

    def catalogs(self) -> dict:
        return self.c.get(f"{BASE}/catalogs", ttl=86400)
