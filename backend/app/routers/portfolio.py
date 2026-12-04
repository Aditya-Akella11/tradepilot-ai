from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import PortfolioHolding, StockProfile, User
from app.schemas import (
    PortfolioHoldingCreateIn,
    PortfolioHoldingOut,
    PortfolioHoldingUpdateIn,
    PortfolioSummaryOut,
)
from app.security import get_current_user
from app.services.market_service import ensure_ticker_bars_up_to_today

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


def _build_portfolio_summary(db: Session, user_id: int) -> PortfolioSummaryOut:
    rows = list(
        db.scalars(
            select(PortfolioHolding)
            .where(PortfolioHolding.user_id == user_id)
            .order_by(PortfolioHolding.created_at.desc())
        ).all()
    )

    holdings_out: list[PortfolioHoldingOut] = []
    total_value = 0.0
    total_cost = 0.0
    total_day_change = 0.0

    # Cache bar lookups per ticker within this request
    quote_cache_local: dict[str, tuple[float, float, bool, float | None]] = {}

    for h in rows:
        t = h.ticker.upper()
        if t not in quote_cache_local:
            profile = db.scalar(select(StockProfile).where(StockProfile.ticker == t))
            if profile is not None:
                bars, _ = ensure_ticker_bars_up_to_today(db, t)
                if bars:
                    cur = float(bars[-1].close)
                    prev = float(bars[-2].close) if len(bars) >= 2 else cur
                    five_day_pct = (
                        round((cur / float(bars[-6].close) - 1) * 100, 2)
                        if len(bars) >= 6 and float(bars[-6].close)
                        else None
                    )
                    quote_cache_local[t] = (cur, cur - prev, True, five_day_pct)
                else:
                    quote_cache_local[t] = (float(h.purchase_price), 0.0, False, None)
            else:
                quote_cache_local[t] = (float(h.purchase_price), 0.0, False, None)

        cur_price, daily_diff, has_market_quote, five_day_pct = quote_cache_local[t]
        shares = float(h.shares)
        buy_price = float(h.purchase_price)
        market_value = round(cur_price * shares, 2)
        cost_basis = round(buy_price * shares, 2)
        pnl = round(market_value - cost_basis, 2)
        pnl_pct = round((pnl / cost_basis) * 100, 2) if cost_basis > 0 else 0.0
        day_change_val = round(daily_diff * shares, 2)

        total_value += market_value
        total_cost += cost_basis
        total_day_change += day_change_val

        holdings_out.append(
            PortfolioHoldingOut(
                id=h.id,
                ticker=t,
                company_name=h.company_name,
                shares=shares,
                purchase_price=buy_price,
                current_price=round(cur_price, 2),
                market_value=market_value,
                cost_basis=cost_basis,
                profit_loss=pnl,
                profit_loss_percent=pnl_pct,
                day_change_value=day_change_val,
                five_day_change_percent=five_day_pct,
                notes=h.notes,
                has_market_quote=has_market_quote,
                created_at=h.created_at,
            )
        )

    total_pnl = round(total_value - total_cost, 2)
    total_pnl_pct = round((total_pnl / total_cost) * 100, 2) if total_cost > 0 else 0.0

    return PortfolioSummaryOut(
        total_value=round(total_value, 2),
        total_cost=round(total_cost, 2),
        total_profit_loss=total_pnl,
        total_profit_loss_percent=total_pnl_pct,
        day_change=round(total_day_change, 2),
        holdings_count=len(holdings_out),
        holdings=holdings_out,
    )


@router.get("", response_model=PortfolioSummaryOut)
def get_portfolio(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _build_portfolio_summary(db, current_user.id)


@router.post("", response_model=PortfolioSummaryOut, status_code=status.HTTP_201_CREATED)
def add_holding(
    payload: PortfolioHoldingCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ticker = payload.ticker.strip().upper()
    profile = db.scalar(select(StockProfile).where(StockProfile.ticker == ticker))
    company_name = (
        profile.name
        if profile is not None
        else (payload.company_name.strip() if payload.company_name else f"{ticker} (Custom Entry)")
    )

    holding = PortfolioHolding(
        user_id=current_user.id,
        ticker=ticker,
        company_name=company_name,
        shares=payload.shares,
        purchase_price=payload.purchase_price,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(holding)
    db.commit()
    return _build_portfolio_summary(db, current_user.id)


@router.patch("/{holding_id}", response_model=PortfolioSummaryOut)
def update_holding(
    holding_id: int,
    payload: PortfolioHoldingUpdateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    holding = db.scalar(
        select(PortfolioHolding).where(
            PortfolioHolding.id == holding_id,
            PortfolioHolding.user_id == current_user.id,
        )
    )
    if holding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio holding not found.",
        )

    holding.shares = payload.shares
    holding.purchase_price = payload.purchase_price
    if payload.notes is not None:
        holding.notes = payload.notes.strip() or None
    db.commit()
    return _build_portfolio_summary(db, current_user.id)


@router.delete("/{holding_id}", response_model=PortfolioSummaryOut)
def delete_holding(
    holding_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    holding = db.scalar(
        select(PortfolioHolding).where(
            PortfolioHolding.id == holding_id,
            PortfolioHolding.user_id == current_user.id,
        )
    )
    if holding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio holding not found.",
        )

    db.delete(holding)
    db.commit()
    return _build_portfolio_summary(db, current_user.id)
