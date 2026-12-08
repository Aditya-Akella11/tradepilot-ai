from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SignalSnapshot, StockProfile, User
from app.schemas import (
    AssistantAskIn,
    AssistantAskOut,
    MarketNewsBundleOut,
    IntradayOut,
    MarketOverviewOut,
    PriceStanceOut,
    ScreenerResponseOut,
    StockDetailOut,
    StockSummaryOut,
)
from app.security import get_current_user
from app.services.indicators import generate_assistant_answer
from app.services.market_service import (
    _apply_shock_hold,
    _load_bars,
    _load_bars_for_tickers,
    _summary_from_bars,
    get_intraday,
    get_market_news_bundle,
    get_market_overview,
    get_stock_detail,
)
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown
from app.services.price_stance import compute_price_stance
from app.services.screener_service import get_stock_screener

router = APIRouter(prefix="/api/market", tags=["market"])


def _parse_filter_values(
    raw: str | None,
    *,
    allowed: set[str],
    label: str,
    uppercase: bool = False,
) -> set[str]:
    if not raw:
        return set()
    values = {part.strip() for part in raw.split(",") if part.strip()}
    if uppercase:
        values = {value.upper() for value in values}
    invalid = values - allowed
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid {label}: {', '.join(sorted(invalid))}",
        )
    return values


@router.get("/overview", response_model=MarketOverviewOut)
def market_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_market_overview(db)


@router.get("/price-stance", response_model=PriceStanceOut)
def stock_price_stance(
    ticker: str = Query(min_length=1, max_length=16),
    price: float = Query(gt=0, allow_inf_nan=False),
    mode: Literal["bought", "considering"] = Query(default="bought"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    norm = ticker.strip().upper()
    profile = db.scalar(select(StockProfile).where(StockProfile.ticker == norm))
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticker not found - check the symbol and try again.",
        )

    bars = _load_bars(db, norm)
    if not bars:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No stored price history is available for this ticker.",
        )
    indicators = compute_indicators_from_bars(bars, include_series=False)
    breakdown = derive_signal_breakdown(
        float(bars[-1].close),
        indicators,
        bars,
        bars[-1].date,
        with_shock_hold=True,
    )
    previous_snapshot = db.scalar(
        select(SignalSnapshot)
        .where(
            SignalSnapshot.ticker == norm,
            SignalSnapshot.bar_date < bars[-1].date,
        )
        .order_by(SignalSnapshot.bar_date.desc())
        .limit(1)
    )
    breakdown, rating_held_by_shock = _apply_shock_hold(
        breakdown, previous_snapshot
    )
    summary = _summary_from_bars(
        profile,
        bars,
        "from_database",
        indicators=indicators,
        breakdown=breakdown,
    )
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No stored price history is available for this ticker.",
        )
    stance = compute_price_stance(
        signal=breakdown.signal,
        outlook=breakdown.trend_bias,
        latest_close=summary.price,
        buy_price=price,
        risk_level=summary.risk_level,
        five_day_change_percent=summary.five_day_change_percent,
        rating_held_by_shock=rating_held_by_shock,
        avg_daily_move_percent=breakdown.avg_daily_move_percent,
        mode=mode,
        sma200=(
            indicators.latest_sma200
            if len(bars) >= 200
            else None
        ),
    )
    if stance is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Price must be greater than zero.",
        )
    return stance


