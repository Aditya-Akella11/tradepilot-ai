from datetime import date

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import ApiFetchLog, PriceBarDaily, StockProfile
from scripts import fetch_daily


@pytest.fixture()
def nightly_db(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(fetch_daily, "SessionLocal", factory)
    monkeypatch.setattr(fetch_daily, "effective_target_date", lambda: date(2026, 12, 14))
    yield factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def add_profile(db, ticker):
    db.add(StockProfile(
        ticker=ticker,
        name=f"{ticker} Test",
        sector="Technology",
        market_cap="$1B",
        pe_ratio="20",
        dividend_yield="0",
    ))
    db.commit()


def add_bar(db, ticker, bar_date):
    db.add(PriceBarDaily(
        ticker=ticker,
        date=bar_date,
        open=100,
        high=101,
        low=99,
        close=100,
        volume=1000,
    ))
    db.commit()


def test_already_current_makes_no_provider_call(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 14))

    called = False

    def should_not_fetch(db, ticker):
        nonlocal called
        called = True
        raise AssertionError("provider call made for current ticker")

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", should_not_fetch)

    assert fetch_daily.main() == 0
    assert not called
    assert "Outcome counts: 0 updated, 1 already_current" in capsys.readouterr().out


def test_stale_target_bar_is_updated(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 11))

    def fetch_and_save(db, ticker):
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", fetch_and_save)

    assert fetch_daily.main() == 0
    assert "1 updated, 0 already_current" in capsys.readouterr().out


def test_no_bars_returned_is_incomplete(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 11))

    monkeypatch.setattr(
        fetch_daily,
        "ensure_ticker_bars_up_to_today",
        lambda db, ticker: ([], "from_database"),
    )

    assert fetch_daily.main() != 0
    out = capsys.readouterr().out
    assert "1 no_bars_returned" in out
    assert "AAPL | no_bars_returned | 2026-12-11" in out
    assert "Coverage incomplete:" in out


def test_still_stale_after_fetch_is_incomplete(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 11))

    def stale_fetch(db, ticker):
        add_bar(db, ticker, date(2026, 12, 12))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", stale_fetch)

    assert fetch_daily.main() != 0
    out = capsys.readouterr().out
    assert "1 still_stale_after_fetch" in out
    assert "AAPL | still_stale_after_fetch | 2026-12-12" in out


def test_profile_without_bars_is_detected(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "MSFT")

    monkeypatch.setattr(
        fetch_daily,
        "ensure_ticker_bars_up_to_today",
        lambda db, ticker: ([], "from_database"),
    )

    assert fetch_daily.main() != 0
    out = capsys.readouterr().out
    assert "MSFT | no_bars_returned | no bars" in out
    assert "Coverage incomplete:" in out


def test_exception_does_not_stop_other_tickers(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_profile(db, "MSFT")
        add_bar(db, "AAPL", date(2026, 12, 11))
        add_bar(db, "MSFT", date(2026, 12, 11))

    def sometimes_fail(db, ticker):
        if ticker == "AAPL":
            raise RuntimeError("provider unavailable")
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", sometimes_fail)

    assert fetch_daily.main() != 0
    out = capsys.readouterr().out
    assert "1 failed" in out
    assert "AAPL | failed | 2026-12-11 | provider unavailable" in out
    assert "1 updated" in out


def test_outcome_counts_and_complete_coverage(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_profile(db, "MSFT")
        add_bar(db, "AAPL", date(2026, 12, 14))
        add_bar(db, "MSFT", date(2026, 12, 13))

    def fetch_msft(db, ticker):
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", fetch_msft)

    assert fetch_daily.main() == 0
    out = capsys.readouterr().out
    assert "Outcome counts: 1 updated, 1 already_current, 0 no_bars_returned, 0 still_stale_after_fetch, 0 failed" in out
    assert "Coverage complete: 2/2 tickers current through 2026-12-14" in out


def test_latest_dates_are_loaded_with_grouped_query_only(nightly_db, monkeypatch):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 11))
        add_profile(db, "MSFT")
        add_bar(db, "MSFT", date(2026, 12, 14))

    calls = []
    original = fetch_daily.latest_stored_dates

    def counted_latest(db):
        calls.append("grouped")
        return original(db)

    monkeypatch.setattr(fetch_daily, "latest_stored_dates", counted_latest)

    def update_aapl(db, ticker):
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", update_aapl)

    assert fetch_daily.main() == 0
    assert len(calls) == 2


