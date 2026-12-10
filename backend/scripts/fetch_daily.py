"""Update known tickers with missing completed daily bars from real providers.

The update is idempotent and never stores incomplete or invented daily bars.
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
