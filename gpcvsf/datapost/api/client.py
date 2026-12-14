"""HTTP client with retries and a small on-disk cache.

Every endpoint used by datapost goes through `Client.get`, so re-rendering a
post (tweaking a layout, trying another format) never hits the API twice, and
a scheduled run can still finish from a stale cache if the API is briefly down.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

USER_AGENT = "datapost/0.1 (infodataset video generator)"
RETRY_STATUS = {429, 500, 502, 503, 504}


class ApiError(RuntimeError):
    def __init__(self, url: str, status: int | None, code: str, detail: str):
        super().__init__(f"{code}: {detail} [{status}] {url}")
        self.url, self.status, self.code, self.detail = url, status, code, detail


class Client:
    def __init__(
        self,
        base: str = "https://reinanbr.com",
        cache_dir: str | os.PathLike | None = ".cache/datapost",
        timeout: float = 90,
        retries: int = 3,
        refresh: bool = False,
        offline: bool = False,
        verbose: bool = False,
    ):
        self.base = base.rstrip("/")
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            (self.cache_dir / "http").mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.retries = retries
        self.refresh = refresh
        self.offline = offline
        self.verbose = verbose
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT

    # -- url / cache helpers -------------------------------------------------
    def url(self, path: str, params: dict | None = None) -> str:
        if path.startswith("http"):
            u = path
        else:
            u = self.base + (path if path.startswith("/") else "/" + path)
        if params:
            clean = {k: v for k, v in params.items() if v is not None}
            if clean:
                u += ("&" if "?" in u else "?") + urlencode(clean, safe=",;")
        return u

    def _cache_paths(self, url: str) -> tuple[Path, Path] | None:
        if not self.cache_dir:
            return None
        key = hashlib.sha256(url.encode()).hexdigest()[:32]
        d = self.cache_dir / "http"
        return d / f"{key}.bin", d / f"{key}.json"

    def _log(self, msg: str) -> None:
        if self.verbose:
            print(f"  [api] {msg}", file=sys.stderr)

    # -- main entry ----------------------------------------------------------
    def get(
        self,
        path: str,
        params: dict | None = None,
        *,
        ttl: float = 3600,
        binary: bool = False,
        timeout: float | None = None,
        retries: int | None = None,
    ) -> Any:
        url = self.url(path, params)
        paths = self._cache_paths(url)
        stale: bytes | None = None
        if paths and paths[0].exists():
            age = time.time() - paths[0].stat().st_mtime
            body = paths[0].read_bytes()
            if (age < ttl and not self.refresh) or self.offline:
                self._log(f"cache hit ({age:.0f}s) {url}")
                return body if binary else json.loads(body)
            stale = body
        if self.offline:
            raise ApiError(url, None, "offline", "no cached response available")

        attempts = (self.retries if retries is None else retries) + 1
        last: Exception | None = None
        for i in range(attempts):
            try:
                self._log(f"GET {url}")
                r = self.session.get(url, timeout=timeout or self.timeout)
                if r.status_code in RETRY_STATUS and i < attempts - 1:
                    last = ApiError(url, r.status_code, "upstream", r.text[:200])
                    time.sleep(min(20, 3 * (i + 1) ** 1.5))
                    continue
                if r.status_code >= 400:
                    raise self._error(url, r)
                body = r.content
                if paths:
                    paths[0].write_bytes(body)
                    paths[1].write_text(json.dumps({
                        "url": url, "status": r.status_code, "fetched_at": time.time(),
                        "content_type": r.headers.get("content-type"),
                    }))
                return body if binary else json.loads(body)
            except requests.RequestException as e:
                last = e
                if i < attempts - 1:
                    time.sleep(min(20, 3 * (i + 1) ** 1.5))
            except ApiError as e:
                last = e
                break
        if stale is not None:
            print(f"  [api] warning: using stale cache for {url} ({last})", file=sys.stderr)
            return stale if binary else json.loads(stale)
        if isinstance(last, ApiError):
            raise last
        raise ApiError(url, None, "network", str(last))

    @staticmethod
    def _error(url: str, r: requests.Response) -> ApiError:
        try:
            j = r.json()
            return ApiError(url, r.status_code, j.get("error", "http_error"), j.get("detail", r.reason))
        except ValueError:
            return ApiError(url, r.status_code, "http_error", r.text[:200] or r.reason)
