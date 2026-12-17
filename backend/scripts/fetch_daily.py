"""Update known tickers with missing completed daily bars from real providers.

Nightly source order:
1. Grouped whole-market daily source for missing completed dates.
2. Optional multi-symbol bulk source for remaining target-date gaps.
3. Gap-only individual history/fallback/verification requests with prioritization,
   deterministic cursor rotation, pacing, and per-source circuit breakers.

The update is idempotent and never stores incomplete or invented daily bars.
"""

from datetime import date, timedelta
import argparse
import inspect
import re
import sys

from sqlalchemy import func, select

from app.adapters.market_data import (
    DailyBarData,
    MarketDataConfigurationError,
    MarketDataEntitlementError,
    MarketDataForbiddenError,
    MarketDataRateLimitError,
    MarketDataRequestError,
    MarketDataSourcesUnavailableError,
    get_market_data_adapter,
)
from app.config import get_settings
from app.database import SessionLocal
from app.models import ApiFetchLog, PriceBarDaily, StockProfile
from app.services.market_service import (
    effective_target_date,
    ensure_ticker_bars_up_to_today,
    upsert_bars_bulk,
)

GAP_CURSOR_FETCH_TYPE = "nightly_gap_cursor"
GROUPED_CURSOR_FETCH_TYPE = "nightly_grouped_cursor"
GROUPED_DATE_FETCH_TYPE = "nightly_grouped_date"
DEFAULT_GROUPED_DATE_LIMIT = 10
MAX_GROUPED_DATE_LIMIT = 100


def _progress(message: str) -> None:
    print(message, flush=True)


def _normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def known_tickers(db) -> list[str]:
    profiles = db.execute(
        select(StockProfile.ticker, StockProfile.is_active)
    ).all()
    active = {
        normalized
        for ticker, is_active in profiles
        if is_active and (normalized := _normalize_ticker(ticker))
    }
    inactive = {
        normalized
        for ticker, is_active in profiles
        if not is_active and (normalized := _normalize_ticker(ticker))
    }
    bar_tickers = {
        normalized
        for ticker in db.scalars(select(PriceBarDaily.ticker).distinct()).all()
        if (normalized := _normalize_ticker(ticker))
    }
    return sorted(active | (bar_tickers - inactive))


def latest_stored_dates(db) -> dict[str, date | None]:
    latest: dict[str, date | None] = {}
    rows = db.execute(
        select(PriceBarDaily.ticker, func.max(PriceBarDaily.date)).group_by(
            PriceBarDaily.ticker
        )
    ).all()
    for ticker, bar_date in rows:
        normalized = _normalize_ticker(ticker)
        if normalized and (normalized not in latest or bar_date > latest[normalized]):
            latest[normalized] = bar_date
    return latest


def latest_stored_closes(db, tickers: list[str]) -> dict[str, float]:
    if not tickers:
        return {}
    latest_dates = (
        select(
            PriceBarDaily.ticker.label("ticker"),
            func.max(PriceBarDaily.date).label("latest_date"),
        )
        .where(PriceBarDaily.ticker.in_(tickers))
        .group_by(PriceBarDaily.ticker)
        .subquery()
    )
    rows = db.execute(
        select(PriceBarDaily.ticker, PriceBarDaily.close).join(
            latest_dates,
            (PriceBarDaily.ticker == latest_dates.c.ticker)
            & (PriceBarDaily.date == latest_dates.c.latest_date),
        )
    ).all()
    return {
        _normalize_ticker(ticker): float(close)
        for ticker, close in rows
    }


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


def _missing_weekdays(
    latest_dates: list[date | None],
    target: date,
    history_start: date,
) -> list[date]:
    """Return each weekday missing for at least one stale ticker."""
    missing: set[date] = set()
    for latest in latest_dates:
        start = history_start if latest is None else latest + timedelta(days=1)
        current = start
        while current <= target:
            if current.weekday() < 5:
                missing.add(current)
            current += timedelta(days=1)
    return sorted(missing)


