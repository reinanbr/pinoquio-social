from __future__ import annotations

from .client import ApiError, Client
from .geo import Geo
from .gw import GravWaves
from .weather import Grid, Weather


class Apis:
    """Bundle of every OpenDataset API client sharing one HTTP session/cache."""

    def __init__(self, client: Client):
        self.client = client
        self.weather = Weather(client)
        self.gw = GravWaves(client)
        self.geo = Geo(client)


__all__ = ["Apis", "ApiError", "Client", "Geo", "GravWaves", "Grid", "Weather"]
