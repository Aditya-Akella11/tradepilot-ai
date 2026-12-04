from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import StockProfile, User, WatchlistItem
from app.schemas import WatchlistAddIn, WatchlistItemOut
from app.security import get_current_user

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])

MAX_WATCHLIST_PER_USER = 10
WATCHLIST_FULL_DETAIL = (
    "Watchlist is full - you can watch at most 10 stocks. "
    "Remove one to add another."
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
    return [
        WatchlistItemOut(id=r.id, ticker=r.ticker, created_at=r.created_at)
        for r in rows
    ]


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
        return WatchlistItemOut(
            id=existing.id,
            ticker=existing.ticker,
            created_at=existing.created_at,
        )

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

    item = WatchlistItem(user_id=current_user.id, ticker=ticker)
    db.add(item)
    db.commit()
    db.refresh(item)
    return WatchlistItemOut(id=item.id, ticker=item.ticker, created_at=item.created_at)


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