def _read_gap_cursor(db) -> str | None:
    return db.scalar(
        select(ApiFetchLog.ticker)
        .where(ApiFetchLog.fetch_type == GAP_CURSOR_FETCH_TYPE)
        .order_by(ApiFetchLog.id.desc())
        .limit(1)
    )


def _write_gap_cursor(db, ticker: str, detail: str) -> None:
    db.add(
        ApiFetchLog(
            ticker=ticker,
            fetch_type=GAP_CURSOR_FETCH_TYPE,
            adapter_name="nightly",
            date_from=None,
            date_to=None,
            bars_saved=0,
            status="cursor",
            detail=detail,
        )
    )
    db.commit()


def _read_grouped_cursor(db) -> tuple[date, date] | None:
    row = db.scalar(
        select(ApiFetchLog)
        .where(ApiFetchLog.fetch_type == GROUPED_CURSOR_FETCH_TYPE)
        .order_by(ApiFetchLog.id.desc())
        .limit(1)
    )
    if row is None or row.status != "pending" or row.date_from is None or row.date_to is None:
        return None
    return row.date_from, row.date_to


def _write_grouped_cursor(
    db, backfill_target: date, next_date: date | None, status: str
) -> None:
    db.add(
        ApiFetchLog(
            ticker="__grouped__",
            fetch_type=GROUPED_CURSOR_FETCH_TYPE,
            adapter_name="grouped_history",
            date_from=backfill_target,
            date_to=next_date,
            bars_saved=0,
            status=status,
            detail=(
                f"Grouped-date backfill {status}; "
                f"next date {next_date.isoformat() if next_date else 'none'}"
            ),
        )
    )
    db.commit()


def _write_grouped_date_log(
    db, requested_date: date, saved: int, status: str, detail: str
) -> None:
    db.add(
        ApiFetchLog(
            ticker="__grouped__",
            fetch_type=GROUPED_DATE_FETCH_TYPE,
            adapter_name="grouped_history",
            date_from=requested_date,
            date_to=requested_date,
            bars_saved=saved,
            status=status,
            detail=detail,
        )
    )
    db.commit()


def _weekdays(start: date, end: date) -> list[date]:
    result = []
    current = start
    while current <= end:
        if current.weekday() < 5:
            result.append(current)
        current += timedelta(days=1)
    return result


