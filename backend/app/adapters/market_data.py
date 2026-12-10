"""Role-based market-data adapters using private runtime configuration."""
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


class MarketDataConfigurationError(Exception):
    """Raised when required private market-data settings are missing."""

    def __init__(self, *variables: str):
        self.variables = variables
        super().__init__(
            "Market-data configuration is missing: "
            + ", ".join(variables)
            + "."
        )


class MarketDataRequestError(Exception):
    """Raised when a market-data request fails (HTTP error / bad payload)."""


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


def _url(base_url: str, path: str = "") -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}" if path else base_url.rstrip("/")


def _get_json(url: str, *, headers: dict | None = None, params: dict | None = None,
              source: str = "market data") -> object:
    try:
        resp = httpx.get(url, headers=headers or {}, params=params or {}, timeout=30.0)
    except httpx.HTTPError:
        raise MarketDataRequestError(f"{source} request failed.") from None
    if resp.status_code in (401, 403):
        raise MarketDataRequestError(
            f"{source} request was rejected (HTTP {resp.status_code})."
        )
    if resp.status_code == 429:
        raise MarketDataRequestError(
            f"{source} rate limit reached (HTTP 429). Try again later."
        )
    if resp.status_code >= 400:
        raise MarketDataRequestError(f"{source} returned HTTP {resp.status_code}.")
    try:
        return resp.json()
    except ValueError as exc:
        raise MarketDataRequestError(f"{source} returned a non-JSON response.") from exc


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


