from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, EmailStr, Field


# ---------- Auth & Domain Allowlist ----------

class AuthCredentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: int
    email: str
    domain: str
    is_admin: bool
    created_at: datetime
    # Server-computed: may this user open the admin Historical Signal
    # Simulator? Only a boolean ever leaves the API - the configured
    # admin domain itself is never exposed.
    can_use_simulator: bool = False
    last_opened_at: datetime | None = None
    previous_last_opened_at: datetime | None = None
    rating_changes_since_last_visit: int = 0


class AdminUserOut(BaseModel):
    email: str
    is_admin: bool
    created_at: datetime
    last_opened_at: datetime | None = None


class DomainAvailabilityOut(BaseModel):
    """One allowlisted signup domain, sourced from the ALLOWED_DOMAINS env
    variable (never from the database); usage is counted live from the
    users table."""

    domain: str
    max_accounts: int
    used_accounts: int
    remaining_spots: int


# ---------- Market & Technical Analysis ----------

SignalType = Literal["BUY", "HOLD", "WATCH", "SELL"]
TrendBias = Literal["Bullish", "Neutral", "Bearish"]
RiskLevel = Literal["Low", "Moderate", "Elevated", "High"]
PositionBand = Literal["ahead", "even", "behind"]
DataSourceBadge = Literal["from_database", "fetched_live_and_saved"]


class MarketIndexOut(BaseModel):
    id: str
    symbol: str
    name: str
    short_desc: str
    value: float
    change: float
    change_percent: float
    sparkline: list[float]
    provider_label: str


class SectorTrendOut(BaseModel):
    sector: str
    change_percent: float
    mood: str
    beginner_note: str


class IntradayPointOut(BaseModel):
    time: str
    sp500: float
    nasdaq: float
    dow: float


class DailyMarketTrendOut(BaseModel):
    headline: str
    summary: str
    advancing_count: int
    declining_count: int
    unchanged_count: int
    intraday_points: list[IntradayPointOut]
    sectors: list[SectorTrendOut]


