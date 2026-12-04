from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import can_use_simulator, get_allowed_domains
from app.database import get_db
from app.models import User
from app.schemas import AuthCredentials, DomainAvailabilityOut, UserOut
from app.security import (
    clear_auth_cookie,
    create_access_token,
    get_current_user,
    hash_password,
    set_auth_cookie,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

SIGNUP_CLOSED_DETAIL = (
    "Signup is closed: no signup domains are configured on this server. "
    "Ask the administrator to set ALLOWED_DOMAINS in the backend .env file."
)


def _extract_domain(email: str) -> str:
    return email.strip().lower().split("@", 1)[1]


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        domain=user.domain,
        is_admin=user.is_admin,
        created_at=user.created_at,
        can_use_simulator=can_use_simulator(user.email),
    )


def _domain_availability(db: Session) -> list[DomainAvailabilityOut]:
    """Allowlisted domains from the ALLOWED_DOMAINS env variable (never
    from the database), with usage counted live from the users table."""
    counts_rows = db.execute(
        select(User.domain, func.count(User.id)).group_by(User.domain)
    ).all()
    counts = {row[0]: int(row[1]) for row in counts_rows}

    return [
        DomainAvailabilityOut(
            domain=domain,
            max_accounts=max_accounts,
            used_accounts=counts.get(domain, 0),
            remaining_spots=max(0, max_accounts - counts.get(domain, 0)),
        )
        for domain, max_accounts in sorted(get_allowed_domains())
    ]


def _lock_signup_domain(db: Session, domain: str) -> None:
    """Serialize concurrent signups for one domain inside the transaction,
    so two simultaneous signups cannot both claim the last spot.

    PostgreSQL (production): a transaction-scoped advisory lock keyed by
    the domain. Other dialects (SQLite dev/tests): lock the existing user
    rows for the domain - SQLite additionally serializes writers within
    the transaction. There is deliberately no domain row to lock: domains
    are env configuration, not database rows.
    """
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"tradepilot-signup:{domain}"},
        )
    db.execute(
        select(User.id).where(User.domain == domain).with_for_update()
    ).all()


@router.get("/domains", response_model=list[DomainAvailabilityOut])
def list_signup_domains(db: Session = Depends(get_db)):
    """Public endpoint returning the env-allowlisted domains and remaining spots."""
    return _domain_availability(db)


@router.post("/signup", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def signup(
    payload: AuthCredentials,
    response: Response,
    db: Session = Depends(get_db),
):
    email_norm = payload.email.strip().lower()
    domain = _extract_domain(email_norm)

    allowed = dict(get_allowed_domains())
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=SIGNUP_CLOSED_DETAIL,
        )
    max_accounts = allowed.get(domain)
    if max_accounts is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This email domain is not allowed.",
        )

    # Ensure a fresh single transaction for atomic cap check + account creation
    if db.in_transaction():
        db.rollback()

    with db.begin():
        # Serialize signups for this domain so the cap check below cannot
        # race a concurrent signup claiming the same last spot.
        _lock_signup_domain(db, domain)

        used_count = int(
            db.scalar(
                select(func.count(User.id)).where(User.domain == domain)
            )
            or 0
        )
        if used_count >= max_accounts:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This domain is full.",
            )

        existing = db.scalar(select(User.id).where(User.email == email_norm))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = User(
            email=email_norm,
            domain=domain,
            password_hash=hash_password(payload.password),
            is_admin=False,
        )
        db.add(user)
        db.flush()
        db.refresh(user)

    token = create_access_token(user.id, user.email, user.is_admin)
    set_auth_cookie(response, token)
    return _to_user_out(user)


@router.post("/login", response_model=UserOut)
def login(
    payload: AuthCredentials,
    response: Response,
    db: Session = Depends(get_db),
):
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_norm))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(user.id, user.email, user.is_admin)
    set_auth_cookie(response, token)
    return _to_user_out(user)


@router.post("/logout")
def logout(response: Response):
    clear_auth_cookie(response)
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return _to_user_out(current_user)
