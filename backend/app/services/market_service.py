import json
import logging
import re
from datetime import date, datetime, time, timedelta
from typing import Iterable, NamedTuple, Sequence
from zoneinfo import ZoneInfo

from sqlalchemy import func, literal_column, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.adapters.market_data import (
    INDEX_PROXIES,
    MarketDataConfigurationError,
    MarketDataRequestError,
    get_market_data_adapter,
)
from app.adapters.market_data import DailyBarData
from app.config import get_settings
from app.models import ApiFetchLog, PriceBarDaily, SignalSnapshot, StockFundamentals, StockProfile
from app.schemas import (
    FlippedFactorOut,
    ScoreTrendPointOut,
    CandleBarOut,
    DailyMarketTrendOut,
    DataSourceBadge,
    EconomicEventOut,
    IntradayPointOut,
    MarketIndexOut,
    MarketNewsBundleOut,
    MarketNewsItemOut,
    MarketOverviewOut,
    SectorTrendOut,
    SignalBreakdownOut,
    StockDetailOut,
    StockSummaryOut,
    FundamentalsSummaryOut,
)
from app.services.cache import quote_cache
from app.services.fundamentals_service import compute_fundamentals
from app.services.read_cache import (
    market_read_cache,
    persistent_cache_get,
    persistent_cache_key,
    persistent_cache_set,
)
from app.services.indicators import (
    compute_indicators_from_bars,
    derive_ai_summary,
    derive_beginner_one_liner,
    derive_key_points,
    derive_opportunities,
    derive_risk_warnings,
    derive_signal_breakdown,
)

logger = logging.getLogger(__name__)
SUMMARY_BAR_LIMIT = 260


def market_read_version(db: Session) -> tuple:
    version_values = db.execute(
        select(
            select(func.max(StockProfile.id)).scalar_subquery(),
            select(func.max(PriceBarDaily.id)).scalar_subquery(),
            select(func.max(PriceBarDaily.date)).scalar_subquery(),
            select(func.max(StockFundamentals.id)).scalar_subquery(),
            select(func.max(StockFundamentals.fetched_at)).scalar_subquery(),
            select(func.max(SignalSnapshot.id)).scalar_subquery(),
            select(func.max(SignalSnapshot.bar_date)).scalar_subquery(),
            select(func.max(ApiFetchLog.id)).scalar_subquery(),
        )
    ).one()
    settings = get_settings()
    return (
        effective_target_date(),
        settings.reference_today,
        settings.historical_cutoff_date,
        *version_values,
    )


class PriceBarRow(NamedTuple):
    ticker: str
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


def _bar_from_row(row) -> PriceBarRow:
    return PriceBarRow(
        ticker=row.ticker,
        date=row.date,
        open=row.open,
        high=row.high,
        low=row.low,
        close=row.close,
        volume=row.volume,
    )


def _load_bars_for_tickers(
    db: Session,
    tickers: Iterable[str],
) -> dict[str, list[PriceBarRow]]:
    ticker_list = list(dict.fromkeys(tickers))
    if not ticker_list:
        return {}

    ranked_bars = (
        select(
            PriceBarDaily.ticker.label("ticker"),
            PriceBarDaily.date.label("date"),
            PriceBarDaily.open.label("open"),
            PriceBarDaily.high.label("high"),
            PriceBarDaily.low.label("low"),
            PriceBarDaily.close.label("close"),
            PriceBarDaily.volume.label("volume"),
            func.row_number().over(
                partition_by=PriceBarDaily.ticker,
                order_by=PriceBarDaily.date.desc(),
            ).label("row_number"),
        )
        .where(PriceBarDaily.ticker.in_(ticker_list))
        .subquery()
    )
    rows = db.execute(
        select(
            ranked_bars.c.ticker,
            ranked_bars.c.date,
            ranked_bars.c.open,
            ranked_bars.c.high,
            ranked_bars.c.low,
            ranked_bars.c.close,
            ranked_bars.c.volume,
        )
        .where(ranked_bars.c.row_number <= SUMMARY_BAR_LIMIT)
        .order_by(ranked_bars.c.ticker.asc(), ranked_bars.c.date.asc())
    ).all()
    bars_by_ticker: dict[str, list[PriceBarRow]] = {}
    for row in rows:
        bars_by_ticker.setdefault(row.ticker, []).append(_bar_from_row(row))
    return bars_by_ticker


