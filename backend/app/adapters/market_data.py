"""Real market-data adapters.

Every value served by this application comes from one of the live providers
below (Tiingo, Finnhub, Massive/Polygon, Alpha Vantage) or from PostgreSQL
rows that were previously fetched from one of them. There is no offline
fallback: if a required provider key is not configured in the backend .env,
ProviderConfigurationError is raised and the API returns a clear 503.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import httpx

from app.config import get_settings

TICKER_UNIVERSE: list[str] = [
    "AAPL", "NVDA", "MSFT", "TSLA", "AMZN", "GOOGL",
    "META", "KO", "JPM", "JNJ", "AMD", "NFLX",
]

# ETFs used as clearly-labeled proxies for the headline indexes.
INDEX_PROXIES: list[tuple[str, str, str, str]] = [
    ("SPY", "SPY", "S&P 500 (via SPY ETF proxy)", "Tracks the S&P 500 index of 500 large U.S. companies."),
    ("QQQ", "QQQ", "Nasdaq-100 (via QQQ ETF proxy)", "Tracks the Nasdaq-100 index of large non-financial Nasdaq companies."),
    ("DIA", "DIA", "Dow Jones (via DIA ETF proxy)", "Tracks the Dow Jones Industrial Average of 30 blue-chip companies."),
]


class ProviderConfigurationError(Exception):
    """Raised when a required provider API key is not configured."""

    def __init__(self, env_var: str):
        self.env_var = env_var
        super().__init__(
            f"{env_var} is not configured. Set it in the backend .env file "
            "before requesting live market data."
        )


class ProviderRequestError(Exception):
    """Raised when a provider request fails (HTTP error / bad payload)."""


@dataclass
class DailyBarData:
    ticker: str
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass
class QuoteData:
    ticker: str
    price: float
    change: float
    change_percent: float
    high: float
    low: float
    open: float
    previous_close: float
    as_of: datetime | None = None


@dataclass
class CompanyProfileData:
    ticker: str
    name: str
    sector: str
    market_cap: str
    pe_ratio: str
    dividend_yield: str
    exchange: str = ""
    currency: str = ""
    web_url: str = ""
    market_cap_billions: float | None = None


@dataclass
class IntradayCandleData:
    time: str  # ISO timestamp (UTC)
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass
class NewsItemData:
    id: str
    title: str
    summary: str
    category: str
    published_label: str
    related_tickers: list[str] = field(default_factory=list)
    source_label: str = ""
    url: str = ""


@dataclass
class EconomicEventData:
    id: str
    title: str
    date_label: str
    time_label: str
    importance: str
    forecast_label: str
    previous_label: str
    country: str = ""


def _format_market_cap(millions: float | None) -> str:
    if not millions or millions <= 0:
        return "-"
    if millions >= 1_000_000:
        return f"${millions / 1_000_000:.2f}T"
    if millions >= 1_000:
        return f"${millions / 1_000:.1f}B"
    return f"${millions:.0f}M"


def _get_json(url: str, *, headers: dict | None = None, params: dict | None = None,
              provider: str = "provider") -> object:
    try:
        resp = httpx.get(url, headers=headers or {}, params=params or {}, timeout=30.0)
    except httpx.HTTPError as exc:
        raise ProviderRequestError(f"{provider} request failed: {exc}") from exc
    if resp.status_code in (401, 403):
        raise ProviderRequestError(
            f"{provider} returned HTTP {resp.status_code} (key rejected or plan does not include this endpoint)."
        )
    if resp.status_code == 429:
        raise ProviderRequestError(f"{provider} rate limit reached (HTTP 429). Try again later.")
    if resp.status_code >= 400:
        raise ProviderRequestError(f"{provider} returned HTTP {resp.status_code}.")
    try:
        return resp.json()
    except ValueError as exc:
        raise ProviderRequestError(f"{provider} returned a non-JSON response.") from exc


class MarketDataAdapter(ABC):
    """Replaceable live market-data adapter interface."""

    name: str = "base"
    is_live_provider: bool = True

    @abstractmethod
    def fetch_daily_bars(self, ticker: str, start_date: date, end_date: date) -> list[DailyBarData]:
        raise NotImplementedError

    @abstractmethod
    def fetch_quote(self, ticker: str) -> QuoteData:
        raise NotImplementedError

    @abstractmethod
    def fetch_company_profile(self, ticker: str) -> CompanyProfileData:
        raise NotImplementedError

    @abstractmethod
    def fetch_general_news(self) -> tuple[list[NewsItemData], str]:
        raise NotImplementedError

    @abstractmethod
    def fetch_economic_events(self, start: date, end: date) -> tuple[list[EconomicEventData], str]:
        raise NotImplementedError


class TiingoAdapter:
    """Tiingo: primary source for historical daily EOD bars."""

    name = "tiingo"

    def __init__(self, api_key: str):
        if not api_key:
            raise ProviderConfigurationError("TIINGO_API_KEY")
        self._key = api_key

    def fetch_daily_bars(self, ticker: str, start_date: date, end_date: date) -> list[DailyBarData]:
        data = _get_json(
            f"https://api.tiingo.com/tiingo/daily/{ticker.upper()}/prices",
            headers={"Authorization": f"Token {self._key}", "Content-Type": "application/json"},
            params={
                "startDate": start_date.isoformat(),
                "endDate": end_date.isoformat(),
                "format": "json",
            },
            provider="Tiingo",
        )
        bars: list[DailyBarData] = []
        for row in data if isinstance(data, list) else []:
            try:
                bar_date = datetime.fromisoformat(str(row["date"]).replace("Z", "+00:00")).date()
                bars.append(DailyBarData(
                    ticker=ticker.upper(), date=bar_date,
                    open=float(row["open"]), high=float(row["high"]),
                    low=float(row["low"]), close=float(row["close"]),
                    volume=int(row.get("volume") or 0),
                ))
            except (KeyError, TypeError, ValueError):
                continue
        return sorted(bars, key=lambda b: b.date)


class MassiveAdapter:
    """Massive (formerly Polygon.io): fallback for daily aggregates."""

    name = "massive"

    def __init__(self, api_key: str):
        if not api_key:
            raise ProviderConfigurationError("MASSIVE_API_KEY")
        self._key = api_key

    def fetch_daily_bars(self, ticker: str, start_date: date, end_date: date) -> list[DailyBarData]:
        data = _get_json(
            f"https://api.massive.com/v2/aggs/ticker/{ticker.upper()}/range/1/day/"
            f"{start_date.isoformat()}/{end_date.isoformat()}",
            headers={"Authorization": f"Bearer {self._key}"},
            params={"adjusted": "true", "sort": "asc", "limit": 5000},
            provider="Massive",
        )
        results = data.get("results", []) if isinstance(data, dict) else []
        bars: list[DailyBarData] = []
        for row in results:
            try:
                bar_date = datetime.fromtimestamp(row["t"] / 1000, tz=timezone.utc).date()
                bars.append(DailyBarData(
                    ticker=ticker.upper(), date=bar_date,
                    open=float(row["o"]), high=float(row["h"]),
                    low=float(row["l"]), close=float(row["c"]),
                    volume=int(row.get("v") or 0),
                ))
            except (KeyError, TypeError, ValueError):
                continue
        return sorted(bars, key=lambda b: b.date)


class AlphaVantageAdapter:
    """Alpha Vantage: optional verification/fallback for quotes and daily bars."""

    name = "alphavantage"

    def __init__(self, api_key: str):
        if not api_key:
            raise ProviderConfigurationError("ALPHAVANTAGE_API_KEY")
        self._key = api_key

    def fetch_quote(self, ticker: str) -> QuoteData:
        data = _get_json(
            "https://www.alphavantage.co/query",
            params={"function": "GLOBAL_QUOTE", "symbol": ticker.upper(), "apikey": self._key},
            provider="Alpha Vantage",
        )
        q = data.get("Global Quote", {}) if isinstance(data, dict) else {}
        if not q or "05. price" not in q:
            raise ProviderRequestError(f"Alpha Vantage returned no quote for {ticker.upper()}.")
        return QuoteData(
            ticker=ticker.upper(),
            price=float(q["05. price"]),
            change=float(q.get("09. change", 0)),
            change_percent=float(str(q.get("10. change percent", "0%")).rstrip("%")),
            high=float(q.get("03. high", 0)), low=float(q.get("04. low", 0)),
            open=float(q.get("02. open", 0)),
            previous_close=float(q.get("08. previous close", 0)),
        )

    def fetch_daily_bars(self, ticker: str, start_date: date, end_date: date) -> list[DailyBarData]:
        data = _get_json(
            "https://www.alphavantage.co/query",
            params={"function": "TIME_SERIES_DAILY", "symbol": ticker.upper(),
                    "outputsize": "full", "apikey": self._key},
            provider="Alpha Vantage",
        )
        series = data.get("Time Series (Daily)", {}) if isinstance(data, dict) else {}
        bars: list[DailyBarData] = []
        for day_str, row in series.items():
            try:
                bar_date = date.fromisoformat(day_str)
                if bar_date < start_date or bar_date > end_date:
                    continue
                bars.append(DailyBarData(
                    ticker=ticker.upper(), date=bar_date,
                    open=float(row["1. open"]), high=float(row["2. high"]),
                    low=float(row["3. low"]), close=float(row["4. close"]),
                    volume=int(row.get("5. volume") or 0),
                ))
            except (KeyError, TypeError, ValueError):
                continue
        return sorted(bars, key=lambda b: b.date)


class FinnhubAdapter:
    """Finnhub: primary source for live quotes, company profiles, and news."""

    name = "finnhub"

    def __init__(self, api_key: str):
        if not api_key:
            raise ProviderConfigurationError("FINNHUB_API_KEY")
        self._key = api_key

    def _headers(self) -> dict:
        return {"X-Finnhub-Token": self._key}

    def fetch_quote(self, ticker: str) -> QuoteData:
        data = _get_json(
            "https://api.finnhub.io/api/v1/quote",
            headers=self._headers(), params={"symbol": ticker.upper()}, provider="Finnhub",
        )
        if not isinstance(data, dict) or not data.get("c"):
            raise ProviderRequestError(f"Finnhub returned no quote for {ticker.upper()}.")
        ts = data.get("t")
        return QuoteData(
            ticker=ticker.upper(),
            price=float(data["c"]), change=float(data.get("d") or 0),
            change_percent=float(data.get("dp") or 0),
            high=float(data.get("h") or 0), low=float(data.get("l") or 0),
            open=float(data.get("o") or 0), previous_close=float(data.get("pc") or 0),
            as_of=datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None,
        )

    def fetch_company_profile(self, ticker: str) -> CompanyProfileData:
        data = _get_json(
            "https://api.finnhub.io/api/v1/stock/profile2",
            headers=self._headers(), params={"symbol": ticker.upper()}, provider="Finnhub",
        )
        if not isinstance(data, dict) or not data.get("name"):
            raise ProviderRequestError(f"Finnhub returned no company profile for {ticker.upper()}.")
        pe_ratio = "-"
        dividend_yield = "-"
        try:
            metric = _get_json(
                "https://api.finnhub.io/api/v1/stock/metric",
                headers=self._headers(),
                params={"symbol": ticker.upper(), "metric": "all"},
                provider="Finnhub",
            )
            m = metric.get("metric", {}) if isinstance(metric, dict) else {}
            pe = m.get("peBasicExclExtraTTM") or m.get("peTTM")
            if pe:
                pe_ratio = f"{float(pe):.1f}x"
            dy = m.get("dividendYieldIndicatedAnnual") or m.get("currentDividendYieldTTM")
            if dy:
                dividend_yield = f"{float(dy):.2f}%"
        except ProviderRequestError:
            pass  # Fundamentals are optional; the profile itself is real Finnhub data.
        return CompanyProfileData(
            ticker=ticker.upper(),
            name=str(data.get("name")),
            sector=str(data.get("finnhubIndustry") or "Unknown"),
            market_cap=_format_market_cap(data.get("marketCapitalization")),
            pe_ratio=pe_ratio, dividend_yield=dividend_yield,
            exchange=str(data.get("exchange") or ""),
            currency=str(data.get("currency") or ""),
            web_url=str(data.get("weburl") or ""),
            market_cap_billions=(
                float(data["marketCapitalization"]) / 1_000
                if data.get("marketCapitalization") is not None
                and float(data["marketCapitalization"]) > 0
                else None
            ),
        )

    def fetch_intraday_candles(self, ticker: str, day: date) -> list[IntradayCandleData]:
        """5-minute candles for one trading day via Finnhub /stock/candle.
        Returns an empty list when the current plan returns no intraday data."""
        from datetime import time as dtime
        start = datetime.combine(day, dtime(0, 0), tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        try:
            data = _get_json(
                "https://api.finnhub.io/api/v1/stock/candle",
                headers=self._headers(),
                params={"symbol": ticker.upper(), "resolution": "5",
                        "from": int(start.timestamp()), "to": int(end.timestamp())},
                provider="Finnhub",
            )
        except ProviderRequestError:
            return []
        if not isinstance(data, dict) or data.get("s") != "ok" or not data.get("t"):
            return []
        points: list[IntradayCandleData] = []
        for i, ts in enumerate(data["t"]):
            try:
                points.append(IntradayCandleData(
                    time=datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                    open=float(data["o"][i]), high=float(data["h"][i]),
                    low=float(data["l"][i]), close=float(data["c"][i]),
                    volume=int(data["v"][i] or 0),
                ))
            except (KeyError, IndexError, TypeError, ValueError):
                continue
        return points

    def fetch_general_news(self) -> tuple[list[NewsItemData], str]:
        try:
            data = _get_json(
                "https://api.finnhub.io/api/v1/news",
                headers=self._headers(), params={"category": "general"}, provider="Finnhub",
            )
        except ProviderRequestError as exc:
            return [], f"Finnhub general news unavailable: {exc}"
        items: list[NewsItemData] = []
        for row in (data if isinstance(data, list) else [])[:30]:
            try:
                published = datetime.fromtimestamp(row["datetime"], tz=timezone.utc)
                related = [t.strip().upper() for t in str(row.get("related") or "").split(",") if t.strip()]
                items.append(NewsItemData(
                    id=str(row.get("id") or published.isoformat()),
                    title=str(row.get("headline") or ""),
                    summary=str(row.get("summary") or ""),
                    category=str(row.get("category") or "general"),
                    published_label=published.strftime("%b %d, %Y %H:%M UTC"),
                    related_tickers=related,
                    source_label=str(row.get("source") or "Finnhub"),
                    url=str(row.get("url") or ""),
                ))
            except (KeyError, TypeError, ValueError):
                continue
        status = "Finnhub general news" if items else "Finnhub returned no general news items right now."
        return items, status

    def fetch_economic_events(self, start: date, end: date) -> tuple[list[EconomicEventData], str]:
        try:
            data = _get_json(
                "https://api.finnhub.io/api/v1/calendar/economic",
                headers=self._headers(),
                params={"from": start.isoformat(), "to": end.isoformat()},
                provider="Finnhub",
            )
        except ProviderRequestError as exc:
            return [], f"Finnhub economic calendar unavailable: {exc}"
        rows = data.get("economicCalendar", []) if isinstance(data, dict) else []
        events: list[EconomicEventData] = []
        for i, row in enumerate(rows):
            try:
                when = str(row.get("time") or "")
                events.append(EconomicEventData(
                    id=f"econ-{i}-{when}",
                    title=str(row.get("event") or "Economic event"),
                    date_label=when[:10], time_label=when[11:16] + (" UTC" if len(when) > 11 else ""),
                    importance=str(row.get("impact") or ""),
                    forecast_label=(f"{row['estimate']} {row.get('unit') or ''}".strip() if row.get("estimate") is not None else "-"),
                    previous_label=(f"{row['prev']} {row.get('unit') or ''}".strip() if row.get("prev") is not None else "-"),
                    country=str(row.get("country") or ""),
                ))
            except (TypeError, ValueError):
                continue
        status = "Finnhub economic calendar" if events else "Finnhub returned no economic events for this period."
        return events, status


class LiveMarketDataAdapter(MarketDataAdapter):
    """Composite live adapter.

    - Daily bars: Tiingo primary, Massive fallback, Alpha Vantage last resort.
    - Quotes / profiles / news: Finnhub primary, Alpha Vantage quote fallback.
    Raises ProviderConfigurationError when no usable key is configured for a
    capability; it never invents data.
    """

    name = "live_providers"

    def __init__(self):
        settings = get_settings()
        self._tiingo = TiingoAdapter(settings.tiingo_api_key) if settings.tiingo_api_key else None
        self._massive = MassiveAdapter(settings.massive_api_key) if settings.massive_api_key else None
        self._finnhub = FinnhubAdapter(settings.finnhub_api_key) if settings.finnhub_api_key else None
        self._alphavantage = (
            AlphaVantageAdapter(settings.alphavantage_api_key) if settings.alphavantage_api_key else None
        )
        self.last_bars_provider: str = ""

    def fetch_daily_bars(self, ticker: str, start_date: date, end_date: date) -> list[DailyBarData]:
        errors: list[str] = []
        for adapter in (self._tiingo, self._massive, self._alphavantage):
            if adapter is None:
                continue
            try:
                bars = adapter.fetch_daily_bars(ticker, start_date, end_date)  # type: ignore[attr-defined]
                self.last_bars_provider = adapter.name
                return bars
            except ProviderRequestError as exc:
                errors.append(str(exc))
        if not (self._tiingo or self._massive or self._alphavantage):
            raise ProviderConfigurationError("TIINGO_API_KEY (or MASSIVE_API_KEY)")
        raise ProviderRequestError("; ".join(errors) or "No daily-bar provider returned data.")

    def fetch_quote(self, ticker: str) -> QuoteData:
        errors: list[str] = []
        for adapter in (self._finnhub, self._alphavantage):
            if adapter is None:
                continue
            try:
                return adapter.fetch_quote(ticker)  # type: ignore[attr-defined]
            except ProviderRequestError as exc:
                errors.append(str(exc))
        if not (self._finnhub or self._alphavantage):
            raise ProviderConfigurationError("FINNHUB_API_KEY")
        raise ProviderRequestError("; ".join(errors) or "No quote provider returned data.")

    def fetch_company_profile(self, ticker: str) -> CompanyProfileData:
        if self._finnhub is None:
            raise ProviderConfigurationError("FINNHUB_API_KEY")
        return self._finnhub.fetch_company_profile(ticker)

    def fetch_intraday_candles(self, ticker: str, day: date) -> tuple[list[IntradayCandleData], str]:
        if self._finnhub is None:
            return [], "FINNHUB_API_KEY is not configured, so intraday data cannot be loaded."
        points = self._finnhub.fetch_intraday_candles(ticker, day)
        if points:
            return points, "Finnhub 5-minute intraday candles"
        return [], "Finnhub returned no intraday candles for this day (the current plan may not include intraday data)."

    def fetch_general_news(self) -> tuple[list[NewsItemData], str]:
        if self._finnhub is None:
            return [], "FINNHUB_API_KEY is not configured, so market news cannot be loaded."
        return self._finnhub.fetch_general_news()

    def fetch_economic_events(self, start: date, end: date) -> tuple[list[EconomicEventData], str]:
        if self._finnhub is None:
            return [], "FINNHUB_API_KEY is not configured, so the economic calendar cannot be loaded."
        return self._finnhub.fetch_economic_events(start, end)


def get_market_data_adapter() -> MarketDataAdapter:
    """Factory returning the live composite adapter (keys from backend .env only)."""
    return LiveMarketDataAdapter()
