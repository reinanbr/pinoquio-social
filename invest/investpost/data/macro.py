"""Macroeconomic indicators from the World Bank API (free, no key, CC BY 4.0)."""
from __future__ import annotations

from dataclasses import dataclass

from .http import Http
from .universe import COUNTRY_SHORT

BASE_URL = "https://api.worldbank.org/v2"


@dataclass(frozen=True)
class Indicator:
    code: str
    label: str        # chart title
    short: str        # tile label
    unit: str         # "usd" | "pct" | "usd_pc" | "count"
    higher: str       # what "higher" means in a caption: "bigger", "faster", ...
    note: str = ""


INDICATORS: dict[str, Indicator] = {
    "gdp": Indicator("NY.GDP.MKTP.CD", "GDP (current US$)", "GDP", "usd", "biggest"),
    "gdp-ppp": Indicator("NY.GDP.MKTP.PP.CD", "GDP at purchasing power parity", "GDP (PPP)", "usd", "biggest"),
    "growth": Indicator("NY.GDP.MKTP.KD.ZG", "Real GDP growth", "GDP growth", "pct", "fastest-growing"),
    "gdp-pc": Indicator("NY.GDP.PCAP.CD", "GDP per person (current US$)", "GDP per capita", "usd_pc", "richest"),
    "inflation": Indicator("FP.CPI.TOTL.ZG", "Consumer price inflation", "Inflation", "pct", "highest-inflation"),
    "unemployment": Indicator("SL.UEM.TOTL.ZS", "Unemployment rate", "Unemployment", "pct", "highest-unemployment",
                              "ILO modelled estimate"),
    "fdi": Indicator("BX.KLT.DINV.CD.WD", "Foreign direct investment, net inflows", "FDI inflows", "usd",
                     "top FDI destination"),
    "fdi-gdp": Indicator("BX.KLT.DINV.WD.GD.ZS", "FDI net inflows (% of GDP)", "FDI / GDP", "pct",
                         "most FDI-intensive"),
    "exports": Indicator("NE.EXP.GNFS.CD", "Exports of goods and services", "Exports", "usd", "top exporter"),
    "debt": Indicator("GC.DOD.TOTL.GD.ZS", "Central government debt (% of GDP)", "Gov. debt", "pct", "most indebted"),
    "population": Indicator("SP.POP.TOTL", "Population", "Population", "count", "most populous"),
    "real-rate": Indicator("FR.INR.RINR", "Real interest rate", "Real rate", "pct", "highest real rate"),
}


class Macro:
    def __init__(self, http: Http):
        self.http = http
        self._countries: dict | None = None

    def countries(self) -> dict[str, dict]:
        """iso3 -> {name, iso2, region, income, capital}; aggregates (World, regions) excluded."""
        if self._countries is None:
            d = self.http.get_json(f"{BASE_URL}/country", {"format": "json", "per_page": "400"}, ttl=30 * 86400)
            out = {}
            for c in d[1]:
                if c["region"]["value"] == "Aggregates":
                    continue
                out[c["id"]] = {"name": COUNTRY_SHORT.get(c["id"], c["name"]), "iso2": c["iso2Code"],
                                "region": c["region"]["value"].strip(), "income": c["incomeLevel"]["value"],
                                "capital": c["capitalCity"]}
            self._countries = out
        return self._countries

    def name(self, iso3: str) -> str:
        return self.countries().get(iso3, {}).get("name", COUNTRY_SHORT.get(iso3, iso3))

    def resolve(self, s: str) -> str:
        """'Brazil' / 'BR' / 'BRA' -> 'BRA'."""
        s = s.strip()
        cs = self.countries()
        if s.upper() in cs:
            return s.upper()
        for k, v in cs.items():
            if v["iso2"].upper() == s.upper() or v["name"].lower() == s.lower():
                return k
        for k, v in cs.items():
            if s.lower() in v["name"].lower():
                return k
        raise ValueError(f"unknown country {s!r}")

    def series(self, indicator: str, countries: list[str] | str = "all", start: int = 1990,
               end: int | None = None) -> dict[str, dict[int, float]]:
        """{iso3: {year: value}} with missing years omitted."""
        ind = INDICATORS[indicator].code if indicator in INDICATORS else indicator
        cs = countries if isinstance(countries, str) else ";".join(countries)
        date = f"{start}:{end}" if end else f"{start}:2100"
        out: dict[str, dict[int, float]] = {}
        page, pages = 1, 1
        while page <= pages:
            d = self.http.get_json(f"{BASE_URL}/country/{cs}/indicator/{ind}",
                                   {"format": "json", "date": date, "per_page": "20000", "page": str(page)},
                                   ttl=7 * 86400)
            if not isinstance(d, list) or len(d) < 2 or d[1] is None:
                break
            pages = d[0].get("pages", 1)
            for row in d[1]:
                if row["value"] is None:
                    continue
                out.setdefault(row["countryiso3code"] or row["country"]["id"], {})[int(row["date"])] = float(row["value"])
            page += 1
        if cs == "all":
            real = self.countries()
            out = {k: v for k, v in out.items() if k in real}
        return out

    def latest(self, indicator: str, countries: list[str] | str = "all", since: int = 2015) -> dict[str, tuple[int, float]]:
        """{iso3: (year, value)} using each country's most recent available year."""
        s = self.series(indicator, countries, since)
        return {k: max(v.items()) for k, v in s.items() if v}

    def ranking(self, indicator: str, year: int | None = None, n: int = 10, countries="all",
                ascending: bool = False) -> tuple[int, list[tuple[str, float]]]:
        """Top-n countries for a year (default: the latest year with broad coverage)."""
        s = self.series(indicator, countries, 2000)
        if year is None:
            counts: dict[int, int] = {}
            for v in s.values():
                for y in v:
                    counts[y] = counts.get(y, 0) + 1
            best = max(counts.values())
            year = max(y for y, c in counts.items() if c >= best * 0.8)
        rows = [(k, v[year]) for k, v in s.items() if year in v]
        rows.sort(key=lambda r: r[1], reverse=not ascending)
        return year, rows[:n]
