"""Refresh stored fundamentals for existing profiles.

No price history is fetched or changed by this script.
"""

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.database import SessionLocal
from app.models import ApiFetchLog, StockFundamentals, StockProfile
from app.adapters.market_data import (
    MarketDataRequestError,
    get_market_data_adapter,
)
from app.services.market_service import upsert_stock_fundamentals


def is_rate_limit(exc: Exception) -> bool:
    text = str(exc).lower()
    return "429" in text or "rate limit" in text


def log_fetch(db, ticker: str, status: str, detail: str) -> None:
    db.add(ApiFetchLog(
        ticker=ticker,
        fetch_type="fundamentals",
        adapter_name="primary",
        date_from=None,
        date_to=None,
        bars_saved=0,
        status=status,
        detail=detail,
    ))
    db.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--ticker", type=str, default=None)
    args = parser.parse_args(argv)

    profiles = []
    skipped = refreshed = failed = 0
    stopped_on_rate_limit = False

    with SessionLocal() as db:
        query = select(StockProfile).order_by(StockProfile.ticker.asc())
        if args.ticker:
            query = query.where(StockProfile.ticker == args.ticker.strip().upper())
        profiles = list(db.scalars(query).all())
        if args.limit is not None:
            profiles = profiles[: max(args.limit, 0)]

        adapter = get_market_data_adapter()
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)

        for index, profile in enumerate(profiles):
            existing = db.scalar(
                select(StockFundamentals).where(
                    StockFundamentals.ticker == profile.ticker
                )
            )
            if not args.force and existing is not None:
                fetched_at = existing.fetched_at
                if fetched_at.tzinfo is None:
                    fetched_at = fetched_at.replace(tzinfo=timezone.utc)
                if fetched_at >= cutoff:
                    skipped += 1
                    continue
            try:
                combined = getattr(adapter, "fetch_company_profile_and_fundamentals", None)
                if combined is None:
                    raise MarketDataRequestError("Fundamentals data is unavailable.")
                _profile, fundamentals = combined(profile.ticker)
                if fundamentals is not None:
                    upsert_stock_fundamentals(db, profile.ticker, fundamentals)
                    log_fetch(db, profile.ticker, "success", "Fundamentals refreshed.")
                    refreshed += 1
                else:
                    log_fetch(db, profile.ticker, "success", "Profile succeeded; fundamentals missing.")
                    skipped += 1
            except Exception as exc:
                db.rollback()
                message = str(exc)
                log_fetch(db, profile.ticker, "failure", message)
                failed += 1
                print(f"{profile.ticker}: failed - {message}")
                if is_rate_limit(exc):
                    stopped_on_rate_limit = True
                    break
            if index + 1 < len(profiles) and not stopped_on_rate_limit:
                time.sleep(1.1)

        profile_count = db.scalar(select(StockProfile).count()) if False else len(list(db.scalars(select(StockProfile)).all()))
        present_count = db.scalar(
            select(StockFundamentals).count()
        ) if False else len(list(db.scalars(select(StockFundamentals.ticker)).all()))

        remaining = max(profile_count - refreshed - skipped - failed, 0)
        print(
            "Fundamentals coverage: "
            f"{profile_count} profiles, {present_count} fundamentals present, "
            f"{refreshed} refreshed, {skipped} skipped fresh, "
            f"{failed} failed, {remaining} remaining"
        )
        if stopped_on_rate_limit:
            print("Stopped cleanly after a clear rate-limit response.")
            return 2
        return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
