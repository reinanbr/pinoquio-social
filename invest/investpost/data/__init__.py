"""Data providers bundled for templates."""
from __future__ import annotations

from .crypto import Crypto
from .fx import FX
from .http import FetchError, Http
from .macro import INDICATORS, Macro
from .market import Market, PriceSeries


class Apis:
    def __init__(self, http: Http, log=print):
        self.http = http
        self.market = Market(http, log)
        self.fx = FX(http)
        self.crypto = Crypto(http)
        self.macro = Macro(http)


__all__ = ["Apis", "Http", "FetchError", "Market", "PriceSeries", "FX", "Crypto", "Macro", "INDICATORS"]
