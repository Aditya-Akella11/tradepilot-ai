"""Seed ticker universe: Dow 30 + Nasdaq-100 + the original TradePilot 12.

These are public index-constituent symbols (reference data, not market
data). The list is deliberately a plain Python list so it is trivial to
expand: paste the full S&P 500 constituent symbols here (e.g. from the
public Wikipedia "List of S&P 500 companies" table) and re-run the seed
script - it is resumable and will only fetch the tickers that are not
seeded yet. Every symbol is validated against Finnhub when it is onboarded,
so a symbol that was removed from an index simply fails validation and is
reported in the seed summary instead of creating bad data.
"""

ORIGINAL_12 = [
    "AAPL", "NVDA", "MSFT", "TSLA", "AMZN", "GOOGL",
    "META", "KO", "JPM", "JNJ", "AMD", "NFLX",
]

DOW_30 = [
    "AAPL", "AMGN", "AMZN", "AXP", "BA", "CAT", "CRM", "CSCO", "CVX", "DIS",
    "GS", "HD", "HON", "IBM", "JNJ", "JPM", "KO", "MCD", "MMM", "MRK",
    "MSFT", "NKE", "NVDA", "PG", "SHW", "TRV", "UNH", "V", "VZ", "WMT",
]

NASDAQ_100 = [
    "AAPL", "ABNB", "ADI", "ADP", "ADSK", "AEP", "AMAT", "AMD", "AMGN", "AMZN",
    "APP", "ARM", "ASML", "AVGO", "AXON", "AZN", "BIIB", "BKNG", "BKR", "CDNS",
    "CDW", "CEG", "CPRT", "CRWD", "CSCO", "CSX", "CTAS", "CTSH", "DASH", "DDOG",
    "DXCM", "EA", "EXC", "FAST", "FANG", "FTNT", "GEHC", "GFS", "GILD", "GOOG",
    "GOOGL", "HON", "IDXX", "INTC", "INTU", "ISRG", "KDP", "KHC", "LIN", "LRCX",
    "LULU", "MAR", "MDB", "MDLZ", "MELI", "META", "MNST", "MRVL", "MSFT", "MSTR",
    "MU", "NFLX", "NVDA", "NXPI", "ODFL", "ON", "ORLY", "PANW", "PAYX", "PCAR",
    "PDD", "PEP", "PLTR", "PYPL", "QCOM", "REGN", "ROP", "ROST", "SBUX", "SMCI",
    "SNPS", "TEAM", "TMUS", "TSLA", "TXN", "TTD", "VRSK", "VRTX", "WBD", "WDAY",
    "XEL", "ZS",
]


def _dedupe(lists: list[list[str]]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for lst in lists:
        for t in lst:
            if t not in seen:
                seen.add(t)
                out.append(t)
    return out


# ~130 unique tickers. Expand to the full S&P 500 by adding symbols here.
UNIVERSE: list[str] = _dedupe([ORIGINAL_12, DOW_30, NASDAQ_100])
