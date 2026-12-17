from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    watchlist_items: Mapped[list["WatchlistItem"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    portfolio_holdings: Mapped[list["PortfolioHolding"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (UniqueConstraint("user_id", "ticker", name="uq_watchlist_user_ticker"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticker: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    buy_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    user: Mapped[User] = relationship(back_populates="watchlist_items")


class PortfolioHolding(Base):
    __tablename__ = "portfolio_holdings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticker: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    shares: Mapped[float] = mapped_column(Float, nullable=False)
    purchase_price: Mapped[float] = mapped_column(Float, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )

    user: Mapped[User] = relationship(back_populates="portfolio_holdings")


class PriceBarDaily(Base):
    __tablename__ = "price_bars_daily"
    __table_args__ = (UniqueConstraint("ticker", "date", name="uq_price_bars_daily_ticker_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)


class ApiFetchLog(Base):
    __tablename__ = "api_fetch_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    fetch_type: Mapped[str] = mapped_column(String(32), nullable=False)
    adapter_name: Mapped[str] = mapped_column(String(64), nullable=False)
    date_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    bars_saved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="success")
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class StockProfile(Base):
    __tablename__ = "stock_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(16), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sector: Mapped[str] = mapped_column(String(120), nullable=False)
    market_cap: Mapped[str] = mapped_column(String(32), nullable=False)
    market_cap_billions: Mapped[float | None] = mapped_column(Float, nullable=True)
    pe_ratio: Mapped[str] = mapped_column(String(32), nullable=False)
    dividend_yield: Mapped[str] = mapped_column(String(32), nullable=False)
    exchange: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    web_url: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class MarketReadCacheEntry(Base):
    __tablename__ = "market_read_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class StockFundamentals(Base):
    __tablename__ = "stock_fundamentals"
    __table_args__ = (UniqueConstraint("ticker", name="uq_stock_fundamentals_ticker"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="primary")
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    revenue_growth_ttm_yoy: Mapped[float | None] = mapped_column(Float, nullable=True)
    revenue_growth_3y: Mapped[float | None] = mapped_column(Float, nullable=True)
    revenue_growth_5y: Mapped[float | None] = mapped_column(Float, nullable=True)
    eps_growth_ttm_yoy: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_income_growth: Mapped[float | None] = mapped_column(Float, nullable=True)
    fcf_growth: Mapped[float | None] = mapped_column(Float, nullable=True)

    gross_margin_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    operating_margin_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_margin_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    ebitda_margin_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    roe_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    roa_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    roi_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)

    operating_cash_flow: Mapped[float | None] = mapped_column(Float, nullable=True)
    free_cash_flow: Mapped[float | None] = mapped_column(Float, nullable=True)
    free_cash_flow_per_share: Mapped[float | None] = mapped_column(Float, nullable=True)
    free_cash_flow_margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    cash_conversion: Mapped[float | None] = mapped_column(Float, nullable=True)
    capex_percent_revenue: Mapped[float | None] = mapped_column(Float, nullable=True)

    cash: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_debt: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_debt: Mapped[float | None] = mapped_column(Float, nullable=True)
    debt_to_equity: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_debt_to_ebitda: Mapped[float | None] = mapped_column(Float, nullable=True)
    interest_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    quick_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)

    pe_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    forward_pe: Mapped[float | None] = mapped_column(Float, nullable=True)
    peg_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_to_sales_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    ev_sales: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_to_book: Mapped[float | None] = mapped_column(Float, nullable=True)
    ev_ebitda_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    earnings_yield: Mapped[float | None] = mapped_column(Float, nullable=True)
    free_cash_flow_yield: Mapped[float | None] = mapped_column(Float, nullable=True)

    dividend_yield: Mapped[float | None] = mapped_column(Float, nullable=True)
    dividend_payout_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    dividend_growth: Mapped[float | None] = mapped_column(Float, nullable=True)
    share_count_change: Mapped[float | None] = mapped_column(Float, nullable=True)

    eps_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_income_per_share: Mapped[float | None] = mapped_column(Float, nullable=True)
    revenue_per_share: Mapped[float | None] = mapped_column(Float, nullable=True)
    book_value_per_share: Mapped[float | None] = mapped_column(Float, nullable=True)
    cash_per_share: Mapped[float | None] = mapped_column(Float, nullable=True)
    enterprise_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    shares_outstanding: Mapped[float | None] = mapped_column(Float, nullable=True)
    beta: Mapped[float | None] = mapped_column(Float, nullable=True)


class SignalSnapshot(Base):
    """One row per ticker per trading day: the rating that was computed for
    that day's latest bar. This is the audit trail that lets the app explain
    exactly how a rating changed from one trading day to the next."""

    __tablename__ = "signal_snapshots"
    __table_args__ = (UniqueConstraint("ticker", "bar_date", name="uq_signal_snapshots_ticker_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    bar_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    total_score: Mapped[int] = mapped_column(Integer, nullable=False)
    signal: Mapped[str] = mapped_column(String(16), nullable=False)
    trend_bias: Mapped[str] = mapped_column(String(16), nullable=False)
    factors: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
