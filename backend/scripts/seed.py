"""
Seed script for TradePilot AI.

What it seeds: market data only (stock profiles + historical daily bars).

Signup domains are NOT seeded and are never stored in the database: the
running API reads the allowlist at runtime from the ALLOWED_DOMAINS
variable in backend/.env (format "example.com:2,example.org:1"). If that
variable is empty, signup is closed. No user accounts are seeded either:
people sign up themselves with an allowlisted email, and an admin is
created afterwards by promoting an account directly in the database
(UPDATE users SET is_admin = true WHERE email = '...').

When run as a script (python -m scripts.seed), stock profiles and
historical daily bars are fetched from the REAL providers:
   - Finnhub: company profiles for the ticker universe.
   - Tiingo (fallback Massive): daily bars from HISTORY_START_DATE up to
     the 2026-11-30 historical cutoff, stored in price_bars_daily.
   Index proxy ETFs (SPY, QQQ, DIA) get bars too (no profile rows), so the
   dashboard index cards work from stored data.
   Real API keys must be set in backend/.env or this step fails with a
   clear configuration error - nothing is invented.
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
    "Signup domains come from the ALLOWED_DOMAINS variable in backend/.env "
    "and are read by the API at runtime - they are never stored in the "
    "database, so there are no domains to seed."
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
    """Fetch real profiles (Finnhub) and real historical bars (Tiingo/Massive).

    Resumable + rate-limit aware:
    - Tickers already fully seeded in price_bars_daily are skipped.
    - On a 429 / rate-limit response it backs off briefly, then stops
      cleanly and reports completed vs remaining tickers, so re-running the
      script later picks up exactly where it left off. Free provider tiers
      cannot seed the whole universe in one run.
    """
    from app.adapters.market_data import ProviderRequestError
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
