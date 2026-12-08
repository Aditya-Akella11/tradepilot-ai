"""Seed stock profiles and daily bars from real configured market-data providers.

Signup domains are configured through ALLOWED_DOMAINS and are never stored in
the database. No synthetic market data is generated.
"""

from datetime import date, timedelta
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.market_data import INDEX_PROXIES, get_market_data_adapter
from scripts.universe import UNIVERSE
from app.config import get_settings
from app.database import SessionLocal
from app.models import StockProfile
from app.services.market_service import _save_bars_idempotent

HISTORICAL_CUTOFF = date(2026, 11, 30)

DOMAINS_ENV_ONLY_NOTE = (
    "Signup domains come from ALLOWED_DOMAINS and are never stored in the database."
)


def _is_rate_limited(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "rate limit" in msg


def _fully_seeded(db: Session, ticker: str) -> bool:
    """A ticker counts as seeded when stored bars reach the historical cutoff
    (within a week, to allow for the cutoff landing near a weekend/holiday)."""
    from app.models import PriceBarDaily
    latest = db.scalar(
        select(func.max(PriceBarDaily.date)).where(PriceBarDaily.ticker == ticker)
    )
    return latest is not None and latest >= HISTORICAL_CUTOFF - timedelta(days=7)


def seed_market_data(db: Session) -> dict[str, int]:
    """Fetch real profiles and historical bars; skip tickers already seeded."""
    from app.models import PriceBarDaily  # noqa: F401  (used by _fully_seeded)
    settings = get_settings()
    adapter = get_market_data_adapter()
    total = len(UNIVERSE)
    done = failed = skipped = 0
    stopped_on_rate_limit = False

    for i, ticker in enumerate(UNIVERSE, start=1):
        if _fully_seeded(db, ticker):
            skipped += 1
            done += 1
            continue
        try:
            existing = db.scalar(select(StockProfile).where(StockProfile.ticker == ticker))
            if existing is None:
                data = adapter.fetch_company_profile(ticker)
                db.add(StockProfile(
                    ticker=ticker, name=data.name, sector=data.sector,
                    market_cap=data.market_cap,
                    market_cap_billions=data.market_cap_billions,
                    pe_ratio=data.pe_ratio,
                    dividend_yield=data.dividend_yield, exchange=data.exchange,
                    currency=data.currency, web_url=data.web_url,
                ))
                db.commit()
            bars = adapter.fetch_daily_bars(
                ticker=ticker,
                start_date=settings.history_start_date,
                end_date=HISTORICAL_CUTOFF,
            )
            _save_bars_idempotent(db, bars)
            done += 1
        except Exception as exc:  # per-ticker isolation: one bad symbol must not kill the run
            db.rollback()
            if _is_rate_limited(exc):
                print(f"Rate limit reached at {ticker}; stopping cleanly so the run can be resumed.")
                stopped_on_rate_limit = True
                break
            failed += 1
            print(f"  ! {ticker}: {exc}")
        print(f"{done + failed}/{total} seeded, {failed} failed, {total - done - failed} remaining")

    # Index proxy ETF bars (SPY/QQQ/DIA) - bars only, no stock profile rows.
    if not stopped_on_rate_limit:
        for symbol, _s, _name, _desc in INDEX_PROXIES:
            if _fully_seeded(db, symbol):
                continue
            try:
                bars = adapter.fetch_daily_bars(
                    ticker=symbol,
                    start_date=settings.history_start_date,
                    end_date=HISTORICAL_CUTOFF,
                )
                _save_bars_idempotent(db, bars)
            except Exception as exc:
                if _is_rate_limited(exc):
                    stopped_on_rate_limit = True
                    break
                print(f"  ! {symbol} (index proxy): {exc}")

    remaining = total - done - failed
    print(
        f"Seed summary: {done}/{total} seeded ({skipped} already present), "
        f"{failed} failed, {remaining} remaining"
        + (" - stopped on rate limit; re-run to continue." if stopped_on_rate_limit else ".")
    )
    return {
        "tickers_seeded_or_present": done,
        "tickers_failed": failed,
        "tickers_remaining": remaining,
        "stopped_on_rate_limit": int(stopped_on_rate_limit),
    }


def seed_database(db: Session, fetch_market_data: bool = False) -> dict[str, int]:
    print(DOMAINS_ENV_ONLY_NOTE)
    summary: dict[str, int] = {}
    if fetch_market_data:
        summary.update(seed_market_data(db))
    return summary


def main() -> None:
    with SessionLocal() as db:
        summary = seed_database(db, fetch_market_data=True)
        print("TradePilot AI seed complete:", summary)


if __name__ == "__main__":
    main()