class CandleBarOut(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


class IndicatorSeriesPointOut(BaseModel):
    date: date
    close: float
    sma20: float | None
    sma50: float | None
    rsi14: float | None
    macd: float | None
    macd_signal: float | None
    macd_histogram: float | None
    volume: int


class IndicatorExplanationOut(BaseModel):
    status_label: str
    tone: Literal["positive", "neutral", "negative", "caution"]
    simple_meaning: str
    what_it_is: str


class TechnicalIndicatorsOut(BaseModel):
    latest_rsi14: float
    latest_macd: float
    latest_macd_signal: float
    latest_macd_histogram: float
    latest_sma20: float
    latest_sma50: float
    latest_sma200: float
    latest_volume: int
    avg_volume20: int
    rsi_explanation: IndicatorExplanationOut
    macd_explanation: IndicatorExplanationOut
    moving_averages_explanation: IndicatorExplanationOut
    volume_explanation: IndicatorExplanationOut
    series: list[IndicatorSeriesPointOut]


class SignalFactorOut(BaseModel):
    """One indicator's contribution to the Buy/Sell/Hold/Watch rating."""

    indicator: str
    reading: str
    verdict: Literal["Bullish", "Bearish", "Neutral"]
    points: int
    explanation: str


class FlippedFactorOut(BaseModel):
    """One indicator check whose points changed since the previous trading day."""

    indicator: str
    previous_points: int
    current_points: int
    explanation: str


class ScoreTrendPointOut(BaseModel):
    """One day in a ticker's recent rating path (Item 12)."""

    date: date
    score: int
    signal: str


class SignalBreakdownOut(BaseModel):
    """Transparent scoring behind the signal: every factor, its points, and the mapping."""

    total_score: int
    min_score: int
    max_score: int
    signal: SignalType
    trend_bias: TrendBias
    confidence_score: int
    method: str
    horizon_label: str
    horizon_detail: str
    disclaimer: str
    short_term_note: str = ""
    single_factor_note: str = ""
    raw_signal: str = ""
    is_shock_day: bool = False
    shock_note: str | None = None
    # Day-over-day change vs the previous stored signal snapshot (Item 7)
    previous_date: date | None = None
    previous_score: int | None = None
    previous_signal: str | None = None
    score_change: int | None = None
    flipped_factors: list[FlippedFactorOut] = []
    stability_label: str = "First rating for this stock"
    stability_warning: str | None = None
    # Sudden-fall metrics (Item 12): how far the price has dropped over
    # the last 5 trading days and from its 20-day high, plus the recent
    # rating path so a step-down is visible while it develops.
    five_day_return_percent: float | None = None
    drawdown_from_20d_high_percent: float | None = None
    # Risk demonstration: the band AND the measured number behind it
    # (average absolute daily move over the last 25 trading days), so the
    # risk label next to a rating is verifiable, not just a word.
    risk_level: str = "Low"
    avg_daily_move_percent: float | None = None
    risk_note: str = ""
    decline_note: str | None = None
    score_trend: list[ScoreTrendPointOut] = []
    factors: list[SignalFactorOut]


class OpportunityScenarioOut(BaseModel):
    type: str
    title: str
    description: str
    trigger_price_range: str


class StockSummaryOut(BaseModel):
    ticker: str
    name: str
    sector: str
    price: float
    change: float
    change_percent: float
    five_day_change_percent: float | None = None
    market_cap: str
    pe_ratio: str
    dividend_yield: str
    week52_high: float
    week52_low: float
    signal: SignalType
    trend_bias: TrendBias
    confidence_score: int
    risk_level: RiskLevel
    beginner_one_liner: str
    data_source: DataSourceBadge
    data_source_label: str
    latest_bar_date: date


class StockCatalogEntryOut(BaseModel):
    ticker: str
    name: str
    sector: str


class ScreenerStockOut(StockSummaryOut):
    score: int
    rsi: float
    price_vs_sma200_percent: float | None


class ScreenerResponseOut(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ScreenerStockOut]
    sectors: list[str]


class FundamentalsSummaryOut(BaseModel):
    ticker: str
    company: str
    industry: str
    market_cap: str
    market_cap_billions: float | None = None
    latest_close: float | None = None
    latest_close_date: date | None = None
    technical_signal: SignalType | None = None
    technical_signal_date: date | None = None
    quality_score: float | None = None
    quality_label: str
    valuation_score: float | None = None
    valuation_label: str
    category_scores: dict[str, float | None]
    key_metrics: dict[str, float | None]
    fcf_yield: float | None = None
    data_coverage: dict[str, int | float]
    fetched_at: datetime | None = None
    combined_title: str
    source: str | None = None


class FundamentalsListResponseOut(BaseModel):
    total: int
    page: int
    page_size: int
    industries: list[str]
    coverage_counts: dict[str, int]
    latest_fetched_at: datetime | None = None
    items: list[FundamentalsSummaryOut]


class FundamentalsMetricRowOut(BaseModel):
    name: str
    value: float | None
    peer_median: float | None = None
    percentile: float | None = None
    comparison_basis: str
    meaning: str


class FundamentalsDetailOut(BaseModel):
    summary: FundamentalsSummaryOut
    category_breakdown: dict[str, float | None]
    grouped_metrics: dict[str, list[FundamentalsMetricRowOut]]
    peer_median: dict[str, float | None]
    warnings: list[str]
    disclaimer: str
    combined_interpretation: str


class StockDetailOut(StockSummaryOut):
    ai_summary: str
    key_bullish_points: list[str]
    risk_warnings: list[str]
    opportunities: list[OpportunityScenarioOut]
    history: list[CandleBarOut]
    indicators: TechnicalIndicatorsOut
    signal_breakdown: SignalBreakdownOut
    fundamentals_summary: FundamentalsSummaryOut | None = None


class MarketOverviewOut(BaseModel):
    reference_today: date
    historical_cutoff: date
    provider_label: str
    indices: list[MarketIndexOut]
    daily_trends: DailyMarketTrendOut
    stocks: list[StockSummaryOut]


class IntradayCandlePointOut(BaseModel):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class IntradayOut(BaseModel):
    ticker: str
    day: date
    available: bool
    provider_label: str
    points: list[IntradayCandlePointOut]


class AssistantAskIn(BaseModel):
    question: str = Field(min_length=2, max_length=500)


class AssistantAskOut(BaseModel):
    ticker: str
    question: str
    answer: str


# ---------- Watchlist & Portfolio ----------

class WatchlistAddIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    buy_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)