def _run_grouped_stage(
    db,
    adapter,
    tickers: list[str],
    latest_dates: dict[str, date | None],
    target: date,
    history_start: date,
    limit: int,
    stats: dict,
    include_historical: bool = False,
) -> tuple[date, ...]:
    cursor = _read_grouped_cursor(db)
    can_grouped = hasattr(adapter, "fetch_grouped_daily_bars") and (
        getattr(adapter, "_history_fallback", object()) is not None
    )
    if not can_grouped:
        if tickers and any(
            latest_dates.get(ticker) is None or latest_dates[ticker] < target
            for ticker in tickers
        ):
            stats["status"] = "unavailable (not configured)"
        stats["deferred"] = 1 if cursor and include_historical else 0
        return ()
    if not tickers:
        return ()

    missing_target = any(
        latest_dates.get(ticker) is None or latest_dates[ticker] < target
        for ticker in tickers
    )

    successful_dates = set(
        db.scalars(
            select(ApiFetchLog.date_to).where(
                ApiFetchLog.fetch_type == GROUPED_DATE_FETCH_TYPE,
                ApiFetchLog.status == "success",
                ~ApiFetchLog.detail.contains("returned 0 known-ticker bars"),
            )
        ).all()
    )
    recent_start = max(history_start, target - timedelta(days=45))
    recent_dates = [
        requested_date
        for requested_date in _weekdays(recent_start, target - timedelta(days=1))
        if requested_date not in successful_dates
    ]
    if not missing_target and not recent_dates and (cursor is None or not include_historical):
        return ()

    if cursor:
        backfill_target, next_date = cursor
        pending = _weekdays(history_start, next_date)
    else:
        backfill_target = target
        pending = _missing_weekdays(
            [latest_dates.get(ticker) for ticker in tickers],
            target,
            history_start,
        )

    ordered_dates = []
    if missing_target:
        ordered_dates.append(target)
    # Repair recent holes before resuming older historical backfill.
    ordered_dates.extend(sorted(set(recent_dates), reverse=True))
    historical_dates = [
        requested_date
        for requested_date in sorted(set(pending), reverse=True)
        if requested_date != target
        and requested_date not in successful_dates
        and requested_date not in recent_dates
    ]
    stats["historical_skipped"] = 0 if include_historical else len(historical_dates)
    if include_historical:
        ordered_dates.extend(historical_dates)
    ordered_dates = list(dict.fromkeys(ordered_dates))
    stats["deferred"] = max(0, len(ordered_dates) - limit)
    if not ordered_dates:
        if cursor and include_historical:
            _write_grouped_cursor(db, backfill_target, None, "complete")
        return ()

    dates_to_process = ordered_dates[:limit]
    _progress(
        f"Grouped stage: {len(dates_to_process)} date(s) to process, "
        f"{stats['deferred']} deferred, "
        f"{stats.get('historical_skipped', 0)} historical skipped"
    )
    succeeded_dates: list[date] = []
    for index, requested_date in enumerate(dates_to_process):
        stats["attempted"] += 1
        _progress(
            f"Grouped {index + 1}/{len(dates_to_process)}: "
            f"fetching {requested_date.isoformat()}"
        )
        try:
            grouped_bars = adapter.fetch_grouped_daily_bars(
                requested_date, set(tickers)
            )
            known = set(tickers)
            valid_bars = [
                bar
                for bar in grouped_bars
                if bar.ticker.strip().upper() in known
                and bar.date == requested_date
                and bar.date <= target
            ]
            inserted, updated = upsert_bars_bulk(db, valid_bars)
            saved = inserted + updated
            stats["inserted"] += inserted
            stats["updated"] += updated
            if not valid_bars:
                stats["empty"] += 1
            stats["succeeded"] += 1
            stats["status"] = (
                "empty responses"
                if stats["empty"] == stats["succeeded"]
                else "ok"
            )
            _write_grouped_date_log(
                db,
                requested_date,
                saved,
                "success" if valid_bars else "empty",
                f"Grouped request returned {len(valid_bars)} known-ticker bars.",
            )
            succeeded_dates.append(requested_date)
            _progress(
                f"Grouped {index + 1}/{len(dates_to_process)}: "
                f"{requested_date.isoformat()} done, {len(valid_bars)} known-ticker bars, "
                f"{inserted} inserted, {updated} updated"
            )
        except MarketDataRateLimitError as exc:
            stats["failed"] += 1
            stats["rate_limited"] += 1
            stats["status"] = f"stopped ({_safe_exception_message(exc)})"
            _write_grouped_date_log(
                db, requested_date, 0, "failure", _safe_exception_message(exc)
            )
            _progress(
                f"Grouped {index + 1}/{len(dates_to_process)}: "
                f"{requested_date.isoformat()} failed: {_safe_exception_message(exc)}"
            )
            break
        except MarketDataForbiddenError as exc:
            stats["failed"] += 1
            stats["source_unavailable"] += 1
            stats["status"] = f"unavailable ({_safe_exception_message(exc)})"
            _write_grouped_date_log(
                db, requested_date, 0, "failure", _safe_exception_message(exc)
            )
            _progress(
                f"Grouped {index + 1}/{len(dates_to_process)}: "
                f"{requested_date.isoformat()} failed: {_safe_exception_message(exc)}"
            )
            break
        except (
            MarketDataRequestError,
            MarketDataConfigurationError,
            MarketDataSourcesUnavailableError,
        ) as exc:
            stats["failed"] += 1
            stats["source_unavailable"] += 1
            stats["status"] = f"unavailable ({_safe_exception_message(exc)})"
            _write_grouped_date_log(
                db, requested_date, 0, "failure", _safe_exception_message(exc)
            )
            _progress(
                f"Grouped {index + 1}/{len(dates_to_process)}: "
                f"{requested_date.isoformat()} failed: {_safe_exception_message(exc)}"
            )
            break

    remaining = ordered_dates[len(succeeded_dates) :]
    historical_remaining = [item for item in remaining if item != target]
    if historical_remaining:
        _write_grouped_cursor(
            db, backfill_target, historical_remaining[0], "pending"
        )
    elif remaining and remaining[0] == target:
        _write_grouped_cursor(db, backfill_target, target, "pending")
    elif cursor or ordered_dates:
        _write_grouped_cursor(db, backfill_target, None, "complete")
    return tuple(succeeded_dates)


