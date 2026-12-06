from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import StockProfile, User
from app.schemas import (
    AssistantAskIn,
    AssistantAskOut,
    MarketNewsBundleOut,
    IntradayOut,
    MarketOverviewOut,
    ScreenerResponseOut,
    StockDetailOut,
    StockSummaryOut,
)
from app.security import get_current_user
from app.services.indicators import generate_assistant_answer
from app.services.market_service import (
    build_stock_summary,
    get_intraday,
    get_market_news_bundle,
    get_market_overview,
    get_stock_detail,
)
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


@router.get("/screener", response_model=ScreenerResponseOut)
def stock_screener(
    signals: str | None = Query(default=None, max_length=64),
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

    return get_stock_screener(
        db,
        signals=_parse_filter_values(
            signals, allowed={"BUY", "WATCH", "HOLD", "SELL"},
            label="signals", uppercase=True,
        ),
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

    results: list[StockSummaryOut] = []
    for p in profiles:
        summary = build_stock_summary(db, p)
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
