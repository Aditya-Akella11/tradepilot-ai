"""Refresh stored fundamentals for existing profiles.

No price history or company profiles are fetched or changed by this script.
"""

import argparse
from datetime import datetime, timedelta, timezone
import re

from sqlalchemy import and_, case, func, or_, select

from app.adapters.market_data import (
    FundamentalsData,
    MarketDataRateLimitError,
    MarketDataRequestError,
    get_market_data_adapter,
)
from app.database import SessionLocal
from app.models import ApiFetchLog, StockFundamentals, StockProfile
from app.services.market_service import upsert_stock_fundamentals


def _safe_error_message(exc: Exception) -> str:
    message = str(exc)
    message = re.sub(
        r"(?i)\b[a-z][a-z0-9+.-]*://[^\s,;]+",
        "[redacted connection string]",
        message,
    )
    return re.sub(
        r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key)\s*[=:]\s*[^\s,;]+",
        r"\1=<redacted>",
        message,
    )


def _log_fetch(db, ticker: str, status: str, detail: str) -> None:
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


def _coverage(db, cutoff: datetime, ticker: str | None = None) -> dict[str, int]:
    query = (
        select(
            func.count(StockProfile.id),
            func.count(StockFundamentals.ticker),
            func.coalesce(
                func.sum(case((StockFundamentals.ticker.is_(None), 1), else_=0)), 0
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                StockFundamentals.ticker.is_not(None),
                                StockFundamentals.fetched_at >= cutoff,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        )
        .select_from(StockProfile)
        .outerjoin(StockFundamentals, StockFundamentals.ticker == StockProfile.ticker)
        .where(StockProfile.is_active.is_(True))
    )
    if ticker:
        query = query.where(StockProfile.ticker == ticker)
    total, present, missing, fresh = db.execute(query).one()
    stale = int(present) - int(fresh)
    return {
        "total_profiles": int(total),
        "fundamentals_present": int(present),
        "fresh": int(fresh),
        "stale": stale,
        "missing": int(missing),
    }


def _has_metrics(data: FundamentalsData | None) -> bool:
    if data is None:
        return False
    return any(
        value is not None
        for name, value in vars(data).items()
        if name != "ticker"
    )


def _priority_query(ticker: str | None, force: bool, cutoff: datetime):
    query = (
        select(StockProfile.ticker)
        .outerjoin(StockFundamentals, StockFundamentals.ticker == StockProfile.ticker)
        .where(StockProfile.is_active.is_(True))
    )
    if ticker:
        query = query.where(StockProfile.ticker == ticker)
    if not force:
        query = query.where(
            or_(
                StockFundamentals.ticker.is_(None),
                StockFundamentals.fetched_at < cutoff,
            )
        )
    return query.order_by(
        case((StockFundamentals.ticker.is_(None), 0), else_=1),
        StockFundamentals.fetched_at.asc(),
        StockProfile.ticker.asc(),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--ticker", type=str, default=None)
    args = parser.parse_args(argv)
    ticker_filter = args.ticker.strip().upper() if args.ticker else None
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    refreshed = skipped_fresh = missing_metrics = failed = rate_limited = 0
    stopped = False
    auth_stopped = False

    with SessionLocal() as db:
        before = _coverage(db, cutoff)
        ticker_exists = (
            db.scalar(
                select(StockProfile.ticker).where(
                    StockProfile.ticker == ticker_filter
                )
            )
            is not None
            if ticker_filter
            else True
        )
        if ticker_filter and not ticker_exists:
            print(f"unknown ticker={ticker_filter}")
        scoped_coverage = (
            _coverage(db, cutoff, ticker_filter) if ticker_filter else before
        )
        eligible = (
            _priority_query(ticker_filter, args.force, cutoff)
            if ticker_exists
            else select(StockProfile.ticker).where(False)
        )
        if args.limit is not None:
            eligible = eligible.limit(max(0, args.limit))
        tickers = list(db.scalars(eligible).all())
        skipped_fresh = 0 if args.force else scoped_coverage["fresh"]

        adapter = get_market_data_adapter()
        for index, ticker in enumerate(tickers, start=1):
            if index == 1 or index % 25 == 0 or index == len(tickers):
                print(f"Fundamentals progress: {index}/{len(tickers)} ticker={ticker}", flush=True)
            try:
                fetch_fundamentals = getattr(adapter, "fetch_fundamentals", None)
                if fetch_fundamentals is None:
                    raise MarketDataRequestError("Fundamentals metrics are unavailable.")
                fundamentals = fetch_fundamentals(ticker)
                if not _has_metrics(fundamentals):
                    _log_fetch(
                        db,
                        ticker,
                        "missing_metrics",
                        "Metrics request returned no usable fundamentals.",
                    )
                    missing_metrics += 1
                    continue
                upsert_stock_fundamentals(db, ticker, fundamentals)
                _log_fetch(db, ticker, "success", "Fundamentals refreshed.")
                refreshed += 1
            except MarketDataRateLimitError as exc:
                db.rollback()
                detail = _safe_error_message(exc)
                _log_fetch(db, ticker, "rate_limited", detail)
                rate_limited += 1
                stopped = True
                print(f"{ticker}: rate limited - {detail}")
                break
            except Exception as exc:
                db.rollback()
                detail = _safe_error_message(exc)
                _log_fetch(db, ticker, "failure", detail)
                failed += 1
                print(f"{ticker}: failed - {detail}")
                if "HTTP 401" in detail or "HTTP 403" in detail:
                    auth_stopped = True
                    print("Stopping: primary source rejected credentials/configuration; fix secrets and rerun.")
                    break

        after = _coverage(db, cutoff)
        scoped_after = (
            _coverage(db, cutoff, ticker_filter) if ticker_filter else None
        )
        remaining = after["missing"] + after["stale"]
        print(
            "Fundamentals coverage before: "
            f"total_profiles={before['total_profiles']}, "
            f"fundamentals_present={before['fundamentals_present']}, "
            f"fresh={before['fresh']}, stale={before['stale']}, missing={before['missing']}"
        )
        print(
            "Fundamentals outcomes: "
            f"refreshed={refreshed}, skipped_fresh={skipped_fresh}, "
            f"missing_metrics={missing_metrics}, failed={failed}, "
            f"rate_limited={rate_limited}, stopped={stopped}, auth_stopped={auth_stopped}"
        )
        print(
            "Fundamentals coverage after: "
            f"total_profiles={after['total_profiles']}, "
            f"fundamentals_present={after['fundamentals_present']}, "
            f"fresh={after['fresh']}, stale={after['stale']}, missing={after['missing']}, "
            f"remaining_missing_or_stale={remaining}"
        )

        if stopped:
            print("Stopped cleanly after a clear rate-limit response; rerun later to resume.")
            return 2
        if auth_stopped:
            return 3
        if (ticker_filter or args.limit is not None) and remaining:
            print(
                "Scoped run completed; global database coverage still has "
                f"{remaining} missing or stale row(s). Rerun to continue."
            )
        if missing_metrics and not failed:
            print(f"Warning: {missing_metrics} ticker(s) returned no usable fundamentals; treating as unsupported, not a workflow failure.")
        if not ticker_exists or failed:
            return 1
        if ticker_filter:
            assert scoped_after is not None
            return 1 if scoped_after["missing"] + scoped_after["stale"] else 0
        if args.limit is not None:
            return 0
        return 1 if remaining > missing_metrics else 0


if __name__ == "__main__":
    raise SystemExit(main())