def _load_chart_bars(db: Session, ticker: str) -> list[PriceBarRow]:
    rows = db.execute(
        select(
            PriceBarDaily.ticker,
            PriceBarDaily.date,
            PriceBarDaily.open,
            PriceBarDaily.high,
            PriceBarDaily.low,
            PriceBarDaily.close,
            PriceBarDaily.volume,
        )
        .where(PriceBarDaily.ticker == ticker)
        .order_by(PriceBarDaily.date.asc())
    ).all()
    return [_bar_from_row(row) for row in rows]


def _load_latest_bar(db: Session, ticker: str) -> tuple[date, float] | None:
    row = db.execute(
        select(PriceBarDaily.date, PriceBarDaily.close)
        .where(PriceBarDaily.ticker == ticker)
        .order_by(PriceBarDaily.date.desc())
        .limit(1)
    ).first()
    return (row.date, float(row.close)) if row else None


TICKER_PATTERN = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")
MARKET_CLOSE_HOUR_ET = 16  # nightly-final: a day counts as completed after 18:00 ET


class TickerNotFoundError(Exception):
    """Raised when a symbol is not a real ticker at the providers."""


def is_valid_ticker_format(ticker: str) -> bool:
    return bool(TICKER_PATTERN.match(ticker.strip().upper()))


def last_completed_trading_day(now: datetime | None = None) -> date:
    """Most recent U.S. trading day whose final daily bar is complete.

    A day only counts once the market is well past close (18:00 ET), so an
    intraday/incomplete bar is never treated - or stored - as a final daily bar.
    """
    et_now = now.astimezone(ZoneInfo("America/New_York")) if now else datetime.now(ZoneInfo("America/New_York"))
    day = et_now.date()
    if et_now.time() < time(MARKET_CLOSE_HOUR_ET, 0):
        day -= timedelta(days=1)
    while day.weekday() >= 5:  # Saturday/Sunday -> back to Friday
        day -= timedelta(days=1)
    return day


def effective_target_date() -> date:
    """Bars are only ever fetched/stored up to the last completed trading day,
    capped by the app's configured reference date."""
    settings = get_settings()
    return min(settings.reference_today, last_completed_trading_day())


def upsert_bars_bulk(db: Session, bars: list[DailyBarData]) -> tuple[int, int]:
    """Idempotent upsert by (ticker, date). Returns (inserted_count, updated_count)."""
    if not bars:
        return 0, 0

    deduped: dict[tuple[str, date], DailyBarData] = {}
    for b in bars:
        deduped[(b.ticker.strip().upper(), b.date)] = DailyBarData(
            ticker=b.ticker.strip().upper(),
            date=b.date,
            open=float(b.open),
            high=float(b.high),
            low=float(b.low),
            close=float(b.close),
            volume=int(b.volume),
        )
    unique_bars = list(deduped.values())

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    inserted = updated = 0
    chunk_size = 1000 if dialect_name == "postgresql" else 100
    for idx in range(0, len(unique_bars), chunk_size):
        chunk = unique_bars[idx : idx + chunk_size]
        existing = {}
        if dialect_name != "postgresql":
            keys = [(b.ticker, b.date) for b in chunk]
            existing_rows = db.execute(
                select(
                    PriceBarDaily.ticker,
                    PriceBarDaily.date,
                    PriceBarDaily.open,
                    PriceBarDaily.high,
                    PriceBarDaily.low,
                    PriceBarDaily.close,
                    PriceBarDaily.volume,
                ).where(tuple_(PriceBarDaily.ticker, PriceBarDaily.date).in_(keys))
            ).all()
            existing = {
                (row.ticker, row.date): row
                for row in existing_rows
            }
            for bar in chunk:
                row = existing.get((bar.ticker, bar.date))
                if row is None:
                    inserted += 1
                elif any(
                    current != incoming
                    for current, incoming in (
                        (row.open, bar.open),
                        (row.high, bar.high),
                        (row.low, bar.low),
                        (row.close, bar.close),
                        (row.volume, bar.volume),
                    )
                ):
                    updated += 1

        rows = [
            {
                "ticker": b.ticker,
                "date": b.date,
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": b.volume,
            }
            for b in chunk
        ]
        if dialect_name == "postgresql":
            stmt = pg_insert(PriceBarDaily).values(rows)
        elif dialect_name == "sqlite":
            stmt = sqlite_insert(PriceBarDaily).values(rows)
        else:
            for b in chunk:
                row = existing.get((b.ticker, b.date))
                if row is None:
                    db.add(
                        PriceBarDaily(
                            ticker=b.ticker,
                            date=b.date,
                            open=b.open,
                            high=b.high,
                            low=b.low,
                            close=b.close,
                            volume=b.volume,
                        )
                    )
                else:
                    row.open, row.high, row.low = b.open, b.high, b.low
                    row.close, row.volume = b.close, b.volume
            continue

        stmt = stmt.on_conflict_do_update(
            index_elements=["ticker", "date"],
            set_={
                "open": stmt.excluded.open,
                "high": stmt.excluded.high,
                "low": stmt.excluded.low,
                "close": stmt.excluded.close,
                "volume": stmt.excluded.volume,
            },
            where=or_(
                PriceBarDaily.open != stmt.excluded.open,
                PriceBarDaily.high != stmt.excluded.high,
                PriceBarDaily.low != stmt.excluded.low,
                PriceBarDaily.close != stmt.excluded.close,
                PriceBarDaily.volume != stmt.excluded.volume,
            ),
        )
        if dialect_name == "postgresql":
            inserted_flags = db.execute(
                stmt.returning(literal_column("(xmax = 0)"))
            ).scalars()
            for was_inserted in inserted_flags:
                if was_inserted:
                    inserted += 1
                else:
                    updated += 1
        else:
            db.execute(stmt)
    db.commit()
    return inserted, updated


