from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import can_use_simulator, get_settings
from app.database import get_db
from app.models import User
from app.schemas import SimulatorOut
from app.security import get_current_user
from app.services.simulator_service import (
    SimulatorInsufficientHistory,
    SimulatorNoBars,
    SimulatorTickerNotFound,
    simulate_stock,
)

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


def require_simulator_access(
    current_user: User = Depends(get_current_user),
) -> User:
    """The simulator is restricted to ONE admin email domain, configured
    only via the ADMIN_DOMAIN env var (never in code). When it is not
    configured the feature is disabled for everyone. Only a boolean
    decision is ever made here - the domain value is never exposed."""
    settings = get_settings()
    if not (settings.admin_domain or "").strip():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "The Historical Signal Simulator is disabled on this server "
                "(ADMIN_DOMAIN is not configured)."
            ),
        )
    if not can_use_simulator(current_user.email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The Historical Signal Simulator is restricted to the admin domain.",
        )
    return current_user


@router.get("/stock", response_model=SimulatorOut)
def simulate(
    ticker: str = Query(min_length=1, max_length=16),
    requested: date = Query(alias="date"),
    db: Session = Depends(get_db),
    _: User = Depends(require_simulator_access),
):
    try:
        return simulate_stock(db, ticker, requested)
    except SimulatorTickerNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticker '{ticker.strip().upper()}' was not found - check the symbol and try again.",
        ) from None
    except SimulatorNoBars as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from None
    except SimulatorInsufficientHistory as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from None
