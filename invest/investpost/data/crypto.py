"""CoinGecko public API (free, no key; attribution required: 'Data by CoinGecko')."""
from __future__ import annotations

from .http import Http

BASE_URL = "https://api.coingecko.com/api/v3"


class Crypto:
    def __init__(self, http: Http):
        self.http = http

    def markets(self, n: int = 10, vs: str = "usd") -> list[dict]:
        """Top coins by market cap with 24h/7d/30d change and a 7-day hourly sparkline."""
        return self.http.get_json(f"{BASE_URL}/coins/markets", {
            "vs_currency": vs, "order": "market_cap_desc", "per_page": str(n), "page": "1",
            "sparkline": "true", "price_change_percentage": "24h,7d,30d"}, ttl=1800)

    def global_stats(self) -> dict:
        return self.http.get_json(f"{BASE_URL}/global", ttl=1800)["data"]
