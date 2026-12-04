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

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/overview", response_model=MarketOverviewOut)
def market_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_market_overview(db)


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

    if needle and not profiles:
        # Dynamic onboarding: an exact, valid ticker that is not in the
        # database yet is validated and onboarded by get_stock_detail.
        from app.services.market_service import get_stock_detail, is_valid_ticker_format
        if is_valid_ticker_format(needle):
            detail = get_stock_detail(db, needle)
            if detail is not None:
                return [StockSummaryOut(**detail.model_dump(exclude={"ai_summary", "key_bullish_points", "risk_warnings", "opportunities", "history", "indicators"}))]
        return []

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