def _save_bars_idempotent(db: Session, bars: list[DailyBarData]) -> int:
    """Insert missing daily bars or update revised bars by (ticker, date)."""
    inserted, updated = upsert_bars_bulk(db, bars)
    return inserted + updated


def _load_bars(db: Session, ticker: str) -> list[PriceBarRow]:
    return _load_bars_for_tickers(db, [ticker]).get(ticker, [])


def ensure_ticker_bars_up_to_today(
    db: Session,
    ticker: str,
    *,
    adapter=None,
    latest_known: tuple[date | None, float | None] | None = None,
    load_chart_bars: bool = True,
) -> tuple[list[PriceBarRow], DataSourceBadge]:
    """Database-first gap-fill (the on-search safety net).

    - Bars already in PostgreSQL are served directly; no API call is made.
    - Only missing *completed* trading days are fetched once, saved
      idempotently, and logged in api_fetch_log.
      The unique (ticker, date) constraint plus the fetch log keep concurrent
      searches from duplicating stored bars.
    - Live intraday quotes are never written here as daily bars: fetching
      stops at the last completed trading day.
    """
    settings = get_settings()
    norm_ticker = ticker.strip().upper()
    target = effective_target_date()

    bars = _load_chart_bars(db, norm_ticker) if load_chart_bars else []
    if latest_known is not None and not load_chart_bars:
        latest_db_date, last_known_close = latest_known
    elif load_chart_bars:
        latest_db_date = bars[-1].date if bars else None
        last_known_close = float(bars[-1].close) if bars else None
    else:
        latest_bar = _load_latest_bar(db, norm_ticker)
        latest_db_date, last_known_close = (
            latest_bar if latest_bar is not None else (None, None)
        )
    if latest_db_date is not None and latest_db_date >= target:
        return bars, "from_database"

    fetch_start = (
        settings.history_start_date
        if latest_db_date is None
        else latest_db_date + timedelta(days=1)
    )
    if fetch_start > target:
        return bars, "from_database"

    adapter = adapter or get_market_data_adapter()
    try:
        fetched_bars = adapter.fetch_daily_bars(
            ticker=norm_ticker,
            start_date=fetch_start,
            end_date=target,
        )
    except TypeError:
        # Test doubles written against the older 4-argument signature.
        fetched_bars = adapter.fetch_daily_bars(  # type: ignore[call-arg]
            ticker=norm_ticker,
            start_date=fetch_start,
            end_date=target,
            last_known_close=last_known_close,
        )
    # Never persist a bar dated after the last completed trading day.
    fetched_bars = [b for b in fetched_bars if b.date <= target]
    saved_count = _save_bars_idempotent(db, fetched_bars)

    adapter_name = getattr(adapter, "last_bars_provider", "") or adapter.name
    db.add(
        ApiFetchLog(
            ticker=norm_ticker,
            fetch_type="daily_bars",
            adapter_name=adapter_name,
            date_from=fetch_start,
            date_to=target,
            bars_saved=saved_count,
            status="success",
            detail=(
                f"Fetched missing completed daily bars ({fetch_start} to {target}) "
                f"and saved {saved_count} row(s) to PostgreSQL."
            ),
        )
    )
    db.commit()

    if fetched_bars:
        latest_fetched = fetched_bars[-1]
        quote_cache.set_quote(
            norm_ticker,
            {
                "date": latest_fetched.date.isoformat(),
                "close": latest_fetched.close,
                "volume": latest_fetched.volume,
            },
        )
        if load_chart_bars:
            bars = _load_chart_bars(db, norm_ticker)
        return bars, "fetched_live_and_saved"

    return bars, "from_database"