class WatchlistPriceUpdateIn(BaseModel):
    buy_price: float | None = Field(gt=0, allow_inf_nan=False)


class PriceStanceOut(BaseModel):
    position_band: PositionBand
    pnl_percent: float
    stance_headline: Literal["Hold", "Watch", "Sell"]
    stance_explanation: str
    reasons: list[str]
    position_line: str = ""
    trend_note: str = ""


class WatchlistItemOut(BaseModel):
    id: int
    ticker: str
    created_at: datetime
    name: str | None = None
    sector: str | None = None
    price: float | None = None
    change: float | None = None
    change_percent: float | None = None
    five_day_change_percent: float | None = None
    signal: SignalType | None = None
    trend_bias: TrendBias | None = None
    confidence_score: int | None = None
    risk_level: RiskLevel | None = None
    buy_price: float | None = None
    pnl_percent: float | None = None
    position_band: PositionBand | None = None
    your_call: PriceStanceOut | None = None


class PortfolioHoldingCreateIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    company_name: str | None = Field(default=None, max_length=200)
    shares: float = Field(gt=0)
    purchase_price: float = Field(gt=0)
    notes: str | None = Field(default=None, max_length=300)


class PortfolioHoldingUpdateIn(BaseModel):
    shares: float = Field(gt=0)
    purchase_price: float = Field(gt=0)
    notes: str | None = Field(default=None, max_length=300)


class PortfolioHoldingOut(BaseModel):
    id: int
    ticker: str
    company_name: str
    shares: float
    purchase_price: float
    current_price: float
    market_value: float
    cost_basis: float
    profit_loss: float
    profit_loss_percent: float
    day_change_value: float
    five_day_change_percent: float | None = None
    notes: str | None
    has_market_quote: bool
    created_at: datetime


class PortfolioSummaryOut(BaseModel):
    total_value: float
    total_cost: float
    total_profit_loss: float
    total_profit_loss_percent: float
    day_change: float
    holdings_count: int
    holdings: list[PortfolioHoldingOut]


# ---------- Market News & Fetch Logs ----------

class MarketNewsItemOut(BaseModel):
    id: str
    title: str
    summary: str
    category: str
    published_label: str
    related_tickers: list[str]
    source_label: str
    url: str = ""


class EconomicEventOut(BaseModel):
    id: str
    title: str
    date_label: str
    time_label: str
    importance: str
    forecast_label: str
    previous_label: str
    country: str = ""


class MarketNewsBundleOut(BaseModel):
    news: list[MarketNewsItemOut]
    economic_events: list[EconomicEventOut]
    provider_label: str
    status_label: str


# ---------- Admin Historical Signal Simulator (Item 11) ----------

class ForwardOutcomeOut(BaseModel):
    """What actually happened after a simulated rating, at one horizon."""

    horizon_label: str
    trading_days: int
    future_date: date
    future_price: float
    return_percent: float


class SimulatorOut(BaseModel):
    """Point-in-time simulation: the rating the live logic produces from
    bars up to as_of_date only, plus the real forward outcomes."""

    ticker: str
    company_name: str
    requested_date: date
    as_of_date: date
    close_price: float
    day_change_percent: float
    indicators: TechnicalIndicatorsOut
    signal_breakdown: SignalBreakdownOut
    forward_outcomes: list[ForwardOutcomeOut]
    spy_forward: list[ForwardOutcomeOut]


class ApiFetchLogOut(BaseModel):
    id: int
    ticker: str
    fetch_type: str
    adapter_name: str
    date_from: date | None
    date_to: date | None
    bars_saved: int
    status: str
    detail: str
    fetched_at: datetime