class HistoricalMarketDataAdapter:
    """Primary source for historical daily bars."""

    name = "history"

    def __init__(self, api_key: str, base_url: str):
        if not api_key or not base_url:
            raise MarketDataConfigurationError(
                "MARKET_DATA_HISTORY_API_KEY", "MARKET_DATA_HISTORY_BASE_URL"
            )
        self._key = api_key
        self.base_url = base_url

    def fetch_daily_bars(self, ticker: str, start_date: date, end_date: date) -> list[DailyBarData]:
        data = _get_json(
            _url(self.base_url, f"daily/{ticker.upper()}/prices"),
            headers={"Authorization": f"Token {self._key}", "Content-Type": "application/json"},
            params={
                "startDate": start_date.isoformat(),
                "endDate": end_date.isoformat(),
                "format": "json",
            },
            source=self.name,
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


class HistoricalFallbackMarketDataAdapter:
    """Fallback source for historical daily aggregates."""

    name = "history_fallback"

    def __init__(self, api_key: str, base_url: str):
        if not api_key or not base_url:
            raise MarketDataConfigurationError(
                "MARKET_DATA_HISTORY_FALLBACK_API_KEY",
                "MARKET_DATA_HISTORY_FALLBACK_BASE_URL",
            )
        self._key = api_key
        self.base_url = base_url

    def fetch_daily_bars(self, ticker: str, start_date: date, end_date: date) -> list[DailyBarData]:
        data = _get_json(
            _url(
                self.base_url,
                f"ticker/{ticker.upper()}/range/1/day/{start_date.isoformat()}/{end_date.isoformat()}",
            ),
            headers={"Authorization": f"Bearer {self._key}"},
            params={"adjusted": "true", "sort": "asc", "limit": 5000},
            source=self.name,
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


class VerificationMarketDataAdapter:
    """Optional verification source for quotes and daily bars."""

    name = "verification"

    def __init__(self, api_key: str, base_url: str):
        if not api_key or not base_url:
            raise MarketDataConfigurationError(
                "MARKET_DATA_VERIFICATION_API_KEY",
                "MARKET_DATA_VERIFICATION_BASE_URL",
            )
        self._key = api_key
        self.base_url = base_url

    def fetch_quote(self, ticker: str) -> QuoteData:
        data = _get_json(
            _url(self.base_url),
            params={"function": "GLOBAL_QUOTE", "symbol": ticker.upper(), "apikey": self._key},
            source=self.name,
        )
        q = data.get("Global Quote", {}) if isinstance(data, dict) else {}
        if not q or "05. price" not in q:
            raise MarketDataRequestError(f"Verification source returned no quote for {ticker.upper()}.")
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
            _url(self.base_url),
            params={"function": "TIME_SERIES_DAILY", "symbol": ticker.upper(),
                    "outputsize": "full", "apikey": self._key},
            source=self.name,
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


class PrimaryMarketDataAdapter:
    """Primary source for live quotes, company profiles, and news."""

    name = "primary"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        auth_header: str,
        sector_field: str,
    ):
        if not all((api_key, base_url, auth_header, sector_field)):
            raise MarketDataConfigurationError(
                "MARKET_DATA_PRIMARY_API_KEY",
                "MARKET_DATA_PRIMARY_BASE_URL",
                "MARKET_DATA_PRIMARY_AUTH_HEADER",
                "MARKET_DATA_PRIMARY_SECTOR_FIELD",
            )
        self._key = api_key
        self.base_url = base_url
        self._auth_header = auth_header
        self._sector_field = sector_field

    def _headers(self) -> dict:
        return {self._auth_header: self._key}

    def fetch_quote(self, ticker: str) -> QuoteData:
        data = _get_json(
            _url(self.base_url, "quote"),
            headers=self._headers(), params={"symbol": ticker.upper()}, source=self.name,
        )
        if not isinstance(data, dict) or not data.get("c"):
            raise MarketDataRequestError(f"Primary source returned no quote for {ticker.upper()}.")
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
            _url(self.base_url, "stock/profile2"),
            headers=self._headers(), params={"symbol": ticker.upper()}, source=self.name,
        )
        if not isinstance(data, dict) or not data.get("name"):
            raise MarketDataRequestError(
                f"Primary source returned no company profile for {ticker.upper()}."
            )
        pe_ratio = "-"
        dividend_yield = "-"
        try:
            metric = _get_json(
                _url(self.base_url, "stock/metric"),
                headers=self._headers(),
                params={"symbol": ticker.upper(), "metric": "all"},
                source=self.name,
            )
            m = metric.get("metric", {}) if isinstance(metric, dict) else {}
            pe = m.get("peBasicExclExtraTTM") or m.get("peTTM")
            if pe:
                pe_ratio = f"{float(pe):.1f}x"
            dy = m.get("dividendYieldIndicatedAnnual") or m.get("currentDividendYieldTTM")
            if dy:
                dividend_yield = f"{float(dy):.2f}%"
        except MarketDataRequestError:
            pass
        return CompanyProfileData(
            ticker=ticker.upper(),
            name=str(data.get("name")),
            sector=str(data.get(self._sector_field) or "Unknown"),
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
        """5-minute candles for one trading day.
        Returns an empty list when the current plan returns no intraday data."""
        from datetime import time as dtime
        start = datetime.combine(day, dtime(0, 0), tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        try:
            data = _get_json(
                _url(self.base_url, "stock/candle"),
                headers=self._headers(),
                params={"symbol": ticker.upper(), "resolution": "5",
                        "from": int(start.timestamp()), "to": int(end.timestamp())},
                source=self.name,
            )
        except MarketDataRequestError:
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
                _url(self.base_url, "news"),
                headers=self._headers(), params={"category": "general"}, source=self.name,
            )
        except MarketDataRequestError as exc:
            return [], f"Primary market news unavailable: {exc}"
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
                    source_label=str(row.get("source") or "Market data"),
                    url=str(row.get("url") or ""),
                ))
            except (KeyError, TypeError, ValueError):
                continue
        status = (
            "Primary market news"
            if items
            else "Primary source returned no general news items right now."
        )
        return items, status

    def fetch_economic_events(self, start: date, end: date) -> tuple[list[EconomicEventData], str]:
        try:
            data = _get_json(
                _url(self.base_url, "calendar/economic"),
                headers=self._headers(),
                params={"from": start.isoformat(), "to": end.isoformat()},
                source=self.name,
            )
        except MarketDataRequestError as exc:
            return [], f"Primary economic calendar unavailable: {exc}"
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
        status = (
            "Primary economic calendar"
            if events
            else "Primary source returned no economic events for this period."
        )
        return events, status