def upsert_stock_fundamentals(db: Session, ticker: str, data) -> StockFundamentals:
    existing = db.scalar(select(StockFundamentals).where(StockFundamentals.ticker == ticker))
    if existing is None:
        existing = StockFundamentals(ticker=ticker, source="primary")
        db.add(existing)
    for column in StockFundamentals.__table__.columns:
        name = column.name
        if name in {"id", "ticker", "source", "fetched_at"}:
            continue
        setattr(existing, name, getattr(data, name, None))
    existing.source = "primary"
    existing.fetched_at = datetime.now(ZoneInfo("UTC"))
    db.commit()
    db.refresh(existing)
    return existing


def ensure_stock_profile(db: Session, ticker: str) -> StockProfile:
    """On-demand ticker onboarding.

    If the ticker has no stock_profiles row, validate it against the live
    configured market-data sources (profile, then quote). Unknown symbols raise
    TickerNotFoundError and nothing is written. Valid symbols get a profile
    row built from a live market-data profile, after which
    ensure_ticker_bars_up_to_today stores their real history.
    """
    norm = ticker.strip().upper()
    if not is_valid_ticker_format(norm):
        raise TickerNotFoundError(norm)

    existing = db.scalar(select(StockProfile).where(StockProfile.ticker == norm))
    if existing is not None:
        return existing

    adapter = get_market_data_adapter()
    profile_data = None
    fundamentals_data = None
    try:
        combined = getattr(adapter, "fetch_company_profile_and_fundamentals", None)
        if combined is not None:
            profile_data, fundamentals_data = combined(norm)
        else:
            profile_data = adapter.fetch_company_profile(norm)
    except MarketDataRequestError:
        profile_data = None

    if profile_data is None:
        # Profile endpoint had nothing - the symbol is only real if a quote exists.
        try:
            quote = adapter.fetch_quote(norm)
            if not quote or quote.price <= 0:
                raise TickerNotFoundError(norm)
        except MarketDataRequestError as exc:
            raise TickerNotFoundError(norm) from exc
        profile = StockProfile(
            ticker=norm, name=norm, sector="Unknown",
            market_cap="-", pe_ratio="-", dividend_yield="-",
            exchange="", currency="", web_url="",
        )
    else:
        profile = StockProfile(
            ticker=norm,
            name=profile_data.name,
            sector=profile_data.sector,
            market_cap=profile_data.market_cap,
            market_cap_billions=profile_data.market_cap_billions,
            pe_ratio=profile_data.pe_ratio,
            dividend_yield=profile_data.dividend_yield,
            exchange=profile_data.exchange,
            currency=profile_data.currency,
            web_url=profile_data.web_url,
        )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    if fundamentals_data is not None:
        upsert_stock_fundamentals(db, norm, fundamentals_data)
    return profile


def _source_label(badge: DataSourceBadge) -> str:
    return (
        "Fetched live & saved"
        if badge == "fetched_live_and_saved"
        else "From database"
    )


def _apply_shock_hold(
    breakdown: SignalBreakdownOut,
    previous_snapshot: SignalSnapshot | None,
) -> tuple[SignalBreakdownOut, bool]:
    if not breakdown.is_shock_day:
        return breakdown, False
    if previous_snapshot is None:
        return breakdown.model_copy(update={
            "stability_label": "Shock day - rating held, provisional score unconfirmed",
            "stability_warning": None,
        }), True
    if previous_snapshot.signal != breakdown.raw_signal:
        return breakdown.model_copy(update={
            "signal": previous_snapshot.signal,
            "trend_bias": previous_snapshot.trend_bias,
            "stability_label": "Shock day - rating held, provisional score unconfirmed",
            "stability_warning": None,
        }), True
    return breakdown, False