def test_grouped_then_bulk_then_gap_fill_order_and_zero_calls_for_current(
    nightly_db, monkeypatch, capsys
):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_profile(db, "MSFT")
        add_profile(db, "NVDA")
        add_profile(db, "TSLA")
        add_bar(db, "AAPL", date(2026, 12, 14))  # already current
        add_bar(db, "MSFT", date(2026, 12, 11))  # updated by bulk
        add_bar(db, "NVDA", date(2026, 12, 11))  # updated by grouped
        add_bar(db, "TSLA", date(2026, 12, 11))  # updated by individual gap fill

    stage_calls = []

    class FakeBulkResult:
        bars = [
            fetch_daily.DailyBarData(
                ticker="MSFT",
                date=date(2026, 12, 14),
                open=100,
                high=101,
                low=99,
                close=100.5,
                volume=1000,
            ),
            # Future/incomplete bar after target must NEVER be stored
            fetch_daily.DailyBarData(
                ticker="MSFT",
                date=date(2026, 12, 15),
                open=101,
                high=102,
                low=100,
                close=101.5,
                volume=1000,
            ),
        ]
        batches_attempted = 1
        requests_made = 1
        pages_fetched = 1
        failed_symbols = set()

    class FakeAdapter:
        is_bulk_configured = True

        def fetch_bulk_daily_bars(self, symbols, start_date, end_date):
            stage_calls.append(("bulk", sorted(symbols)))
            assert "AAPL" not in symbols
            return FakeBulkResult()

        def fetch_grouped_daily_bars(self, target_date, known_tickers):
            stage_calls.append(("grouped", target_date, sorted(known_tickers)))
            assert known_tickers == {"AAPL", "MSFT", "NVDA", "TSLA"}
            return [
                fetch_daily.DailyBarData(
                    ticker="NVDA",
                    date=date(2026, 12, 14),
                    open=120,
                    high=121,
                    low=119,
                    close=120.5,
                    volume=2000,
                )
            ]

    monkeypatch.setattr(fetch_daily, "get_market_data_adapter", lambda: FakeAdapter())

    def gap_fill(db, ticker):
        stage_calls.append(("gap", ticker))
        assert ticker == "TSLA"
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", gap_fill)

    assert fetch_daily.main() == 0
    out = capsys.readouterr().out
    assert "3 updated, 1 already_current" in out
    assert "Initial coverage: 1/4 current, 3 missing target date" in out
    assert "Grouped stage:" in out
    assert "Grouped 1/" in out
    assert "After grouped stage: 1 resolved, 2 still missing target date" in out
    assert "Gap-fill stage: 1 ticker(s) to attempt" in out
    assert "Gap-fill 1/1: attempting TSLA" in out
    assert "Coverage complete: 4/4 tickers current through 2026-12-14" in out
    grouped_dates = [c[1] for c in stage_calls if c[0] == "grouped"]
    assert grouped_dates[0] == date(2026, 12, 14)
    assert grouped_dates[1:4] == [
        date(2026, 12, 11),
        date(2026, 12, 10),
        date(2026, 12, 9),
    ]
    assert [c[0] for c in stage_calls[-2:]] == ["bulk", "gap"]

    with nightly_db() as db:
        dates = fetch_daily.latest_stored_dates(db)
        assert dates["MSFT"] == date(2026, 12, 14)  # 2026-12-15 was not stored


def test_gap_fill_prioritizes_no_bars_and_stalest_first_with_cursor(
    nightly_db, monkeypatch
):
    with nightly_db() as db:
        add_profile(db, "AAA")
        add_profile(db, "BBB")
        add_profile(db, "CCC")
        add_bar(db, "AAA", date(2026, 12, 11))  # 1 day behind
        add_bar(db, "BBB", date(2026, 12, 4))   # stalest with bars
        # CCC has no bars at all

    order = []

    class NoBulkAdapter:
        is_bulk_configured = False

        def fetch_grouped_daily_bars(self, *_args, **_kwargs):
            return []

    monkeypatch.setattr(fetch_daily, "get_market_data_adapter", lambda: NoBulkAdapter())

    def record_gap(db, ticker):
        order.append(ticker)
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", record_gap)

    assert fetch_daily.main() == 0
    assert order == ["CCC", "BBB", "AAA"]


def test_nightly_gap_fill_receives_latest_values_without_chart_history(
    nightly_db, monkeypatch
):
    with nightly_db() as db:
        add_profile(db, "AAA")
        add_bar(db, "AAA", date(2026, 12, 11))

    class NoBulkAdapter:
        is_bulk_configured = False

        def fetch_grouped_daily_bars(self, *_args, **_kwargs):
            return []

    monkeypatch.setattr(fetch_daily, "get_market_data_adapter", lambda: NoBulkAdapter())
    received = {}

    def gap_fill(
        db, ticker, *, adapter=None, latest_known=None, load_chart_bars=True
    ):
        received.update(
            ticker=ticker,
            adapter=adapter,
            latest_known=latest_known,
            load_chart_bars=load_chart_bars,
        )
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", gap_fill)

    assert fetch_daily.main() == 0
    assert received["ticker"] == "AAA"
    assert received["latest_known"] == (date(2026, 12, 11), 100.0)
    assert received["load_chart_bars"] is False


def test_gap_cursor_rotates_when_last_attempt_is_no_longer_pending():
    latest = {
        "AAA": date(2026, 12, 11),
        "BBB": date(2026, 12, 11),
        "CCC": date(2026, 12, 11),
    }

    ordered = fetch_daily._prioritize_gap_tickers(
        ["AAA", "CCC"],
        latest,
        "BBB",
        rotation_universe=["AAA", "BBB", "CCC"],
    )

    assert ordered == ["CCC", "AAA"]