@router.get("/screener", response_model=ScreenerResponseOut)
def stock_screener(
    signal: list[str] | None = Query(default=None),
    trend_bias: str | None = Query(default=None, max_length=32),
    risk_levels: str | None = Query(default=None, max_length=64),
    sector: str | None = Query(default=None, max_length=120),
    min_market_cap: float | None = Query(default=None),
    max_market_cap: float | None = Query(default=None),
    rsi_min: float | None = Query(default=None, ge=0, le=100),
    rsi_max: float | None = Query(default=None, ge=0, le=100),
    trend_position: str | None = Query(default=None),
    q: str = Query(default="", max_length=60),
    sort: str = Query(default="score"),
    direction: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    allowed_sorts = {
        "score", "change_percent", "market_cap", "price", "ticker",
        "rsi", "price_vs_sma200_percent",
    }
    allowed_directions = {"asc", "desc"}
    allowed_positions = {"above_sma200", "below_sma200"}
    if sort not in allowed_sorts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid sort: {sort}",
        )
    if direction not in allowed_directions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid direction: {direction}",
        )
    if trend_position is not None and trend_position not in allowed_positions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid trend_position: {trend_position}",
        )

    selected_signal = None
    if signal:
        if len(signal) > 1 or "," in signal[0]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Choose at most one screener signal.",
            )
        value = signal[0].strip().upper()
        if value:
            if value not in {"BUY", "WATCH", "HOLD", "SELL"}:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid signal: {value}",
                )
            selected_signal = value

    return get_stock_screener(
        db,
        signal=selected_signal,
        trend_bias=_parse_filter_values(
            trend_bias, allowed={"Bullish", "Neutral", "Bearish"}, label="trend_bias"
        ),
        risk_levels=_parse_filter_values(
            risk_levels, allowed={"Low", "Moderate", "Elevated", "High"},
            label="risk_levels",
        ),
        sector=sector,
        min_market_cap=min_market_cap,
        max_market_cap=max_market_cap,
        rsi_min=rsi_min,
        rsi_max=rsi_max,
        trend_position=trend_position,
        q=q,
        sort=sort,
        direction=direction,
        page=page,
        page_size=page_size,
    )


@router.get("/stocks", response_model=list[StockSummaryOut])
def search_stocks(
    q: str = Query(default="", max_length=60),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    profiles = list(db.scalars(select(StockProfile).order_by(StockProfile.ticker.asc())).all())
    needle = q.strip().lower()
    if needle:
        profiles = [
            p
            for p in profiles
            if needle in p.ticker.lower()
            or needle in p.name.lower()
            or needle in p.sector.lower()
        ]

    bars_by_ticker = _load_bars_for_tickers(db, (profile.ticker for profile in profiles))
    results: list[StockSummaryOut] = []
    for p in profiles:
        summary = _summary_from_bars(
            p, bars_by_ticker.get(p.ticker, []), "from_database",
        )
        if summary is not None:
            results.append(summary)
    return results


@router.get("/stocks/{ticker}", response_model=StockDetailOut)
def stock_detail(
    ticker: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    detail = get_stock_detail(db, ticker)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticker not found - check the symbol and try again.",
        )
    return detail


@router.get("/stocks/{ticker}/intraday", response_model=IntradayOut)
def stock_intraday(
    ticker: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = get_intraday(db, ticker)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticker not found - check the symbol and try again.",
        )
    return result


@router.post("/stocks/{ticker}/assistant-ask", response_model=AssistantAskOut)
def ask_assistant(
    ticker: str,
    payload: AssistantAskIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    detail = get_stock_detail(db, ticker)
    profile = db.scalar(
        select(StockProfile).where(StockProfile.ticker == ticker.strip().upper())
    )
    if detail is None or profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticker '{ticker.upper()}' was not found.",
        )

    answer = generate_assistant_answer(
        risk_warnings=detail.risk_warnings,
        profile=profile,
        price=detail.price,
        change_percent=detail.change_percent,
        signal=detail.signal,
        trend_bias=detail.trend_bias,
        risk_level=detail.risk_level,
        indicators=detail.indicators,
        question=payload.question,
    )
    return AssistantAskOut(
        ticker=detail.ticker,
        question=payload.question,
        answer=answer,
    )


@router.get("/news", response_model=MarketNewsBundleOut)
def market_news(_: User = Depends(get_current_user)):
    return get_market_news_bundle()