class LiveMarketDataAdapter(MarketDataAdapter):
    """Composite live adapter.

    Historical bars try the history source, its fallback, then verification.
    Quotes try the primary source, then verification.
    """

    name = "market_data"

    def __init__(self):
        settings = get_settings()
        self._history = (
            HistoricalMarketDataAdapter(
                settings.market_data_history_api_key,
                settings.market_data_history_base_url,
            )
            if settings.market_data_history_api_key or settings.market_data_history_base_url
            else None
        )
        self._history_fallback = (
            HistoricalFallbackMarketDataAdapter(
                settings.market_data_history_fallback_api_key,
                settings.market_data_history_fallback_base_url,
            )
            if settings.market_data_history_fallback_api_key
            or settings.market_data_history_fallback_base_url
            else None
        )
        self._primary = (
            PrimaryMarketDataAdapter(
                settings.market_data_primary_api_key,
                settings.market_data_primary_base_url,
                settings.market_data_primary_auth_header,
                settings.market_data_primary_sector_field,
            )
            if any(
                (
                    settings.market_data_primary_api_key,
                    settings.market_data_primary_base_url,
                    settings.market_data_primary_auth_header,
                    settings.market_data_primary_sector_field,
                )
            )
            else None
        )
        self._verification = (
            VerificationMarketDataAdapter(
                settings.market_data_verification_api_key,
                settings.market_data_verification_base_url,
            )
            if settings.market_data_verification_api_key
            or settings.market_data_verification_base_url
            else None
        )
        self.last_bars_provider: str = ""

    def fetch_daily_bars(self, ticker: str, start_date: date, end_date: date) -> list[DailyBarData]:
        errors: list[str] = []
        for adapter in (self._history, self._history_fallback, self._verification):
            if adapter is None:
                continue
            try:
                bars = adapter.fetch_daily_bars(ticker, start_date, end_date)
                self.last_bars_provider = adapter.name
                return bars
            except MarketDataRequestError as exc:
                errors.append(str(exc))
        if not (self._history or self._history_fallback or self._verification):
            raise MarketDataConfigurationError(
                "MARKET_DATA_HISTORY_API_KEY",
                "MARKET_DATA_HISTORY_BASE_URL",
                "MARKET_DATA_HISTORY_FALLBACK_API_KEY",
                "MARKET_DATA_HISTORY_FALLBACK_BASE_URL",
            )
        raise MarketDataRequestError("; ".join(errors) or "No source returned daily bars.")

    def fetch_quote(self, ticker: str) -> QuoteData:
        errors: list[str] = []
        for adapter in (self._primary, self._verification):
            if adapter is None:
                continue
            try:
                return adapter.fetch_quote(ticker)
            except MarketDataRequestError as exc:
                errors.append(str(exc))
        if not (self._primary or self._verification):
            raise MarketDataConfigurationError(
                "MARKET_DATA_PRIMARY_API_KEY",
                "MARKET_DATA_PRIMARY_BASE_URL",
                "MARKET_DATA_VERIFICATION_API_KEY",
                "MARKET_DATA_VERIFICATION_BASE_URL",
            )
        raise MarketDataRequestError("; ".join(errors) or "No source returned a quote.")

    def fetch_company_profile(self, ticker: str) -> CompanyProfileData:
        if self._primary is None:
            raise MarketDataConfigurationError(
                "MARKET_DATA_PRIMARY_API_KEY", "MARKET_DATA_PRIMARY_BASE_URL"
            )
        return self._primary.fetch_company_profile(ticker)

    def fetch_intraday_candles(self, ticker: str, day: date) -> tuple[list[IntradayCandleData], str]:
        if self._primary is None:
            return [], "Primary market-data configuration is missing; intraday data is unavailable."
        points = self._primary.fetch_intraday_candles(ticker, day)
        if points:
            return points, "Primary market-data 5-minute candles"
        return [], "Primary source returned no intraday candles for this day."

    def fetch_general_news(self) -> tuple[list[NewsItemData], str]:
        if self._primary is None:
            return [], "Primary market-data configuration is missing; market news is unavailable."
        return self._primary.fetch_general_news()

    def fetch_economic_events(self, start: date, end: date) -> tuple[list[EconomicEventData], str]:
        if self._primary is None:
            return [], "Primary market-data configuration is missing; economic events are unavailable."
        return self._primary.fetch_economic_events(start, end)


def get_market_data_adapter() -> MarketDataAdapter:
    """Factory returning the live composite adapter."""
    return LiveMarketDataAdapter()