def _summary_from_bars(
    profile: StockProfile,
    bars: Sequence[PriceBarRow],
    data_source: DataSourceBadge,
    *,
    indicators=None,
    breakdown=None,
) -> StockSummaryOut | None:
    if not bars:
        return None
    indicators = indicators or compute_indicators_from_bars(bars)
    latest = bars[-1]
    prev = bars[-2] if len(bars) >= 2 else latest
    price = float(latest.close)
    change = round(price - float(prev.close), 2)
    change_pct = round((change / max(0.01, float(prev.close))) * 100, 2)
    five_day_change_pct = None
    if len(bars) >= 6 and float(bars[-6].close):
        five_day_change_pct = round((price / float(bars[-6].close) - 1) * 100, 2)
    recent_252 = bars[-252:]
    week52_high = round(max(float(b.high) for b in recent_252), 2)
    week52_low = round(min(float(b.low) for b in recent_252), 2)
    breakdown = breakdown or derive_signal_breakdown(
        price, indicators, bars, latest.date, with_shock_hold=False
    )
    return StockSummaryOut(
        ticker=profile.ticker,
        name=profile.name,
        sector=profile.sector,
        price=price,
        change=change,
        change_percent=change_pct,
        five_day_change_percent=five_day_change_pct,
        market_cap=profile.market_cap,
        pe_ratio=profile.pe_ratio,
        dividend_yield=profile.dividend_yield,
        week52_high=week52_high,
        week52_low=week52_low,
        signal=breakdown.signal,
        trend_bias=breakdown.trend_bias,
        confidence_score=breakdown.confidence_score,
        risk_level=breakdown.risk_level,
        beginner_one_liner=derive_beginner_one_liner(
            profile.ticker, price, indicators, breakdown.signal, breakdown.trend_bias
        ),
        data_source=data_source,
        data_source_label=_source_label(data_source),
        latest_bar_date=latest.date,
    )


def build_stock_summary(db: Session, profile: StockProfile) -> StockSummaryOut | None:
    bars = _load_bars(db, profile.ticker)
    return _summary_from_bars(profile, bars, "from_database")



def _market_shock(db: Session) -> tuple[bool, float | None]:
    """Broad-market shock check from stored SPY/QQQ daily bars.

    Returns (is_shock, largest absolute proxy move %) - a shock is either
    proxy moving >= 3% on its latest stored trading day.
    """
    moves: list[float] = []
    for proxy in ("SPY", "QQQ"):
        rows = (
            db.query(PriceBarDaily)
            .filter(PriceBarDaily.ticker == proxy)
            .order_by(PriceBarDaily.bar_date.desc())
            .limit(2)
            .all()
        )
        if len(rows) == 2 and float(rows[1].close):
            moves.append((float(rows[0].close) - float(rows[1].close)) / float(rows[1].close) * 100)
    if not moves:
        return False, None
    biggest = max(moves, key=abs)
    return abs(biggest) >= 3, biggest


