"""Polite cached HTTP: disk cache with per-call TTL, per-host spacing, retry with
backoff on 429/5xx, and a stale-cache fallback so a rate-limited provider does
not break the daily run."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

import requests

USER_AGENT = "Mozilla/5.0 (compatible; investpost/0.1; +https://github.com/)"


class FetchError(RuntimeError):
    pass


class Http:
    def __init__(self, cache_dir: str | Path, refresh: bool = False, offline: bool = False,
                 verbose: bool = False, log=print):
        self.dir = Path(cache_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.refresh, self.offline, self.verbose, self.log = refresh, offline, verbose, log
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        self._last: dict[str, float] = {}
        self.spacing: dict[str, float] = {"query1.finance.yahoo.com": 0.8, "query2.finance.yahoo.com": 0.8,
                                          "api.coingecko.com": 2.5}

    def _key(self, url: str, params: dict | None) -> Path:
        full = url + ("?" + urlencode(sorted((params or {}).items())) if params else "")
        h = hashlib.sha1(full.encode()).hexdigest()[:20]
        host = urlparse(url).netloc.replace(":", "_")
        return self.dir / host / f"{h}.json"

    def _wait(self, host: str) -> None:
        gap = self.spacing.get(host, 0.0)
        if gap:
            dt = time.time() - self._last.get(host, 0.0)
            if dt < gap:
                time.sleep(gap - dt)
        self._last[host] = time.time()

    def get_json(self, url: str, params: dict | None = None, ttl: float = 3600, retries: int = 3) -> Any:
        path = self._key(url, params)
        cached = None
        if path.exists():
            try:
                cached = json.loads(path.read_text())
            except Exception:
                cached = None
        if cached and not self.refresh and (self.offline or time.time() - cached["at"] < ttl):
            return cached["data"]
        if self.offline:
            raise FetchError(f"offline and not cached: {url}")
        host = urlparse(url).netloc
        err = None
        for k in range(retries):
            self._wait(host)
            try:
                if self.verbose:
                    self.log(f"    GET {url} {params or ''}")
                r = self.s.get(url, params=params, timeout=25)
                if r.status_code == 429 or r.status_code >= 500:
                    err = FetchError(f"HTTP {r.status_code} from {host}")
                    time.sleep(min(20, 2.5 * 2 ** k))
                    continue
                if r.status_code >= 400:
                    raise FetchError(f"HTTP {r.status_code} from {url}: {r.text[:160]}")
                data = r.json()
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"at": time.time(), "url": url, "params": params, "data": data}))
                return data
            except (requests.RequestException, ValueError) as e:
                err = FetchError(f"{host}: {e}")
                time.sleep(1.5 * (k + 1))
        if cached:
            age = (time.time() - cached["at"]) / 3600
            self.log(f"  ! {err}; using cached copy from {age:.1f} h ago")
            return cached["data"]
        raise err or FetchError(f"failed: {url}")