def test_grouped_fetch_requests_only_recent_dates_missing_from_coverage():
    assert fetch_daily._missing_weekdays(
        [date(2026, 12, 11)],
        date(2026, 12, 14),
        date(2026, 12, 1),
    ) == [date(2026, 12, 14)]


def test_grouped_fetch_covers_every_missing_completed_weekday():
    assert fetch_daily._missing_weekdays(
        [date(2026, 12, 9), None],
        date(2026, 12, 14),
        date(2026, 12, 10),
    ) == [
        date(2026, 12, 10),
        date(2026, 12, 11),
        date(2026, 12, 14),
    ]


def test_grouped_backfill_is_capped_target_first_and_resumes(
    nightly_db, monkeypatch, capsys
):
    with nightly_db() as db:
        add_profile(db, "AAA")

    from app.config import get_settings

    monkeypatch.setattr(
        get_settings(), "history_start_date", date(2026, 12, 1)
    )
    grouped_dates = []

    class NoBulkAdapter:
        is_bulk_configured = False

        def fetch_grouped_daily_bars(self, requested_date, _tickers):
            grouped_dates.append(requested_date)
            return []

    monkeypatch.setattr(fetch_daily, "get_market_data_adapter", lambda: NoBulkAdapter())
    monkeypatch.setattr(
        fetch_daily,
        "ensure_ticker_bars_up_to_today",
        lambda *_args, **_kwargs: ([], "from_database"),
    )

    assert fetch_daily.main(["--grouped-date-limit", "2"]) != 0
    assert grouped_dates == [date(2026, 12, 14), date(2026, 12, 11)]
    output = capsys.readouterr().out
    assert "deferred=8" in output

    with nightly_db() as db:
        cursor = db.scalar(
            select(ApiFetchLog)
            .where(ApiFetchLog.fetch_type == fetch_daily.GROUPED_CURSOR_FETCH_TYPE)
            .order_by(ApiFetchLog.id.desc())
        )
        assert cursor is not None
        assert cursor.status == "pending"

    grouped_dates.clear()
    assert fetch_daily.main(["--grouped-date-limit", "2"]) != 0
    assert grouped_dates == [date(2026, 12, 14), date(2026, 12, 11)]


def test_gap_fill_stops_cleanly_when_rate_limited(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        for sym in ("AAA", "BBB", "CCC", "DDD"):
            add_profile(db, sym)
            add_bar(db, sym, date(2026, 12, 11))

    class NoBulkAdapter:
        is_bulk_configured = False

        def fetch_grouped_daily_bars(self, *_args, **_kwargs):
            return []

    monkeypatch.setattr(fetch_daily, "get_market_data_adapter", lambda: NoBulkAdapter())

    attempts = []

    def always_rate_limited(db, ticker):
        attempts.append(ticker)
        raise fetch_daily.MarketDataRateLimitError("all sources rate limited")

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", always_rate_limited)

    assert fetch_daily.main() == 1
    assert len(attempts) == 1  # stopped immediately instead of hammering all 4
    out = capsys.readouterr().out
    assert "Coverage incomplete: 0/4 tickers current through 2026-12-14" in out
    assert "4 failed" in out


def test_upsert_bars_idempotent_and_updates_revisions(nightly_db):
    from app.services.market_service import _save_bars_idempotent, upsert_bars_bulk
    from app.adapters.market_data import DailyBarData

    with nightly_db() as db:
        b1 = DailyBarData("AAPL", date(2026, 12, 14), 100, 102, 99, 101, 1000)
        assert upsert_bars_bulk(db, [b1]) == (1, 0)
        assert _save_bars_idempotent(db, [b1]) == 0  # idempotent on duplicate

        # Revised bar updates values without creating duplicate row
        b1_rev = DailyBarData("AAPL", date(2026, 12, 14), 100, 103, 99, 102.5, 1500)
        assert upsert_bars_bulk(db, [b1_rev]) == (0, 1)
        rows = db.query(PriceBarDaily).filter_by(ticker="AAPL", date=date(2026, 12, 14)).all()
        assert len(rows) == 1
        assert rows[0].close == 102.5
        assert rows[0].volume == 1500


def test_postgres_bulk_upsert_counts_without_preselecting_existing_rows():
    class Result:
        def scalars(self):
            return iter((True, False))

    class FakeDB:
        bind = type("Bind", (), {"dialect": postgresql.dialect()})()

        def __init__(self):
            self.statements = []

        def execute(self, statement):
            self.statements.append(statement)
            return Result()

        def commit(self):
            pass

    db = FakeDB()
    bars = [
        fetch_daily.DailyBarData(
            ticker=ticker,
            date=date(2026, 12, 14),
            open=100,
            high=101,
            low=99,
            close=100,
            volume=100,
        )
        for ticker in ("AAA", "BBB")
    ]

    assert fetch_daily.upsert_bars_bulk(db, bars) == (1, 1)
    assert len(db.statements) == 1
    assert "RETURNING (xmax = 0)" in str(
        db.statements[0].compile(dialect=postgresql.dialect())
    )