def _enrich_breakdown_with_snapshot(db: Session, ticker: str, breakdown, bar_date):
    """Compare today's breakdown with the previous trading day's snapshot,
    fill in the change/stability fields, then upsert today's snapshot.

    Snapshots are written ONLY here - for the current latest-bar breakdown
    in get_stock_detail - never for historical/backtest computations.
    """
    prev = db.scalar(
        select(SignalSnapshot)
        .where(SignalSnapshot.ticker == ticker, SignalSnapshot.bar_date < bar_date)
        .order_by(SignalSnapshot.bar_date.desc())
        .limit(1)
    )

    updates: dict = {}
    if prev is None:
        updates.update(
            previous_date=None, previous_score=None, previous_signal=None,
            score_change=None, flipped_factors=[],
            stability_label="First rating for this stock",
            stability_warning=None,
        )
    else:
        change = breakdown.total_score - prev.total_score
        try:
            prev_factors = {f["indicator"]: f for f in json.loads(prev.factors or "[]")}
        except ValueError:
            prev_factors = {}
        flipped = []
        for f in breakdown.factors:
            pf = prev_factors.get(f.indicator)
            if pf is not None and pf.get("points") != f.points:
                flipped.append(FlippedFactorOut(
                    indicator=f.indicator,
                    previous_points=int(pf.get("points", 0)),
                    current_points=f.points,
                    explanation=(
                        f"{f.indicator} changed from {int(pf.get('points', 0)):+d} to "
                        f"{f.points:+d}: {f.explanation}"
                    ),
                ))
        if breakdown.signal == prev.signal:
            label = "Confirmed - same rating as previous trading day"
            warning = None
        elif abs(change) >= 4:
            label = "Large one-day change - unconfirmed, use caution"
            warning = (
                f"This rating swung by {change:+d} points in one trading day. That usually "
                "happens when the price gaps across several averages at once - for example "
                "after earnings or major news. The factor list below shows exactly what "
                "flipped. Treat the new rating as unconfirmed until it holds for a second "
                "trading day."
            )
        else:
            label = "Changed today - unconfirmed"
            warning = (
                f"This rating changed today ({prev.signal} -> {breakdown.signal}, "
                f"{change:+d} points). One day is not a trend - treat the new rating as "
                "unconfirmed until it holds for a second trading day."
            )
        updates.update(
            previous_date=prev.bar_date,
            previous_score=prev.total_score,
            previous_signal=prev.signal,
            score_change=change,
            flipped_factors=flipped,
            stability_label=label,
            stability_warning=warning,
        )

    enriched = breakdown.model_copy(update=updates)
    enriched, _ = _apply_shock_hold(enriched, prev)

    factors_json = json.dumps([f.model_dump() for f in enriched.factors])
    existing = db.scalar(
        select(SignalSnapshot).where(
            SignalSnapshot.ticker == ticker, SignalSnapshot.bar_date == bar_date
        )
    )
    if existing is None:
        db.add(SignalSnapshot(
            ticker=ticker, bar_date=bar_date, total_score=enriched.total_score,
            signal=enriched.signal, trend_bias=enriched.trend_bias, factors=factors_json,
        ))
    else:
        existing.total_score = enriched.total_score
        existing.signal = enriched.signal
        existing.trend_bias = enriched.trend_bias
        existing.factors = factors_json
    db.commit()

    # Item 12: the recent rating path (oldest -> newest, ending today) so
    # a step-down is visible while it develops, not just after the fact.
    recent_snaps = list(db.scalars(
        select(SignalSnapshot)
        .where(SignalSnapshot.ticker == ticker, SignalSnapshot.bar_date <= bar_date)
        .order_by(SignalSnapshot.bar_date.desc())
        .limit(10)
    ).all())
    trend = [
        ScoreTrendPointOut(date=s.bar_date, score=s.total_score, signal=s.signal)
        for s in reversed(recent_snaps)
    ]
    return enriched.model_copy(update={"score_trend": trend})


def get_stock_detail(db: Session, ticker: str) -> StockDetailOut | None:
    norm = ticker.strip().upper()
    if not is_valid_ticker_format(norm):
        return None
    try:
        profile = ensure_stock_profile(db, norm)
    except TickerNotFoundError:
        return None

    try:
        bars, data_source = ensure_ticker_bars_up_to_today(db, norm)
    except Exception:
        db.rollback()
        bars = _load_chart_bars(db, norm)
        if not bars:
            raise
        data_source = "from_database"
        logger.exception("Gap-fill failed for %s; serving stored bars", norm)
    summary = _summary_from_bars(profile, bars, data_source)
    if summary is None:
        return None

    indicators = compute_indicators_from_bars(bars)
    price = summary.price
    risk_warnings = derive_risk_warnings(price, indicators, bars, summary.risk_level)
    breakdown = derive_signal_breakdown(
        price, indicators, bars, bars[-1].date if bars else None
    )
    if bars:
        breakdown = _enrich_breakdown_with_snapshot(db, norm, breakdown, bars[-1].date)

    try:
        fundamentals = compute_fundamentals(db, norm)
    except Exception:
        db.rollback()
        logger.exception("Fundamentals summary failed for %s", norm)
        fundamentals = {
            "ticker": norm,
            "company": profile.name,
            "industry": profile.sector,
            "market_cap": profile.market_cap,
            "market_cap_billions": profile.market_cap_billions,
            "latest_close": summary.price,
            "latest_close_date": summary.latest_bar_date,
            "technical_signal": summary.signal,
            "technical_signal_date": summary.latest_bar_date,
            "quality_score": None,
            "quality_label": "Insufficient data",
            "valuation_score": None,
            "valuation_label": "Insufficient data",
            "category_scores": {},
            "key_metrics": {},
            "fcf_yield": None,
            "data_coverage": {"available": 0, "total": 47, "percent": 0.0},
            "fetched_at": None,
            "combined_title": "Fundamentals temporarily unavailable",
            "warnings": ["Fundamentals summary could not be loaded."],
            "source": None,
        }
    fundamentals.pop("row", None)
    fundamentals_summary = FundamentalsSummaryOut(**fundamentals)

    return StockDetailOut(
        **summary.model_dump(),
        ai_summary=derive_ai_summary(
            profile.name, profile.ticker, price, indicators,
            summary.signal, summary.trend_bias, summary.risk_level,
        ),
        key_bullish_points=derive_key_points(price, indicators),
        risk_warnings=risk_warnings,
        opportunities=derive_opportunities(price, indicators, summary.signal),
        history=[
            CandleBarOut(
                date=b.date, open=float(b.open), high=float(b.high),
                low=float(b.low), close=float(b.close), volume=int(b.volume),
            )
            for b in bars
        ],
        indicators=indicators,
        signal_breakdown=breakdown,
        fundamentals_summary=fundamentals_summary,
    )


