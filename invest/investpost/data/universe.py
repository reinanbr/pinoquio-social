"""Curated asset universes and country metadata used by templates and the
daily rotation. Symbols are Yahoo Finance tickers."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Asset:
    symbol: str
    name: str          # display name
    short: str         # <= 10 chars for tight labels
    kind: str          # index | stock | commodity | crypto | fx | rate | etf
    region: str = ""   # country / market label
    unit: str = ""     # override price unit, e.g. "%" for yields
    coingecko: str = ""


def A(symbol, name, short=None, kind="stock", region="", unit="", cg=""):
    return Asset(symbol, name, short or name, kind, region, unit, cg)


UNIVERSES: dict[str, dict] = {
    "world-indices": dict(title="World stock markets", kicker="Global indices", assets=[
        A("^GSPC", "S&P 500", "S&P 500", "index", "USA"),
        A("^IXIC", "Nasdaq Composite", "Nasdaq", "index", "USA"),
        A("^STOXX50E", "Euro Stoxx 50", "Stoxx 50", "index", "Eurozone"),
        A("^FTSE", "FTSE 100", "FTSE 100", "index", "UK"),
        A("^GDAXI", "DAX", "DAX", "index", "Germany"),
        A("^N225", "Nikkei 225", "Nikkei", "index", "Japan"),
        A("^HSI", "Hang Seng", "Hang Seng", "index", "Hong Kong"),
        A("000001.SS", "Shanghai Composite", "Shanghai", "index", "China"),
        A("^BSESN", "BSE Sensex", "Sensex", "index", "India"),
        A("^BVSP", "Ibovespa", "Ibovespa", "index", "Brazil"),
    ]),
    "us-indices": dict(title="Wall Street", kicker="US indices", assets=[
        A("^GSPC", "S&P 500", "S&P 500", "index", "USA"),
        A("^IXIC", "Nasdaq Composite", "Nasdaq", "index", "USA"),
        A("^DJI", "Dow Jones", "Dow", "index", "USA"),
        A("^RUT", "Russell 2000", "Russell", "index", "USA"),
        A("^VIX", "VIX volatility", "VIX", "index", "USA"),
    ]),
    "big-tech": dict(title="Big Tech stocks", kicker="US mega caps", assets=[
        A("AAPL", "Apple", region="USA"), A("MSFT", "Microsoft", region="USA"),
        A("NVDA", "Nvidia", region="USA"), A("GOOGL", "Alphabet", region="USA"),
        A("AMZN", "Amazon", region="USA"), A("META", "Meta", region="USA"),
        A("TSLA", "Tesla", region="USA"), A("AVGO", "Broadcom", region="USA"),
    ]),
    "commodities": dict(title="Commodities", kicker="Raw materials", assets=[
        A("GC=F", "Gold", kind="commodity", unit="USD/oz"),
        A("SI=F", "Silver", kind="commodity", unit="USD/oz"),
        A("CL=F", "Crude oil (WTI)", "WTI oil", "commodity", unit="USD/bbl"),
        A("BZ=F", "Brent crude", "Brent", "commodity", unit="USD/bbl"),
        A("NG=F", "Natural gas", "Nat. gas", "commodity", unit="USD/MMBtu"),
        A("HG=F", "Copper", kind="commodity", unit="USD/lb"),
        A("ZW=F", "Wheat", kind="commodity", unit="USc/bu"),
        A("KC=F", "Coffee", kind="commodity", unit="USc/lb"),
    ]),
    "crypto": dict(title="Crypto market", kicker="Cryptocurrencies", assets=[
        A("BTC-USD", "Bitcoin", "BTC", "crypto", cg="bitcoin"),
        A("ETH-USD", "Ethereum", "ETH", "crypto", cg="ethereum"),
        A("SOL-USD", "Solana", "SOL", "crypto", cg="solana"),
        A("XRP-USD", "XRP", "XRP", "crypto", cg="ripple"),
        A("BNB-USD", "BNB", "BNB", "crypto", cg="binancecoin"),
        A("DOGE-USD", "Dogecoin", "DOGE", "crypto", cg="dogecoin"),
        A("ADA-USD", "Cardano", "ADA", "crypto", cg="cardano"),
    ]),
    "europe-stocks": dict(title="European blue chips", kicker="Europe", assets=[
        A("ASML.AS", "ASML", region="Netherlands"), A("SAP.DE", "SAP", region="Germany"),
        A("MC.PA", "LVMH", region="France"), A("NOVO-B.CO", "Novo Nordisk", "Novo", region="Denmark"),
        A("NESN.SW", "Nestlé", region="Switzerland"), A("SHEL.L", "Shell", region="UK"),
        A("SIE.DE", "Siemens", region="Germany"), A("AZN.L", "AstraZeneca", "AstraZen.", region="UK"),
    ]),
    "brazil-stocks": dict(title="Brazil's biggest stocks", kicker="B3 · Brazil", assets=[
        A("PETR4.SA", "Petrobras", region="Brazil"), A("VALE3.SA", "Vale", region="Brazil"),
        A("ITUB4.SA", "Itaú Unibanco", "Itaú", region="Brazil"), A("BBDC4.SA", "Bradesco", region="Brazil"),
        A("BBAS3.SA", "Banco do Brasil", "BB", region="Brazil"), A("WEGE3.SA", "WEG", region="Brazil"),
        A("ABEV3.SA", "Ambev", region="Brazil"), A("B3SA3.SA", "B3", region="Brazil"),
    ]),
    "asia-stocks": dict(title="Asia's tech giants", kicker="Asia", assets=[
        A("TSM", "TSMC", region="Taiwan"), A("005930.KS", "Samsung", region="South Korea"),
        A("9988.HK", "Alibaba", region="China"), A("0700.HK", "Tencent", region="China"),
        A("7203.T", "Toyota", region="Japan"), A("6758.T", "Sony", region="Japan"),
        A("RELIANCE.NS", "Reliance", region="India"), A("BIDU", "Baidu", region="China"),
    ]),
    "us-rates": dict(title="US Treasury yields", kicker="Bond market", assets=[
        A("^IRX", "13-week T-bill", "3M", "rate", "USA", "%"),
        A("^FVX", "5-year Treasury", "5Y", "rate", "USA", "%"),
        A("^TNX", "10-year Treasury", "10Y", "rate", "USA", "%"),
        A("^TYX", "30-year Treasury", "30Y", "rate", "USA", "%"),
    ]),
}

# Any symbol can be looked up; these give nicer names for common ones.
_ALL = {a.symbol: a for u in UNIVERSES.values() for a in u["assets"]}
_ALL.update({a.symbol: a for a in [
    A("^DJI", "Dow Jones", "Dow", "index", "USA"),
    A("EURUSD=X", "Euro / US dollar", "EUR/USD", "fx"),
    A("BRL=X", "US dollar / Brazilian real", "USD/BRL", "fx"),
    A("JPY=X", "US dollar / Japanese yen", "USD/JPY", "fx"),
    A("DX-Y.NYB", "US Dollar Index", "DXY", "index", "USA"),
    A("SPY", "SPDR S&P 500 ETF", "SPY", "etf", "USA"),
    A("QQQ", "Invesco QQQ ETF", "QQQ", "etf", "USA"),
    A("BRK-B", "Berkshire Hathaway", "Berkshire", "stock", "USA"),
    A("JPM", "JPMorgan Chase", "JPMorgan", "stock", "USA"),
    A("NFLX", "Netflix", "Netflix", "stock", "USA"),
]})


def asset(symbol: str) -> Asset:
    s = symbol.strip()
    if s in _ALL:
        return _ALL[s]
    for a in _ALL.values():
        if a.name.lower() == s.lower() or a.short.lower() == s.lower():
            return a
    kind = ("crypto" if s.endswith("-USD") else "fx" if s.endswith("=X") else "commodity" if s.endswith("=F")
            else "index" if s.startswith("^") else "stock")
    return Asset(s.upper() if kind == "stock" else s, s.upper(), s.upper()[:10], kind)


def universe(key: str) -> dict:
    if key not in UNIVERSES:
        raise KeyError(f"unknown universe {key!r}; choose from {', '.join(UNIVERSES)}")
    return UNIVERSES[key]


# -- currencies (ECB reference rates via Frankfurter) -----------------------------
CURRENCY_NAMES = {
    "USD": "US dollar", "EUR": "Euro", "GBP": "British pound", "JPY": "Japanese yen", "CHF": "Swiss franc",
    "CNY": "Chinese yuan", "BRL": "Brazilian real", "INR": "Indian rupee", "MXN": "Mexican peso",
    "CAD": "Canadian dollar", "AUD": "Australian dollar", "KRW": "South Korean won", "ZAR": "South African rand",
    "TRY": "Turkish lira", "SEK": "Swedish krona", "NOK": "Norwegian krone", "PLN": "Polish zloty",
    "IDR": "Indonesian rupiah", "HKD": "Hong Kong dollar", "SGD": "Singapore dollar", "NZD": "New Zealand dollar",
    "THB": "Thai baht", "PHP": "Philippine peso", "MYR": "Malaysian ringgit", "CZK": "Czech koruna",
    "HUF": "Hungarian forint", "DKK": "Danish krone", "ILS": "Israeli shekel", "ISK": "Icelandic krona",
    "RON": "Romanian leu",
}
CURRENCY_SETS = {
    "majors": ["EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "CNY"],
    "emerging": ["BRL", "MXN", "INR", "ZAR", "TRY", "IDR", "KRW"],
    "americas": ["BRL", "MXN", "CAD"],
    "asia": ["JPY", "CNY", "INR", "KRW", "IDR", "SGD", "THB"],
    "europe": ["EUR", "GBP", "CHF", "SEK", "NOK", "PLN", "CZK"],
}

# -- countries (World Bank ISO3) ------------------------------------------------------
COUNTRY_SETS = {
    "g7": ["USA", "JPN", "DEU", "GBR", "FRA", "ITA", "CAN"],
    "brics": ["BRA", "RUS", "IND", "CHN", "ZAF", "EGY", "ETH", "IRN", "ARE", "IDN"],
    "g20": ["USA", "CHN", "JPN", "DEU", "IND", "GBR", "FRA", "ITA", "BRA", "CAN", "KOR", "RUS", "AUS", "MEX",
            "IDN", "TUR", "SAU", "ARG", "ZAF"],
    "latam": ["BRA", "MEX", "ARG", "COL", "CHL", "PER", "URY", "ECU"],
    "europe": ["DEU", "GBR", "FRA", "ITA", "ESP", "NLD", "POL", "CHE", "SWE", "PRT"],
    "asia": ["CHN", "JPN", "IND", "KOR", "IDN", "THA", "VNM", "PHL", "MYS", "SGP"],
    "africa": ["NGA", "EGY", "ZAF", "DZA", "ETH", "KEN", "MAR", "AGO", "GHA", "CIV"],
    "lusophone": ["BRA", "PRT", "AGO", "MOZ", "CPV", "GNB", "STP", "TLS"],
}
COUNTRY_SET_NAMES = {"g7": "G7", "brics": "BRICS", "g20": "G20 economies", "latam": "Latin America",
                     "europe": "Europe", "asia": "Asia", "africa": "Africa", "lusophone": "Portuguese-speaking world"}
# Short display names (World Bank names are long: "Korea, Rep.", "Egypt, Arab Rep.")
COUNTRY_SHORT = {
    "USA": "United States", "GBR": "United Kingdom", "KOR": "South Korea", "RUS": "Russia", "EGY": "Egypt",
    "IRN": "Iran", "ARE": "UAE", "VNM": "Vietnam", "TUR": "Türkiye", "SAU": "Saudi Arabia", "VEN": "Venezuela",
    "CZE": "Czechia", "SVK": "Slovakia", "HKG": "Hong Kong", "LAO": "Laos", "SYR": "Syria", "YEM": "Yemen",
    "CIV": "Côte d'Ivoire", "COD": "DR Congo", "COG": "Congo", "GMB": "Gambia", "BHS": "Bahamas",
    "KGZ": "Kyrgyzstan", "MKD": "North Macedonia", "PRK": "North Korea", "STP": "São Tomé", "CPV": "Cabo Verde",
    "GNB": "Guinea-Bissau", "TLS": "Timor-Leste", "MAC": "Macao", "MOZ": "Mozambique",
}
# Main stock index and currency per country, for country profiles.
COUNTRY_MARKET = {
    "USA": ("^GSPC", "USD"), "BRA": ("^BVSP", "BRL"), "JPN": ("^N225", "JPY"), "DEU": ("^GDAXI", "EUR"),
    "GBR": ("^FTSE", "GBP"), "FRA": ("^FCHI", "EUR"), "ITA": ("FTSEMIB.MI", "EUR"), "CAN": ("^GSPTSE", "CAD"),
    "CHN": ("000001.SS", "CNY"), "IND": ("^BSESN", "INR"), "KOR": ("^KS11", "KRW"), "MEX": ("^MXX", "MXN"),
    "AUS": ("^AXJO", "AUD"), "ESP": ("^IBEX", "EUR"), "NLD": ("^AEX", "EUR"), "CHE": ("^SSMI", "CHF"),
    "ZAF": ("^J203.JO", "ZAR"), "IDN": ("^JKSE", "IDR"), "TUR": ("XU100.IS", "TRY"), "ARG": ("^MERV", "ARS"),
    "PRT": ("PSI20.LS", "EUR"), "SWE": ("^OMX", "SEK"), "POL": ("WIG20.WA", "PLN"),
}
