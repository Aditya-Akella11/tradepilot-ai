from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SignalSnapshot, StockProfile, User, WatchlistItem
from app.schemas import (
    PriceStanceOut,
    WatchlistAddIn,
    WatchlistItemOut,
    WatchlistPriceUpdateIn,
)
from app.security import get_current_user
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown
from app.services.market_service import (
    _apply_shock_hold,
    _load_bars,
    _summary_from_bars,
)
from app.services.price_stance import compute_price_stance

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])

MAX_WATCHLIST_PER_USER = 10
WATCHLIST_FULL_DETAIL = (
    "Watchlist is full - you can watch at most 10 stocks. "
    "Remove one to add another."
)


def _watchlist_item_out(db: Session, item: WatchlistItem) -> WatchlistItemOut:
    profile = db.scalar(
        select(StockProfile).where(StockProfile.ticker == item.ticker)
    )
    summary = None
    breakdown = None
    latest_bar_date = None
    if profile is not None:
        bars = _load_bars(db, item.ticker)
        if bars:
            latest_bar_date = bars[-1].date
            indicators = compute_indicators_from_bars(bars, include_series=False)
            breakdown = derive_signal_breakdown(
                float(bars[-1].close),
                indicators,
                bars,
                bars[-1].date,
                with_shock_hold=False,
            )
            summary = _summary_from_bars(
                profile,
                bars,
                "from_database",
                indicators=indicators,
                breakdown=breakdown,
            )

    buy_price = float(item.buy_price) if item.buy_price is not None else None
    your_call: PriceStanceOut | None = None
    if summary is not None and breakdown is not None and buy_price is not None:
        rating_held_by_shock = False
        if breakdown.is_shock_day and latest_bar_date is not None:
            previous_snapshot = db.scalar(
                select(SignalSnapshot)
                .where(
                    SignalSnapshot.ticker == item.ticker,
                    SignalSnapshot.bar_date < latest_bar_date,
                )
                .order_by(SignalSnapshot.bar_date.desc())
                .limit(1)
            )
            _, rating_held_by_shock = _apply_shock_hold(
                breakdown, previous_snapshot
            )
        your_call = compute_price_stance(
            signal=summary.signal,
            outlook=summary.trend_bias,
            latest_close=summary.price,
            buy_price=buy_price,
            risk_level=summary.risk_level,
            five_day_change_percent=summary.five_day_change_percent,
            rating_held_by_shock=rating_held_by_shock,
            avg_daily_move_percent=breakdown.avg_daily_move_percent,
        )

    return WatchlistItemOut(
        id=item.id,
        ticker=item.ticker,
        created_at=item.created_at,
        name=summary.name if summary else profile.name if profile else None,
        sector=summary.sector if summary else profile.sector if profile else None,
        price=summary.price if summary else None,
        change=summary.change if summary else None,
        change_percent=summary.change_percent if summary else None,
        five_day_change_percent=summary.five_day_change_percent if summary else None,
        signal=summary.signal if summary else None,
        trend_bias=summary.trend_bias if summary else None,
        confidence_score=summary.confidence_score if summary else None,
        risk_level=summary.risk_level if summary else None,
        buy_price=buy_price,
        pnl_percent=your_call.pnl_percent if your_call else None,
        position_band=your_call.position_band if your_call else None,
        your_call=your_call,
    )


@router.get("", response_model=list[WatchlistItemOut])
def get_watchlist(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = list(
        db.scalars(
            select(WatchlistItem)
            .where(WatchlistItem.user_id == current_user.id)
            .order_by(WatchlistItem.created_at.asc())
        ).all()
    )
    return [_watchlist_item_out(db, row) for row in rows]


@router.post("", response_model=WatchlistItemOut, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(
    payload: WatchlistAddIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ticker = payload.ticker.strip().upper()
    # Validates the symbol against the live providers and creates its
    # profile row on first use; unknown symbols are rejected with a 404.
    from app.services.market_service import TickerNotFoundError, ensure_stock_profile
    try:
        ensure_stock_profile(db, ticker)
    except TickerNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticker not found - check the symbol and try again.",
        )

    existing = db.scalar(
        select(WatchlistItem).where(
            WatchlistItem.user_id == current_user.id,
            WatchlistItem.ticker == ticker,
        )
    )
    if existing is not None:
        if payload.buy_price is not None:
            existing.buy_price = Decimal(str(payload.buy_price))
            db.commit()
            db.refresh(existing)
        return _watchlist_item_out(db, existing)

    current_count = db.scalar(
        select(func.count(WatchlistItem.id)).where(
            WatchlistItem.user_id == current_user.id
        )
    ) or 0
    if current_count >= MAX_WATCHLIST_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=WATCHLIST_FULL_DETAIL,
        )

    item = WatchlistItem(
        user_id=current_user.id,
        ticker=ticker,
        buy_price=(
            Decimal(str(payload.buy_price))
            if payload.buy_price is not None
            else None
        ),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _watchlist_item_out(db, item)


@router.patch("/{ticker}", response_model=WatchlistItemOut)
def update_watchlist_buy_price(
    ticker: str,
    payload: WatchlistPriceUpdateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    norm = ticker.strip().upper()
    item = db.scalar(
        select(WatchlistItem).where(
            WatchlistItem.user_id == current_user.id,
            WatchlistItem.ticker == norm,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watchlist item not found.",
        )

    item.buy_price = (
        Decimal(str(payload.buy_price))
        if payload.buy_price is not None
        else None
    )
    db.commit()
    db.refresh(item)
    return _watchlist_item_out(db, item)


@router.delete("/{ticker}")
def remove_from_watchlist(
    ticker: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    norm = ticker.strip().upper()
    item = db.scalar(
        select(WatchlistItem).where(
            WatchlistItem.user_id == current_user.id,
            WatchlistItem.ticker == norm,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watchlist item not found.",
        )
    db.delete(item)
    db.commit()
    return {"message": f"Removed {norm} from watchlist."}
