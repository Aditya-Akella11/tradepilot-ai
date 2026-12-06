"""
Nightly batch: bring price_bars_daily up to date for every known ticker.

Primary DB-update mechanism. For every ticker found IN THE DATABASE
(stock_profiles tickers + every distinct ticker already in price_bars_daily,
which includes the SPY/QQQ/DIA index proxies and any ticker a user onboarded
via search), it fetches only the missing COMPLETED trading days from
Tiingo (fallback Massive), saves them idempotently, and logs each fetch to
api_fetch_log. Tickers that are already current make zero API calls.

It never stores an intraday/incomplete bar as a daily bar: fetching stops at
the last completed trading day (see market_service.last_completed_trading_day).

Run manually:
    python -m scripts.fetch_daily

The repository also runs this script from .github/workflows/nightly-fetch.yml
at 23:30 UTC on weekdays, with manual workflow dispatch available.

Schedule it on the VPS with cron, after the U.S. market close, Mon-Fri:
    # /etc/cron.d/tradepilot  (18:30 America/New_York, weekdays)
    30 18 * * 1-5  tradepilot  cd /opt/tradepilot/backend && TZ=America/New_York .venv/bin/python -m scripts.fetch_daily >> /var/log/tradepilot-fetch.log 2>&1
(Use `crontab -e` with a CRON_TZ=America/New_York line if /etc/cron.d is not
available. The docker-compose.yml in the repo root also ships an optional,
commented-out `fetcher` profile that runs this script on a loop.)
"""

from sqlalchemy import select

from app.database import SessionLocal
from app.models import PriceBarDaily, StockProfile
from app.services.market_service import ensure_ticker_bars_up_to_today, effective_target_date


def known_tickers(db) -> list[str]:
    profile_tickers = list(db.scalars(select(StockProfile.ticker)).all())
    bar_tickers = list(db.scalars(select(PriceBarDaily.ticker).distinct()).all())
    return sorted({t.upper() for t in profile_tickers + bar_tickers})


def main() -> None:
    target = effective_target_date()
    with SessionLocal() as db:
        tickers = known_tickers(db)
        print(f"Nightly fetch: {len(tickers)} known tickers, target completed day = {target}")
        updated = current = failed = 0
        for ticker in tickers:
            try:
                _bars, source = ensure_ticker_bars_up_to_today(db, ticker)
                if source == "fetched_live_and_saved":
                    updated += 1
                else:
                    current += 1
            except Exception as exc:  # one ticker must not stop the batch
                failed += 1
                print(f"  ! {ticker}: {exc}")
        print(f"Nightly fetch complete: {updated} updated, {current} already current, {failed} failed.")


if __name__ == "__main__":
    main()
