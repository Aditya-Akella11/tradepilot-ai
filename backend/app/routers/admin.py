from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApiFetchLog, User
from app.routers.auth import _domain_availability
from app.schemas import ApiFetchLogOut, DomainAvailabilityOut
from app.security import get_admin_user

router = APIRouter(prefix="/api/admin", tags=["admin"])

ENV_ONLY_DETAIL = (
    "Domains are configured in the server .env file (ALLOWED_DOMAINS), "
    "not in the database. Edit ALLOWED_DOMAINS in backend/.env and "
    "restart the backend to change them."
)


@router.get("/domains", response_model=list[DomainAvailabilityOut])
def admin_list_domains(
    db: Session = Depends(get_db),
    _: User = Depends(get_admin_user),
):
    """Read-only view of the env-configured signup domains with live usage."""
    return _domain_availability(db)


@router.post("/domains", status_code=status.HTTP_400_BAD_REQUEST)
def admin_create_domain(_: User = Depends(get_admin_user)):
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=ENV_ONLY_DETAIL,
    )


@router.patch("/domains/{domain_id}", status_code=status.HTTP_400_BAD_REQUEST)
def admin_update_domain(domain_id: int, _: User = Depends(get_admin_user)):
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=ENV_ONLY_DETAIL,
    )


@router.delete("/domains/{domain_id}", status_code=status.HTTP_400_BAD_REQUEST)
def admin_delete_domain(domain_id: int, _: User = Depends(get_admin_user)):
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=ENV_ONLY_DETAIL,
    )


@router.get("/fetch-logs", response_model=list[ApiFetchLogOut])
def admin_fetch_logs(
    db: Session = Depends(get_db),
    _: User = Depends(get_admin_user),
):
    rows = list(
        db.scalars(
            select(ApiFetchLog).order_by(ApiFetchLog.fetched_at.desc()).limit(100)
        ).all()
    )
    return [
        ApiFetchLogOut(
            id=r.id,
            ticker=r.ticker,
            fetch_type=r.fetch_type,
            adapter_name=r.adapter_name,
            date_from=r.date_from,
            date_to=r.date_to,
            bars_saved=r.bars_saved,
            status=r.status,
            detail=r.detail,
            fetched_at=r.fetched_at,
        )
        for r in rows
    ]