def _index_from_bars(
    symbol: str, name: str, short_desc: str, bars: Sequence[PriceBarRow]
) -> MarketIndexOut | None:
    if not bars:
        return None
    latest = bars[-1]
    prev = bars[-2] if len(bars) >= 2 else latest
    value = float(latest.close)
    change = round(value - float(prev.close), 2)
    change_pct = round((change / max(0.01, float(prev.close))) * 100, 2)
    return MarketIndexOut(
        id=symbol.lower(), symbol=symbol, name=name, short_desc=short_desc,
        value=value, change=change, change_percent=change_pct,
        sparkline=[float(b.close) for b in bars[-30:]],
        provider_label="ETF proxy - daily bars stored in PostgreSQL",
    )


def get_market_overview(db: Session) -> MarketOverviewOut:
    version = market_read_version(db)
    key = ("market-overview", version)
    cached = market_read_cache.get(key)
    if cached is not None:
        logger.info("Market overview cache hit loaded 0 bar rows")
        return cached
    persistent_key = persistent_cache_key("market-overview", version)
    payload = persistent_cache_get(db, persistent_key)
    if payload:
        try:
            result = MarketOverviewOut.model_validate_json(payload)
            market_read_cache.set(key, result)
            logger.info("Market overview persistent cache hit loaded 0 bar rows")
            return result
        except Exception:
            pass
    result = _build_market_overview(db)
    market_read_cache.set(key, result)
    persistent_cache_set(db, persistent_key, result.model_dump_json())
    return result


