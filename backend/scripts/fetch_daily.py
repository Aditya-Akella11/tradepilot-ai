"""Update known tickers with missing completed daily bars from real providers.

The update is idempotent and never stores incomplete or invented daily bars.
"""

import re

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import PriceBarDaily, StockProfile
from app.services.market_service import ensure_ticker_bars_up_to_today, effective_target_date


def _normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def known_tickers(db) -> list[str]:
    profile_tickers = list(db.scalars(select(StockProfile.ticker)).all())
    bar_tickers = list(db.scalars(select(PriceBarDaily.ticker).distinct()).all())
    return sorted({
        normalized
        for ticker in profile_tickers + bar_tickers
        if (normalized := _normalize_ticker(ticker))
    })


def latest_stored_dates(db) -> dict[str, object | None]:
    latest: dict[str, object | None] = {}
    rows = db.execute(
        select(PriceBarDaily.ticker, func.max(PriceBarDaily.date))
        .group_by(PriceBarDaily.ticker)
    ).all()
    for ticker, bar_date in rows:
        normalized = _normalize_ticker(ticker)
        if normalized and (normalized not in latest or bar_date > latest[normalized]):
            latest[normalized] = bar_date
    return latest


def latest_stored_date(db, ticker: str):
    return db.scalar(
        select(func.max(PriceBarDaily.date)).where(
            func.upper(PriceBarDaily.ticker) == ticker
        )
    )


def _safe_exception_message(exc: Exception) -> str:
    message = str(exc)
    message = re.sub(
        r"(?i)\b[a-z][a-z0-9+.-]*://[^\s,;]+",
        "[redacted connection string]",
        message,
    )
    message = re.sub(
        r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key)\s*[=:]\s*[^\s,;]+",
        r"\1=<redacted>",
        message,
    )
    return message


def main() -> int:
    target = effective_target_date()
    with SessionLocal() as db:
        tickers = known_tickers(db)
        print(f"Nightly fetch: {len(tickers)} known tickers, target completed day = {target}")
        outcomes = {
            "updated": [],
            "already_current": [],
            "no_bars_returned": [],
            "still_stale_after_fetch": [],
            "failed": [],
        }
        exceptions: dict[str, str] = {}
        latest = latest_stored_dates(db)

        for ticker in tickers:
            before = latest.get(ticker)
            if before is not None and before >= target:
                outcomes["already_current"].append(ticker)
                continue
            try:
                _bars, source = ensure_ticker_bars_up_to_today(db, ticker)
                after = latest_stored_date(db, ticker)
                latest[ticker] = after
                if after is not None and after >= target:
                    outcomes["updated"].append(ticker)
                elif source == "fetched_live_and_saved":
                    outcomes["still_stale_after_fetch"].append(ticker)
                else:
                    outcomes["no_bars_returned"].append(ticker)
            except Exception as exc:  # one ticker must not stop the batch
                db.rollback()
                message = _safe_exception_message(exc)
                outcomes["failed"].append(ticker)
                exceptions[ticker] = message

        latest = latest_stored_dates(db)
        incomplete = [
            ticker
            for ticker in tickers
            if latest.get(ticker) is None or latest[ticker] < target
        ]
        count = len(tickers)
        current_count = count - len(incomplete)

        print(
            "Outcome counts: "
            f"{len(outcomes['updated'])} updated, "
            f"{len(outcomes['already_current'])} already_current, "
            f"{len(outcomes['no_bars_returned'])} no_bars_returned, "
            f"{len(outcomes['still_stale_after_fetch'])} still_stale_after_fetch, "
            f"{len(outcomes['failed'])} failed"
        )
        print("Updated tickers:")
        print("  " + (", ".join(outcomes["updated"]) if outcomes["updated"] else "none"))
        print("Already current tickers:")
        print("  " + (", ".join(outcomes["already_current"]) if outcomes["already_current"] else "none"))
        print("No bars returned tickers:")
        print("  " + (", ".join(outcomes["no_bars_returned"]) if outcomes["no_bars_returned"] else "none"))
        print("Still stale after fetch tickers:")
        print("  " + (", ".join(outcomes["still_stale_after_fetch"]) if outcomes["still_stale_after_fetch"] else "none"))
        print("Failed tickers:")
        print("  " + (", ".join(outcomes["failed"]) if outcomes["failed"] else "none"))

        print("Incomplete tickers:")
        if not incomplete:
            print("  none")
        for ticker in incomplete:
            outcome = next(
                name
                for name, names in outcomes.items()
                if ticker in names
            )
            latest_date = latest.get(ticker)
            latest_text = latest_date.isoformat() if latest_date is not None else "no bars"
            exception_text = f" | {exceptions[ticker]}" if ticker in exceptions else ""
            print(f"  {ticker} | {outcome} | {latest_text}{exception_text}")

        if incomplete:
            print(
                f"Coverage incomplete: {current_count}/{count} tickers "
                f"current through {target}"
            )
            return 1

        print(f"Coverage complete: {current_count}/{count} tickers current through {target}")
        return 1 if outcomes["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