def _prioritize_gap_tickers(
    tickers: list[str],
    latest: dict[str, date | None],
    last_cursor: str | None,
    rotation_universe: list[str] | None = None,
) -> list[str]:
    """Order tickers: no bars first, then oldest stored date, rotated past last_cursor."""
    universe = sorted(set(rotation_universe or tickers))
    positions = {ticker: index for index, ticker in enumerate(universe)}
    cursor_position = positions.get(last_cursor, -1) if last_cursor else -1

    def rotated_position(ticker: str) -> int:
        return (positions.get(ticker, len(universe)) - cursor_position - 1) % max(
            len(universe), 1
        )

    no_bars = sorted(
        (t for t in tickers if latest.get(t) is None),
        key=rotated_position,
    )
    stale_with_dates = sorted(
        (t for t in tickers if latest.get(t) is not None),
        key=lambda t: (latest[t], rotated_position(t)),
    )
    return no_bars + stale_with_dates


def _call_gap_fill(
    db,
    ticker: str,
    adapter,
    latest_known: tuple[date | None, float | None],
) -> tuple[list, str]:
    fetch = ensure_ticker_bars_up_to_today
    parameters = inspect.signature(fetch).parameters
    kwargs = {}
    if "adapter" in parameters:
        kwargs["adapter"] = adapter
    if "latest_known" in parameters:
        kwargs["latest_known"] = latest_known
    if "load_chart_bars" in parameters:
        kwargs["load_chart_bars"] = False
    return fetch(db, ticker, **kwargs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--grouped-date-limit",
        type=int,
        default=DEFAULT_GROUPED_DATE_LIMIT,
        help="Maximum grouped dates to request this run (1-100).",
    )
    parser.add_argument(
        "--include-historical-backfill",
        action="store_true",
        help="Also process old grouped historical dates (default: recent only).",
    )
    args = parser.parse_args(argv if argv is not None else [])
    if not 1 <= args.grouped_date_limit <= MAX_GROUPED_DATE_LIMIT:
        parser.error(
            f"--grouped-date-limit must be between 1 and {MAX_GROUPED_DATE_LIMIT}"
        )

    target = effective_target_date()
    settings = get_settings()
    adapter = get_market_data_adapter()

    with SessionLocal() as db:
        tickers = known_tickers(db)
        _progress(
            f"Nightly fetch: {len(tickers)} known tickers, target completed day = {target}"
        )

        initial_fetch_log_id = db.scalar(select(func.max(ApiFetchLog.id))) or 0
        initial_latest = latest_stored_dates(db)
        already_current = [
            t for t in tickers if initial_latest.get(t) is not None and initial_latest[t] >= target
        ]
        missing_tickers = [
            t for t in tickers if initial_latest.get(t) is None or initial_latest[t] < target
        ]
        _progress(
            f"Initial coverage: {len(already_current)}/{len(tickers)} current, "
            f"{len(missing_tickers)} missing target date"
        )

        # Track per-source metrics for transparent reporting.
        bulk_stats = {
            "configured": bool(getattr(adapter, "is_bulk_configured", False)),
            "batches": 0,
            "requests": 0,
            "pages": 0,
            "inserted": 0,
            "updated": 0,
            "failed": 0,
            "invalid_symbols": set(),
            "status": (
                "pending"
                if getattr(adapter, "is_bulk_configured", False) and missing_tickers
                else (
                    "not_needed"
                    if getattr(adapter, "is_bulk_configured", False)
                    else "not_configured (falling through)"
                )
            ),
        }
        grouped_stats = {
            "attempted": 0,
            "succeeded": 0,
            "failed": 0,
            "empty": 0,
            "inserted": 0,
            "updated": 0,
            "deferred": 0,
            "historical_skipped": 0,
            "rate_limited": 0,
            "source_unavailable": 0,
            "status": "skipped",
        }
        gap_stats = {
            "attempted": 0,
            "rate_limited": 0,
            "source_unavailable": 0,
            "circuit_breaker_stopped": False,
        }

        # Stage 1: Grouped whole-market history, capped and resumed by date.
        grouped_adapter = adapter
        _run_grouped_stage(
            db,
            grouped_adapter,
            tickers,
            initial_latest,
            target,
            settings.history_start_date,
            args.grouped_date_limit,
            grouped_stats,
            include_historical=args.include_historical_backfill,
        )
        latest_after_grouped = (
            latest_stored_dates(db)
            if grouped_stats["inserted"] + grouped_stats["updated"] > 0
            else initial_latest
        )
        still_missing = [
            ticker
            for ticker in missing_tickers
            if latest_after_grouped.get(ticker) is None
            or latest_after_grouped[ticker] < target
        ]
        _progress(
            f"After grouped stage: {len(missing_tickers) - len(still_missing)} resolved, "
            f"{len(still_missing)} still missing target date"
        )
        if bulk_stats["configured"] and not still_missing:
            bulk_stats["status"] = "not_needed (grouped coverage complete)"

        # Stage 2: Optional multi-symbol bulk history for remaining target gaps.
        if still_missing and bulk_stats["configured"]:
            recent_missing = [
                t
                for t in still_missing
                if latest_after_grouped.get(t) is not None
                and (target - latest_after_grouped[t]).days <= 30  # type: ignore[operator]
            ]
            backfill_missing = [
                t for t in still_missing if t not in set(recent_missing)
            ]
            ranges: list[tuple[list[str], date]] = []
            if recent_missing:
                recent_start = min(
                    latest_after_grouped[t] + timedelta(days=1)  # type: ignore[operator]
                    for t in recent_missing
                )
                ranges.append((recent_missing, recent_start))
            if backfill_missing:
                ranges.append((backfill_missing, settings.history_start_date))

            def save_bulk_page(page_bars, symbols, start):
                requested = set(symbols)
                eligible = [
                    bar
                    for bar in page_bars
                    if bar.ticker.strip().upper() in requested
                    and start <= bar.date <= target
                ]
                inserted, updated = upsert_bars_bulk(db, eligible)
                bulk_stats["inserted"] += inserted
                bulk_stats["updated"] += updated

            try:
                for batch_symbols, batch_start in ranges:
                    def save_page(page_bars, symbols=batch_symbols, start=batch_start):
                        save_bulk_page(page_bars, symbols, start)

                    fetch_bulk = adapter.fetch_bulk_daily_bars
                    supports_streaming = "on_bars" in inspect.signature(
                        fetch_bulk
                    ).parameters
                    if supports_streaming:
                        res = fetch_bulk(
                            batch_symbols,
                            batch_start,
                            target,
                            on_bars=save_page,
                        )
                    else:
                        res = fetch_bulk(batch_symbols, batch_start, target)
                    bulk_stats["batches"] += res.batches_attempted
                    bulk_stats["requests"] += res.requests_made
                    bulk_stats["pages"] += res.pages_fetched
                    bulk_stats["invalid_symbols"].update(res.failed_symbols)
                    if not supports_streaming:
                        save_bulk_page(res.bars, batch_symbols, batch_start)
                bulk_stats["status"] = (
                    "partial_invalid_symbols"
                    if bulk_stats["invalid_symbols"]
                    else "ok"
                )
            except MarketDataEntitlementError as exc:
                bulk_stats["failed"] += 1
                partial = getattr(exc, "bulk_result", None)
                if partial is not None:
                    bulk_stats["batches"] += partial.batches_attempted
                    bulk_stats["requests"] += partial.requests_made
                    bulk_stats["pages"] += partial.pages_fetched
                    bulk_stats["invalid_symbols"].update(partial.failed_symbols)
                bulk_stats["status"] = f"entitlement_unavailable ({_safe_exception_message(exc)})"
            except MarketDataRateLimitError as exc:
                bulk_stats["failed"] += 1
                partial = getattr(exc, "bulk_result", None)
                if partial is not None:
                    bulk_stats["batches"] += partial.batches_attempted
                    bulk_stats["requests"] += partial.requests_made
                    bulk_stats["pages"] += partial.pages_fetched
                    bulk_stats["invalid_symbols"].update(partial.failed_symbols)
                bulk_stats["status"] = f"rate_limited ({_safe_exception_message(exc)})"
            except (MarketDataRequestError, MarketDataConfigurationError) as exc:
                bulk_stats["failed"] += 1
                partial = getattr(exc, "bulk_result", None)
                if partial is not None:
                    bulk_stats["batches"] += partial.batches_attempted
                    bulk_stats["requests"] += partial.requests_made
                    bulk_stats["pages"] += partial.pages_fetched
                    bulk_stats["invalid_symbols"].update(partial.failed_symbols)
                bulk_stats["status"] = f"unavailable ({_safe_exception_message(exc)})"

        # Recompute latest dates via grouped SQL only if bulk saved bars.
        latest_after_bulk = (
            latest_stored_dates(db)
            if bulk_stats["inserted"] + bulk_stats["updated"] > 0
            else latest_after_grouped
        )
        gap_tickers = [
            t
            for t in missing_tickers
            if latest_after_bulk.get(t) is None or latest_after_bulk[t] < target
        ]

        # Stage 3: Gap-only individual requests (prioritized + cursor-rotated)
        outcomes: dict[str, list[str]] = {
            "updated": [],
            "already_current": list(already_current),
            "no_bars_returned": [],
            "still_stale_after_fetch": [],
            "failed": [],
        }
        exceptions: dict[str, str] = {}
        attempted_sources: dict[str, str] = {}

        # Tickers resolved by Stage 1 / Stage 2 are already updated!
        gap_set = set(gap_tickers)
        for t in missing_tickers:
            if t not in gap_set:
                outcomes["updated"].append(t)

        if gap_tickers:
            latest_closes = latest_stored_closes(db, gap_tickers)
            last_cursor = _read_gap_cursor(db)
            prioritized = _prioritize_gap_tickers(
                gap_tickers,
                latest_after_bulk,
                last_cursor,
                rotation_universe=tickers,
            )
            last_attempted: str | None = None
            _progress(f"Gap-fill stage: {len(prioritized)} ticker(s) to attempt")

            for idx, ticker in enumerate(prioritized):
                gap_stats["attempted"] += 1
                last_attempted = ticker
                if idx == 0 or (idx + 1) % 10 == 0 or idx + 1 == len(prioritized):
                    _progress(
                        f"Gap-fill {idx + 1}/{len(prioritized)}: attempting {ticker}"
                    )
                try:
                    _bars, source = _call_gap_fill(
                        db,
                        ticker,
                        adapter,
                        (latest_after_bulk.get(ticker), latest_closes.get(ticker)),
                    )
                    attempted_sources[ticker] = source
                except MarketDataRateLimitError as exc:
                    db.rollback()
                    message = _safe_exception_message(exc)
                    gap_stats["rate_limited"] += 1
                    gap_stats["circuit_breaker_stopped"] = True
                    outcomes["failed"].append(ticker)
                    exceptions[ticker] = message
                    for remaining_ticker in prioritized[idx + 1 :]:
                        gap_stats["rate_limited"] += 1
                        outcomes["failed"].append(remaining_ticker)
                        exceptions[remaining_ticker] = "skipped after rate-limit circuit breaker"
                    break
                except (MarketDataForbiddenError, MarketDataSourcesUnavailableError) as exc:
                    db.rollback()
                    message = _safe_exception_message(exc)
                    gap_stats["source_unavailable"] += 1
                    gap_stats["circuit_breaker_stopped"] = True
                    outcomes["failed"].append(ticker)
                    exceptions[ticker] = message
                    for remaining_ticker in prioritized[idx + 1 :]:
                        outcomes["failed"].append(remaining_ticker)
                        exceptions[remaining_ticker] = (
                            "skipped after all configured history sources were unavailable"
                        )
                    break
                except Exception as exc:  # one ticker must not stop the batch
                    db.rollback()
                    message = _safe_exception_message(exc)
                    outcomes["failed"].append(ticker)
                    exceptions[ticker] = message

            if last_attempted:
                _write_gap_cursor(
                    db,
                    last_attempted,
                    f"Last gap-fill ticker attempted for {target.isoformat()}",
                )

        latest = latest_stored_dates(db)
        gap_changes = db.execute(
            select(ApiFetchLog.adapter_name, func.sum(ApiFetchLog.bars_saved))
            .where(
                ApiFetchLog.id > initial_fetch_log_id,
                ApiFetchLog.fetch_type == "daily_bars",
            )
            .group_by(ApiFetchLog.adapter_name)
        ).all()
        gap_changes_text = ", ".join(
            f"{source}={int(count or 0)}" for source, count in gap_changes
        ) or "none"
        for ticker, source in attempted_sources.items():
            after = latest.get(ticker)
            if after is not None and after >= target:
                outcomes["updated"].append(ticker)
            elif source == "fetched_live_and_saved":
                outcomes["still_stale_after_fetch"].append(ticker)
            else:
                outcomes["no_bars_returned"].append(ticker)

        incomplete = [
            ticker
            for ticker in tickers
            if latest.get(ticker) is None or latest[ticker] < target
        ]
        count = len(tickers)
        current_count = count - len(incomplete)

        print(
            "Source summary: "
            f"bulk[configured={bulk_stats['configured']}, status={bulk_stats['status']}, "
            f"batches={bulk_stats['batches']}, requests={bulk_stats['requests']}, "
            f"pages={bulk_stats['pages']}, failed={bulk_stats['failed']}, "
            f"inserted={bulk_stats['inserted']}, updated={bulk_stats['updated']}, "
            f"invalid_symbols={len(bulk_stats['invalid_symbols'])}], "
            f"grouped[attempted={grouped_stats['attempted']}, succeeded={grouped_stats['succeeded']}, "
            f"failed={grouped_stats['failed']}, empty={grouped_stats['empty']}, "
            f"rate_limited={grouped_stats['rate_limited']}, "
            f"source_unavailable={grouped_stats['source_unavailable']}, "
            f"inserted={grouped_stats['inserted']}, updated={grouped_stats['updated']}, "
            f"deferred={grouped_stats.get('deferred', 0)}, status={grouped_stats['status']}], "
            f"gap_fill[attempted={gap_stats['attempted']}, rate_limited={gap_stats['rate_limited']}, "
            f"source_unavailable={gap_stats['source_unavailable']}, "
            f"bars_changed_by_source={gap_changes_text}, "
            f"stopped={gap_stats['circuit_breaker_stopped']}]"
        )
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
                (name for name, names in outcomes.items() if ticker in names),
                "failed",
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
    raise SystemExit(main(sys.argv[1:]))
