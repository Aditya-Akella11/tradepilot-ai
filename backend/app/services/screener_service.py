import json
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import SignalSnapshot, StockProfile
from app.schemas import ScreenerResponseOut, ScreenerStockOut
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown
from app.services.market_service import (
    _load_bars_for_tickers,
    _summary_from_bars,
    market_read_version,
)
from app.services.read_cache import (
    market_read_cache,
    persistent_cache_get,
    persistent_cache_key,
    persistent_cache_set,
)

logger = logging.getLogger(__name__)


def _build_screener_base(
    db: Session,
) -> tuple[list[tuple[ScreenerStockOut, float | None]], list[str]]:
    profiles = list(
        db.scalars(
            select(StockProfile)
            .where(StockProfile.is_active.is_(True))
            .order_by(StockProfile.ticker.asc())
        ).all()
    )
    sectors = list(
        db.scalars(
            select(StockProfile.sector)
            .where(StockProfile.is_active.is_(True))
            .distinct()
            .order_by(StockProfile.sector.asc())
        ).all()
    )
    tickers = [profile.ticker for profile in profiles]
    if not tickers:
        logger.info("Screener loaded 0 bar rows across 0 tickers")
        return [], sectors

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

        snapshot = snapshots_by_ticker.get(profile.ticker)
        score = breakdown.total_score
        if snapshot is not None and snapshot.bar_date == latest.date:
            score = snapshot.total_score
        matches.append(
            (
                ScreenerStockOut(
                    **summary.model_dump(),
                    score=score,
                    rsi=indicators.latest_rsi14,
                    price_vs_sma200_percent=price_vs_sma200_percent,
                ),
                profile.market_cap_billions,
            )
        )
    return matches, sectors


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
    version = market_read_version(db)
    cache_key = ("screener-base", version)
    cached = market_read_cache.get(cache_key)
    if cached is None:
        persistent_key = persistent_cache_key("screener-base", version)
        payload = persistent_cache_get(db, persistent_key)
        if payload:
            try:
                data = json.loads(payload)
                matches = [
                    (ScreenerStockOut.model_validate(item), cap)
                    for item, cap in data["matches"]
                ]
                sectors = list(data["sectors"])
                cached = (matches, sectors)
                market_read_cache.set(cache_key, cached)
                logger.info(
                    "Screener persistent cache hit loaded 0 bar rows across %d tickers",
                    len(matches),
                )
            except Exception:
                cached = None
        if cached is None:
            matches, sectors = _build_screener_base(db)
            market_read_cache.set(cache_key, (matches, sectors))
            persistent_cache_set(
                db,
                persistent_key,
                json.dumps(
                    {
                        "matches": [
                            [item.model_dump(mode="json"), cap]
                            for item, cap in matches
                        ],
                        "sectors": sectors,
                    }
                ),
            )
        else:
            matches, sectors = cached
    else:
        matches, sectors = cached
        logger.info(
            "Screener base cache hit loaded 0 bar rows across %d tickers",
            len(matches),
        )

    needle = q.strip().casefold()
    filtered = []
    for item, market_cap in matches:
        if sector and item.sector != sector:
            continue
        if min_market_cap is not None and (
            market_cap is None or market_cap < min_market_cap
        ):
            continue
        if max_market_cap is not None and (
            market_cap is None or market_cap > max_market_cap
        ):
            continue
        if needle and needle not in item.ticker.casefold() and needle not in item.name.casefold():
            continue
        if signal is not None and item.signal != signal:
            continue
        if trend_bias and item.trend_bias not in trend_bias:
            continue
        if risk_levels and item.risk_level not in risk_levels:
            continue
        if rsi_min is not None and item.rsi < rsi_min:
            continue
        if rsi_max is not None and item.rsi > rsi_max:
            continue
        if trend_position == "above_sma200" and (
            item.price_vs_sma200_percent is None or item.price_vs_sma200_percent <= 0
        ):
            continue
        if trend_position == "below_sma200" and (
            item.price_vs_sma200_percent is None or item.price_vs_sma200_percent >= 0
        ):
            continue
        filtered.append((item, market_cap))

    filtered.sort(key=lambda entry: entry[0].ticker)
    reverse = direction == "desc"
    if sort in {"market_cap", "price_vs_sma200_percent"}:

        def sort_value(entry: tuple[ScreenerStockOut, float | None]):
            return entry[1] if sort == "market_cap" else entry[0].price_vs_sma200_percent

        known_values = [entry for entry in filtered if sort_value(entry) is not None]
        unknown_values = [entry for entry in filtered if sort_value(entry) is None]
        known_values.sort(key=sort_value, reverse=reverse)
        filtered = known_values + unknown_values
    elif sort == "ticker":
        filtered.sort(key=lambda entry: entry[0].ticker, reverse=reverse)
    else:
        filtered.sort(key=lambda entry: getattr(entry[0], sort), reverse=reverse)

    total = len(filtered)
    start = (page - 1) * page_size
    return ScreenerResponseOut(
        total=total,
        page=page,
        page_size=page_size,
        items=[entry[0] for entry in filtered[start : start + page_size]],
        sectors=sectors,
    )