def _build_market_overview(db: Session) -> MarketOverviewOut:
    settings = get_settings()

    profiles = list(
        db.scalars(
            select(StockProfile)
            .where(StockProfile.is_active.is_(True))
            .order_by(StockProfile.ticker.asc())
        ).all()
    )
    requested_tickers = [profile.ticker for profile in profiles]
    requested_tickers.extend(symbol for symbol, *_ in INDEX_PROXIES)
    bars_by_ticker = _load_bars_for_tickers(db, requested_tickers)
    stocks: list[StockSummaryOut] = []
    for p in profiles:
        summary = _summary_from_bars(
            p, bars_by_ticker.get(p.ticker, []), "from_database",
        )
        if summary is not None:
            stocks.append(summary)

    indices: list[MarketIndexOut] = []
    proxy_bars: dict[str, list[PriceBarRow]] = {}
    for symbol, _sym, name, desc in INDEX_PROXIES:
        bars = bars_by_ticker.get(symbol, [])
        proxy_bars[symbol] = bars
        idx = _index_from_bars(symbol, name, desc, bars)
        if idx is not None:
            indices.append(idx)

    loaded_bar_rows = sum(len(bars) for bars in bars_by_ticker.values())
    logger.info(
        "Market overview loaded %d bar rows across %d profiles and %d index proxies",
        loaded_bar_rows,
        len(profiles),
        sum(1 for symbol, *_ in INDEX_PROXIES if symbol in bars_by_ticker),
    )

    # Daily trends computed from the tracked stocks + proxy bars actually stored.
    advancing = sum(1 for s in stocks if s.change > 0)
    declining = sum(1 for s in stocks if s.change < 0)
    unchanged = sum(1 for s in stocks if s.change == 0)

    sector_map: dict[str, list[float]] = {}
    for s in stocks:
        sector_map.setdefault(s.sector, []).append(s.change_percent)
    sectors = [
        SectorTrendOut(
            sector=sector,
            change_percent=round(sum(vals) / len(vals), 2),
            mood="Positive" if sum(vals) / len(vals) > 0.25 else "Negative" if sum(vals) / len(vals) < -0.25 else "Mixed",
            beginner_note="Average latest-session move across the tracked stocks in this sector.",
        )
        for sector, vals in sorted(sector_map.items())
    ]

    # Recent daily closes for the three proxy ETFs, aligned on SPY's dates.
    points: list[IntradayPointOut] = []
    spy_bars = proxy_bars.get("SPY", [])[-20:]
    qqq_by_date = {b.date: float(b.close) for b in proxy_bars.get("QQQ", [])}
    dia_by_date = {b.date: float(b.close) for b in proxy_bars.get("DIA", [])}
    last_qqq = last_dia = None
    for b in spy_bars:
        last_qqq = qqq_by_date.get(b.date, last_qqq)
        last_dia = dia_by_date.get(b.date, last_dia)
        if last_qqq is None or last_dia is None:
            continue
        points.append(IntradayPointOut(
            time=b.date.isoformat(), sp500=float(b.close), nasdaq=last_qqq, dow=last_dia,
        ))

    idx_text = ", ".join(
        f"{i.symbol} {i.change_percent:+.2f}%" for i in indices
    ) or "no index proxy data stored yet"
    headline = f"Latest completed session ({effective_target_date().isoformat()}): {idx_text}"
    summary = (
        f"Across {len(stocks)} tracked stocks, {advancing} advanced and {declining} declined "
        f"in the latest stored session. Headline index figures use SPY, QQQ and DIA as ETF proxies "
        "for the S&P 500, Nasdaq-100 and Dow Jones Industrial Average; all values come from daily "
        "bars stored in PostgreSQL."
    )

    return MarketOverviewOut(
        reference_today=settings.reference_today,
        historical_cutoff=settings.historical_cutoff_date,
        provider_label="PostgreSQL stored daily bars and live market data",
        indices=indices,
        daily_trends=DailyMarketTrendOut(
            headline=headline, summary=summary,
            advancing_count=advancing, declining_count=declining, unchanged_count=unchanged,
            intraday_points=points, sectors=sectors,
        ),
        stocks=stocks,
    )


def get_intraday(db: Session, ticker: str):
    """Intraday candles for the last completed trading day.

    Returns (IntradayOut, None) or (None, "not_found"). When the provider
    returns no intraday data the response is honest: available=False and an
    explanatory label - points are never invented.
    """
    from app.schemas import IntradayCandlePointOut, IntradayOut
    norm = ticker.strip().upper()
    if not is_valid_ticker_format(norm):
        return None
    try:
        ensure_stock_profile(db, norm)
    except TickerNotFoundError:
        return None
    adapter = get_market_data_adapter()
    day = effective_target_date()
    try:
        points, label = adapter.fetch_intraday_candles(norm, day)  # type: ignore[attr-defined]
    except MarketDataConfigurationError as exc:
        points, label = [], str(exc)
    return IntradayOut(
        ticker=norm, day=day, available=bool(points), provider_label=label,
        points=[
            IntradayCandlePointOut(
                time=pt.time, open=pt.open, high=pt.high,
                low=pt.low, close=pt.close, volume=pt.volume,
            )
            for pt in points
        ],
    )


def get_market_news_bundle() -> MarketNewsBundleOut:
    settings = get_settings()
    adapter = get_market_data_adapter()
    try:
        news_data, news_status = adapter.fetch_general_news()
    except MarketDataConfigurationError as exc:
        news_data, news_status = [], str(exc)
    start = settings.reference_today
    end = settings.reference_today + timedelta(days=45)
    try:
        events_data, events_status = adapter.fetch_economic_events(start, end)
    except MarketDataConfigurationError as exc:
        events_data, events_status = [], str(exc)
    return MarketNewsBundleOut(
        news=[
            MarketNewsItemOut(
                id=n.id, title=n.title, summary=n.summary, category=n.category,
                published_label=n.published_label, related_tickers=n.related_tickers,
                source_label=n.source_label, url=n.url,
            )
            for n in news_data
        ],
        economic_events=[
            EconomicEventOut(
                id=e.id, title=e.title, date_label=e.date_label, time_label=e.time_label,
                importance=e.importance, forecast_label=e.forecast_label,
                previous_label=e.previous_label, country=e.country,
            )
            for e in events_data
        ],
        provider_label="Primary market data",
        status_label=f"{news_status} | {events_status}",
    )
