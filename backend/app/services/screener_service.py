import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import SignalSnapshot, StockProfile
from app.schemas import ScreenerResponseOut, ScreenerStockOut
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown
from app.services.market_service import _load_bars_for_tickers, _summary_from_bars

logger = logging.getLogger(__name__)

def get_stock_screener(
    db: Session,
    *,
    signal: str | None,
    trend_bias: set[str],
    risk_levels: set[str],
    sector: str | None,
    min_market_cap: float | None,
    max_market_cap: float | None,
    rsi_min: float | None,
    rsi_max: float | None,
    trend_position: str | None,
    q: str,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
) -> ScreenerResponseOut:
    sectors = list(db.scalars(
        select(StockProfile.sector).distinct().order_by(StockProfile.sector.asc())
    ).all())
    profiles_query = select(StockProfile).order_by(StockProfile.ticker.asc())
    if sector:
        profiles_query = profiles_query.where(StockProfile.sector == sector)
    if min_market_cap is not None:
        profiles_query = profiles_query.where(
            StockProfile.market_cap_billions >= min_market_cap
        )
    if max_market_cap is not None:
        profiles_query = profiles_query.where(
            StockProfile.market_cap_billions <= max_market_cap
        )
    profiles = list(db.scalars(profiles_query).all())

    needle = q.strip().casefold()
    if needle:
        profiles = [
            profile
            for profile in profiles
            if needle in profile.ticker.casefold() or needle in profile.name.casefold()
        ]
    tickers = [profile.ticker for profile in profiles]
    if not tickers:
        logger.info("Screener loaded 0 bar rows across 0 tickers")
        return ScreenerResponseOut(
            total=0, page=page, page_size=page_size, items=[], sectors=sectors
        )

    bars_by_ticker = _load_bars_for_tickers(db, tickers)
    loaded_bar_rows = sum(len(ticker_bars) for ticker_bars in bars_by_ticker.values())
    logger.info(
        "Screener loaded %d bar rows across %d tickers",
        loaded_bar_rows,
        len(bars_by_ticker),
    )

    latest_snapshot_dates = (
        select(
            SignalSnapshot.ticker,
            func.max(SignalSnapshot.bar_date).label("bar_date"),
        )
        .where(SignalSnapshot.ticker.in_(tickers))
        .group_by(SignalSnapshot.ticker)
        .subquery()
    )
    snapshots = db.scalars(
        select(SignalSnapshot).join(
            latest_snapshot_dates,
            (SignalSnapshot.ticker == latest_snapshot_dates.c.ticker)
            & (SignalSnapshot.bar_date == latest_snapshot_dates.c.bar_date),
        )
    ).all()
    snapshots_by_ticker = {snapshot.ticker: snapshot for snapshot in snapshots}

    matches: list[tuple[ScreenerStockOut, float | None]] = []
    for profile in profiles:
        ticker_bars = bars_by_ticker.get(profile.ticker, [])
        if not ticker_bars:
            continue

        indicators = compute_indicators_from_bars(ticker_bars, include_series=False)
        latest = ticker_bars[-1]
        breakdown = derive_signal_breakdown(
            float(latest.close),
            indicators,
            ticker_bars,
            latest.date,
            with_shock_hold=False,
        )
        summary = _summary_from_bars(
            profile,
            ticker_bars,
            "from_database",
            indicators=indicators,
            breakdown=breakdown,
        )
        if summary is None:
            continue

        price_vs_sma200_percent = None
        if len(ticker_bars) >= 200 and indicators.latest_sma200:
            price_vs_sma200_percent = (
                (summary.price - indicators.latest_sma200)
                / indicators.latest_sma200
                * 100
            )

        if signal is not None and summary.signal != signal:
            continue
        if trend_bias and summary.trend_bias not in trend_bias:
            continue
        if risk_levels and summary.risk_level not in risk_levels:
            continue
        if rsi_min is not None and indicators.latest_rsi14 < rsi_min:
            continue
        if rsi_max is not None and indicators.latest_rsi14 > rsi_max:
            continue
        if trend_position == "above_sma200" and (
            price_vs_sma200_percent is None or price_vs_sma200_percent <= 0
        ):
            continue
        if trend_position == "below_sma200" and (
            price_vs_sma200_percent is None or price_vs_sma200_percent >= 0
        ):
            continue

        snapshot = snapshots_by_ticker.get(profile.ticker)
        score = breakdown.total_score
        if snapshot is not None and snapshot.bar_date == latest.date:
            score = snapshot.total_score
        matches.append((
            ScreenerStockOut(
                **summary.model_dump(),
                score=score,
                rsi=indicators.latest_rsi14,
                price_vs_sma200_percent=price_vs_sma200_percent,
            ),
            profile.market_cap_billions,
        ))

    matches.sort(key=lambda entry: entry[0].ticker)
    reverse = direction == "desc"
    if sort in {"market_cap", "price_vs_sma200_percent"}:
        def sort_value(entry: tuple[ScreenerStockOut, float | None]):
            return entry[1] if sort == "market_cap" else entry[0].price_vs_sma200_percent

        known_values = [entry for entry in matches if sort_value(entry) is not None]
        unknown_values = [entry for entry in matches if sort_value(entry) is None]
        known_values.sort(key=sort_value, reverse=reverse)
        matches = known_values + unknown_values
    elif sort == "ticker":
        matches.sort(key=lambda entry: entry[0].ticker, reverse=reverse)
    else:
        matches.sort(key=lambda entry: getattr(entry[0], sort), reverse=reverse)

    total = len(matches)
    start = (page - 1) * page_size
    return ScreenerResponseOut(
        total=total,
        page=page,
        page_size=page_size,
        items=[entry[0] for entry in matches[start : start + page_size]],
        sectors=sectors,
    )
